"""Replay Imprint's four scripted policy exports against published quantity cases."""
import json
from pathlib import Path
import sys

import contract
import engine


# (workflow revision, ordered, billed, received, expected). See EXTERNAL.md.
PROBES = (
    (1, 100, 105, 100, "clear"),
    (1, 100, 106, 100, "hold"),
    (2, 100, 83, 80, "clear"),
    (2, 100, 85, 80, "hold"),
    (3, 100, 84, 80, "hold"),
    (4, 5, 5, 5, "clear"),
    (4, 2, 2, None, "hold"),
)


def replay(stream):
    policies = {}
    for revision in range(1, 5):
        raw = stream.readline(contract.MAX_BYTES + 1)
        policy = contract.loads(raw)
        if policy.get("revision") != revision or policy["tenant"] != "north":
            raise ValueError("Expected four ordered North lessons.")
        policies[revision] = policy
    if stream.read(1):
        raise ValueError("Unexpected data after the fourth lesson.")

    for index, (key, order, bill, received, expected) in enumerate(PROBES, 1):
        result = contract.decide(policies[key], order, bill, received)
        if result != expected:
            raise ValueError(f"Quantity case {index} expected {expected}, got {result}")

    # The receipt allowance of four units happens to equal five percent
    # at 80 units. Reusing the same policy at 40 produces a false clearance.
    wrong = contract.decide(policies[2], 100, 43, 40)
    if wrong != "clear" or 43 * 100 <= 40 * 105:
        raise ValueError("Revisit the fixed-unit negative control.")

    # The North gate grades against its own strict policy, regardless of
    # how many external examples happened to agree with each lesson.
    gates = [engine.evaluate(p, "north") for p in policies.values()]
    mistakes = [row["false_clears"] for row in gates]
    if mistakes != [5, 4, 4, 0] or any(row["needless_holds"] for row in gates):
        raise ValueError("The North gate changed. Review every scored case.")
    return {"published_quantity_examples_matched": len(PROBES),
            "out_of_scope_control": {"fixed_units": wrong, "five_percent": "hold"},
            "north_false_clears_per_nine": mistakes}


if __name__ == "__main__":
    if sys.argv[1:] == ["-"]:
        report = replay(sys.stdin.buffer)
    elif len(sys.argv) == 1:
        with Path(__file__).with_name("vendor_workflows.jsonl").open("rb") as source:
            report = replay(source)
    else:
        raise SystemExit("Use vendor_check.py or vendor_check.py - for stdin.")
    print(json.dumps(report, sort_keys=True, indent=2))
