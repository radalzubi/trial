"""Adversarial tests for the shared 96-carton purchase order."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch
from reservations import Ledger, initialize


class SharedReceipt(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)/"orders.db"
        initialize(self.path)
        self.n=Ledger(self.path,"north")

    def simultaneous(self,a,b):
        barrier=Barrier(2)
        def request(key):
            db=Ledger(self.path,"north")
            barrier.wait(timeout=10)
            return db.reserve("north",key,32,1)
        with ThreadPoolExecutor(max_workers=2) as pool:
            return sorted(pool.map(request,[a,b]))

    def test_two_ids_compete(self):
        self.assertEqual(self.simultaneous("A","B"),["reserved","waiting"])
        state=self.n.read()
        self.assertEqual((state["reserved"],state["available"],state["reserved_usd"]),(32,0,800))
        held=next(k for k,*_,s in state["claims"] if s=="waiting")
        self.assertEqual(self.n.receive("north","new",32,1),"received")
        self.assertEqual(self.n.receive("north","new",32,1),"replayed")
        with self.assertRaises(ValueError): self.n.reserve("north",held,32,1)
        self.assertEqual(self.n.reserve("north",held,32,2),"reserved")
        self.assertEqual(self.n.read()["reserved_usd"],1600)

    def test_idempotent_same_request(self):
        self.assertEqual(self.simultaneous("A","A"),["replayed","reserved"])
        self.assertEqual(len(self.n.read()["claims"]),1)
        with self.assertRaises(ValueError): self.n.reserve("north","A",31,1)
        with self.assertRaises(ValueError): self.n.receive("north","first",31,1)

    def test_tenant_isolation(self):
        self.n.reserve("north","A",32,1)
        with self.assertRaises(PermissionError): self.n.reserve("south","B",32,1)
        with self.assertRaises(PermissionError): self.n.receive("south","second",32,1)
        self.assertEqual(Ledger(self.path,"south").reserve("south","A",32,1),"reserved")

    def test_rollback_and_invoice_revisions(self):
        initial=self.n.read()
        with patch.object(self.n,"_log",side_effect=RuntimeError("abort after write")):
            with self.assertRaises(RuntimeError): self.n.reserve("north","A",32,1)
            with self.assertRaises(RuntimeError): self.n.receive("north","second",32,1)
        self.assertEqual(initial,self.n.read())
        self.n.reserve("north","A",32,1)
        self.n.reserve("north","A",20,1,2)
        stable=self.n.read()
        for qty,v in ((33,3),(32,1),(32,4)):
            with self.assertRaises(ValueError): self.n.reserve("north","A",qty,1,v)
        with self.assertRaises(sqlite3.IntegrityError): self.n.receive("north","excess",65,1)
        self.assertEqual(stable,self.n.read())
        self.assertEqual(self.n.reserve("north","B",12,1),"reserved")

    def test_crash_after_commit(self):
        child=subprocess.run([sys.executable,"-B","-S",str(Path(__file__).with_name("reservations.py")),
                              "--lost-ack",str(self.path)],timeout=20)
        self.assertEqual(child.returncode,86)
        self.assertEqual(self.n.reserve("north","A",32,1),"replayed")
        self.assertEqual(self.n.reserve("north","B",32,1),"waiting")
        self.assertEqual(self.n.read()["reserved"],32)
