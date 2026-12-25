"""Counterexample ordering, paired rows and immutable imported evidence."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("node"), "Node required for sandbox")
class ChallengeTest(unittest.TestCase):
    def test_trial(self):
        rows = json.loads(Path("holdout.json").read_text())
        out = json.loads(subprocess.check_output(["node", "-e", """
const C=require("./lab/challenge"), W=require("./lab/workflow"), fixtures=require("./holdout.json");
const costs={clear:261,hold:19}, reports=[];
for(const tenant of ["north","south"]) for(const policy of ["two_way","three_way"]) for(let tolerance=0;tolerance<=20;tolerance++){
  const examples=fixtures.slice(0,tolerance%4+1).map(({ordered,received,returned,billed})=>{
    const x={ordered,received,returned,billed};
    return {...x,decision:W.decide({policy,tolerance},x)};
  });
  const w=W.create(tenant,policy,tolerance,examples);
  const before=JSON.stringify(w);
  const scope=C.firstScope(w,fixtures,costs);
  const r=C.run(w,fixtures,costs,scope);
  if(JSON.stringify(w)!==before) throw Error("Evidence changed");
  reports.push({tenant,policy,tolerance,...r});
}
console.log(JSON.stringify(reports));
"""]))
        self.assertEqual(len(out), 84)
        for r in out:
            def label(x):
                allowed = x["ordered"]
                if r["policy"] == "three_way":
                    allowed = min(allowed, x["received"] - x["returned"])
                return "hold" if x["billed"] - r["tolerance"] > allowed else "clear"
            split = r["tolerance"] % 4 + 1
            self.assertEqual(r["count"], 24 - split)
            failures = {}
            for tenant in ("north", "south"):
                failed = [x for x in rows[split:] if label(x) != x[tenant]]
                failures[tenant] = failed
                cost = sum(261 if x[tenant] == "hold" else 19 for x in failed)
                self.assertEqual(r["baseline"][tenant], dict(cost=cost, failed=failed))
            other = "south" if r["tenant"] == "north" else "north"
            expected = r["tenant"] if failures[r["tenant"]] or not failures[other] else other
            self.assertEqual(r["scope"], expected)
            self.assertEqual(r["fixes"], failures[expected])
            self.assertEqual(r["regressions"], [])
            self.assertEqual(r["fixed"], dict(cost=0, failed=[]))
            self.assertEqual(r["witness"]["x"], failures[expected][0])
            self.assertEqual(r["witness"]["after"], failures[expected][0][expected])
            conflicts = [i+1 for i, x in enumerate(rows[:split]) if label(x) != x[expected]]
            self.assertEqual(r["conflicts"], conflicts if expected == r["tenant"] else [])

    def test_adversarial_labels(self):
        subprocess.run(["node", "-e", """
const C=require("./lab/challenge"),A=require("assert"),data=require("./holdout.json");
const w=require("./workflow.sample.json"), costs={clear:20,hold:10};
const first=data[0], wrong={...first,name:"outside",north:"clear"};
const r=C.run({...w,policy:"two_way", examples:[]},[first,wrong],costs,"north");
A.equal(r.fixes[0],first); A.equal(r.regressions[0],wrong);
A.equal(r.fixed.cost,10); A.equal(r.fixed.failed.length,1);
A.throws(()=>C.run(w,data,costs,"west"));
"""], check=True)
