"""Compare both ledgers to per-carton ownership on the shared synthetic order."""
from pathlib import Path
import json
import random
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from reservations import Ledger, initialize


class Cartons:
    """Independent reference. Give each received unit a unique owner or None."""
    def __init__(self):
        self.owners = [None] * 32
        self.receipts = {"first": 32}
        self.latest = {}

    def apply(self, request):
        key, qty = request["id"], request["qty"]
        rev, version = request["revision"], request.get("version", 1)
        if rev > len(self.receipts):
            return "reject"
        if request["action"] == "receive":
            if key in self.receipts:
                return "replayed" if self.receipts[key] == qty else "reject"
            if rev != len(self.receipts) or len(self.owners) + qty > 96:
                return "reject"
            self.receipts[key] = qty
            self.owners.extend([None] * qty)
            return "received"

        old, old_qty, seen = self.latest.get(key, (0, 0, 0))
        if version not in (old, old + 1) or version < 1:
            return "reject"
        if version == old:
            if qty != old_qty:
                return "reject"
            if key in self.owners:
                return "replayed"
        slots = [i for i, owner in enumerate(self.owners) if owner is None or owner == key]
        if len(slots) < qty:
            if key in self.owners:
                return "reject"
            if version == old and seen == len(self.receipts):
                return "replayed"
        if rev != len(self.receipts):
            return "reject"
        self.latest[key] = version, qty, rev
        if len(slots) < qty:
            return "waiting"
        for i in slots:
            self.owners[i] = None
        for i in slots[:qty]:
            self.owners[i] = key
        return "reserved"

    def snapshot(self):
        return [len(self.owners), self.owners.count(None),
                self.owners.count("A"), self.owners.count("B")]


def bill(key, qty, revision=1, version=1):
    return dict(action="reserve", id=key, qty=qty, revision=revision, version=version)


def cases(seed=9617):
    # A waiting invoice fits after a downward amendment, without another delivery.
    yield [bill("A",32), bill("B",12), bill("B",12), bill("A",20,1,2),
           bill("B",12), bill("B",12), bill("A",32), bill("B",12,9)]
    rng=random.Random(seed)
    for _ in range(40):
        steps=[]
        for i in range(28):
            if i in (12,17):
                steps.append(dict(action="receive", id="second", qty=32, revision=1))
            else:
                steps.append(bill(rng.choice("AB"), rng.randint(1,48),
                                  1 if i<12 else rng.choice([1,2,2]), rng.randint(1,3)))
        yield steps


def check_sqlite(path, steps):
    initialize(path)
    ledger=Ledger(path,"north")
    answers=[]
    for r in steps:
        args=("north",r["id"],r["qty"],r["revision"])
        try:
            result=(ledger.receive(*args) if r["action"]=="receive"
                    else ledger.reserve(*args,version=r["version"]))
        except ValueError:
            result="reject"
        snapshot=ledger.read()
        units={k:q for k,q,_,_,s in snapshot["claims"] if s=="reserved"}
        answers.append([result,snapshot["received"],snapshot["available"],
                        units.get("A",0),units.get("B",0)])
    return answers


class Reference(unittest.TestCase):
    def test_carton_ownership(self):
        matrix=list(cases())
        expected=[]
        with TemporaryDirectory() as tmp:
            for index, steps in enumerate(matrix):
                model=Cartons()
                outcomes=[[model.apply(step),*model.snapshot()] for step in steps]
                expected.append(outcomes)
                with self.subTest(index=index):
                    self.assertEqual(check_sqlite(Path(tmp)/f"{index}.db",steps),outcomes)
        self.assertEqual(expected[0][4],["reserved",32,0,20,12])
        if not shutil.which("node"):
            return
        program="""
const store=require('./lab/receipt.js')();
const requests=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
const responses=requests.map(steps=>{
  let state=store.empty("north");
  return steps.map(step=>{
    // A failed IndexedDB transaction discards the isolated working copy.
    const trial=structuredClone(state);
    let result;
    try {result=store.transition(trial,step);state=trial;}
    catch {result="reject";}
    const {received,free}=store.balance(state);
    const held=id=>state.claims[id]?.status==="reserved"?state.claims[id].qty:0;
    return [result,received,free,held("A"),held("B")];
  });
});
console.log(JSON.stringify(responses));
"""
        raw=subprocess.check_output(["node","-e",program],input=json.dumps(matrix).encode())
        self.assertEqual(json.loads(raw),expected)
