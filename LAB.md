# Release control

Append `#reserveLedger` for the shared receipt or `#holdout` for the separate comparison. The worked ledger is readable with scripts off.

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

With sibling checkouts, run `node check_transfer.cjs`. The check passes all 84 guided combinations through Imprint’s lesson and export functions and Trial’s parser. It verifies 8,064 decisions across cohorts and abstention settings, then 12,096 simulated delivery attempts including altered and foreign requests before and after commit. These are deterministic branch checks on 24 public invoices.

The browser check also switches customers after approval at +20 and imports a South file while an invalid cost pauses scoring on a North run. A new import clears the previous worker record immediately. Fixing the cost starts the new customer with zero writes.

With full Git history, Imprint checked out beside Trial, Chromium and Python Playwright, run `python lab_check.py`. Optionally set CHROMIUM to its executable path. Assets are intercepted from the local checkouts in an offline browser context. The test covers touch at 320/390 px and keyboard activation at 1024/1440 px, reduced motion, viewport overflow, replay URLs, export/import, invalidation, correction, reversals, regression search, costs, abstention, rollback, crash and isolation. Keyboard targeting uses programmatic focus, so this check cannot prove tab order or screen reader behavior.

On this shared Linux host, Chromium 156 took 3.05 ms median at 3df08c0 and 3.20 ms after these additions for 48-case redraw plus layout at 1440 px. Each series drops five warmups and uses 20 samples. These measurements vary with load and exclude navigation, network and painting.

## Crash the supplied rule

Select an invoice in either cohort, then **Test a crash**. The browser always runs the supplied contract for its named customer, even while you compare a different policy or the other cohort. Changing the invoice clears the short-lived ledger. Keeping the same invoice preserves it across changes to costs, hypothetical policies and cohort labels.

1. **Crash after saving** starts a local Web Worker. Its only inputs are a copy of the validated workflow, the selected invoice ID and four quantities. The worker receives no expected labels. It proposes a decision. A separate page-owned ledger records one matching intent, then the page terminates the worker before sending confirmation. A blocked worker environment falls back to an explicitly labeled in-thread simulation.
2. **Retry unchanged** starts a fresh worker. A matching request reads the prior decision and records no second effect. **Change billed units** alters the request by one. Even if the resulting decision is identical, the ledger rejects the changed payload. **Switch customer** probes the same invoice outside the original scope. No extra customer state is available to the worker.
3. Compare the proposed and stored fields under the diagram. The write counter counts simulated decisions only. No payment occurs. Page memory survives a worker restart, but not a reload or reset. A shared link recreates the original commit and the most recently selected retry path. It carries neither stored records nor an approval. Earlier attempts and wall-clock timing are excluded.
4. **Roll back** compares the previous order-only policy. **Undo rollback** restores the candidate and abstention setting. Toggle the other cohort on the same invoice to see why an identical decision can have opposite consequences.

For a real SQLite commit and child process exit, save the synthetic workflow in the rule inspector and run the following locally.

```sh
python3 -B -S replay_worker.py workflow.v2.json --case h01
python3 -B -S -m unittest test_lab -v
```

The [Python reproduction](replay_worker.py) uses the ERP's designated d08 fault-injection slot. It copies the selected held-out line into that slot, retaining the imported policy, allowance, revision and customer. The parent verifies exit 86 and a committed decision, then retries with the original key, changed bill and different customer. It reopens SQLite and checks that exactly the initial decision remains. Teaching overlap and unknown fixture IDs fail closed.

[Browser delivery](lab/delivery.js) uses structured field equality in an isolated run. [SQLite delivery](erp.py) uses a durable outbox and stored fingerprints. Its fingerprint covers tenant, invoice ID, invoice version, quantities and decision. The workflow revision in the CLI report describes the input rule and is separate from that invoice version. Both are tested on synthetic data. The parity test checks all 24 invoices, two tenants, two policies and 0/2/20 allowances in JavaScript, then runs 12 equivalent h01 child-process experiments. The 30-day crash capture remains available separately. This single-machine demonstration does not model distributed transaction guarantees, payment authorization or external supplier delivery.

### Keyboard replay

Each cohort has a single Tab stop. Left and right move through invoices, Home and End jump to the boundaries, and up and down move between matched invoices in each cohort. Enter selects the focused invoice. Focus alone preserves the current worker experiment. Changing to another invoice clears the ledger. The browser check now includes real Tab, arrow and Enter navigation across the two rows. Programmatic focus remains in use for targeting other controls.

The expanded lab adds live candidate elimination, draggable shipments, cohort navigation, and the worker flow to the original benchmark. A follow-up Chromium 156 run measured 15.70 → 12.85 ms median for Imprint and 6.90 → 7.15 ms for Trial using the same 58f07ef and 3df08c0 baselines and 20-sample protocol. Shared-host timing variation prevents a reliable performance claim. Automated axe-core 4.14.1 WCAG A/AA checks found no violations at 390 and 1440 px on both starting pages, the completed lesson and the blocked retry. These checks do not certify accessibility or cover every state.

## Two IDs, one delivery

Run the opening experiment with A first, B first or simultaneous arrivals. Each $800 bill passes on its own under the strict quantity rule. A separate reservation check caps their combined quantity at 32. At $25 per carton, committing both against one receipt would leave $800 uncovered. The waiting bill is still eligible after another 32 arrive. This cumulative check is independent of both workflow.v2 and the 24 held-out invoices.

Each [browser worker](lab/receipt.js) opens its own IndexedDB connection. In simultaneous mode both signal readiness before dispatch. The winning write transaction is intentionally unspecified. The transaction reads the purchase order and both claims, checks the remaining capacity and writes the updated state in one operation. The key scopes the synthetic order to a run and customer. Receipt IDs are immutable. A changed bill under the same ID requires the next invoice version. An amendment that cannot fit preserves the old reservation. A stale receipt version cannot promote a waiting bill.

The opening simulation defaults to simultaneous arrivals and a crash. **Crash after saving** closes the winning worker without sending its result. The page reopens IndexedDB. Replay uses the same invoice ID and version, so it adds zero units. Delivery 2 advances the receipt revision. **Check the waiting bill** retries the waiting ID against revision 2. The final count is 64 reserved of 64 received. **Start over** deletes the active run. Browser storage can retain prior synthetic runs after closing the page. There are no external account checks or payments. Browsers that disable local workers or IndexedDB can use the SQLite reproduction.

```sh
python3 -B -S reservations.py
python3 -B -S -m unittest test_reservations -v
python test_race_browser.py
```

The [SQLite tests](test_reservations.py) launch two independent connections behind a barrier, force a process exit after commit, inject failures between writes, check revised bills and receipts, and reject cross-customer access. SQLite takes its write lock before reading the balance. The optional browser script requires Playwright, Chromium and a sibling Imprint checkout. It exercises four viewport widths, both arrival orders, simultaneous workers, a lost reply, idempotent replay, a second receipt, reconciliation, invalid updates and transaction aborts. The performance harness opens the collapsed holdout before timing its redraw.

## Independent reservation check

Run `python3 -B -S -m unittest test_reference -v` from Trial. The [reference](test_reference.py) gives each received carton an owner or leaves it unclaimed. Its state is independent of the summed balances used by the two implementations. Forty generated histories with seed 9617 and one targeted regression exercise 1,128 operations. Python checks SQLite, and with Node 20+ installed the same histories run through the browser transaction logic against isolated state copies. [Browser checks](test_race_browser.py) exercise IndexedDB transactions and their abort path directly.

An invoice that has reserved 32 is final for its current version. A request for 12 that could not fit may become eligible if the first invoice is amended down to 20. No receipt revision changed. Rechecking the waiting request must claim the released 12 once. Replaying it again adds zero. A request citing a future receipt revision is rejected.

After reconciliation, start a new race with the opposite arrival order. In the separate holdout, **Next invoice** stays within the selected cohort and skips excluded examples. Source links next to an outcome point at the relevant logic and regression checks at pinned revisions. The computations are local. Following those links needs connectivity.

## Trace a failure back to the lesson

In Imprint teach **Pay now** twice for North with zero allowance. Approve the rule and send it here. **Find the first failure** tests that exact workflow on the selected customer, excluding quantities already shown in training. The order-only rule clears h01 because 99 is within the 107 ordered. North expects hold because 104 arrived and seven returned, leaving 97. **Recheck** tests North’s specified rule against the identical rows. At the default penalty eight mistakes cost $2,000. All eight disappear, but the change contradicts teaching answer #2. **Revise these answers in Imprint** opens the original lesson for explicit repair and fresh approval. It only appears for uniquely recoverable Imprint lessons on the imported customer.

After you return with the repaired rule, North passes. The test then checks a hypothetical South transfer. Requiring receipts there would delay eight valid bills. The [comparison](lab/challenge.js) fixes only the selected row and keeps the other row’s costs and mistakes visible. A tenant override is proposed from its written terms before looking at scores. It never modifies the supplied file or the worker. The two public rows are paired scenarios on the same quantities. Their costs are not additive. Exposure to labels or retesting changes the exercise into regression checking, so a pass has no independent predictive interpretation.

Run `python3 -B -S -m unittest test_challenge -v` with Node to check all 84 combinations of policy, allowance and scope, with varying exclusions. An inconsistent label test forces a new regression despite fixing the first failure. With the same Playwright setup as lab_check.py, run `python3 test_adversarial_browser.py` to verify the two-way handoff, revision, restoration, shared replay, costs and worker isolation at four widths offline.

## Does the file specify a unique rule?

**Find the first failure** also checks the supplied examples against both policy families and every whole allowance from +0 through +20. The same [search](lab/specificity.js) runs in Imprint. It displays the fewest extra bills whose predicted answers would identify exactly the imported policy and allowance. The search takes each example's actual order, receipts and returns into account, including unknown counts. Disagreement with a proposed repair is separate from inconsistency in the submitted file. An inconsistent file is rejected before scoring. An ambiguous file is valid if its declared rule fits the examples.

For example, paying 32 billed on 32 received and 96 billed on 95 received selects order-only at +0. Across allowances, 41 combinations fit. One prediction, holding 97 billed on 96 received, excludes all 40 rivals. With a single missing-receipt hold, all 42 remain possible. No suggested answer is added to the imported file or removed from the evaluation. These explanations describe the supplied rule even when the customer-specific repair is shown.

Run `python3 -B -S -m unittest test_specificity -v` to reproduce the independent 336-lesson [minimality check](test_specificity.py). With both repositories present, `node check_transfer.cjs` also compares the proofs before and after transfer and after revision. The [construction](https://github.com/radalzubi/imprint/blob/main/LAB.md#how-many-answers-actually-identify-the-rule) explains why two follow-up bills suffice. Only an unambiguous lesson that fits the 96-carton editor can return to Imprint for editing. Other valid files still get the complete comparison here.
