# Release control

Open `lab/index.html` directly in a modern browser. All computations use local files, with no external scripts. For two-way navigation, copy the contents of this repository's `lab/` to a folder named `trial/` beside a folder named `imprint/` containing Imprint's lab. See [the setup example](https://github.com/radalzubi/imprint/blob/main/LAB.md).

Import a synthetic workflow.v2 file or follow a link from Imprint. A direct transfer puts the workflow in a URL fragment, visible in browser history. Do not use real records. An invalid import blocks the panel. Reloading restores the URL state or sample, discarding manual changes.

## Reproduce the benchmark

```sh
python3 -B -S -m unittest discover -q
python3 -B -S audit.py
```

Install Node 20+ to include the lab checks. [test_lab.py](test_lab.py) checks the browser copy of [holdout.json](holdout.json) and [workflow.sample.json](workflow.sample.json) against the originals. It verifies contract parity, cost bounds, abstention, cohort scope, training overlap, empty evaluation, regression and rollback. The Python audit independently exercises the SQLite application.

The 24 synthetic cases were held out when the original policies were developed and are now public. Prior knowledge or tuning on these cases invalidates a fresh generalization claim. Each example tuple supplied in a workflow is excluded across both rows. The other tenant row uses only a hypothetical policy on the same public fixtures. No authority or record access transfers between tenants.

The sample tightens order-only to net receipts at zero allowance. With $250 per false clearance, $14 per needless hold and $8 per manual review, the following are deterministic results for this fixture set.

| Cohort | Baseline | Candidate | Change | Review disagreements |
| --- | --- | --- | --- | --- |
| North | 16/24 | 24/24 | 8 fixes, $2,000 less | 8 reviews, $64 |
| South | 24/24 | 16/24 | 8 regressions, $112 more | 8 reviews, $64 |

The gate requires at least one scored row and all decisions correct. A review counts against automatic coverage and blocks the gate even at zero cost. Costs represent independent penalties per case, excluding invoice value and delay. Rollback changes the simulated candidate to order-only and turns off abstention. It restores North's eight errors. No external writes, author authentication, deployment or real payments occur.

## Reversals and recovery

**Share replay** selects a URL with workflow, comparison mode, abstention, selected fixture and costs. Loading it reruns the scorer. A bill flip changes one field to the nearest opposite decision before abstention. If zero net receipts under zero tolerance make every positive bill fail, the control explains that limitation. Every flip is isolated from scoring. Tests check the boundary across both policies, all 21 allowances and 24 cases.

The +4 and 5% experiment illustrates a separate model boundary. Both receipt limits are 84 at 80. They differ at 40, where 43 exceeds 42 but fits 44. Run `python3 -B -S vendor_check.py` for the related negative control. The percentage example is outside the workflow contract.

The crash viewer steps through captured events from the day-8 SQLite child-process failure and deduplicated retry. The customer-isolation control shows the actual denied delivery from a separate North-only nine-case run. To regenerate the evidence use `python3 -B -S lab_capture.py > lab/crash.js`. Tests reproduce this capture. Browsing these records does not start a new worker.

## Integration checks and timing

With full Git history, Imprint checked out beside Trial, Chromium and Python Playwright, run `python lab_check.py`. Optionally set CHROMIUM to its executable path. Assets are intercepted from the local checkouts in an offline browser context. The test covers touch at 320/390 px and keyboard activation at 1024/1440 px, reduced motion, viewport overflow, replay URLs, export/import, invalidation, correction, reversals, regression search, costs, abstention, rollback, crash and isolation. Keyboard targeting uses programmatic focus, so this check cannot prove tab order or screen reader behavior.

On this shared Linux host, Chromium 156 took 3.05 ms median at 3df08c0 and 3.20 ms after these additions for 48-case redraw plus layout at 1440 px. Each series drops five warmups and uses 20 samples. These measurements vary with load and exclude navigation, network and painting.
