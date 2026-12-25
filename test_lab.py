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
