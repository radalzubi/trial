"""Cross-check the static quantity lab against the existing Python contract."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest
import contract


@unittest.skipUnless(shutil.which("node"), "Install Node 20+ for the static lab")
class Lab(unittest.TestCase):
    def test_browser_contract(self):
        w = Path("workflow.sample.json").read_text()
        corpus = [w, w.replace("96", "96.0"), w.replace("96", "96e0"),
                  w.replace("96", "true"), w.replace("95", "96"),
                  w.replace("95", "null"), w.replace("record", "pay"),
                  w.replace("north", "west"), w.replace("0,", "21,", 1),
                  '{"schema":1,' + w[1:], '{"sc\\u0068ema":1,' + w[1:],
                  w + " " * 4096, w.replace("95", "-1"), w.replace("95", "1000001"),
                  w.replace('"returned": 0', '"returned": 97'),
                  w.replace('"returned": 0', '"returned": null'),
                  w.replace('"clear"', '"hold"'), "[]", "null", "{}"]
        expected = []
        for raw in corpus:
            try:
                expected.append(contract.loads(raw))
            except ValueError:
                expected.append(None)
        program = """
const W = require('./lab/workflow.js');
const inputs = JSON.parse(require('fs').readFileSync(0,'utf8'));
const results = inputs.map(raw => { try {return W.parse(raw)} catch {return null} });
for(const tenant of ['north','south']) for(const policy of ['two_way','three_way'])
for(let tolerance=0;tolerance<=20;tolerance++){
  const x = {ordered:96,billed:96,received:95-tolerance,returned:0};
  results.push(W.create(tenant,policy,tolerance,[{...x,decision:W.decide({policy,tolerance},x)}]));
}
console.log(JSON.stringify(results));
"""
        got = json.loads(subprocess.check_output(["node", "-e", program], input=json.dumps(corpus).encode()))
        self.assertEqual(expected, got[:len(corpus)])
        self.assertEqual(84, len(got) - len(corpus))
        for w in got[len(corpus):]:
            self.assertEqual(w, contract.validate(w))

    def test_holdout(self):
        program = """
const assert = require("node:assert/strict");
const W = require("./lab/workflow.js");
const {compare,bounds,opposite} = require("./lab/replay.js");
assert.deepEqual(bounds(80,84),{fixed:84,percent:84,byUnits:"clear",byRate:"clear"});
assert.deepEqual(bounds(40,43),{fixed:44,percent:42,byUnits:"clear",byRate:"hold"});
const data = require("./holdout.json"), rule = require("./workflow.sample.json");
const fs = require("fs");
assert.deepEqual(fixtures, data);
assert.deepEqual(sample, rule);
const costs = {clear:250,hold:14,review:8};
const score = (tenant,policy="actual",guard=false)=>compare(rule,data,tenant,costs,policy,guard);
const n=score("north"),s=score("south");
assert.deepEqual([n.before,n.correct,n.fixes,n.baseCost,n.cost,n.pass],[16,24,8,2000,0,true]);
assert.deepEqual([s.before,s.correct,s.regressions,s.cost,s.pass],[24,16,8,112,false]);
assert.equal(score("north","order").cost,2000);
assert.equal(score("south","order").pass,true);
assert.equal(score("north","actual",true).reviews,8);
assert.equal(score("north","actual",true).cost,64);
assert.equal(score("north","actual",true).pass,false);
assert.equal(compare(rule,data,"south",{...costs,hold:0}).pass,false);
assert.throws(()=>compare(rule,data,"south",{...costs,hold:-1}));
assert.throws(()=>compare(rule,data,"other",costs));
assert.throws(()=>compare(rule,data,"north",costs,"constructor"));
assert.equal(opposite(rule,{...data[0],received:null}),null);
assert.equal(opposite(rule,{...data[0],returned:null}),null);
for(const x of data) for(const policy of ["two_way","three_way"]) for(let tolerance=0;tolerance<=20;tolerance++){
  const w = {policy,tolerance}, y=opposite(w,x);
  if(y===null) {assert.equal(x.received-x.returned+tolerance,0);continue;}
  assert.notEqual(W.decide(w,x),W.decide(w,y));
  const next={...y,billed:y.billed+Math.sign(x.billed-y.billed)};
  assert.equal(W.decide(w,x),W.decide(w,next));
}
const x = data[0];
const copy = W.create("north","three_way",0,[{ordered:x.ordered,received:x.received,
  billed:x.billed,returned:x.returned,decision:"hold"}]);
assert.equal(compare(copy,data,"north",costs).excluded,1);
assert.equal(compare(copy,[x],"north",costs).pass,false);
assert.equal(compare(rule,[{...x,received:null}],"north",costs,"actual",true).reviews,1);
"""
        subprocess.check_call(["node", "-e", Path("lab/data.js").read_text() + program])

    def test_captured_crash(self):
        import lab_capture
        self.assertEqual(Path("lab/crash.js").read_text(), lab_capture.capture())

    def test_worker_parity(self):
        import replay_worker
        program = """
const D=require("./lab/delivery.js"), W=require("./lab/workflow.js"), data=require("./holdout.json");
const assert=require("node:assert/strict");
const results=[];
for(const tenant of ["north","south"]) for(const policy of ["two_way","three_way"])
for(const tolerance of [0,2,20]){
  const rule=W.create(tenant,policy,tolerance,[{ordered:96,received:32,billed:32,returned:0,decision:"clear"}]);
  rule.revision=17;
  for(const x of data){
    const journal=D.create(rule,x);
    const intent=D.prepare(journal.job());
    assert.equal(intent.decision,W.decide(rule,x));
    assert.equal(intent.revision,17);
    assert.equal(journal.receive({...intent,version:2}),"blocked");
    assert.equal(journal.count(),0);
    assert.equal(journal.receive(intent),"committed");
    for(const [branch,expected] of [["foreign","denied"],["changed","blocked"],["same","deduplicated"]]){
      assert.equal(journal.receive(D.prepare(journal.job(branch))),expected);
      assert.equal(journal.count(),1);
      assert.deepEqual(journal.read(),intent);
    }
    if(x.name==="h01") results.push({rule,intent});
  }
}
console.log(JSON.stringify(results));
"""
        for item in json.loads(subprocess.check_output(["node","-e",program])):
            evidence = replay_worker.replay(json.dumps(item["rule"]),"h01")
            for field in ("tenant","invoice","policy","allowance","revision","decision"):
                self.assertEqual(item["intent"][field],evidence[field])
            self.assertEqual(evidence["writes"],1)
        raw = Path("workflow.sample.json").read_text()
        with self.assertRaises(ValueError):
            replay_worker.replay(raw,"not-a-case")
        rule = json.loads(raw)
        x = json.loads(Path("holdout.json").read_text())[0]
        rule["examples"] = [{**{k:x[k] for k in contract.QUANTITIES},"decision":"hold"}]
        with self.assertRaises(ValueError):
            replay_worker.replay(json.dumps(rule),"h01")
