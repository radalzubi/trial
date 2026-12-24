"""Release packets must reproduce their source verdict and stay within scope."""

from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import app
from brief import current_brief, saved_brief
import erp
from trial import REASONS, Trial, configure, replay_report, reproduce

ROOT = Path(__file__).parent
PUBLIC = {"agent": "workflow", "suite": "public"}


def imported(tenant, suite="public"):
    workflow = json.loads((ROOT / "workflow.sample.json").read_bytes())
    workflow["tenant"] = tenant
    return configure(
        dict(agent="import", suite=suite, tenant=tenant, workflow=json.dumps(workflow))
    )


class Brief(unittest.TestCase):
    def test_reproduce_and_choose_fallback(self):
        payload = (ROOT / "checks/release.json").read_bytes()
        with Trial(PUBLIC) as run:
            south = current_brief(run, "south")
            north = current_brief(run, "north")
            self.assertEqual(run.export(), json.loads(payload))
            self.assertEqual(south, saved_brief(payload, "south"))
            for brief in (north, south):
                self.assertIn(brief["rollback"][1], run.export()["rollback"])
            self.assertEqual(south["markdown"], (ROOT / "checks/south.md").read_text())
            self.assertEqual(north["markdown"], (ROOT / "checks/north.md").read_text())
            self.assertEqual(south["delta"], "$42 more")
            self.assertEqual(north["delta"], "$750 less")
            self.assertIn("Restore it", south["rollback"][1])
            self.assertIn("Route this check to a person", north["rollback"][1])
            self.assertNotIn("south", json.dumps(north).lower())
            self.assertNotIn("north", json.dumps(south).lower())

    def test_changed_prices_and_open_challenges(self):
        with Trial(PUBLIC) as run:
            before = current_brief(run, "south")
            run.prices_from({"false_clear": 0, "needless_hold": 19})
            after = current_brief(run, "south")
            self.assertNotEqual(before["replay_id"], after["replay_id"])
            self.assertEqual(after["delta"], "$57 more")
            for row in after["work"]:
                run.challenge("south", row["case"], "hold", REASONS[0])
            changed = current_brief(run, "south")
            self.assertEqual(changed["disputed"], 3)
            self.assertEqual(changed["after"]["correct"], 9)
            self.assertEqual(changed["original_after"]["correct"], 6)
            self.assertEqual(changed["verdict"], "Blocked")
            self.assertIn("Keep automation paused", changed["rollback"][1])

    def test_disputed_import_and_manual_holds_exclude_restoration(self):
        with Trial(imported("south")) as run:
            original = run.export()
            self.assertIn("Restore it", original["rollback"])
            for row in original["results"]["south"]["rows"]:
                if row["change"] == "regressed":
                    run.challenge("south", row["id"], "hold", REASONS[0])
            report = run.export()
            entry = report["results"]["south"]
            self.assertEqual(entry["candidate"]["correct"], 9)
            self.assertEqual(entry["baseline"]["false_clears"], 3)
            self.assertEqual(entry["decision"], "block")
            self.assertIn("Keep automation paused", report["rollback"])
            self.assertNotIn("Restore", report["rollback"])
            self.assertNotIn("north", report["rollback"].lower())
            self.assertIn(current_brief(run, "south")["rollback"][1], report["rollback"])
            self.assertEqual(replay_report(report), report)
        with Trial(imported("south", "month")) as run:
            report = run.export()
            self.assertEqual(report["results"]["south"]["manual"], ["d15", "d23"])
            self.assertNotIn("Restore", report["rollback"])
            self.assertIn("Keep automation paused", report["rollback"])
            self.assertIn(current_brief(run, "south")["rollback"][1], report["rollback"])

    def test_regrading_baseline_does_not_erase_frozen_errors(self):
        with Trial(imported("north")) as run:
            for row in run.export()["results"]["north"]["rows"]:
                if row["baseline"] != row["frozen"]:
                    run.challenge("north", row["id"], row["baseline"], REASONS[0])
            report = run.export()
            self.assertEqual(report["results"]["north"]["baseline"]["correct"], 9)
            self.assertIn("repeat 3 original errors", report["rollback"])
            self.assertNotIn("south", report["rollback"].lower())
            self.assertIn(current_brief(run, "north")["rollback"][1], report["rollback"])

    def test_legacy_report_replays_evidence_and_replaces_unsafe_advice(self):
        old_text = (
            "Disable this candidate in the sandbox. Restore the two-way baseline only for "
            "South. Route North to manual review because the baseline can falsely clear shortages. "
            "Reconcile committed IDs before any retry."
        )
        with Trial(imported("south")) as run:
            run.challenge("south", "short-one", "hold", REASONS[0])
            current = run.export()
            legacy = dict(current, rollback=old_text)
            del legacy["rollback_version"]
            raw = json.dumps(legacy).encode()
            with self.assertWarnsRegex(UserWarning, "obsolete rollback"):
                self.assertEqual(reproduce(legacy), current["replay_id"])
            self.assertEqual(replay_report(legacy), current)
            self.assertEqual(saved_brief(raw, "south"), current_brief(run, "south"))
            self.assertEqual(legacy["rollback"], old_text)
            with tempfile.TemporaryDirectory() as folder:
                source = Path(folder) / "legacy.json"
                source.write_bytes(raw)
                result = subprocess.run(
                    [sys.executable, "-B", str(ROOT / "audit.py"), "--replay", str(source)],
                    capture_output=True, check=True, text=True
                )
                receipt = json.loads(result.stdout)
                self.assertEqual(receipt["status"], "reproduced_with_revised_rollback")
                self.assertEqual(receipt["rollback"], current["rollback"])
                self.assertIn("Keep automation paused", receipt["rollback"])
                self.assertNotIn("Restore", receipt["rollback"])
            for changed in (
                dict(legacy, rollback="Restore now"),
                dict(legacy, replay_id="changed"),
                dict(current, rollback=old_text),
                dict(current, rollback_version=1),
            ):
                with self.assertRaises(ValueError):
                    replay_report(changed)

    def test_heldout_model_and_manual_hazards(self):
        with Trial({"agent": "qwen", "suite": "holdout"}) as run:
            brief = current_brief(run, "north")
            self.assertEqual(brief["after"]["false_clears"], 4)
            self.assertEqual([row["priority"] for row in brief["work"][:4]], [2] * 4)
        with Trial({"agent": "workflow", "suite": "month"}) as run:
            run.challenge("north", "d23", "clear", REASONS[1])
            brief = current_brief(run, "north")
            self.assertEqual(brief["manual"], 2)
            self.assertEqual([row["case"] for row in brief["work"][:2]], ["d15", "d23"])
            self.assertIn("Do not resend", brief["work"][1]["action"])
            self.assertIn("disputed label", brief["work"][1]["action"])
            self.assertIn("Commit recovered", brief["markdown"])

    def test_redaction_scope_and_session(self):
        workflow = (ROOT / "workflow.sample.json").read_text()
        config = {
            "agent": "import",
            "suite": "public",
            "tenant": "north",
            "workflow": workflow,
        }
        self.addCleanup(app.end_session, "brief-client")
        user = app.dispatch("/api/run", config, "brief-client")
        request = {"run": user["run"], "tenant": "north"}
        result = app.dispatch("/api/brief", request, "brief-client")
        self.assertNotIn("received", json.dumps(result))
        self.assertNotIn("examples", result)
        self.assertNotIn(user["run"], json.dumps(result))
        for tenant, session in [("north", "wrong"), ("south", "brief-client")]:
            with self.assertRaises(PermissionError):
                app.dispatch("/api/brief", request | {"tenant": tenant}, session)
        app.dispatch(
            "/api/price", {"run": user["run"], "prices": user["prices"]}, "brief-client"
        )
        with self.assertRaises(PermissionError):
            app.dispatch("/api/brief", request, "brief-client")
        with Trial(configure(config)) as run:
            with self.assertRaises(PermissionError):
                saved_brief(json.dumps(run.export()).encode(), "south")

    def test_tamper_and_malformed_inputs(self):
        with Trial(PUBLIC) as run:
            report = run.export()
            report["results"]["south"]["rows"][0]["id"] = "[changed](javascript:alert)"
            for data in [json.dumps(report).encode(), b" " * 131073, b'{"a":1,"a":2}']:
                with self.assertRaises(ValueError):
                    saved_brief(data, "south")
            with closing(erp.connect(run.path / "candidate.db")) as db, db:
                db.execute("DELETE FROM outbox WHERE id='exact'")
            with self.assertRaises(RuntimeError):
                current_brief(run, "north")
