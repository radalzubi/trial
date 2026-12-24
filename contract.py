"""Imprint ↔ Trial. Copy unchanged. No network, files, dynamic code or approvals.

Validate untrusted bytes with loads(), parsed objects with validate(). Validation
never grants access. The receiving app must match tenant to its own authority.
"""
from __future__ import annotations

from copy import deepcopy
import json
from typing import Literal, TypedDict


Tenant = Literal["north", "south"]
Policy = Literal["two_way", "three_way"]
Decision = Literal["clear", "hold"]


class Example(TypedDict):
    ordered: int
    billed: int
    received: int | None
    returned: int | None
    decision: Decision


class Fields(TypedDict):
    tenant: Tenant
    policy: Policy
    tolerance: int


class Legacy(Fields):
    schema: Literal["workflow.v1"]


class Workflow(Fields):
    schema: Literal["workflow.v2"]
    revision: int
    preconditions: list[str]
    permissions: list[str]
    effects: list[str]
    examples: list[Example]


MAX_BYTES = 4096
LIMIT = 1_000_000
PRECONDITIONS = ("quantity.v1", "single_line", "same_unit", "matched_price")
PERMISSIONS = ("line.read", "quantity.record")
EFFECTS = ("quantity.decision.v1",)
BASIC = frozenset({"schema", "tenant", "policy", "tolerance"})
EXTENDED = BASIC | {"revision", "preconditions", "permissions", "effects", "examples"}
QUANTITIES = ("ordered", "billed", "received", "returned")


def integer(value, low=0, high=LIMIT):
    return type(value) is int and low <= value <= high


def valid_line(ordered, billed, received, returned):
    """Known positive order and bill. Unknown receipt or returns are explicit."""
    return (integer(ordered, 1) and integer(billed, 1)
            and (received is None or integer(received))
            and (returned is None or integer(returned))
            and (received is None or returned is None or returned <= received))


def decide(w: dict, ordered: int, billed: int, received: int | None,
           returned: int | None = 0) -> Decision:
    """Run a *validated* policy on one line. Unknown or malformed input holds."""
    if not valid_line(ordered, billed, received, returned) or received is None or returned is None:
        return "hold"
    if type(w) is not dict or w.get("policy") not in ("two_way", "three_way"):
        return "hold"
    tolerance = w.get("tolerance")
    if not integer(tolerance, 0, 20) or billed > ordered + tolerance:
        return "hold"
    if w["policy"] == "three_way" and billed > received - returned + tolerance:
        return "hold"
    return "clear"


def validate(w: dict) -> Legacy | Workflow:
    """Enforce the closed schema. Returns an independent, validated copy."""
    if type(w) is not dict or w.get("schema") not in ("workflow.v1", "workflow.v2"):
        raise ValueError("Unsupported workflow schema")
    legacy = w["schema"] == "workflow.v1"
    if w.keys() != (BASIC if legacy else EXTENDED):
        raise ValueError("Unexpected or missing workflow fields")
    if w["tenant"] not in ("north", "south") or w["policy"] not in ("two_way", "three_way"):
        raise ValueError("Unknown tenant or policy")
    if not integer(w["tolerance"], 0, 0 if legacy else 20):
        raise ValueError("Unsupported tolerance")
    if legacy:
        return deepcopy(w)
    if not integer(w["revision"], 1):
        raise ValueError("Invalid workflow revision")
    if (w["preconditions"] != list(PRECONDITIONS) or w["permissions"] != list(PERMISSIONS)
            or w["effects"] != list(EFFECTS)):
        raise ValueError("Unsupported preconditions, permissions or effects")
    examples = w["examples"]
    if type(examples) is not list or not 1 <= len(examples) <= 12:
        raise ValueError("Expected one to twelve examples")
    seen = set()
    for item in examples:
        if type(item) is not dict or item.keys() != {*QUANTITIES, "decision"}:
            raise ValueError("Invalid example fields")
        values = tuple(item[key] for key in QUANTITIES)
        if not valid_line(*values):
            raise ValueError("Impossible quantity example")
        if values in seen or item["decision"] != decide(w, *values):
            raise ValueError("Duplicate or inconsistent example")
        seen.add(values)
    return deepcopy(w)


def _unique(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("Duplicate workflow field")
    return values


def _invalid(_):
    raise ValueError("Expected an integer, string, array, object or null")


def loads(raw: bytes | str) -> Legacy | Workflow:
    """Strict UTF-8 only. Enforce the 4 KiB limit before JSON decoding."""
    if type(raw) not in (bytes, str) or len(raw) > MAX_BYTES:
        raise ValueError("Supply a workflow of at most 4 KiB")
    if type(raw) is str:
        raw = raw.encode("utf-8")
    if len(raw) > MAX_BYTES:
        raise ValueError("Workflow exceeds 4 KiB")
    try:
        return validate(json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                                   parse_constant=_invalid, parse_float=_invalid))
    except (RecursionError, json.JSONDecodeError, UnicodeError) as exc:
        raise ValueError("Expected a valid UTF-8 workflow object") from exc
