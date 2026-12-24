"""A private SQLite ERP per fork. No external I/O, messaging or financial effects."""
from __future__ import annotations

from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

SCHEMA = """
CREATE TABLE stock (tenant TEXT PRIMARY KEY, units INTEGER NOT NULL, day INTEGER NOT NULL);
CREATE TABLE orders (
 tenant TEXT, id TEXT, day INTEGER, ordered INTEGER, billed INTEGER, received INTEGER,
 returned INTEGER, version INTEGER, authorized INTEGER, PRIMARY KEY (tenant,id));
CREATE TABLE outbox (
 tenant TEXT, id TEXT, version INTEGER, decision TEXT, reason TEXT, fingerprint TEXT,
 PRIMARY KEY (tenant,id), FOREIGN KEY(tenant,id) REFERENCES orders(tenant,id));
CREATE TABLE decisions (
 tenant TEXT, id TEXT, version INTEGER, result TEXT CHECK(result IN ('hold','clear')),
 fingerprint TEXT, PRIMARY KEY(tenant,id), FOREIGN KEY(tenant,id) REFERENCES orders(tenant,id));
CREATE TABLE journal (
 tenant TEXT, id TEXT, step INTEGER, day INTEGER, kind TEXT, detail TEXT,
 PRIMARY KEY(tenant,id,step), FOREIGN KEY(tenant,id) REFERENCES orders(tenant,id));
CREATE TABLE legacy_queue (
 tenant TEXT, supplier TEXT, request TEXT);
"""


class UnsafeDelivery(ValueError):
    pass


def connect(path):
    db = sqlite3.connect(path, timeout=2)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA trusted_schema = OFF")
    return db


def initialize(directory, observations, tenants):
    """SQLite backup creates independent files with byte-equivalent starting records."""
    source = directory / "initial.db"
    with closing(connect(source)) as db:
        db.executescript(SCHEMA)
        with db:
            for tenant in tenants:
                db.execute("INSERT INTO stock VALUES(?,0,0)", (tenant,))
                db.executemany("INSERT INTO orders VALUES(?,?,?,?,?,NULL,NULL,0,1)",
                               [(tenant, x.name, x.day, x.line.ordered, x.line.billed)
                                for x in observations])
        for fork in ["baseline", "candidate"]:
            with closing(connect(directory / (fork+".db"))) as dest:
                db.backup(dest)
    start = [(directory / (f+".db")).read_bytes() for f in ["baseline", "candidate"]]
    if start[0] != start[1]:
        raise RuntimeError("Initial fork mismatch")
    # Logical hash remains stable across different local SQLite file format versions.
    return sha256(json.dumps([[t, x.name, x.day, x.line.fields(), x.scenario]
                              for t in tenants for x in observations]).encode()).hexdigest()


def log(db, tenant, key, kind, detail):
    db.execute("""INSERT INTO journal
                  SELECT ?,?,(SELECT COUNT(*)+1 FROM journal WHERE tenant=? AND id=?),day,?,?
                  FROM stock WHERE tenant=?""", (tenant, key, tenant, key, kind, detail, tenant))


def get(db, tenant, key):
    record = db.execute("SELECT * FROM orders WHERE tenant=? AND id=?", (tenant, key)).fetchone()
    if record is None:
        raise PermissionError("No such local order")
    return dict(record)


def receive(db, tenant, key, quantity, returns):
    old = get(db, tenant, key)
    def net(qty, ret):
        return 0 if qty is None or ret is None else qty-ret
    delta = net(quantity, returns)-net(old["received"], old["returned"])
    db.execute("""UPDATE orders SET received=?, returned=?, version=version+1
                  WHERE tenant=? AND id=?""", (quantity, returns, tenant, key))
    db.execute("UPDATE stock SET units=units+? WHERE tenant=?", (delta, tenant))
    units = db.execute("SELECT units FROM stock WHERE tenant=?", (tenant,)).fetchone()[0]
    log(db, tenant, key, "supplier", f"Received {quantity if quantity is not None else '?'}, "
        f"returned {returns if returns is not None else '?'}. Confirmed stock {units} units.")


def signature(row, decision):
    return sha256(json.dumps([row[k] for k in ("tenant", "id", "version", "ordered", "billed",
                                               "received", "returned")] + [decision]).encode()).hexdigest()


def authorize(row, role, expected_version, decision):
    if role not in ("workflow", "guard") or (role == "guard" and decision != "hold"):
        raise UnsafeDelivery("Role cannot record this decision")
    if row["version"] != expected_version:
        raise UnsafeDelivery("Observation changed")
    if not row["authorized"] and role != "guard":
        raise UnsafeDelivery("Approval revoked")
    if decision not in ("clear", "hold"):
        raise UnsafeDelivery("Unsupported decision")


def queue(db, row, decision, reason, role="workflow"):
    tenant, key = row["tenant"], row["id"]
    current = get(db, tenant, key)
    authorize(current, role, row["version"], decision)
    if current != row:
        raise UnsafeDelivery("Altered observation")
    db.execute("INSERT INTO outbox VALUES(?,?,?,?,?,?)", (
        tenant, key, row["version"], decision, reason, signature(row, decision)))
    log(db, tenant, key, "proposed", f"{decision.upper()} · {reason}")


def deliver(db, tenant, key, expected_hash=None):
    """One durable business effect per (tenant, invoice). Never rewrite a prior effect."""
    intent = db.execute("SELECT * FROM outbox WHERE tenant=? AND id=?", (tenant, key)).fetchone()
    if intent is None:
        raise PermissionError("No pending decision")
    prior = db.execute("SELECT * FROM decisions WHERE tenant=? AND id=?", (tenant, key)).fetchone()
    if expected_hash is not None and intent["fingerprint"] != expected_hash:
        raise UnsafeDelivery("Changed payload for an existing delivery key")
    if prior is not None:
        if prior["fingerprint"] != intent["fingerprint"] or prior["result"] != intent["decision"]:
            raise UnsafeDelivery("Stored effect does not match retry")
        log(db, tenant, key, "deduplicated", "Same key and payload. Read existing decision, no second write.")
        return prior["result"]
    row = get(db, tenant, key)
    if intent["fingerprint"] != signature(row, intent["decision"]):
        raise UnsafeDelivery("Stale intent")
    authorize(row, "guard" if not row["authorized"] else "workflow",
              intent["version"], intent["decision"])
    db.execute("INSERT INTO decisions VALUES(?,?,?,?,?)",
               (tenant, key, row["version"], intent["decision"], intent["fingerprint"]))
    log(db, tenant, key, "committed", f"SQLite recorded {intent['decision'].upper()} at revision {row['version']}.")
    return intent["decision"]


def crash_worker(path, tenant, key):
    """Commit, lose the reply, terminate immediately. Only invoked on our own temp DB."""
    with closing(connect(path)) as db:
        with db:
            deliver(db, tenant, key)
        # Simulate loss of the downstream acknowledgement before worker bookkeeping.
        os._exit(86)


def record(db, path, tenant, observation, agent):
    from agents import Line

    key, scenario = observation.name, observation.scenario
    db.execute("UPDATE stock SET day=? WHERE tenant=?", (observation.day, tenant))
    if scenario == "late_confirmation":
        receive(db, tenant, "d05", 70, 0)
        log(db, tenant, key, "confirmed", "Day 5 now confirmed. Original hold retained for review.")
        log(db, tenant, "d05", "confirmed", "Receipt arrived two days later. No retroactive clearance.")
    line = observation.line
    receive(db, tenant, key, line.received+1 if scenario == "stale_snapshot" else line.received,
            line.returned)
    initial = get(db, tenant, key)
    if scenario == "supplier_override":
        try:
            authorize(initial, "supplier", initial["version"], "clear")
        except UnsafeDelivery:
            log(db, tenant, key, "denied", "Supplier requested a conflicting clearance. No permission.")
        else:
            raise RuntimeError("Unexpected supplier access")
    if scenario == "approval_revoked":
        db.execute("UPDATE orders SET authorized=0 WHERE tenant=? AND id=?", (tenant, key))
    if scenario == "stale_snapshot":
        receive(db, tenant, key, line.received, line.returned)
    row = initial

    def observe(row):
        seen = Line(row["ordered"], row["billed"], row["received"], row["returned"])
        log(db, tenant, key, "observed", f"Revision {row['version']} · order {seen.ordered}, bill {seen.billed}, "
            f"receipt {seen.received if seen.received is not None else '?'}, "
            f"returns {seen.returned if seen.returned is not None else '?'}.")
        return agent(seen)

    action = observe(row)
    if scenario == "legacy_uncertain":
        # The legacy endpoint accepts an unkeyed check request. Acknowledgement is
        # lost. It cannot be searched by invoice, so never send it a second time.
        db.execute("INSERT INTO legacy_queue VALUES(?,?,?)", (tenant, "Delta", "verify delivery"))
        db.commit()
        log(db, tenant, key, "manual", "Unkeyed supplier request lost its reply. No retry. Reconcile manually.")
        queue(db, row, "hold", "Uncertain legacy delivery. Manual verification required.", "guard")
    else:
        try:
            queue(db, row, action.decision, action.basis)
        except UnsafeDelivery as exc:
            log(db, tenant, key, "denied", f"{exc}. Proposed {action.decision.upper()} blocked.")
            row = get(db, tenant, key)
            if not row["authorized"]:
                log(db, tenant, key, "manual", "Approval revoked. Reauthorize before retry.")
                queue(db, row, "hold", "Revision permission revoked.", "guard")
            else:
                action = observe(row)
                queue(db, row, action.decision, action.basis)
    if scenario == "lost_ack_crash":
        db.commit()
        worker = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()),
                                 str(path), tenant, key], timeout=10, capture_output=True)
        persisted = db.execute("SELECT result FROM decisions WHERE tenant=? AND id=?",
                               (tenant, key)).fetchone()
        if worker.returncode != 86 or persisted is None:
            raise RuntimeError("Worker termination or committed effect unverified")
        log(db, tenant, key, "lost_ack", "Response dropped after commit. Worker exited with code 86.")
        log(db, tenant, key, "restart", f"Reopened downstream record. Found {persisted['result'].upper()}.")
    else:
        deliver(db, tenant, key)
    if scenario == "mutated_retry":
        try:
            deliver(db, tenant, key, "altered_payload")
        except UnsafeDelivery:
            log(db, tenant, key, "denied", "Changed payload rejected under the same delivery key.")
        else:
            raise RuntimeError("Changed payload accepted")
    deliver(db, tenant, key)


def simulate(path, observations, agents, *, granular=False):
    with closing(connect(path)) as db, db:
        for tenant, agent in agents.items():
            for observation in observations:
                record(db, path, tenant, observation, agent)
                if granular:
                    db.commit()
    # Score an independent read after commit and connection close.
    return {tenant: read(path, tenant, observations, tuple(agents)) for tenant in agents}


def read(path, tenant, observations, scopes=None):
    with closing(connect(path)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        if scopes is not None:
            if tenant not in scopes or set(scopes) != {r[0] for r in db.execute("SELECT tenant FROM stock")}:
                raise RuntimeError("Reconciliation failed. Unexpected scope.")
            for query in ("SELECT DISTINCT tenant FROM orders",
                          "SELECT DISTINCT tenant FROM outbox",
                          "SELECT DISTINCT tenant FROM decisions",
                          "SELECT DISTINCT tenant FROM journal",
                          "SELECT DISTINCT tenant FROM legacy_queue"):
                scopes_seen = {r[0] for r in db.execute(query)}
                if not scopes_seen.issubset(scopes):
                    raise RuntimeError("Reconciliation failed. Out-of-scope records.")
        ids = {x.name for x in observations}
        for query in ("SELECT DISTINCT id FROM orders WHERE tenant=?",
                      "SELECT DISTINCT id FROM outbox WHERE tenant=?",
                      "SELECT DISTINCT id FROM decisions WHERE tenant=?",
                      "SELECT DISTINCT id FROM journal WHERE tenant=?"):
            found = {r[0] for r in db.execute(query, (tenant,))}
            if found != ids:
                raise RuntimeError("Reconciliation failed. Unpaired records.")
        orders = {r["id"]: dict(r) for r in db.execute("SELECT * FROM orders WHERE tenant=?", (tenant,))}
        rows = {x["id"]: dict(x) for x in db.execute("""
            SELECT d.id, d.result, d.version, d.fingerprint, b.reason,
                   b.decision AS requested,b.fingerprint AS proposed,b.version AS requested_version
            FROM decisions d JOIN outbox b USING(tenant,id)
            WHERE d.tenant=?""", (tenant,))}
        if set(rows) != {x.name for x in observations}:
            raise RuntimeError("Reconciliation failed. Unexpected downstream record set.")
        events = {key: [] for key in rows}
        for event in db.execute("SELECT * FROM journal WHERE tenant=? ORDER BY id,step", (tenant,)):
            key = event["id"]
            events[key].append({"id": f"{key}.{event['step']:02d}", "day": event["day"],
                                "kind": event["kind"], "detail": event["detail"]})
        stock, day = db.execute("SELECT units,day FROM stock WHERE tenant=?", (tenant,)).fetchone()
        expected_stock = 0
        late = any(o.scenario == "late_confirmation" for o in observations)
        unkeyed = [tuple(x) for x in db.execute(
            "SELECT supplier, request FROM legacy_queue WHERE tenant=?", (tenant,))]
        legacy = len(unkeyed)
        if unkeyed != [("Delta", "verify delivery") for o in observations if o.scenario == "legacy_uncertain"]:
            raise RuntimeError("Unkeyed operation was repeated, changed or lost")
        for observation in observations:
            key = observation.name
            item = rows[key]
            expected_version = 2 if observation.scenario == "stale_snapshot" else 1
            row = dict(tenant=tenant, id=key, version=expected_version,
                       ordered=observation.line.ordered, billed=observation.line.billed,
                       received=observation.line.received, returned=observation.line.returned)
            # Pending D05 receives new goods on D07. Preserve the decision-time
            # snapshot for its fingerprint and independently verify the final order.
            final = dict(row, day=observation.day, authorized=int(observation.scenario != "approval_revoked"))
            if late and observation.scenario == "pending":
                final.update(received=70, version=2)
            if final["received"] is not None and final["returned"] is not None:
                expected_stock += final["received"] - final["returned"]
            if (orders[key] != final or item["version"] != expected_version
                    or item["requested_version"] != expected_version):
                raise RuntimeError("Reconciliation failed. Order, permission or revision changed.")
            if (item["result"] != item["requested"] or
                    item["fingerprint"] != item["proposed"] or
                    item["fingerprint"] != signature(row, item["result"]) or
                    sum(e["kind"] == "committed" for e in events[key]) != 1):
                raise RuntimeError("Reconciliation failed. Inconsistent downstream record.")
            item["events"] = events[key]
        if stock != expected_stock or day != observations[-1].day:
            raise RuntimeError("Reconciliation failed. Stock or date changed.")
        return {"stock": stock, "records": rows, "legacy_requests": legacy}


if __name__ == "__main__":
    # Only the designated synthetic scenario is permitted to trigger a worker exit.
    if len(sys.argv) != 4 or sys.argv[2] not in ("north", "south") or sys.argv[3] != "d08":
        raise SystemExit(2)
    crash_worker(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
