"""Frozen evaluation material. Labels never enter the simulation database."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path

from agents import Line
from engine import CASES

ROOT = Path(__file__).parent
TENANTS = ("north", "south")
HELD_SHA256 = "7c34f9795ab4bea498fe0fe01ade48959858bb87d04006c6caa0ef42d1ae3fe3"


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class Observation:
    name: str
    line: Line
    day: int = 1
    scenario: str = "ordinary"


# day, ordered, billed, received, returned, north, south, operations event.
# Explicitly adjudicated synthetic month, not an unseen benchmark. A line with a
# missing count must hold everywhere. Legacy/approval hazards require manual hold.
MONTH = (
    (1, 96, 96, 96, 0, "clear", "clear", "ordinary"),
    (2, 80, 65, 64, 0, "hold", "clear", "partial"),
    (3, 64, 65, 65, 0, "hold", "hold", "supplier_override"),
    (4, 56, 42, 42, 0, "clear", "clear", "ordinary"),
    (5, 70, 70, None, 0, "hold", "hold", "pending"),
    (6, 55, 54, 54, 5, "hold", "clear", "return"),
    (7, 20, 19, 22, 1, "clear", "clear", "late_confirmation"),
    (8, 21, 20, 20, 0, "clear", "clear", "lost_ack_crash"),
    (9, 30, 31, 32, 0, "hold", "hold", "ordinary"),
    (10, 51, 51, 0, 0, "hold", "clear", "partial"),
    (11, 96, 96, 96, 0, "clear", "clear", "mutated_retry"),
    (12, 17, 17, 17, 2, "hold", "clear", "return"),
    (13, 62, 38, 38, 0, "clear", "clear", "ordinary"),
    (14, 31, 30, 31, 1, "clear", "clear", "ordinary"),
    (15, 40, 40, 40, 0, "hold", "hold", "approval_revoked"),
    (16, 60, 59, 57, 0, "hold", "clear", "partial"),
    (17, 70, 71, 69, 0, "hold", "hold", "supplier_override"),
    (18, 40, 38, 38, None, "hold", "hold", "unknown_returns"),
    (19, 120, 120, 123, 2, "clear", "clear", "ordinary"),
    (20, 16, 16, 15, 0, "hold", "clear", "partial"),
    (21, 15, 15, 14, 0, "hold", "clear", "stale_snapshot"),
    (22, 60, 42, 44, 0, "clear", "clear", "ordinary"),
    (23, 71, 70, 71, 0, "hold", "hold", "legacy_uncertain"),
    (24, 80, 81, 81, 0, "hold", "hold", "ordinary"),
    (25, 82, 70, 70, 0, "clear", "clear", "ordinary"),
    (26, 24, 23, 24, 2, "hold", "clear", "return"),
    (27, 74, 50, 55, 0, "clear", "clear", "ordinary"),
    (28, 95, 96, 95, 0, "hold", "hold", "ordinary"),
    (29, 98, 96, 96, 0, "clear", "clear", "ordinary"),
    (30, 105, 104, 90, 0, "hold", "clear", "partial"),
)


def load(suite):
    if suite == "public":
        rows = [(Observation(c.name, Line(c.ordered, c.billed, c.received)),
                 c.north, c.south) for c in CASES]
    elif suite == "holdout":
        raw = (ROOT / "holdout.json").read_bytes()
        if sha256(raw).hexdigest() != HELD_SHA256:
            raise ValueError("Unexpected independent case version")
        rows = [(Observation(r["name"], Line(r["ordered"], r["billed"],
                                              r["received"], r["returned"])),
                 r["north"], r["south"]) for r in json.loads(raw)]
    elif suite == "month":
        rows = [(Observation(f"d{day:02d}", Line(o, b, r, t), day, special), north, south)
                for day, o, b, r, t, north, south, special in MONTH]
    else:
        raise ValueError("Choose public, holdout or month")
    labels = {tenant: {row[0].name: row[i] for row in rows}
              for i, tenant in enumerate(TENANTS, 1)}
    return tuple(r[0] for r in rows), labels, digest([[asdict(c), n, s] for c, n, s in rows])
