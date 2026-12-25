"""Independent shortest-witness oracle. Run with Node and Python stdlib."""
import itertools
import json
import random
import shutil
import subprocess
import unittest

import contract

RULES = list(itertools.product(("two_way", "three_way"), range(21)))
ALL = (1 << len(RULES)) - 1


def line(order, bill, received, returned=0):
    return dict(ordered=order, billed=bill, received=received, returned=returned)


def passes(row):
    if row["received"] is None or row["returned"] is None:
        return 0
    order, kept = row["ordered"], row["received"] - row["returned"]
    return sum(1 << i for i, (policy, t) in enumerate(RULES)
               if row["billed"] - t <= (order if policy == "two_way" else min(order, kept)))


def matching(rows):
    live = ALL
    for row in rows:
        clear = passes(row)
        live &= clear if row["decision"] == "clear" else ALL ^ clear
    return live


def lessons():
    rng = random.Random(960042)
    for i, (policy, tolerance) in enumerate(RULES):
        for tenant in ("north", "south"):
            for n in (1, 2, 6, 12):
                examples = [line(1_000_000, 1, None, 20)]
                while len(examples) < n:
                    ordered = rng.randint(1, 700)
                    received = rng.randint(0, ordered + 15)
                    billed = max(1, rng.choice([ordered, received]) + rng.randint(-1, 22))
                    row = line(ordered, billed, received, rng.randint(0, received))
                    if row not in examples:
                        examples.append(row)
                for row in examples:
                    row["decision"] = "clear" if passes(row) & (1 << i) else "hold"
                yield contract.validate(dict(schema="workflow.v2", tenant=tenant, revision=72,
                    policy=policy, tolerance=tolerance, examples=examples,
                    preconditions=list(contract.PRECONDITIONS), permissions=list(contract.PERMISSIONS),
                    effects=list(contract.EFFECTS)))


@unittest.skipUnless(shutil.which("node"), "Requires Node")
class Specificity(unittest.TestCase):
    def test_shortest_examples(self):
        rules = list(lessons())
        script = """
const S=require('./lab/specificity'),assert=require('node:assert/strict');
const cases=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
console.log(JSON.stringify(cases.map(w=>{
  const before=JSON.stringify(w), result=S.identify(w);
  assert.equal(JSON.stringify(w),before);
  const bad=JSON.parse(before);
  bad.examples[0].decision="clear"; // Unknown receipt must hold.
  assert.throws(()=>S.identify(bad));
  return result;
})));
"""
        proofs = json.loads(subprocess.check_output(["node", "-e", script], input=json.dumps(rules).encode()))
        # Enumerate all concrete bills, using net as sufficient statistic for
        # receipts and returns. No gap partitions or search logic imported.
        patterns = {passes(line(96, b, net)) for net in range(97) for b in range(1, 118)}
        self.assertEqual(len(patterns), 253)
        for w, proof in zip(rules, proofs, strict=True):
            target = 1 << RULES.index((w["policy"], w["tolerance"]))
            before = matching(w["examples"])
            single = any(before & (x if x & target else ALL ^ x) == target for x in patterns)
            minimum = 0 if before == target else 1 if single else 2
            self.assertEqual(proof["count"], before.bit_count())
            self.assertEqual(len(proof["witnesses"]), minimum)
            self.assertEqual(proof["space"], len(w["examples"]) + minimum <= 12)
            self.assertEqual(matching(w["examples"] + proof["witnesses"]), target)
            for row in proof["witnesses"]:
                self.assertEqual(row["ordered"], 96)
                self.assertTrue(0 <= row["received"] <= 96 and 1 <= row["billed"] <= 117)
                self.assertEqual(row["returned"], 0)

    def test_minimum_conflict(self):
        # An earlier pair contradicts, but the later single line is impossible.
        a = line(96, 96, 95)
        rows = [dict(a, decision="hold"), dict(a, decision="clear"),
                dict(line(96, 32, 32), decision="hold")]
        rng = random.Random(410)
        cases = [rows]
        for rule in list(lessons())[::3]:
            rows = rule["examples"]
            for row in rows:
                if rng.random() < .5:
                    row["decision"] = "hold" if row["decision"] == "clear" else "clear"
            cases.append(rows)
        script = """
const S=require('./lab/specificity'),rows=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
console.log(JSON.stringify(rows.map(S.conflict)));
"""
        out = json.loads(subprocess.check_output(["node", "-e", script], input=json.dumps(cases).encode()))
        self.assertEqual(out[0], [2])
        for rows, ids in zip(cases, out, strict=True):
            if matching(rows):
                self.assertEqual(ids, [])
                continue
            smallest = next(g for n in range(1, len(rows)+1)
                            for g in itertools.combinations(range(len(rows)), n)
                            if not matching([rows[i] for i in g]))
            self.assertEqual(ids, list(smallest))
