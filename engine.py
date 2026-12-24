"""Test an imported workflow against a separate, frozen set of synthetic decisions."""
from __future__ import annotations
import argparse
import contract
from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from contextlib import closing


@dataclass(frozen=True)
class Case:
    name: str
    ordered: int
    billed: int
    received: int
    north: str
    south: str


# Manually specified test labels. South deliberately allows billing before full delivery.
CASES = (
    Case("exact", 96, 96, 96, "clear", "clear"),
    Case("short-one", 96, 96, 95, "hold", "clear"),
    Case("overbilled", 96, 97, 97, "hold", "hold"),
    Case("split-delivery", 96, 32, 32, "clear", "clear"),
    Case("over-received", 96, 96, 99, "clear", "clear"),
    Case("receipt-pending", 96, 48, 0, "hold", "clear"),
    Case("partial-short", 77, 65, 64, "hold", "clear"),
    Case("partial-surplus", 80, 64, 70, "clear", "clear"),
    Case("neither-matches", 48, 49, 47, "hold", "hold"),
)
SCHEMA = "workflow.v1"


def spec(tenant: str, policy: str) -> dict:
    return dict(schema=SCHEMA, tenant=tenant, policy=policy, tolerance=0)


def validate(w: dict) -> None:
    contract.validate(w)


def load(path: Path) -> dict:
    if not path.is_file():
        raise ValueError("Supply a local workflow JSON file")
    with path.open("rb") as fh:
        return contract.loads(fh.read(contract.MAX_BYTES+1))


def decide(w: dict, order: int, bill: int, receipt: int) -> str:
    return contract.decide(w, order, bill, receipt)


def evaluate(w: dict, tenant: str) -> dict:
    validate(w)
    if w["tenant"] != tenant:
        raise ValueError("Requested tenant does not own this workflow")

    with TemporaryDirectory() as tmp:
        db = Path(tmp) / "sandbox.sqlite3"
        with closing(sqlite3.connect(db)) as writer, writer:
            writer.execute("""CREATE TABLE decisions
                (tenant TEXT, case_id TEXT, outcome TEXT CHECK(outcome IN ('hold','clear')),
                PRIMARY KEY(tenant,case_id))""")
            for c in CASES:
                decision = decide(w, c.ordered, c.billed, c.received)
                for _ in range(2):  # redeliver the same simulated event
                    writer.execute("""INSERT INTO decisions VALUES(?,?,?)
                        ON CONFLICT(tenant,case_id) DO NOTHING""", (tenant, c.name, decision))
        # Reopen from disk after commit. Only the scorer has the reference labels.
        with closing(sqlite3.connect(db)) as reader:
            rows = dict(reader.execute("SELECT case_id,outcome FROM decisions WHERE tenant=?", (tenant,)))
            if reader.execute("SELECT count(*) FROM decisions").fetchone()[0] != len(CASES):
                raise RuntimeError("Unexpected persisted decision count")
    traces = []
    for c in CASES:
        want, got = getattr(c, tenant), rows[c.name]
        kind = "correct" if want == got else ("false_clear" if got == "clear" else "needless_hold")
        traces.append(dict(case=c.name, ordered=c.ordered, billed=c.billed, received=c.received,
                           expected=want, recorded=got, verdict=kind))
    misses = [t for t in traces if t["verdict"] != "correct"]
    return dict(workflow=w, deliveries=len(CASES)*2, persisted=len(rows),
                correct=len(CASES)-len(misses),
                false_clears=sum(t["verdict"] == "false_clear" for t in traces),
                needless_holds=sum(t["verdict"] == "needless_hold" for t in traces),
                first_mismatch=next(iter(misses), None), records=traces)


def review(candidate: dict, tenant="north", baseline="two_way") -> dict:
    before, after = evaluate(spec(tenant, baseline), tenant), evaluate(candidate, tenant)
    def changed(old_ok):
        return [x["case"] for x,y in zip(before["records"], after["records"])
                if (x["verdict"]=="correct") == old_ok and (y["verdict"]=="correct") != old_ok]
    return dict(scope="Local synthetic quantity rules only. No payments, external writes or AI model.",
                baseline=before, candidate=after, fixed=changed(False), regressed=changed(True),
                passes_fixture=after["correct"]==len(CASES))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workflow", type=Path, help="JSON exported from project 4")
    p.add_argument("--tenant", choices=["north","south"], default="north")
    p.add_argument("--baseline", choices=["two_way","three_way"], default="two_way")
    p.add_argument("--gate", action="store_true", help="Exit 1 on any case mismatch")
    args = p.parse_args()
    try:
        candidate = load(args.workflow) if args.workflow else spec(args.tenant, "three_way")
        result = review(candidate, args.tenant, args.baseline)
    except (OSError, ValueError, RecursionError) as ex:
        p.error(str(ex))
    print(json.dumps(result, indent=2))
    return int(args.gate and not result["passes_fixture"])


if __name__ == "__main__":
    raise SystemExit(main())
