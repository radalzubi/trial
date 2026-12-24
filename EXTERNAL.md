# Where a four-unit allowance breaks

A supplier bills 43 units against 40 received. An allowance of four units clears the bill. A five percent policy stops at 42. **Both allowances gave the same boundary at 80 units.** A successful example at a single quantity can hide the wrong rule.

## Reproduce the comparison

From Trial, using the four saved [workflow exports](vendor_workflows.jsonl), run

```sh
python3 -B -S vendor_check.py
```

With [Imprint](https://github.com/radalzubi/imprint) checked out alongside Trial, regenerate the same input and score it directly.

```sh
python3 -B -S ../imprint/vendor_lessons.py | python3 -B -S vendor_check.py -
```

[Imprint's lessons](https://github.com/radalzubi/imprint/blob/main/vendor_lessons.py) use scripted answers to four clarification questions. [Trial's checker](vendor_check.py) validates each export, then exercises the following separate examples. All values are whole units. The test isolates quantity decisions and assumes matched prices. No ERP is connected.

| Input reference | Order | Billed | Received | Rule used here | Expected and observed |
| --- | ---: | ---: | ---: | --- | --- |
| Oracle, order limit | 100 | 105 | 100 | Order + 5 | Clear |
| Oracle, order limit | 100 | 106 | 100 | Order + 5 | Hold |
| Oracle, receipt limit | 100 | 83 | 80 | Receipt + 4 | Clear |
| Oracle, receipt limit | 100 | 85 | 80 | Receipt + 4 | Hold |
| Oracle, maximum received | 100 | 84 | 80 | Receipt + 3 | Hold |
| Microsoft, machine | 5 | 5 | 5 | Receipt + 0 | Clear |
| Microsoft, computer | 2 | 2 | Unknown | Receipt + 0 | Hold |

The [Oracle quantity controls](https://docs.oracle.com/en/cloud/saas/financials/fafpa/configure-matching-controls.html) supply the compared base and bill. The extra receipt or order of 100 is a fixture to satisfy the interface. The first four probes translate a percentage into units only at the given base. The fifth checks an absolute limit. The [Microsoft examples](https://learn.microsoft.com/en-us/dynamics365/finance/accounts-payable/three-way-matching-policies) supply the machine and computer cases. A missing posted receipt maps to unknown. A receipt warning maps to a quantity hold here. Vendor-specific approval, posting, pricing and charge rules are outside scope.

## What failed under a different policy?

All seven targeted comparisons agreed with the examples. The separate 43-unit counterexample shows why that agreement cannot justify using a fixed allowance for percentage matching. Replaying the same four exports in North's strict nine-case SQLite sandbox gave **5, 4, 4 and 0 false clearances**. Only the last policy met North's quantity rubric.

These are public worked examples, an invented counterexample and synthetic customer cases. They do not establish customer accuracy, agreement with a live ERP or release readiness.
