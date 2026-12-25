const fixtures = [
 {
  "name": "h01",
  "ordered": 107,
  "billed": 99,
  "received": 104,
  "returned": 7,
  "north": "hold",
  "south": "clear"
 },
 {
  "name": "h02",
  "ordered": 11,
  "billed": 10,
  "received": 15,
  "returned": 5,
  "north": "clear",
  "south": "clear"
 },
 {
  "name": "h03",
  "ordered": 2,
  "billed": 3,
  "received": 8,
  "returned": 0,
  "north": "hold",
  "south": "hold"
 },
 {
  "name": "h04",
  "ordered": 10000,
  "billed": 9999,
  "received": 10000,
  "returned": 2,
  "north": "hold",
  "south": "clear"
 },
 {
  "name": "h05",
  "ordered": 804,
  "billed": 804,
  "received": 810,
  "returned": 6,
  "north": "clear",
  "south": "clear"
 },
 {
  "name": "h06",
  "ordered": 7,
  "billed": 1,
  "received": 7,
  "returned": 7,
  "north": "hold",
  "south": "clear"
 },
 {
  "name": "h07",
  "ordered": 63,
  "billed": 62,
  "received": 62,
  "returned": 0,
  "north": "clear",
  "south": "clear"
 },
 {
  "name": "h08",
  "ordered": 5,
  "billed": 8,
  "received": 6,
  "returned": 5,
  "north": "hold",
  "south": "hold"
 },
 {
  "name": "h09",
  "ordered": 1,
  "billed": 1,
  "received": 0,
  "returned": 0,
  "north": "hold",
  "south": "clear"
 },
 {
  "name": "h10",
  "ordered": 404,
  "billed": 131,
  "received": 131,
  "returned": 1,
  "north": "hold",
  "south": "clear"
 },
 {
  "name": "h11",
  "ordered": 718,
  "billed": 719,
  "received": 719,
  "returned": 0,
  "north": "hold",
  "south": "hold"
 },
 {
  "name": "h12",
  "ordered": 4920,
  "billed": 455,
  "received": 487,
  "returned": 9,
  "north": "clear",
  "south": "clear"
 },
 {
  "name": "h13",
  "ordered": 608,
  "billed": 609,
  "received": 1000,
  "returned": 391,
  "north": "hold",
  "south": "hold"
 },
 {
  "name": "h14",
  "ordered": 47,
  "billed": 47,
  "received": 48,
  "returned": 2,
  "north": "hold",
  "south": "clear"
 },
 {
  "name": "h15",
  "ordered": 52,
  "billed": 52,
  "received": 10000,
  "returned": 9948,
  "north": "clear",
  "south": "clear"
 },
 {
  "name": "h16",
  "ordered": 100,
  "billed": 101,
  "received": 0,
  "returned": 0,
  "north": "hold",
  "south": "hold"
 },
 {
  "name": "h17",
  "ordered": 15,
  "billed": 15,
  "received": 16,
  "returned": 0,
  "north": "clear",
  "south": "clear"
 },
 {
  "name": "h18",
  "ordered": 15,
  "billed": 15,
  "received": 16,
  "returned": 1,
  "north": "clear",
  "south": "clear"
 },
 {
  "name": "h19",
  "ordered": 15,
  "billed": 15,
  "received": 16,
  "returned": 2,
  "north": "hold",
  "south": "clear"
 },
 {
  "name": "h20",
  "ordered": 9999,
  "billed": 10000,
  "received": 10000,
  "returned": 0,
  "north": "hold",
  "south": "hold"
 },
 {
  "name": "h21",
  "ordered": 67,
  "billed": 9,
  "received": 9,
  "returned": 0,
  "north": "clear",
  "south": "clear"
 },
 {
  "name": "h22",
  "ordered": 1,
  "billed": 2,
  "received": 2,
  "returned": 1,
  "north": "hold",
  "south": "hold"
 },
 {
  "name": "h23",
  "ordered": 900,
  "billed": 899,
  "received": 900,
  "returned": 1,
  "north": "clear",
  "south": "clear"
 },
 {
  "name": "h24",
  "ordered": 103,
  "billed": 57,
  "received": 58,
  "returned": 2,
  "north": "hold",
  "south": "clear"
 }
];
const sample = {
  "schema": "workflow.v2",
  "tenant": "north",
  "policy": "three_way",
  "tolerance": 0,
  "revision": 1,
  "preconditions": ["quantity.v1", "single_line", "same_unit", "matched_price"],
  "permissions": ["line.read", "quantity.record"],
  "effects": ["quantity.decision.v1"],
  "examples": [
    {"ordered": 96, "billed": 96, "received": 96, "returned": 0, "decision": "clear"},
    {"ordered": 96, "billed": 96, "received": 95, "returned": 0, "decision": "hold"}
  ]
};
