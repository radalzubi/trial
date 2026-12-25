# Trial

**[Run Trial](https://radalzubi.github.io/radalzubi/trial/index.html)** · [All six experiments](https://radalzubi.github.io/radalzubi/)

The buyer received 32 cartons at $25 each. Two different invoices each ask for $800 against that same delivery.

Open [the reservation experiment](https://radalzubi.github.io/radalzubi/trial/index.html#reserveLedger) and run both invoices with a crash. One worker reserves the cartons and stops before it can confirm. Retry that invoice. The saved claim still covers $800 and the retry adds $0. Receive another 32 cartons to see when the second bill can pass.

[The rollout comparison](https://radalzubi.github.io/radalzubi/trial/index.html#holdout) tests 24 other invoices separately. North requires delivery. South allows early billing. Import a rule from [Imprint](https://radalzubi.github.io/radalzubi/imprint/index.html) or try the sample to see which bills would be held unnecessarily. These are fictional invoices. No payments are sent.

[Run locally and review limits](LAB.md) · [Browser transactions](lab/receipt.js) · [SQLite ledger](reservations.py) · [Failure tests](test_reservations.py) · [Carton ownership checks](test_reference.py) · [Comparison tests](test_challenge.py) · [Browser round trip](test_adversarial_browser.py)

[![Verify](https://github.com/radalzubi/trial/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/radalzubi/trial/actions/workflows/check.yml)

## Original replay and local ERP

**[Open the original Trial demo](https://rad-alzubi.snugcactus.chatgpt.site/trial/)**

The original browser replay rescores captured SQLite runs. Run the Python app below to execute fresh transactions. [Test the limits of a fixed allowance](EXTERNAL.md) on examples adapted from Oracle and Microsoft.

**Should a new invoice check ship to both customers?** One order has 96 units billed and only 95 received. North must hold the line. South allows early billing. Requiring the receipt fixes three mistakes at North and introduces three at South.

Trial runs both workflow versions against separate copies of a synthetic ERP, reopens the records after each run and produces a release decision for each distributor. You can challenge the rubric and inspect exactly which downstream effects changed.

| Public replay | Correct decisions | Estimated error cost | Release brief |
| --- | ---: | ---: | --- |
| North | 6/9 → 9/9 | $750 → $0 | [Pass on these cases. Keep a manual fallback.](checks/north.md) |
| South | 9/9 → 6/9 | $0 → $42 | [Block the change. Keep order-only in the sandbox.](checks/south.md) |

The costs use adjustable assumptions. All records and customers are fictional. [Inspect the original verdict](checks/release.json) or [compare every benchmark](checks/reference.json).

![One change fixes three North cases and breaks three South cases. The selected case shows a one-unit shortage.](docs/desktop.jpg)

[Phone layout](docs/mobile.jpg) · [Browser checks](#browser-checks)

## Start here

From this directory, use Python 3.10+ with SQLite. No installation, API key or network access is required for the default app or audit.

```sh
python3 -B app.py
```

Open [Trial on localhost](http://127.0.0.1:8715/). Press Ctrl+C to stop. A managed runner may deny listening sockets. On such a runner the audit and optional DOM test exercise the same core without binding a port.

```sh
python3 -B audit.py
python3 -B -m unittest discover -v
python3 -B audit.py --replay checks/release.json
```

The audit emits JSON to stdout. It runs each fixed comparison three times, checks both persisted branches, injects a process exit, reproduces a redacted import and compares grouped and per-line commits. `checks/reference.json` preserves one measured run. `checks/release.json` is an example verdict from the same export code used in the UI. Recompute any downloaded verdict by replacing the last path above. The optional `node test_dom.cjs` uses Node 20+ and jsdom 25. It drives the page and Python dispatch over a private pipe. With axe-core 4.14.1 and @napi-rs/canvas 0.1.100 available, use `DOM_AXE=1 node test_dom.cjs` for additional accessibility checks on the public comparison, brief and month. These checks cannot verify geometry, contrast or native browser controls.

## One-minute walkthrough

1. Both versions clear a line with 96 ordered, received and billed. North requires net receipts to cover the bill. South permits billing within the order before delivery is complete.
2. North goes from 6 to 9 correct. South falls from 9 to 6. Select South 02, the default case. Inspect the 95-unit receipt, then choose **Find smallest reversal**. Receiving one more unit clears a new isolated record. The scored record stays on hold.
3. Compare the two **Release brief** buttons. Select a case inside a brief to jump to its record. Expand **Saved ERP records** to compare actual transactions. Choose **Challenge score** to grade both forks against an alternative answer. The original survives in the export. An open dispute blocks the gate even when all revised answers match.
4. Select **30 days**, then day 8. Find the committed decision, exit code 86, recovered record and rejected duplicate write. Day 23 demonstrates a separate unkeyed supplier request that must stay on manual hold.
5. Select **24 held out**, then **Qwen3-8B**. Both distributors get 19 correct. Four North false clearances cost more under the stated assumptions. Change the prices or export the verdict.

Use J and K to move between cases, Tab and Enter for controls, Escape to dismiss a dialog. Changing the dataset or agent creates a fresh run. Prices and disputed labels apply to the current run only.

## Reproduce a release brief

Open **Release brief** on a distributor card. The brief shows the measured outcomes, estimated cost difference, which errors to resolve and which fixes to preserve. A revoked approval or uncertain supplier request takes priority over a score change. **Save Markdown** checks the live run again. A stale tab cannot download an earlier release after the underlying challenge, price or session changes.

The brief lists the chosen distributor's results and omits raw invoice quantities, imported examples and session credentials. **Export verdict** saves the full replay JSON, which can include both distributors. Keep that file local. To regenerate the brief offline, substitute your own JSON path or try the included verdict.

```sh
python3 -B brief.py checks/release.json --tenant south
python3 -B brief.py checks/release.json --tenant north
```

The CLI rebuilds and compares the entire verdict before rendering. A modified verdict or a distributor outside the file's scope fails verification. The JSON export and Markdown brief use the same per-customer check. Order-only can resume in the sandbox only if it matched the original labels and there are no manual holds or disputes. A challenged score cannot erase the original risk. The earlier format carried fixed advice even for untested customers. Replaying an exact legacy file verifies its evidence, warns about obsolete text and supplies revised instructions. New reports include `rollback_version` 2. The UI explains that two-way matching requires known counts but only compares against the order. The original SQLite reason codes stay unchanged for reproducible replay IDs.

A suggested rollback is a checklist for a human. Trial never deploys or rolls back a system.

## Review a workflow without Imprint

Choose **Import rule**, authorize North and open `workflow.sample.json`. The local selector grants access to a synthetic distributor for the current comparison. A North file cannot be replayed or challenged as South. No real-world identity or access provider is connected.

The read-only CLI runs the original nine-case gate. A mismatch exits with code 1 when `--gate` is set. Invalid inputs exit with code 2.

```sh
python3 -B engine.py --workflow workflow.sample.json --tenant north --gate
python3 -B engine.py --tenant south
```

A minimal outside workflow is `{"schema":"workflow.v1","tenant":"north","policy":"three_way","tolerance":0}`. Version 2 also requires a positive revision, fixed effect, permissions, preconditions and 1–12 unique demonstrations consistent with the declared rule. See `contract.py` for exact types. Workflow files must contain one UTF-8 object, up to 4 KiB. Unknown fields, duplicate keys, arbitrary code, extra permissions, nonintegers, and impossible returns fail validation. Examples are excluded from grading. The standalone export contains the exact contract validator and has no runtime import from another product.

### What the verdict means

- A clear requires a known order, bill, receipt and returns, equal unit and price, one line, and billed ≤ ordered + tolerance. Three-way also requires billed ≤ received − returned + tolerance. Unknown counts force a hold. Order and bill are positive, other quantities nonnegative and all quantities at most one million. Version 2 permits 0–20 units of tolerance.
- The customer's rubric is independent of the file under review. North requires both inequalities at zero tolerance. South checks the order at zero tolerance. Missing data, revoked approval and unresolvable delivery uncertainty require a hold. Every false clearance, needless hold, open dispute or manual review blocks the fixture gate. A pass covers only this dataset. No action deploys a rule.
- Default estimates charge $250 per false clearance and $14 per unnecessary hold. Edit either whole-dollar figure from 0 to 100,000. Recovery labor, delay and downstream losses are unpriced. These are assumptions for comparing alternatives.
- Each rule reversal checks both sides of every integer threshold in one field while preserving the others. The minimum absolute change wins, with receipt preferred in a tie. A new SQLite record verifies the flip. The learned classifier searches up to eight units per field. Operational holds, missing inputs and unmeasured model prompts do not claim a numerical reversal.

## Evidence and limits

| Synthetic evaluation | North baseline → candidate | South baseline → candidate | Outcome |
| --- | --- | --- | --- |
| Original 9, three-way | 6 → 9 | 9 → 6 | Three South regressions |
| Separate 24, three-way | 16 → 24 | 24 → 16 | Eight South holds |
| Separate 24, Qwen | 16 → 19 | 24 → 19 | Four North false clearances and one unnecessary hold, five South holds |
| Simulated month, three-way | 21 → 30 | 30 → 21 | Both blocked by days 15 and 23 |

`engine.py` keeps the nine public labels. A separate reviewer wrote the 24 new cases in [holdout.json](holdout.json) after the candidate policies were frozen, using the rubric above. They are now public, synthetic and too small for a general accuracy claim. No operator labels are available. `fixtures.py` separately curates the 30-day calendar with one order per day per distributor. The company is limited to one SKU, deterministic updates and a local supplier queue. There is no external ERP or financial transaction.

`erp.py` copies the same initial SQLite file to both forks and checks initial bytes. Both see identical scheduled observations. Decisions are keyed by distributor and order. Each intent binds the quantities, revision and result. The scorer reopens the committed databases, checks exact order, decision, outbox and journal key sets, then verifies fingerprints, authorization, revision, stock and legacy effects. Stable event IDs are scoped by fork, distributor and invoice. Stock counts confirmed receipts net of returns. Pending day 5 is confirmed on day 7 without changing the prior decision. Day 8 uses an actual child process terminating after commit. Its parent reads the surviving record before duplicate delivery. Day 11 changes the retry payload, day 15 revokes permission and day 21 forces a stale observation refresh. Day 23 simulates a legacy supplier with no deduplication key. An uncertain request is sent once to a local table and held for manual resolution.

The release JSON contains the frozen and alternate scores, per-case outcomes, assumptions, replay ID, concerns and rollback. An input hash identifies the redacted source. Replay rebuilds the semantic contract without the original examples, then compares the complete verdict. This checks reproducibility. It cannot authenticate the original author. Keep any source workflow separately if provenance matters.

### What happens after a lost response?

```mermaid
flowchart TD
    A{"Reliable operation key?"} -->|Day 8| B["Commit quantity decision"]
    B --> C["Worker exits before reply"]
    C --> D["Read decision and reject duplicate write"]
    A -->|Day 23| E["Commit supplier request"]
    E --> F["Response lost"]
    F --> G["Hold for manual reconciliation"]
    D --> H["Compare persisted ERP records"]
    G --> H
```

The worker actually exits on day 8. Day 23 tests a different failure mode where replay could issue a duplicate request. Both are exercised by [the regression suite](test_trial.py).

### Local model evidence

The default rule and the five-neighbor classifier execute locally on each run. The classifier uses two quantity margins and 128 synthetic training pairs with seed 731. Refit seeds 731–735 changed at least one decision on 13 of 24 cases. All five refits were correct on 11 North and 7 South cases. The UI clearly labels the third option as a **recorded Qwen run**. It validates model, prompt and capture hashes, matches every input and checks both logits before replaying the action into fresh ERP forks.

On the Apple silicon host, the managed process could not access Metal. `qwen.py` therefore uses an offline NumPy CPU forward pass through all 36 layers of the pinned [Qwen3-8B 4-bit checkpoint](https://huggingface.co/mlx-community/Qwen3-8B-4bit), revision `545dc4251c05440727734bcd94334791f6ab0192`. It unpacks [MLX affine weights](https://ml-explore.github.io/mlx/build/html/python/_autosummary/mlx.core.quantize.html) one projection at a time and compares only the clear and hold token logits. The prompt always asks for a strict three-way check. Neither the tenant nor the evaluation labels are in the prompt. No unrestricted text or executable tool output is accepted.

With separately installed packages from `model-requirements.txt` and an existing local checkpoint directory containing model.safetensors and tokenizer.json, run the following optional measurements. The default path is under ~/Developer/models using the exact model name and revision above. No downloads are attempted.

```sh
python3 -B qwen.py --suite public
python3 -B qwen.py --suite holdout
python3 -B verify_qwen.py
```

All three commands accept `--model /path/to/local/checkpoint`. The independent validation additionally used Torch 2.15.0, Transformers 5.27.1 and safetensors 0.8.0 with CPython 3.13.15. No model files ship in this repository. The public batches took 12.125, 12.318 and 12.105 seconds on CPU, with one action sequence across all three. The separate 24-line batch took 19.95 seconds once. The repeat process peaked at 4,619,436,032 bytes of resident memory on Darwin. Transformers agreed on all nine public actions with maximum absolute logit difference below 0.000182. `qwen-*.json` retains raw results. A deterministic repeated mistake is still a mistake.

### Profiling and operations

On Darwin arm64 with Python 3.14.3, 12 alternating paired comparisons of 24 lines × 2 distributors × 2 forks, including export checks and cleanup, had a median 34.29 ms with per-line commits and 10.15 ms grouped. The corresponding p95 samples were 39.608 and 10.46 ms. Grouping won 12 pairs and preserved the same release ID. The profiler counted 96 redundant explicit commit calls in the per-line variant. The default uses transaction context commits and preserves explicit durability boundaries around operational failures. These measurements cover local evaluation, separate from inference, browser and network latency.

Session objects are private to the local browser session, with a new capability on each accepted mutation. The default app keeps up to 16 reviews, one per session. New runs replace the old run. Temporary directories are discarded on reset, expiry, eviction and normal shutdown. The cleanup sweep runs once a minute for 30-minute sessions. A forced process kill can leave a private trial- directory in the OS temporary folder. Imported examples remain in browser memory while switching suites. Erase the session or close the tab when finished. Downloads remain on disk. Never use confidential data. The app binds to loopback, enforces same-origin JSON and bounded schemas and has no network client or arbitrary connector. The optional model environment is a separate trust boundary. This single-user sandbox has no production identity or multi-host recovery guarantee.

## Interview and pilot

The first reviewer changed an order's approval after the worker had committed. The original inner join still produced a pass and hid an extra unpaired row. The fix compares each table's keys, validates final and decision-time revisions separately and fails closed on state drift. The distinction matters because a delayed receipt can legitimately change the final row. The regression suite exercises both the real delayed confirmation and tampered authorization.

[τ-bench](https://arxiv.org/abs/2406.12045) and [Sierra](https://sierra.ai/blog/benchmarking-ai-agents) motivated final-state checks and repeated trials. [Sola](https://www.sola.ai/articles/world-model-generator/figures-research.html) demonstrates a broader simulation strategy. [AWS idempotency guidance](https://docs.aws.amazon.com/wellarchitected/2025-02-25/framework/rel_prevent_interaction_failure_idempotent.html) informs duplicate handling. Trial's commercial hypothesis is narrower. An ERP implementation partner might pay for customer-specific release evidence and rollback guidance.

Ask one partner to bring two redacted past changes and adjudicate exceptions before seeing any scores. Compare missed regressions, false alarms, review minutes and rollback usefulness with their existing acceptance tests. Offer the next change as a paid review only if this finds a material issue or saves review time. No operator approval, outreach, deployment or demand validation has occurred.

## Browser checks

Chrome opens the South brief, reverses a saved decision, inspects a worker crash and a manual hold, imports the North workflow and reproduces its downloaded verdict.

Run `python3 -B -S browser_check.py` in an isolated checkout with Chrome and a matching ChromeDriver on your path. Stop any previous instance first. The test starts its own loopback process, checks 1440 and 390 pixel viewports and saves captures under `dist/browser/`. A phone viewport in headless Chrome does not establish physical device compatibility.
