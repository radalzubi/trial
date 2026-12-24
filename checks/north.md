# North release review · Fixture pass

**Proceed only to a supervised rehearsal of this candidate.**

Public examples · 9 synthetic cases · Order only → Order and net receipts

## Decision costs

| Review | Correct | False clears | Extra holds | Estimated cost |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 6 | 3 | 0 | $750 |
| Candidate | 9 | 0 | 0 | $0 |

**$750 less** in estimated costs with the current labels. Assumes $250 per false clearance and $14 per unnecessary hold. Recovery labor is excluded.

Manual holds 0 · Disputed labels 0 · Blocked attempts 0

## Rollback checklist

- [ ] Pause candidate writes. Compare each committed order ID with the outbox before retrying.
- [ ] Route this check to a person. Restoring order-only would repeat 3 original errors.
- [ ] Resolve every flagged case. Run the frozen set again and retain the new replay ID.

## Cases to preserve or resolve

| Case | Baseline → candidate | Frozen → reviewed | Action |
| --- | --- | --- | --- |
| `short-one` | clear → hold | hold → hold | Preserve this fix in any fallback. |
| `receipt-pending` | clear → hold | hold → hold | Preserve this fix in any fallback. |
| `partial-short` | clear → hold | hold → hold | Preserve this fix in any fallback. |

## Reproduce the verdict

Replay `e6fe58c55c4c1887ab41` · Fork `586aa3f7fd90e3b40861`

Dataset SHA-256 `f0395aff8a2959c4235bcbcdbce28a70d5c8af7117110764c77cbf365bf722da`

Keep the matching JSON verdict locally. It can include other authorized distributors.

```sh
python3 -B audit.py --replay trial-e6fe58c55c4c1887ab41.json
```

This synthetic rehearsal grants no production approval. A customer policy owner must still review the release.
