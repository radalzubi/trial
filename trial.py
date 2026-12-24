"""Score only reconciled records, keeping alternative labels distinct from frozen labels."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import json
import math
from pathlib import Path
import tempfile
from time import perf_counter
import warnings

from agents import Action, Line, reference, nearest
import contract
import engine
import erp
import fixtures
import qwen

VERSION = "trial.1"
ROLLBACK_VERSION = 2
# Historical bytes for exact evidence verification only. Never present these as advice.
_LEGACY_ROLLBACK = (
    "Disable this candidate in the sandbox. Restore the two-way baseline only for "
    "South. Route North to manual review because the baseline can falsely clear shortages. "
    "Reconcile committed IDs before any retry."
)
PRICES = {"false_clear": 250, "needless_hold": 14}
REASONS = ("Different customer terms", "Missing supporting document", "Incorrect reference label")
CAPTURES = {"public": "2a4e21810534ab94592535a01896124d3243c1038a6cf61aca6345239d934416",
            "holdout": "6f693374ff5e7ababa3781eeec9398dd3fccd5333225928466b4c29eb0e1a6a0"}


def recorded_scores(suite, observations):
    if suite not in CAPTURES:
        raise ValueError("Qwen outputs are available for public and held-out cases only")
    raw = (fixtures.ROOT / f"qwen-{suite}.json").read_bytes()
    if sha256(raw).hexdigest() != CAPTURES[suite]:
        raise ValueError("Unexpected model capture version")
    data = json.loads(raw)
    if (data["revision"] != qwen.REVISION or data["sha256"] != qwen.PIN or
            data["prompt_sha256"] != sha256(qwen.PROMPT.encode()).hexdigest()):
        raise ValueError("Wrong model or prompt")
    actions = {}
    for source, capture in zip(observations, data["lines"], strict=True):
        if capture["input"] != list(source.line.fields()):
            raise ValueError("Model input mismatch")
        a, b = capture["logits_clear_hold"]
        if not all(math.isfinite(x) for x in [a, b]) or capture["decision"] != ("clear" if a > b else "hold"):
            raise ValueError("Untrusted model output")
        actions[source.line] = Action(capture["decision"],
                                      f"Recorded Qwen3 logits · clear {a:.3f}, hold {b:.3f}. Higher wins.")
    return actions, data["elapsed_s"]


def configure(body):
    """Discard examples and untrusted metadata before writing any run to disk."""
    if body.get("suite") not in ("public", "month", "holdout"):
        raise ValueError("Unknown evaluation set")
    mode = body.get("agent")
    if mode == "import":
        if set(body) != {"suite", "agent", "workflow", "tenant"}:
            raise ValueError("Provide a workflow file and authorized destination")
        w = contract.loads(body["workflow"])
        if body["tenant"] != w["tenant"]:
            raise PermissionError("This workflow belongs to another scope")
        return {"suite": body["suite"], "agent": mode,
                "policy": w["policy"], "tenant": w["tenant"], "schema": w["schema"],
                "tolerance": w["tolerance"], "revision": w.get("revision", 0),
                "source_sha256": fixtures.digest(w)}
    if mode not in ("workflow", "nearest", "qwen") or set(body) != {"suite", "agent"}:
        raise ValueError("Unknown candidate configuration")
    return dict(body)


def replay_config(options):
    if type(options) is not dict:
        raise ValueError("Invalid review configuration")
    if options.get("agent") != "import":
        return configure(options)
    import re
    if (set(options) != {"suite", "agent", "policy", "tenant", "schema", "tolerance", "revision",
                         "source_sha256"} or type(options["source_sha256"]) is not str or
            not re.fullmatch("[a-f0-9]{64}", options["source_sha256"])):
        raise ValueError("Malformed redacted contract")
    w = {k: options[k] for k in contract.BASIC}
    if w["schema"] == "workflow.v2":
        w.update(revision=options["revision"], permissions=list(contract.PERMISSIONS),
                 effects=list(contract.EFFECTS), preconditions=list(contract.PRECONDITIONS),
                 examples=[dict(ordered=1, billed=1, received=1, returned=0, decision="clear")])
    elif not contract.integer(options["revision"], 0, 0):
        raise ValueError("Invalid legacy revision")
    restored = configure(dict(suite=options["suite"], agent="import",
                              workflow=json.dumps(w), tenant=options["tenant"]))
    # The source fingerprint is opaque. The replay cannot authenticate the source file.
    restored["source_sha256"] = options["source_sha256"]
    return restored


def classify(outcome, expected):
    if outcome == expected:
        return "correct"
    return "false_clear" if outcome == "clear" else "needless_hold"


def totals(rows, branch, prices, label="expected"):
    kinds = [classify(x[branch], x[label]) for x in rows]
    return {"correct": kinds.count("correct"), "false_clears": kinds.count("false_clear"),
            "needless_holds": kinds.count("needless_hold"),
            "cost": sum(prices.get(kind, 0) for kind in kinds)}


def rollback_instruction(entry):
    """A favorable regrade cannot make an unsafe fallback safe."""
    rows = entry["rows"]
    misses = sum(row["baseline"] != row["frozen"] for row in rows)
    if misses:
        return (
            "Route this check to a person. Restoring order-only would repeat "
            f"{misses} original {'error' if misses == 1 else 'errors'}."
        )
    if entry["manual"] or any(row["dispute"] for row in rows):
        return "Keep automation paused until manual holds and disputed labels are resolved."
    return (
        "The order-only baseline passed every original case here. Restore it in the "
        "sandbox and verify the affected records before any further trial."
    )


def _rollback(results):
    instructions = ["Pause candidate writes. Compare each committed order ID with the outbox before retrying."]
    for tenant, entry in results.items():
        instructions.append(f"{tenant.title()} — {rollback_instruction(entry)}")
    return "\n".join(instructions)


class Trial:
    def __init__(self, config, *, granular=False):
        started = perf_counter()
        self.config = replay_config(config)
        self.suite = self.config["suite"]
        self.mode = self.config["agent"]
        self.tenants = (self.config["tenant"],) if self.mode == "import" else fixtures.TENANTS
        self.obs, labels, self.version = fixtures.load(self.suite)
        self.labels = {t: labels[t] for t in self.tenants}
        self.scenarios = {x.name: x for x in self.obs}
        self.model_s = None
        self.actions = {}
        if self.mode == "qwen":
            self.actions, self.model_s = recorded_scores(self.suite, self.obs)
        self.prices = PRICES.copy()
        self.challenges = {t: {} for t in self.tenants}
        self.temp = tempfile.TemporaryDirectory(prefix="trial-")
        self.path = Path(self.temp.name)
        try:
            self.start_hash = erp.initialize(self.path, self.obs, self.tenants)
            self.saved = {}
            self.timing = {}
            for branch in ["baseline", "candidate"]:
                begin = perf_counter()
                agents = {tenant: self.actor(tenant, branch) for tenant in self.tenants}
                self.saved[branch] = erp.simulate(self.path/(branch+".db"), self.obs,
                                                  agents, granular=granular)
                self.timing[branch] = round((perf_counter()-begin)*1000, 3)
            self.timing["total"] = round((perf_counter()-started)*1000, 3)
            self.fork_id = fixtures.digest([VERSION, self.config, self.version, self.start_hash, self.saved])[:20]
        except Exception:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self.temp.cleanup()

    def actor(self, tenant, branch):
        if tenant not in self.tenants:
            raise PermissionError("Unknown scope")
        if branch == "baseline":
            policy = engine.spec(tenant, "two_way")
        elif self.mode == "nearest":
            return nearest
        elif self.mode == "qwen":
            return self.actions.__getitem__
        else:
            policy = self.config if self.mode == "import" else engine.spec(tenant, "three_way")
        return lambda line: reference(policy, line)

    def authorize(self, tenant, key):
        if tenant not in self.tenants or type(key) is not str or key not in self.scenarios:
            raise PermissionError("Unknown local record")

    def challenge(self, tenant, key, expected, reason):
        self.authorize(tenant, key)
        if expected == self.labels[tenant][key] and reason == "":
            self.challenges[tenant].pop(key, None)
        elif expected in ("clear", "hold") and expected != self.labels[tenant][key] and reason in REASONS:
            self.challenges[tenant][key] = {"expected": expected, "reason": reason}
        else:
            raise ValueError("Choose the alternative label and reason, or restore the original")

    def prices_from(self, value):
        if (type(value) is not dict or set(value) != set(PRICES) or
                any(not contract.integer(n, 0, 100000) for n in value.values())):
            raise ValueError("Use whole dollar amounts from 0 through 100,000")
        self.prices = value.copy()

    def _score(self, tenant):
        rows = []
        before, after = [self.saved[name][tenant] for name in ("baseline", "candidate")]
        for item in self.obs:
            key = item.name
            base = before["records"][key]
            new = after["records"][key]
            frozen = self.labels[tenant][key]
            dispute = self.challenges[tenant].get(key)
            expected = dispute["expected"] if dispute else frozen
            a, b = base["result"], new["result"]
            change = ("fixed" if b == expected else "regressed") if a != b else "unchanged"
            flags = [e["kind"] for e in new["events"]]
            rows.append(dict(id=key, line=asdict(item.line), day=item.day, scenario=item.scenario,
                             baseline=a, candidate=b, frozen=frozen, expected=expected, dispute=dispute,
                             change=change, verdict=classify(b, expected), manual="manual" in flags,
                             denied=flags.count("denied"), recovered="restart" in flags))
        errors = [r["id"] for r in rows if r["verdict"] != "correct"]
        false_clears = [r["id"] for r in rows if r["verdict"] == "false_clear"]
        manual = [r["id"] for r in rows if r["manual"]]
        denied = sum(r["denied"] for r in rows)
        concerns = []
        if errors:
            concerns.append("Candidate errors · "+", ".join(errors))
        if manual:
            concerns.append("Manual review · "+", ".join(manual))
        if self.challenges[tenant]:
            concerns.append("Unresolved rubric changes · "+", ".join(sorted(self.challenges[tenant])))
        return dict(tenant=tenant, rows=rows, count=len(rows),
                    fixed=sum(r["change"]=="fixed" for r in rows),
                    regressed=sum(r["change"]=="regressed" for r in rows),
                    baseline=totals(rows, "baseline", self.prices),
                    candidate=totals(rows, "candidate", self.prices),
                    frozen=totals(rows, "candidate", self.prices, "frozen"),
                    final_stock=after["stock"], legacy_requests=after["legacy_requests"],
                    policy_violations=false_clears, blocked_attempts=denied, manual=manual,
                    concerns=concerns, decision="block" if concerns else "fixture_pass")

    @property
    def replay_id(self):
        return fixtures.digest([self.fork_id, self.prices, self.challenges])[:20]

    def score(self):
        return deepcopy(dict(replay_id=self.replay_id, fork_id=self.fork_id,
                    config=self.config, start_hash=self.start_hash,
                    dataset_sha256=self.version, timing_ms=self.timing, model_s=self.model_s,
                    prices=self.prices, reasons=list(REASONS),
                    results={t: self._score(t) for t in self.tenants}))

    def inspect(self, tenant, key):
        self.authorize(tenant, key)
        result = {}
        for branch in ("baseline", "candidate"):
            fresh = erp.read(self.path/(branch+".db"), tenant, self.obs, self.tenants)
            if fresh != self.saved[branch][tenant]:
                raise ValueError("The saved record changed. Rerun the comparison.")
            result[branch] = fresh["records"][key]
        return result

    def counterfactual(self, tenant, key):
        self.authorize(tenant, key)
        case = self.scenarios[key]
        old = self.inspect(tenant, key)["candidate"]
        if self.mode == "qwen":
            return {"blocked": "Only measured inputs have model outputs. Choose a rule to fork quantities."}
        if any(x["kind"] == "manual" for x in old["events"]):
            return {"blocked": "Resolve the operational hold before changing quantities."}
        if None in case.line.fields():
            return {"blocked": "Confirm the missing quantity to enable a numeric fork."}
        actor = self.actor(tenant, "candidate")
        current = old["result"]
        values = asdict(case.line)
        order, bill, received, returned = case.line.fields()
        margin = self.config.get("tolerance", 0)
        # Every boundary of the two inequalities, on both sides. For fixed
        # other inputs, no intermediate integer can switch a rule decision.
        switches = {
            "received": (bill+returned-margin, bill+returned-margin-1),
            "billed": (order+margin, order+margin+1, received-returned+margin,
                       received-returned+margin+1),
            "ordered": (bill-margin, bill-margin-1),
            "returned": (received+margin-bill, received+margin-bill+1)}
        if self.mode == "nearest":
            switches = {k: range(v-8, v+9) for k, v in values.items()}
        options = []
        for rank, (field, candidates) in enumerate(switches.items()):
            for replacement in candidates:
                changes = values | {field: replacement}
                if not contract.valid_line(**changes) or replacement == values[field]:
                    continue
                line = Line(**changes)
                if actor(line).decision != current:
                    options.append((abs(replacement-values[field]), rank, replacement, field))
        if not options:
            return {"blocked": "No one-field reversal found"+(" within 8 units." if self.mode == "nearest" else ".")}
        distance, _, value, field = min(options)
        fork = fixtures.Observation(key, Line(**(values | {field: value})))
        with tempfile.TemporaryDirectory(prefix="trial-replay-") as folder:
            erp.initialize(Path(folder), [fork], [tenant])
            check = erp.simulate(Path(folder)/"candidate.db", [fork], {tenant: actor})
        record = check[tenant]["records"][key]
        if record["result"] == current:
            raise RuntimeError("Failed to reproduce reversal")
        return dict(field=field, before=values[field], after=value, distance=distance,
                    recorded=record["result"], reason=record["reason"],
                    fingerprint=record["fingerprint"], events=record["events"])

    def export(self):
        # Reconcile again on the release boundary before emitting any verdict.
        for tenant in self.tenants:
            self.inspect(tenant, self.obs[0].name)
        review = self.score()
        review.pop("timing_ms")
        return dict(schema=VERSION, scope="Synthetic quantity release rehearsal only",
                    **review, rubric_changes=deepcopy(self.challenges),
                    rollback_version=ROLLBACK_VERSION, rollback=_rollback(review["results"]),
                    unresolved="Independent operator adjudication and a supervised pilot remain outstanding.")


def replay_report(report):
    """Check every field of the submitted format. Always return current guidance."""
    if type(report) is not dict or report.get("schema") != VERSION:
        raise ValueError("Unsupported release report")
    with Trial(report["config"]) as run:
        run.prices_from(report["prices"])
        for tenant, changes in report["rubric_changes"].items():
            for key, item in changes.items():
                run.challenge(tenant, key, item["expected"], item["reason"])
        rebuilt = run.export()
        expected = rebuilt
        if "rollback_version" not in report:
            # Earlier exports had one fixed message, even for single-tenant imports.
            # Only accept that exact historical format and never return its message.
            expected = dict(rebuilt, rollback=_LEGACY_ROLLBACK)
            del expected["rollback_version"]
        if fixtures.digest(expected) != fixtures.digest(report):
            raise ValueError("Release report does not match replay")
        return rebuilt


def reproduce(report):
    rebuilt = replay_report(report)
    if "rollback_version" not in report:
        warnings.warn(
            "Evidence reproduced. Discard the obsolete rollback text and use replay_report() "
            "for current instructions.", UserWarning, stacklevel=2
        )
    return rebuilt["replay_id"]
