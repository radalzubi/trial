"""Turn verified local evidence into a single-distributor release and rollback brief."""

from __future__ import annotations

import argparse
from pathlib import Path

from local_server import decode
from trial import reproduce, totals

AGENTS = {
    "workflow": "Order and net receipts",
    "nearest": "Five-neighbor classifier, seed 731",
    "qwen": "Qwen3-8B, recorded strict-match decisions",
}
SUITES = {
    "public": "Public examples",
    "holdout": "Separately adjudicated examples",
    "month": "Thirty-day operations replay",
}


def usd(n):
    return f"${n:,}"


def _candidate(config):
    if config["agent"] != "import":
        return AGENTS[config["agent"]]
    implementation = (
        "Order and net receipts" if config["policy"] == "three_way" else "Order only"
    )
    version = config["schema"]
    if config["revision"]:
        version += f", revision {config['revision']}"
    return f"{implementation} · {version} · {config['tolerance']} units of tolerance"


def _triage(row):
    """Keep overlapping hazards. A challenge cannot hide an uncertain commit."""
    actions = []
    if row["scenario"] == "legacy_uncertain":
        actions.append(
            (0, "Confirm the unkeyed supplier request manually. Do not resend.")
        )
    if row["scenario"] == "approval_revoked":
        actions.append((0, "Keep on hold. Obtain a new authorization before retrying."))
    if row["dispute"]:
        actions.append(
            (
                1,
                "Resolve the disputed label with the policy owner. "
                + row["dispute"]["reason"]
                + ".",
            )
        )
    if row["verdict"] == "false_clear":
        actions.append((2, "Stop this clearance and reconcile the committed record."))
    elif row["verdict"] == "needless_hold" and not row["manual"]:
        actions.append((3, "Review the hold against the customer's billing terms."))
    elif row["change"] == "fixed" and not row["dispute"]:
        actions.append((4, "Preserve this fix in any fallback."))
    if row["recovered"]:
        actions.append(
            (5, "Commit recovered after worker exit. Do not duplicate the write.")
        )
    if actions:
        return actions[0][0], " ".join(note for _, note in actions)
    return None


def _verified_brief(report, tenant):
    """Internal renderer for a fresh Trial.export() or a fully reproduced report."""
    if type(tenant) is not str or tenant not in report["results"]:
        raise PermissionError("No such distributor in this release")
    entry = report["results"][tenant]
    prices, rows = report["prices"], entry["rows"]
    before, after = entry["baseline"], entry["candidate"]
    original = totals(rows, "baseline", prices, "frozen")
    delta = after["cost"] - before["cost"]
    cost = (
        f"{usd(abs(delta))} {'more' if delta > 0 else 'less'}"
        if delta
        else "No difference"
    )
    disputed = sum(bool(r["dispute"]) for r in rows)
    frozen_misses = [r["id"] for r in rows if r["baseline"] != r["frozen"]]
    # A challenged label must never turn an unsafe fallback into a safe one.
    if frozen_misses:
        restore = (
            "Route this check to a person. Restoring order-only would repeat "
            f"{len(frozen_misses)} original errors."
        )
    elif disputed or entry["manual"]:
        restore = "Keep automation paused until manual holds and disputed labels are resolved."
    else:
        restore = (
            "The order-only baseline passed every original case here. Restore it in the "
            "sandbox and verify the affected records before any further trial."
        )
    verdict = "Blocked" if entry["decision"] == "block" else "Fixture pass"
    decision = (
        "Keep this candidate disabled. Resolve the open items and rerun both forks."
        if verdict == "Blocked"
        else "Proceed only to a supervised rehearsal of this candidate."
    )
    work = []
    for row in rows:
        item = _triage(row)
        if item:
            priority, action = item
            work.append(
                dict(
                    priority=priority,
                    case=row["id"],
                    before=row["baseline"],
                    after=row["candidate"],
                    original=row["frozen"],
                    reviewed=row["expected"],
                    action=action,
                )
            )
    work.sort(key=lambda x: x["priority"])
    tasks = [
        "Pause candidate writes. Compare each committed order ID with the outbox before retrying.",
        restore,
        "Resolve every flagged case. Run the frozen set again and retain the new replay ID.",
    ]
    result = dict(
        tenant=tenant,
        title=f"{tenant.title()} release review",
        verdict=verdict,
        decision=decision,
        candidate=_candidate(report["config"]),
        count=entry["count"],
        suite=SUITES[report["config"]["suite"]],
        delta=cost,
        before=before,
        after=after,
        original_before=original,
        original_after=entry["frozen"],
        disputed=disputed,
        manual=len(entry["manual"]),
        blocked_attempts=entry["blocked_attempts"],
        rollback=tasks,
        work=work,
        replay_id=report["replay_id"],
        prices=prices,
        dataset=report["dataset_sha256"],
        fork_id=report["fork_id"],
    )
    return result | {"markdown": _markdown(result)}


def _markdown(b):
    lines = [
        f"# {b['title']} · {b['verdict']}",
        "",
        f"**{b['decision']}**",
        "",
        f"{b['suite']} · {b['count']} synthetic cases · Order only → {b['candidate']}",
        "",
        "## Decision costs",
        "",
        "| Review | Correct | False clears | Extra holds | Estimated cost |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    pairs = [("Baseline", b["before"]), ("Candidate", b["after"])]
    if b["disputed"]:
        pairs += [
            ("Baseline, frozen labels", b["original_before"]),
            ("Candidate, frozen labels", b["original_after"]),
        ]
    for name, r in pairs:
        lines.append(
            f"| {name} | {r['correct']} | {r['false_clears']} | {r['needless_holds']} | {usd(r['cost'])} |"
        )
    lines += [
        "",
        f"**{b['delta']}** in estimated costs with the current labels. "
        f"Assumes {usd(b['prices']['false_clear'])} per false clearance and "
        f"{usd(b['prices']['needless_hold'])} per unnecessary hold. Recovery labor is excluded.",
        "",
        f"Manual holds {b['manual']} · Disputed labels {b['disputed']} · Blocked attempts {b['blocked_attempts']}",
        "",
        "## Rollback checklist",
        "",
    ]
    lines.extend("- [ ] " + text for text in b["rollback"])
    if b["work"]:
        lines += [
            "",
            "## Cases to preserve or resolve",
            "",
            "| Case | Baseline → candidate | Frozen → reviewed | Action |",
            "| --- | --- | --- | --- |",
        ]
        lines.extend(
            f"| `{x['case']}` | {x['before']} → {x['after']} | "
            f"{x['original']} → {x['reviewed']} | {x['action']} |"
            for x in b["work"]
        )
    lines += [
        "",
        "## Reproduce the verdict",
        "",
        f"Replay `{b['replay_id']}` · Fork `{b['fork_id']}`",
        "",
        f"Dataset SHA-256 `{b['dataset']}`",
        "",
        "Keep the matching JSON verdict locally. It can include other authorized distributors.",
        "",
        "```sh",
        f"python3 -B audit.py --replay trial-{b['replay_id']}.json",
        "```",
        "",
        "This synthetic rehearsal grants no production approval. A customer policy owner must still review the release.",
        "",
    ]
    return "\n".join(lines)


def current_brief(run, tenant):
    if type(tenant) is not str or tenant not in run.tenants:
        raise PermissionError("Unknown distributor")
    # Export reopens the databases and checks every source row and durable effect.
    return _verified_brief(run.export(), tenant)


def saved_brief(payload, tenant):
    if type(payload) is not bytes or len(payload) > 131072:
        raise ValueError("Expected a verdict file up to 128 KiB")
    report = decode(payload)
    reproduce(report)
    return _verified_brief(report, tenant)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("verdict", type=Path)
    parser.add_argument("--tenant", choices=["north", "south"], required=True)
    args = parser.parse_args()
    try:
        if args.verdict.is_symlink() or not args.verdict.is_file():
            raise ValueError("Expected a regular file")
        with args.verdict.open("rb") as fp:
            output = saved_brief(fp.read(131073), args.tenant)
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError, OSError):
        parser.error(
            "This verdict could not be reproduced for the selected distributor"
        )
    print(output["markdown"], end="")
