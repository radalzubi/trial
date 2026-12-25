"""One synthetic purchase order per customer. No connection to a payment system."""
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import sqlite3
import sys


def initialize(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE orders(
                tenant TEXT PRIMARY KEY, received INTEGER NOT NULL, revision INTEGER NOT NULL,
                CHECK(received BETWEEN 0 AND 96), CHECK(revision>0));
            INSERT INTO orders VALUES ('north',32,1), ('south',32,1);
            CREATE TABLE receipts(
                tenant TEXT REFERENCES orders(tenant), id TEXT, qty INTEGER NOT NULL,
                PRIMARY KEY(tenant,id));
            INSERT INTO receipts VALUES ('north','first',32),('south','first',32);
            CREATE TABLE invoices(
                tenant TEXT REFERENCES orders(tenant), id TEXT, qty INTEGER NOT NULL,
                version INTEGER NOT NULL, seen INTEGER NOT NULL, status TEXT NOT NULL,
                CHECK(qty BETWEEN 1 AND 96), CHECK(version>0),
                CHECK(status IN ('reserved','waiting')), PRIMARY KEY(tenant,id));
            CREATE TABLE log(
                seq INTEGER PRIMARY KEY, tenant TEXT REFERENCES orders(tenant),
                id TEXT, action TEXT, available INTEGER CHECK(available BETWEEN 0 AND 96));
        """)


class Ledger:
    def __init__(self, path, tenant):
        if tenant not in ("north","south"):
            raise PermissionError("Unknown customer")
        self.path, self.tenant = path, tenant

    @contextmanager
    def transaction(self, tenant):
        if tenant != self.tenant:
            raise PermissionError("Different customer")
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            # Take SQLite's writer lock BEFORE observing either receipts or reservations.
            db.execute("BEGIN IMMEDIATE")
            yield db
            self._read(db)  # Abort the entire operation on an accounting mismatch.

    def _read(self, db):
        t=(self.tenant,)
        r, rev=db.execute("SELECT received,revision FROM orders WHERE tenant=?",t).fetchone()
        total, count = db.execute(
            "SELECT SUM(qty),COUNT(*) FROM receipts WHERE tenant=?", t).fetchone()
        claims=db.execute("SELECT id,qty,version,seen,status FROM invoices WHERE tenant=? ORDER BY id",t).fetchall()
        held=sum(q for _,q,_,_,s in claims if s=="reserved")
        # Conservation: each receipt contributes once, and no two reservations
        # together may consume more cartons than the customer has received.
        if not (0 <= held <= r <= 96 and total == r and rev == count):
            raise ValueError("Receipt balance mismatch")
        if any(seen>rev for _,_,_,seen,_ in claims):
            raise ValueError("Invoice saw a future receipt")
        return dict(received=r,revision=rev,reserved=held,available=r-held,
                    reserved_usd=25*held,claims=claims)

    def read(self):
        with self.transaction(self.tenant) as db:
            return self._read(db)

    def _log(self,db,key,action):
        db.execute("INSERT INTO log(tenant,id,action,available) VALUES (?,?,?,?)",
                   (self.tenant,key,action,self._read(db)["available"]))

    @staticmethod
    def _validate(key,qty,revision):
        if (type(key) is not str or not key or len(key)>64 or type(qty) is not int
                or not 1<=qty<=96 or type(revision) is not int or revision<1):
            raise ValueError("Bad synthetic request")

    def receive(self,tenant,key,qty,revision):
        self._validate(key,qty,revision)
        with self.transaction(tenant) as db:
            if revision > self._read(db)["revision"]:
                raise ValueError("Future receipt revision")
            prior=db.execute("SELECT qty FROM receipts WHERE tenant=? AND id=?",(tenant,key)).fetchone()
            if prior:
                if prior!=(qty,): raise ValueError("Receipt ID reused")
                return "replayed"
            if self._read(db)["revision"]!=revision:
                raise ValueError("Stale receipt revision")
            db.execute("INSERT INTO receipts VALUES(?,?,?)",(tenant,key,qty))
            db.execute("UPDATE orders SET received=received+?,revision=revision+1 WHERE tenant=?",(qty,tenant))
            self._log(db,key,"received")
            return "received"

    def reserve(self,tenant,key,qty,revision,version=1):
        self._validate(key,qty,revision)
        if type(version) is not int or version<1:
            raise ValueError("Bad invoice version")
        with self.transaction(tenant) as db:
            state=self._read(db)
            prior=db.execute("SELECT qty,version,seen,status FROM invoices WHERE tenant=? AND id=?",
                             (tenant,key)).fetchone()
            if revision > state["revision"]:
                raise ValueError("Future receipt revision")
            available=state["available"]
            if prior:
                old, v, seen, status=prior
                if version==v:
                    if old!=qty: raise ValueError("Changed payload under same ID and version")
                    # A committed decision is immutable for this invoice version.
                    # A waiting invoice may now fit if a peer reduced its claim.
                    still_waiting = seen == state["revision"] and qty > available
                    if status == "reserved" or still_waiting:
                        return "replayed"
                elif version!=v+1:
                    raise ValueError("Stale or skipped invoice version")
                if status=="reserved":
                    available+=old
                    if qty>available: raise ValueError("Amendment would lose prior reservation")
            elif version!=1: raise ValueError("First version required")
            if revision!=state["revision"]: raise ValueError("Stale receipt revision")
            result="reserved" if qty<=available else "waiting"
            db.execute("""INSERT INTO invoices VALUES(?,?,?,?,?,?)
                          ON CONFLICT(tenant,id) DO UPDATE SET qty=excluded.qty,version=excluded.version,
                          seen=excluded.seen,status=excluded.status""",(tenant,key,qty,version,revision,result))
            self._log(db,key,result)
            return result


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--lost-ack":
        Ledger(Path(sys.argv[2]),"north").reserve("north","A",32,1)
        os._exit(86)
    with TemporaryDirectory() as folder:
        path=Path(folder)/"race.db"
        initialize(path)
        book=Ledger(path,"north")
        for task in [lambda: book.reserve("north","A",32,1),
                     lambda: book.reserve("north","B",32,1),
                     lambda: book.reserve("north","A",32,1),
                     lambda: book.receive("north","second",32,1),
                     lambda: book.reserve("north","B",32,2)]:
            print(json.dumps({"action":task(),**book.read()}))
