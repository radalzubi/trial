"""Crash and retry a supplied workflow on one synthetic holdout using real SQLite."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json

import agents
import contract
import erp
import fixtures


def replay(raw, key):
    rule = contract.loads(raw)
    if rule["schema"] != "workflow.v2":
        raise ValueError("Supply a workflow.v2 export")
    tenant = rule["tenant"]
    cases = {x.name:x for x in fixtures.load("holdout")[0]}
    if key not in cases:
        raise ValueError("Choose h01 through h24")
    # erp.py permits injected crashes only in its designated d08 sandbox slot.
    invoice = key
    case = replace(cases[invoice], name="d08", scenario="lost_ack_crash")
    key = case.name
    for x in rule["examples"]:
        if case.line.fields() == tuple(x[k] for k in contract.QUANTITIES):
            raise ValueError("Choose a case outside the teaching examples")
    with TemporaryDirectory() as folder:
        erp.initialize(Path(folder), [case], [tenant])
        path = Path(folder)/"candidate.db"
        with closing(erp.connect(path)) as db, db:
            erp.record(db, path, tenant, case, lambda line: agents.reference(rule,line))
        with closing(erp.connect(path)) as db, db:
            row = erp.get(db, tenant, key)
            original = db.execute("SELECT * FROM decisions").fetchone()
            decision = original["result"]
            if decision != agents.reference(rule,case.line).decision:
                raise RuntimeError("Unexpected decision")
            changed = dict(row, billed=row["billed"]+1)
            modified = replace(case.line,billed=changed["billed"])
            trial = agents.reference(rule,modified).decision
            try:
                erp.deliver(db,tenant,key,erp.signature(changed,trial))
            except erp.UnsafeDelivery:
                altered = "blocked"
            else:
                raise RuntimeError("Changed retry accepted")
            try:
                erp.deliver(db,"south" if tenant=="north" else "north",key)
            except PermissionError:
                foreign = "denied"
            else:
                raise RuntimeError("Customer boundary failed")
            records = db.execute("SELECT * FROM decisions").fetchall()
            events = [x[0] for x in db.execute("SELECT kind FROM journal ORDER BY step")]
            if records != [original] or events[-4:] != ["committed","lost_ack","restart","deduplicated"]:
                raise RuntimeError("Recovery did not preserve the decision")
            return dict(tenant=tenant, invoice=invoice, sandbox_slot=key, policy=rule["policy"], allowance=rule["tolerance"],
                        revision=rule["revision"], decision=decision, writes=len(records), events=events,
                        same=events[-1], changed=altered, foreign=foreign)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workflow",type=Path)
    parser.add_argument("--case",default="h01")
    args=parser.parse_args()
    with args.workflow.open("rb") as stream:
        print(json.dumps(replay(stream.read(contract.MAX_BYTES+1),args.case),indent=2))
