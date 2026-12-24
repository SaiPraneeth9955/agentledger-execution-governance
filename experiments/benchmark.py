"""Local deterministic measurements, including storage and anchor publication."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import tempfile
import time
import statistics
import sys

import psutil

from agentledger.domain import Actor, Order, Request, Policy, authorize, registry
from agentledger.ledger import digest, transaction
from agentledger.model import Decision
from agentledger.runtime import Runtime

op = Actor("operator", "demo", "operator")
reviewer = Actor("reviewer", "demo", "reviewer")
order = Order(tenant="demo", order="O1", paid_cents=3200, delivery="lost", customer="buyer")
request = Request(order="O1", customer="buyer", text="Refund please")
decision = Decision(tool="refund", order="O1", cents=3200, handoff="finish")


def fixture(model, stage, context, timeout):
    if stage == "resolution":
        return decision, {}
    name, target = {
        "intake": ("lookup_order", "investigation"),
        "investigation": ("check_delivery", "resolution"),
    }[stage]
    return Decision(tool=name, order="O1", cents=0, handoff=target), {}


def timed(fn):
    start = time.perf_counter_ns()
    value = fn()
    return time.perf_counter_ns() - start, value


def run(rt):
    id = rt.submit(op, request)
    assert rt.run(op, id) == "waiting"
    key = rt.report(op, id)["run"]["approval"]["id"]
    approval, _ = timed(lambda: rt.review(reviewer, id, key, True))
    assert rt.run(op, id) == "completed"
    export, data = timed(lambda: json.dumps(rt.report(op, id)))
    assert json.loads(data)["verified"]
    if rt.telemetry.enabled:
        assert len(json.loads(data)["spans"]) == 15
    return dict(approval=approval, export=export)


def stats(samples):
    return dict(
        n=len(samples),
        first_ns=samples[0],
        p50_ns=statistics.median(samples[1:]),
        p95_ns=statistics.quantiles(samples[1:], n=100, method="inclusive")[94],
        max_ns=max(samples),
    )


def main():
    out = {}
    process = psutil.Process()
    with tempfile.TemporaryDirectory() as root:
        tool = registry().tools["refund"]
        context = dict(
            stage="resolution", order="O1", role="operator", tenant="demo", customer="buyer"
        )
        policy = Policy()
        for key, fn in dict(
            policy=lambda: authorize(context, order, decision, tool, policy),
            digest=lambda: digest(context),
            tool=lambda: tool.function(order),
        ).items():
            out[key] = stats([timed(fn)[0] for i in range(1001)])
        for enabled in (False, True):
            rt = Runtime(Path(root) / str(enabled), inference=fixture, enabled=enabled)
            rt.seed(order)
            rows = []
            for _ in range(41):
                elapsed, data = timed(lambda: run(rt))
                rows.append(dict(run=elapsed, **data))
            out[str(enabled)] = {k: stats([r[k] for r in rows]) for k in rows[0]}
            out[str(enabled)]["samples"] = rows
            if enabled:
                out["checkpoint"] = stats(
                    [timed(lambda: rt.submit(op, request))[0] for _ in range(101)]
                )
                with ThreadPoolExecutor(4) as pool:
                    elapsed, _ = timed(lambda: list(pool.map(lambda n: run(rt), range(24))))
                with transaction(rt.dest.path) as db:
                    assert db.execute("SELECT count(*) FROM receipts").fetchone()[0] == 1
                out["concurrent"] = dict(
                    workers=4, count=24, ns=elapsed, per_second=24e9 / elapsed, receipts=1
                )
        out["python"] = sys.version
        out["rss_bytes"] = process.memory_info().rss
    with Path("evidence/benchmark-v2.json").open("x") as f:
        json.dump(out, f, indent=2)


if __name__ == "__main__":
    main()
