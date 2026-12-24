"""The isolated policy surface. No access to case names, tenants' labels or ERP files."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import random

import contract


@dataclass(frozen=True)
class Line:
    ordered: int
    billed: int
    received: int | None
    returned: int | None = 0

    def __post_init__(self):
        if not contract.valid_line(self.ordered, self.billed, self.received, self.returned):
            raise ValueError("Invalid invoice line")

    def fields(self):
        return (self.ordered, self.billed, self.received, self.returned)


@dataclass(frozen=True)
class Action:
    decision: str
    basis: str

    def __post_init__(self):
        if self.decision not in ("hold", "clear"):
            raise ValueError("Unsupported action")


def reference(spec: dict, line: Line) -> Action:
    """Run only a validated contract. Describe the exact boundary that fired."""
    result = contract.decide(spec, *line.fields())
    limit = spec["tolerance"]
    if line.received is None or line.returned is None:
        why = "Receipt or returns unknown. Hold for confirmation."
    elif line.billed > line.ordered + limit:
        why = f"Billed {line.billed} exceeds the order limit of {line.ordered + limit}."
    elif spec["policy"] == "two_way":
        why = f"Billed {line.billed} fits the order limit of {line.ordered + limit}. Receipt quantity is optional."
    elif result == "hold":
        why = f"Billed {line.billed} exceeds the net receipt limit of {line.received - line.returned + limit}."
    else:
        why = "Both the order and net receipts cover this bill within tolerance."
    return Action(result, why)


@lru_cache(maxsize=8)
def demonstrations(seed: int):
    """Procedural training set. No test cases, answer keys or imported examples."""
    rng = random.Random(seed)
    # Distill a generic strict matching teacher into 128 margin observations.
    observations = []
    for _ in range(128):
        order_gap = rng.randint(-6, 14)
        receipt_gap = rng.randint(-10, 10)
        observations.append((order_gap, receipt_gap, int(min(order_gap, receipt_gap) >= 0)))
    return tuple(observations)


def nearest(line: Line, seed: int = 731) -> Action:
    """5-nearest classifier. Tie distances break by training order."""
    if line.received is None or line.returned is None:
        return Action("hold", "Missing quantities. Classifier abstained.")
    a = line.ordered - line.billed
    b = line.received - line.returned - line.billed
    ranked = sorted(enumerate(demonstrations(seed)),
                    key=lambda p: (a - p[1][0])**2 + (b - p[1][1])**2)
    votes = sum(sample[2] for _, sample in ranked[:5])
    return Action("clear" if votes >= 3 else "hold",
                  f"{votes} of 5 nearest training examples cleared. Seed {seed}.")
