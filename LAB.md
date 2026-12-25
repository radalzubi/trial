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
