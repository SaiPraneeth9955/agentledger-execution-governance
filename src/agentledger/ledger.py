from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time
import uuid


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def connect(path):
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    db.execute("PRAGMA synchronous=FULL")
    return db


@contextmanager
def transaction(path):
    db = connect(path)
    try:
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    finally:
        db.close()


def verify(events, anchor):
    head = "0" * 64
    for seq, item in enumerate(events, 1):
        body = dict(item)
        current = body.pop("digest", None)
        if (
            body.get("run") != events[0]["run"]
            or body.get("seq") != seq
            or body.get("previous") != head
            or digest(body) != current
        ):
            return False
        head = current
    return bool(events) and anchor == {"run": events[0]["run"], "seq": len(events), "digest": head}


class Ledger:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "runtime.sqlite"
        self.traces = self.root / "traces.sqlite"
        self.anchor = self.root / "anchors"
        self.anchor.mkdir(exist_ok=True)
        with transaction(self.path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,tenant TEXT,state TEXT,body TEXT)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS events(run TEXT,seq INTEGER,body TEXT,PRIMARY KEY(run,seq))"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS orders(tenant TEXT,id TEXT,body TEXT,PRIMARY KEY(tenant,id))"
            )
            db.execute("CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY,body TEXT)")
            for op in ("UPDATE", "DELETE"):
                db.execute(
                    f"CREATE TRIGGER IF NOT EXISTS forbid_{op} BEFORE {op} ON events BEGIN SELECT RAISE(ABORT,'append only'); END"
                )

        with transaction(self.traces) as db:
            db.execute("CREATE TABLE IF NOT EXISTS spans(run TEXT,body TEXT)")

    def events(self, db, run):
        return [
            json.loads(row[0])
            for row in db.execute("SELECT body FROM events WHERE run=? ORDER BY seq", (run,))
        ]

    def append(self, db, run, op, actor, payload, decision=None):
        run["seq"] += 1
        event = dict(
            id=uuid.uuid4().hex,
            run=run["id"],
            seq=run["seq"],
            actor=actor,
            agent=run["agent"],
            operation=op,
            decision=decision,
            time_ns=time.time_ns(),
            correlation=run["trace"],
            payload=payload,
            previous=run["head"],
        )
        run["head"] = event["digest"] = digest(event)
        db.execute("INSERT INTO events VALUES(?,?,?)", (run["id"], run["seq"], canonical(event)))
        db.execute(
            "INSERT INTO runs VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state,body=excluded.body",
            (run["id"], run["tenant"], run["state"], canonical(run)),
        )

    def checkpoint(self, run):
        # Serialize publication with other writers, including a later transition.
        with transaction(self.path) as db:
            row = json.loads(db.execute("SELECT body FROM runs WHERE id=?", (run,)).fetchone()[0])
            path = self.anchor / (run + ".anchor")
            events = self.events(db, run)
            head = dict(run=run, seq=row["seq"], digest=row["head"])
            if not verify(events, head):
                raise ValueError("invalid ledger")
            if path.exists():
                previous = json.loads(path.read_text())
                if not verify(events[: previous["seq"]], previous):
                    raise ValueError("trusted checkpoint mismatch")
            temp = path.with_suffix(".tmp")
            with temp.open("w") as f:
                f.write(canonical(head))
                f.flush()
                os.fsync(f.fileno())
            temp.replace(path)

    def report(self, db, run):
        events = self.events(db, run)
        path = self.anchor / (run + ".anchor")
        anchor = json.loads(path.read_text()) if path.exists() else None
        with transaction(self.traces) as traces:
            spans = [
                json.loads(row[0])
                for row in traces.execute("SELECT body FROM spans WHERE run=?", (run,))
            ]
        return dict(
            events=events,
            anchor=anchor,
            verified=verify(events, anchor),
            spans=spans,
        )


class Destination:
    def __init__(self, path):
        self.path = path
        with transaction(path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS receipts(key TEXT PRIMARY KEY,arguments TEXT,receipt TEXT)"
            )

    def submit(self, key, args):
        with transaction(self.path) as db:
            row = db.execute(
                "SELECT arguments,receipt FROM receipts WHERE key=?", (key,)
            ).fetchone()
            if row:
                if row[0] != canonical(args):
                    raise ValueError("parameter mismatch")
                return row[1]
            receipt = uuid.uuid4().hex
            db.execute("INSERT INTO receipts VALUES(?,?,?)", (key, canonical(args), receipt))
            return receipt

    def lookup(self, key, args):
        with transaction(self.path) as db:
            row = db.execute(
                "SELECT arguments,receipt FROM receipts WHERE key=?", (key,)
            ).fetchone()
            if row and row[0] != canonical(args):
                raise ValueError("parameter mismatch")
            return row[1] if row else None
