"""Reproduce Trial release decisions, read-back checks and measured comparisons.

No network calls, no customer records and no model downloads. Qwen replay uses
the pinned logit captures. qwen.py reruns optional inference on local weights.
"""
from __future__ import annotations

import argparse
import cProfile
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import platform
import pstats
import resource
from statistics import median, pstdev
import sys
from time import perf_counter

from agents import nearest
from fixtures import ROOT, TENANTS, load
from local_server import decode
from trial import PRICES, Trial, replay_report, reproduce, configure

REPEATS = 3
POLICY_SEEDS = (731, 732, 733, 734, 735)
PAIRS = 12


def distribution(values):
    sample = sorted(values)
    def quantile(p):
        return sample[ceil(p*len(sample))-1]
    return dict(n=len(values), median=round(median(sample),3), p95=quantile(.95),
                min=sample[0], max=sample[-1], population_sd=round(pstdev(sample),3), values=values)


def measured(config, repeats=REPEATS):
    durations = []
    ids = []
    for _ in range(repeats):
        start = perf_counter()
        with Trial(config) as comparison:
            credit = comparison.export()
            ids.append(credit["replay_id"])
            durations.append(round((perf_counter()-start)*1000,3))
    if len(set(ids)) != 1:
        raise RuntimeError("Fixed input release decisions diverged")
    return dict(config=config, replay_id=ids[0], dataset_sha256=credit["dataset_sha256"],
                initial_state_sha256=credit["start_hash"], distinct_release_ids=len(set(ids)),
                comparison_and_export_ms=distribution(durations),
                results={tenant:{**{k:row[k] for k in [
                    "decision","fixed","regressed","baseline","candidate","count","manual",
                    "blocked_attempts","policy_violations","legacy_requests","final_stock"]},
                    "failures":{x["id"]:x["verdict"] for x in row["rows"] if x["verdict"]!="correct"},
                    "paired_rows":[[x["id"],x["frozen"],x["baseline"],x["candidate"]]
                                   for x in row["rows"]]}
                         for tenant,row in credit["results"].items()})


def variations():
    observations, labels, _ = load("holdout")
    attempts = {seed:[nearest(c.line, seed).decision for c in observations]
                for seed in POLICY_SEEDS}
    customers = {}
    for tenant in TENANTS:
        outcomes = [labels[tenant][item.name] for item in observations]
        counts = [sum(a==b for a,b in zip(agent, outcomes)) for agent in attempts.values()]
        stable_success = sum(all(a==gold for a in decisions)
                             for gold,decisions in zip(outcomes, zip(*attempts.values())))
        customers[tenant] = {"correct_out_of_24":distribution(counts),
                             "correct_in_all_refits":stable_success}
    return {"method":"5-neighbor refits vary the synthetic training sample only",
            "training_seeds":list(POLICY_SEEDS), "n_training_pairs_per_seed":128,
            "responsive_cases":[x.name for x,answers in zip(observations,zip(*attempts.values()))
                                if len(set(answers))!=1],
            "customers":customers, "decisions_in_holdout_order":attempts}


def profile(granular):
    """Count real commit calls for exactly the same two-fork held-out release."""
    profiler = cProfile.Profile()
    profiler.enable()
    with Trial(dict(suite="holdout",agent="workflow"),granular=granular) as trial:
        trial.export()
    profiler.disable()
    stats=pstats.Stats(profiler)
    return {"explicit_sqlite_commits":sum(data[1] for k,data in stats.stats.items()
                                         if "'commit' of 'sqlite3.Connection'" in k[2]),
            "profiled_total_ms":round(stats.total_tt*1000,3)}


def paired_performance():
    runs = {False:[],True:[]}
    ids = set()
    # Interleave to avoid giving either implementation all warm-cache runs.
    for i in range(PAIRS):
        for granular in ((False,True) if i%2 else (True,False)):
            start = perf_counter()
            with Trial(dict(suite="holdout",agent="workflow"), granular=granular) as t:
                ids.add(t.export()["replay_id"])
            runs[granular].append(round((perf_counter()-start)*1000,3))
    if len(ids) != 1:
        raise RuntimeError("Different batched writes changed the result")
    return {"workload":"24 held-out lines x two tenants x two forks. Includes export reconciliation and cleanup.",
            "replay_id":ids.pop(),"per_line_ms":distribution(runs[True]),"grouped_ms":distribution(runs[False]),
            "grouped_wins":sum(a<b for a,b in zip(runs[False],runs[True])),
            "median_paired_speedup":round(median([b/a for a,b in zip(runs[False],runs[True])]),3),
            "per_line_profile":profile(True), "grouped_profile":profile(False),
            "limits":"The month keeps durable boundaries before injected failures. Machine timings are samples."}


def qwen_checks():
    report = json.loads((ROOT/"qwen-public.json").read_bytes())
    independent = json.loads((ROOT/"qwen-independent.json").read_bytes())
    repeats = json.loads((ROOT/"qwen-repeats.json").read_bytes())
    all_runs = [report, *repeats["repeat_runs"]]
    outcomes=[]
    for run in all_runs:
        if [row["input"] for row in run["lines"]] != [x["input"] for x in report["lines"]]:
            raise RuntimeError("Mismatched prompts")
        for row in run["lines"]:
            clear,hold=row["logits_clear_hold"]
            if row["decision"] != ("clear" if clear>hold else "hold"):
                raise RuntimeError("Recorded action did not match logits")
        outcomes.append(tuple(x["decision"] for x in run["lines"]))
    other = independent["logits_clear_hold"]
    votes = sum(("clear" if a>b else "hold")==r for (a,b),r in zip(other,outcomes[0],strict=True))
    delta = max(abs(a-b) for pair,ref in zip(other,report["lines"],strict=True)
                for a,b in zip(pair,ref["logits_clear_hold"],strict=True))
    if votes!=9 or delta>.05:
        raise RuntimeError("The independent CPU measurement differs from the stored public model outputs")
    return {"model":report["model"],"revision":report["revision"],"sha256":report["sha256"],
            "prompt_sha256":report["prompt_sha256"],"backend":report["backend"],
            "source":"three stored public inference measurements. Replay never runs fresh inference.",
            "public_batch_seconds":distribution([run["elapsed_s"] for run in all_runs]),
            "holdout_batch_seconds":json.loads((ROOT/"qwen-holdout.json").read_bytes())["elapsed_s"],
            "distinct_action_sequences":len(set(outcomes)),
            "independent_public_label_agreements":votes,"max_abs_logit_delta":delta,
            "torch":independent["torch"],"transformers":independent["transformers"],
            "numpy":report["numpy"],"tokenizers":report["tokenizers"],
            "darwin_repeat_process_maxrss_bytes":repeats["process_high_water_bytes_darwin"]}


def audit():
    results = [measured(dict(suite=group,agent=agent)) for group in ("public","holdout","month")
               for agent in ("workflow","nearest","qwen") if not (group=="month" and agent=="qwen")]
    with Trial(configure(dict(agent="import",suite="public",tenant="north",
                              workflow=(ROOT/"workflow.sample.json").read_text()))) as t:
        sample = t.export()
        imported = reproduce(sample)
    with Trial(dict(agent="workflow",suite="public")) as t:
        first = t.counterfactual("south","short-one")
    with Trial(dict(agent="workflow",suite="month")) as t:
        crash = t.inspect("north","d08")["candidate"]
        no_key = t.inspect("south","d23")["candidate"]
    measurements = dict(benchmark=paired_performance(), learner_variability=variations(),
                        model_capture_checks=qwen_checks())
    rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {"product":"Trial", "dataset":"Synthetic distributor v1. Frozen 9, independently authored 24, curated 30 days.",
            "python":platform.python_version(), "os":platform.system(),"arch":platform.machine(),
            "main_process_peak_rss_bytes":rss if sys.platform=="darwin" else rss*1024,
            "scope":"In-process ERP only. Excludes HTTP and worker launch on non-month sets. No real transactions.",
            "interpretation":"False clearances violate the quantity rule. Blocked writes never count as successful writes. Manual holds block the gate.",
            "assumed_usd_per_error":PRICES, "unpriced":"Recovery labor, approval delays and false-negative opportunity cost.",
            "paired_row_columns":["case","expectation","order_only","candidate"],
            "synthetic_fixture_gate":"Any decision error, unresolved challenge or manual review blocks.",
            "comparisons":results, "first_public_reversal":first,
            "north_worker_crash":crash, "south_nonkeyed_hold":no_key,
            "redacted_import_reproduction":imported,
            "contract_sha256":sha256((ROOT/"contract.py").read_bytes()).hexdigest(),
            **measurements}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay",type=Path, help="Recompute one exported verdict")
    opts = parser.parse_args()
    if opts.replay:
        if not opts.replay.is_file():
            parser.error("Select a local Trial verdict file")
        with opts.replay.open("rb") as fp:
            raw = fp.read(131073)
        if len(raw)>131072:
            parser.error("Report exceeds 128 KiB")
        try:
            report = decode(raw)
            rebuilt = replay_report(report)
        except (AttributeError,KeyError,TypeError,ValueError,RecursionError,PermissionError):
            parser.error("Invalid report or replay diverged from the original evidence")
        receipt = dict(status="reproduced", replay_id=rebuilt["replay_id"])
        if "rollback_version" not in report:
            receipt.update(status="reproduced_with_revised_rollback",
                           warning="Discard the obsolete rollback text in this file.",
                           rollback=rebuilt["rollback"])
        print(json.dumps(receipt))
    else:
        print(json.dumps(audit(), indent=2))
