"""Capture a separate deterministic crash case for the workbench."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from agentledger.domain import Actor, Order, Request
from agentledger.runtime import Runtime
from agentledger.ledger import transaction

op = Actor("operator", "demo", "operator")
reviewer = Actor("reviewer", "demo", "reviewer")


def fixture(model, stage, context, timeout):
    tool, handoff = {
        "intake": ("lookup_order", "investigation"),
        "investigation": ("check_delivery", "resolution"),
        "resolution": ("refund", "finish"),
    }[stage]
    return dict(tool=tool, order="O900", cents=3200 if tool == "refund" else 0, handoff=handoff), {}


def main():
    with TemporaryDirectory() as tmp:
        rt = Runtime(tmp, inference=fixture, model="fixture")
        rt.seed(
            Order(order="O900", tenant="demo", customer="buyer", paid_cents=3200, delivery="lost")
        )
        run = rt.submit(op, Request(order="O900", customer="buyer", text="Refund my lost order"))
        assert rt.run(op, run) == "waiting"
        rt.review(reviewer, run, rt.report(op, run)["run"]["approval"]["id"], True)
        start = perf_counter()
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                f"from agentledger.runtime import Runtime,Actor; Runtime({tmp!r},fault='after_commit').run(Actor('operator','demo','operator'),{run!r})",
            ],
            timeout=20,
        )
        assert proc.returncode == 71
        rt = Runtime(tmp, inference=fixture, model="fixture")
        assert rt.report(op, run)["run"]["state"] == "committing"
        assert rt.recover(op, run) == "completed"
        data = rt.report(op, run)
        with transaction(rt.dest.path) as db:
            count = db.execute("SELECT count(*) FROM receipts").fetchone()[0]
        assert count == 1 and data["verified"]
        data.update(
            fixture=True,
            group="recovery",
            exit_code=proc.returncode,
            effects=count,
            recovery_ms=round((perf_counter() - start) * 1000, 2),
            fault="after_commit",
        )
        with Path("evidence/recovery.json").open("x") as out:
            json.dump(data, out, indent=2)


if __name__ == "__main__":
    main()
