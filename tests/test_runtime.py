from concurrent.futures import ThreadPoolExecutor
import json
import subprocess
import sys
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from agentledger.api import create_app
from agentledger.domain import Actor, Order, Request, Policy
from agentledger.ledger import transaction, verify
from agentledger.runtime import Runtime, transition

operator = Actor("op", "demo", "operator")
reviewer = Actor("reviewer", "demo", "reviewer")
auditor = Actor("audit", "demo", "auditor")
request_data = dict(customer="buyer", order="O2", text="secret@example.test Refund please")


def fixture(model, stage, context, timeout):
    tool, handoff = {
        "intake": ("lookup_order", "investigation"),
        "investigation": ("check_delivery", "resolution"),
        "resolution": ("refund", "finish"),
    }[stage]
    return dict(
        tool=tool, handoff=handoff, order="O2", cents=3200 if stage == "resolution" else 0
    ), {}


@pytest.fixture
def engine(tmp_path):
    rt = Runtime(tmp_path, inference=fixture)
    rt.seed(
        Order(
            order="O2",
            customer="buyer",
            paid_cents=3200,
            tenant="demo",
            delivery="lost",
            note="private",
        )
    )
    return rt


def waiting(rt):
    id = rt.submit(operator, Request(**request_data))
    assert rt.run(operator, id) == "waiting"
    return id, rt.report(auditor, id)["run"]["approval"]["id"]


def effects(rt):
    with transaction(rt.dest.path) as db:
        return db.execute("SELECT count(*) FROM receipts").fetchone()[0]


def test_approval_restart(engine):
    id, key = waiting(engine)
    rt = Runtime(engine.ledger.root, inference=fixture)
    assert rt.review(reviewer, id, key, True) == "approved"
    assert rt.run(operator, id) == "completed"
    data = rt.report(auditor, id)
    assert data["run"]["approval"]["status"] == "consumed"
    assert data["verified"] and effects(rt) == 1
    assert "secret@" not in json.dumps(data) and "private" not in json.dumps(data)
    assert sum(e["operation"] == "handoff" for e in data["events"]) == 2
    spans = data["spans"]
    ids = {s["id"] for s in spans}
    assert len({s["trace"] for s in spans}) == 1
    assert all(s["parent"] in ids for s in spans if s["name"] != "run")
    assert len([s for s in spans if s["name"].startswith("chat")]) == 3
    with pytest.raises(ValueError):
        rt.review(reviewer, id, key, True)
    with pytest.raises(ValueError):
        rt.control(operator, id, "cancelled")


def test_policy_change(engine):
    id, key = waiting(engine)
    engine.review(reviewer, id, key, True)
    engine.configure(Policy(version=2, threshold=1000))
    assert engine.run(operator, id) == "blocked"
    assert effects(engine) == 0


@pytest.mark.parametrize(
    "change", ["order", "cents", "handoff", "tool", "extra", "type", "missing"]
)
def test_invalid(engine, change):
    def invalid(*args):
        d, _ = fixture(*args)
        if change == "extra":
            d["role"] = "reviewer"
        elif change == "missing":
            del d["tool"]
        else:
            d.update(
                {
                    {"type": "cents"}.get(change, change): dict(
                        order="O3", cents=15, handoff="finish", tool="refund", type="0"
                    )[change]
                }
            )
        return d, {}

    engine.inference = invalid
    id = engine.submit(operator, Request(**request_data))
    assert engine.run(operator, id) in ("failed", "blocked")
    assert effects(engine) == 0


def test_concurrent_review_and_workers(engine):
    id, key = waiting(engine)

    def approve(n):
        try:
            return engine.review(reviewer, id, key, True)
        except ValueError:
            return "stale"

    with ThreadPoolExecutor(4) as pool:
        assert list(pool.map(approve, range(8))).count("approved") == 1
        list(pool.map(lambda n: engine.run(operator, id), range(5)))
    assert effects(engine) == 1
    assert engine.report(auditor, id)["verified"]


def test_duplicate(engine):
    ids = []
    for _ in range(3):
        id, key = waiting(engine)
        engine.review(reviewer, id, key, True)
        ids.append(id)
    with ThreadPoolExecutor(3) as pool:
        assert set(pool.map(lambda id: engine.run(operator, id), ids)) == {"completed"}
    runs = [engine.report(auditor, id)["run"] for id in ids]
    assert effects(engine) == len({r["receipt"] for r in runs}) == 1
    with pytest.raises(ValueError):
        engine.dest.submit(runs[0]["intent"]["key"], dict(cents=500))


def test_control(engine):
    id = engine.submit(operator, Request(**request_data))
    engine.control(operator, id, "paused")
    assert engine.run(operator, id) == "paused"
    engine.control(operator, id, "queued")
    assert engine.run(operator, id) == "waiting"
    engine.control(operator, id, "cancelled")
    assert engine.report(auditor, id)["run"]["approval"]["status"] == "revoked"
    with pytest.raises(ValueError):
        transition(dict(state="completed"), "running")


def test_review_rejection(engine):
    id, key = waiting(engine)
    with pytest.raises(PermissionError):
        engine.review(auditor, id, key, True)
    with pytest.raises(PermissionError):
        engine.review(Actor("wrong", "demo", "reviewer"), id, key, True)
    with pytest.raises(ValueError):
        engine.review(reviewer, id, "wrong", True)
    assert engine.review(reviewer, id, key, False) == "rejected"
    assert engine.run(operator, id) == "blocked"


def test_expiration(engine, monkeypatch):
    id, key = waiting(engine)
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 125)
    assert engine.review(reviewer, id, key, True) == "expired"


def test_budget(engine):
    def timeout(*args):
        raise httpx.ReadTimeout("timeout")

    engine.inference = timeout
    id = engine.submit(operator, Request(**request_data))
    assert engine.run(operator, id) == "failed"
    assert engine.report(auditor, id)["run"]["calls"] == 6


def test_integrity(engine):
    id, _ = waiting(engine)
    data = engine.report(auditor, id)
    events = data["events"]
    assert verify(events, data["anchor"])
    for changed in [
        events[:-1],
        events[1:],
        events[::-1],
        events + events,
        [dict(events[0], actor="different")] + events[1:],
    ]:
        assert not verify(changed, data["anchor"])


def test_api(engine):
    actors = {
        "op": operator,
        "review": reviewer,
        "audit": auditor,
        "other": Actor("op", "other", "operator"),
        "peer": Actor("peer", "demo", "operator"),
    }
    client = TestClient(
        create_app(engine, {digest_raw(k): v for k, v in actors.items()}),
        base_url="http://localhost",
    )

    def auth(key):
        return {"Authorization": "Bearer " + key}

    assert client.post("/runs", json=request_data).status_code == 401
    assert (
        client.post("/runs", json=dict(request_data, actor="op"), headers=auth("op")).status_code
        == 422
    )
    id = client.post("/runs", json=request_data, headers=auth("op")).json()["id"]
    path = "/runs/" + id
    for key in ("other", "peer"):
        assert client.get(path, headers=auth(key)).status_code == 403
    assert client.post(path + "/execute", headers=auth("audit")).status_code == 403
    assert client.post(path + "/execute", headers=auth("op")).json()["state"] == "waiting"
    key = client.get(path, headers=auth("review")).json()["run"]["approval"]["id"]
    approval = path + "/approvals/" + key
    assert (
        client.post(approval, json=dict(approve=True, cents=1), headers=auth("review")).status_code
        == 422
    )
    assert client.post(approval, json=dict(approve=True), headers=auth("review")).status_code == 200
    assert client.post(path + "/execute", headers=auth("op")).json()["state"] == "completed"
    assert (
        "event-stream"
        in client.get(path + "/events", headers=auth("audit")).headers["content-type"]
    )
    assert "/runs" in client.get("/openapi.json").json()["paths"]


def digest_raw(value):
    import hashlib

    return hashlib.sha256(value.encode()).hexdigest()


@pytest.mark.parametrize(
    "fault", ["before_tool", "during_tool", "after_commit", "approval", "event", "model"]
)
def test_process_exit(engine, fault, monkeypatch):
    id, key = waiting(engine)
    if fault != "approval":
        engine.review(reviewer, id, key, True)
    if fault == "model":
        id = engine.submit(operator, Request(**request_data))
    script = f"""
from agentledger.runtime import Runtime
from agentledger.domain import Actor
rt=Runtime({str(engine.ledger.root)!r},fault={fault!r},inference=lambda *a: (dict(tool='lookup_order',order='O2',cents=0,handoff='investigation'),{{}}))
if {fault!r}=='approval':
    rt.review(Actor('reviewer','demo','reviewer'),{id!r},{key!r},True)
else:
    rt.run(Actor('op','demo','operator'),{id!r})
"""
    start = time.perf_counter()
    assert subprocess.run([sys.executable, "-c", script], timeout=15).returncode == 71
    rt = Runtime(engine.ledger.root, inference=fixture)
    assert effects(rt) == int(fault == "after_commit")
    if fault == "approval":
        assert rt.review(reviewer, id, key, True) == "approved"
    elif fault == "model":
        now = time.time()
        monkeypatch.setattr(time, "time", lambda: now + 60)
        assert rt.recover(operator, id) == "retrying"
        assert rt.run(operator, id) == "waiting"
        rt.review(reviewer, id, rt.report(auditor, id)["run"]["approval"]["id"], True)
    elif fault != "event":
        assert rt.recover(operator, id) == ("completed" if fault == "after_commit" else "retrying")
    assert rt.run(operator, id) == "completed"
    assert effects(rt) == 1 and rt.report(auditor, id)["verified"]
    print(fault, round((time.perf_counter() - start) * 1000, 1), "ms")


def test_replay_isolation(engine):
    id, key = waiting(engine)
    engine.review(reviewer, id, key, True)
    assert engine.run(operator, id) == "completed"
    data = engine.replay(operator, id)
    assert data["replay"]["run"]["origin"] == id
    assert data["replay"]["run"]["id"] != id
    assert data["replay"]["run"]["state"] == "waiting"
    assert effects(engine) == 1


def test_cross_run_and_approval_binding(engine):
    first, key = waiting(engine)
    second, other = waiting(engine)
    with pytest.raises(ValueError):
        engine.review(reviewer, second, key, True)
    engine.review(reviewer, first, key, True)
    with transaction(engine.path) as db:
        run = engine.read(db, operator, first)
        run["approval"]["binding"] = "incorrect"
        db.execute("UPDATE runs SET body=? WHERE id=?", (json.dumps(run), first))
    assert engine.run(operator, first) == "blocked"
    assert effects(engine) == 0
    assert engine.report(reviewer, second)["run"]["approval"]["id"] == other


def test_cancel_inflight(engine):
    id = engine.submit(operator, Request(**request_data))

    def interrupted(*args):
        engine.control(operator, id, "cancelled")
        return fixture(*args)

    engine.inference = interrupted
    assert engine.run(operator, id) == "cancelled"
    assert effects(engine) == 0


def test_approval_timeout_on_poll(engine, monkeypatch):
    id, _ = waiting(engine)
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 125)
    assert engine.run(operator, id) == "blocked"
    assert engine.report(reviewer, id)["run"]["approval"]["status"] == "expired"


def test_tenant_list(engine):
    id, _ = waiting(engine)
    assert engine.list_runs(Actor("peer", "demo", "operator")) == []
    assert engine.list_runs(Actor("audit", "other", "auditor")) == []
    assert engine.list_runs(auditor)[0]["id"] == id
