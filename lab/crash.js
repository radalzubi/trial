const crashTrace = [
  {
    "id": "d08.01",
    "day": 8,
    "kind": "supplier",
    "detail": "Received 20, returned 0. Confirmed stock 427 units."
  },
  {
    "id": "d08.02",
    "day": 8,
    "kind": "observed",
    "detail": "Revision 1 \u00b7 order 21, bill 20, receipt 20, returns 0."
  },
  {
    "id": "d08.03",
    "day": 8,
    "kind": "proposed",
    "detail": "CLEAR \u00b7 Both the order and net receipts cover this bill within tolerance."
  },
  {
    "id": "d08.04",
    "day": 8,
    "kind": "committed",
    "detail": "SQLite recorded CLEAR at revision 1."
  },
  {
    "id": "d08.05",
    "day": 8,
    "kind": "lost_ack",
    "detail": "Response dropped after commit. Worker exited with code 86."
  },
  {
    "id": "d08.06",
    "day": 8,
    "kind": "restart",
    "detail": "Reopened downstream record. Found CLEAR."
  },
  {
    "id": "d08.07",
    "day": 8,
    "kind": "deduplicated",
    "detail": "Same key and payload. Read existing decision, no second write."
  }
];
const isolatedRetry = "Denied \u00b7 PermissionError when South retries exact on a North-only database.";
