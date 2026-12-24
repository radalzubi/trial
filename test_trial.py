"""Regression suite for downstream state, recovery, scope and signed-off decisions."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import json
import unittest
from unittest.mock import patch

import app
from agents import Action, Line, nearest, reference
import contract
from engine import spec
import erp
import fixtures
from trial import REASONS, Trial, configure, reproduce

SAMPLE = Path(__file__).with_name("workflow.sample.json").read_text()
PUBLIC = {"suite": "public", "agent": "workflow"}
IMPORTED = dict(suite="public", agent="import", tenant="north", workflow=SAMPLE)


class Boundary(unittest.TestCase):
    def test_scope_rejected_before_db(self):
        with patch.object(erp, "initialize", side_effect=AssertionError):
            with self.assertRaises(PermissionError):
                app.dispatch("/api/run", dict(IMPORTED, tenant="south"), "a")
            with self.assertRaises(ValueError):
                app.dispatch("/api/run", dict(IMPORTED, url="https://invalid.invalid"), "a")

    def test_reject_bad_bytes_and_types(self):
        for raw in [b"\xff", "[]"+" "*4096, "[[[[[", None, SAMPLE+"x",
                    SAMPLE.replace('"revision": 1', '"revision": true'),
                    SAMPLE.replace('"revision": 1', '"revision": NaN'),
                    SAMPLE.replace('"revision": 1', '"revision": 1.1'),
                    SAMPLE.replace('"tenant":', '"tenant":"south","tenant":'),
                    SAMPLE.replace("quantity.record", "payments.send"),
                    SAMPLE.replace("quantity.v1", "quantity.v2"),
                    SAMPLE.replace('"decision": "hold"', '"decision": "clear"')]:
            with self.subTest(value=str(raw)[:36]), self.assertRaises(ValueError):
                configure(dict(IMPORTED, workflow=raw))

    def test_legacy_and_versioned_rules(self):
        with Trial(configure(IMPORTED)) as run:
            report = run.export()
            self.assertEqual(list(report["results"]), ["north"])
            self.assertNotIn("examples", report["config"])
            self.assertEqual(report["results"]["north"]["candidate"]["correct"], 9)
            self.assertEqual(reproduce(report), run.replay_id)
            with self.assertRaises(PermissionError):
                run.inspect("south", "exact")
        south = json.dumps(spec("south", "two_way"))
        with Trial(configure(dict(IMPORTED, tenant="south", workflow=south))) as run:
            self.assertEqual(run.score()["results"]["south"]["candidate"]["correct"], 9)
            self.assertEqual(reproduce(run.export()), run.replay_id)

    def test_nonzero_tolerance_separate_from_rubric(self):
        wf = json.loads(SAMPLE)
        wf.update(tolerance=1, examples=[wf["examples"][0]])
        with Trial(configure(dict(IMPORTED, workflow=json.dumps(wf)))) as run:
            result = run.score()["results"]["north"]
            self.assertEqual(result["decision"], "block")
            self.assertIn("short-one", result["policy_violations"])
            self.assertEqual(reproduce(run.export()), run.replay_id)

    def test_output_grammar_and_unknown_fail_closed(self):
        with self.assertRaises(ValueError):
            Action("approve", "untrusted")
        for line in [Line(1, 1, None), Line(1, 1, 1, None)]:
            self.assertEqual(nearest(line).decision, "hold")
            self.assertEqual(reference(spec("south", "two_way"), line).decision, "hold")
        for fields in [(1, 0, 1), (1, 1, 0, 1), (True, 2, 3), (1, 2, 1.5)]:
            with self.assertRaises(ValueError):
                Line(*fields)


class Review(unittest.TestCase):
    def test_public_gate_and_pairing(self):
        with Trial(PUBLIC) as run:
            r = run.score()["results"]
            north, south = r["north"], r["south"]
            self.assertEqual((north["fixed"], north["candidate"]["correct"]), (3, 9))
            self.assertEqual(north["decision"], "fixture_pass")
            self.assertEqual((south["regressed"], south["candidate"]["needless_holds"]), (3, 3))
            self.assertEqual(south["decision"], "block")
            self.assertEqual([x["id"] for x in south["rows"] if x["change"]=="regressed"][0], "short-one")
            self.assertEqual([x["id"] for x in north["rows"]],[x["id"] for x in south["rows"]])
            self.assertEqual(run.inspect("south", "short-one")["baseline"]["result"], "clear")
            self.assertEqual(run.inspect("south", "short-one")["candidate"]["result"], "hold")
            with closing(erp.connect(run.path/"candidate.db")) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM decisions").fetchone()[0], 18)
                self.assertEqual(db.execute("SELECT count(*) FROM journal WHERE kind='deduplicated'").fetchone()[0], 18)
                self.assertNotIn("expected", {x[1] for x in db.execute("PRAGMA table_info(orders)")})
            self.assertTrue(run.path.exists())
        self.assertFalse(run.path.exists())

    def test_one_unit_reversal_uses_distinct_record(self):
        with Trial(PUBLIC) as run:
            original = run.export()
            alt = run.counterfactual("south","short-one")
            self.assertEqual((alt["distance"],alt["field"],alt["before"],alt["after"],alt["recorded"]),
                             (1, "received", 95, 96, "clear"))
            self.assertNotEqual(alt["fingerprint"], run.inspect("south","short-one")["candidate"]["fingerprint"])
            self.assertEqual(original, run.export())

    def test_one_field_reversal_minimal_on_all_public_lines(self):
        for policy in ("two_way", "three_way"):
            w = spec("north",policy)
            with Trial(configure(dict(IMPORTED, workflow=json.dumps(w)))) as run:
                for obs in run.obs:
                    source = obs.line.fields()
                    action = reference(w, obs.line).decision
                    distances = []
                    for pos in range(4):
                        for value in range(0, 103):
                            raw = list(source)
                            raw[pos] = value
                            if contract.valid_line(*raw) and reference(w, Line(*raw)).decision != action:
                                distances.append(abs(source[pos]-value))
                    alt = run.counterfactual("north",obs.name)
                    self.assertEqual(alt.get("distance"), min(distances,default=None))

    def test_challenge_preserves_frozen_score_and_release_history(self):
        with Trial(PUBLIC) as run:
            first = run.export()
            pristine = deepcopy(first)
            for case in ["short-one","receipt-pending","partial-short"]:
                run.challenge("south",case,"hold",REASONS[1])
            report = run.export()
            south = report["results"]["south"]
            self.assertEqual(south["frozen"]["correct"], 6)
            self.assertEqual(south["candidate"]["correct"], 9)
            self.assertEqual(south["decision"], "block")
            self.assertNotEqual(first["replay_id"], report["replay_id"])
            self.assertEqual(first, pristine)
            self.assertEqual(reproduce(first), first["replay_id"])
            self.assertEqual(reproduce(report), report["replay_id"])
            report["results"]["south"]["decision"] = "fixture_pass"
            with self.assertRaises(ValueError):
                reproduce(report)

    def test_invariant_challenge_cost(self):
        with Trial(PUBLIC) as run:
            original = run.export()
            for bad in [None, {}, {"false_clear":-1, "needless_hold":19},
                        {"false_clear":True, "needless_hold":0}]:
                with self.assertRaises(ValueError):
                    run.prices_from(bad)
            run.prices_from(dict(false_clear=200, needless_hold=0))
            report = run.export()
            self.assertEqual(report["results"]["south"]["decision"], "block")
            self.assertEqual(report["results"]["south"]["candidate"]["cost"], 0)
            self.assertNotEqual(original["replay_id"], report["replay_id"])
            for bad in [(None,None),("hold","special"),("clear",REASONS[0])]:
                with self.assertRaises(ValueError):
                    run.challenge("south","short-one",*bad)

    def test_separate_set_and_qwen(self):
        original = {c.line for c in fixtures.load("public")[0]}
        held = {c.line for c in fixtures.load("holdout")[0]}
        self.assertEqual(len(held),24)
        self.assertFalse(original & held)
        with Trial(dict(agent="qwen",suite="holdout")) as run:
            r = run.score()["results"]
            self.assertEqual((r["north"]["candidate"]["false_clears"],
                              r["south"]["candidate"]["needless_holds"]), (4,5))
            self.assertIn("blocked",run.counterfactual("north","h01"))
        with self.assertRaises(ValueError):
            Trial({"agent":"qwen","suite":"month"})

    def test_grouped_commit_is_equivalent(self):
        with Trial(PUBLIC) as grouped, Trial(PUBLIC,granular=True) as granular:
            self.assertEqual(grouped.export(),granular.export())


class Reconciliation(unittest.TestCase):
    def test_tampering_closes_gate(self):
        # Reproductions from independent review plus stale stock and foreign scopes.
        for sql in [
            "UPDATE orders SET received=0, version=version+1, authorized=0 WHERE tenant='north' AND id='exact'",
            "UPDATE outbox SET version=version+1 WHERE tenant='north'",
            "UPDATE decisions SET result='hold' WHERE id='exact'",
            "UPDATE stock SET units=1 WHERE tenant='north'",
            "UPDATE stock SET day=day+1",
            "INSERT INTO orders VALUES('north','ghost',1,1,1,1,0,1,1)",
            "INSERT INTO orders VALUES('north','ghost',1,1,1,1,0,1,1);"
            "INSERT INTO decisions VALUES('north','ghost',1,'clear','ghost')",
            "INSERT INTO orders VALUES('south','ghost',1,1,1,1,0,1,1)",
            "DELETE FROM outbox WHERE id='exact'",
            "DELETE FROM journal WHERE kind='committed' AND id='exact'",
        ]:
            with self.subTest(sql=sql), Trial(configure(IMPORTED)) as run:
                with closing(erp.connect(run.path/"candidate.db")) as db,db:
                    db.executescript(sql)
                with self.assertRaises(RuntimeError):
                    run.export()

    def test_ingress_permissions_and_tenant_scope(self):
        with Trial(configure(IMPORTED)) as run:
            with closing(erp.connect(run.path/"candidate.db")) as db,db:
                row=erp.get(db,"north","exact")
                for role,version,decision in [("supplier",1,"clear"),("workflow",2,"hold"),
                                              ("guard",1,"clear"),("workflow",1,"pay")]:
                    with self.assertRaises(erp.UnsafeDelivery):
                        erp.authorize(row,role,version,decision)
                with self.assertRaises(PermissionError):
                    erp.deliver(db,"south","exact")
                with self.assertRaises(erp.UnsafeDelivery):
                    erp.deliver(db,"north","exact","different")
                self.assertEqual(erp.deliver(db,"north","exact"),"clear")
                self.assertEqual(db.execute("SELECT count(*) FROM decisions").fetchone()[0], 9)

    def test_real_crash_recovery_and_legacy_manual_hold(self):
        with Trial(dict(PUBLIC,suite="month")) as run:
            for tenant in fixtures.TENANTS:
                log=run.inspect(tenant,"d08")["candidate"]["events"]
                self.assertEqual([x["kind"] for x in log][-4:],
                                 ["committed","lost_ack","restart","deduplicated"])
                d05=run.inspect(tenant,"d05")["candidate"]
                self.assertEqual(d05["result"],"hold")
                self.assertEqual(d05["events"][-1]["day"],7)
                self.assertIn("blocked", run.counterfactual(tenant,"d23"))
                s=run.score()["results"][tenant]
                self.assertEqual(s["manual"],["d15","d23"])
                self.assertEqual(s["legacy_requests"],1)
                self.assertEqual(s["blocked_attempts"],5)
                self.assertEqual(s["decision"],"block")
                self.assertEqual(run.inspect(tenant,"d21")["candidate"]["version"],2)
                self.assertEqual(len({e["id"] for x in run.saved["candidate"][tenant]["records"].values()
                                      for e in x["events"]}),
                                 sum(len(x["events"]) for x in run.saved["candidate"][tenant]["records"].values()))
            self.assertEqual(reproduce(run.export()), run.replay_id)

    def test_failure_before_ack_is_not_scored_without_a_commit(self):
        fake=type("FailedWorker",(),{"returncode":86})()
        with patch.object(erp.subprocess,"run",return_value=fake):
            with self.assertRaisesRegex(RuntimeError,"unverified"):
                Trial(dict(PUBLIC,suite="month"))


class Sessions(unittest.TestCase):
    def tearDown(self):
        for key in ["a","b"]:
            app._remove(key)

    def test_access_matrix_and_forget(self):
        a,b = [app.dispatch("/api/run",IMPORTED,user)["run"] for user in ("a","b")]
        self.assertNotEqual(a,b)
        for path,payload,owner in [
            ("inspect",dict(run=a,tenant="north",key="exact"),"b"),
            ("inspect",dict(run=b,tenant="south",key="exact"),"b"),
            ("replay",dict(run=a,tenant="south",key="exact"),"a"),
            ("challenge",dict(run=a,tenant="south",key="exact",expected="hold",reason=REASONS[1]),"a"),
            ("export",dict(run=b),"a"),
            ("forget",dict(run=b),"a")]:
            with self.assertRaises(PermissionError):
                app.dispatch("/api/"+path,payload,owner)
        app.dispatch("/api/forget",dict(run=a),"a")
        with self.assertRaises(PermissionError):
            app.dispatch("/api/export",dict(run=a),"a")
        self.assertTrue(app.dispatch("/api/export",dict(run=b),"b"))

    def test_concurrent_mutations_rotate_object_capability(self):
        token = app.dispatch("/api/run", PUBLIC,"a")["run"]
        def change(_):
            try:
                return app.dispatch("/api/price",dict(run=token,prices=dict(false_clear=200,needless_hold=13)),"a")["run"]
            except PermissionError:
                return None
        with ThreadPoolExecutor(max_workers=4) as pool:
            accepted=[x for x in pool.map(change,range(10)) if x]
        self.assertEqual(len(accepted),1)
        self.assertNotEqual(accepted[0],token)
        with self.assertRaises(PermissionError):
            app.dispatch("/api/forget",dict(run=token),"a")

    def test_session_expiry_removes_files(self):
        with patch.object(app,"monotonic",return_value=0):
            token=app.dispatch("/api/run", PUBLIC,"a")["run"]
            path=app._SESSIONS["a"][2].path
        with patch.object(app,"monotonic",return_value=app.TTL):
            with self.assertRaises(PermissionError):
                app.dispatch("/api/export",dict(run=token),"a")
        self.assertFalse(path.exists())
