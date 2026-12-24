import json
import unittest
import tempfile
from pathlib import Path
from engine import review, spec, evaluate, load, validate, CASES


class TestRelease(unittest.TestCase):
    def test_north(self):
        r = review(spec('north','three_way'))
        self.assertEqual(r['baseline']['false_clears'],3)
        self.assertEqual(r['baseline']['first_mismatch']['case'],'short-one')
        self.assertTrue(r['passes_fixture'])
        self.assertEqual(len(r['fixed']),3)
        self.assertFalse(r['regressed'])

    def test_south(self):
        r = review(spec('south','three_way'),'south')
        self.assertEqual(r['candidate']['needless_holds'],3)
        self.assertEqual(r['baseline']['correct'],len(CASES))
        self.assertFalse(r['passes_fixture'])
        self.assertEqual(len(r['regressed']),3)

    def test_delivery_count(self):
        r = evaluate(spec('south','two_way'),'south')
        self.assertEqual(r['deliveries'],2*r['persisted'])
        self.assertEqual(r['persisted'],len(CASES))

    def test_tenant(self):
        with self.assertRaises(ValueError):
            review(spec('north','three_way'),'south')

    def test_untrusted_fields(self):
        for change in [{'schema':'workflow.v2'}, {'policy':'unknown'}, {'tenant':'other'},
                       {'tolerance':True},{'tolerance':0.0},{'tolerance':1},{'url':'unapproved'}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate(spec('north','three_way') | change)

    def test_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"trial.json"
            truth=spec("north","three_way")
            p.write_text(json.dumps(truth))
            self.assertEqual(load(p),truth)
            p.write_text('{"tenant":"south",'+json.dumps(truth)[1:])
            with self.assertRaisesRegex(ValueError,"Duplicate"):
                load(p)
            p.write_bytes(b'x'*4097)
            with self.assertRaises(ValueError):
                load(p)
