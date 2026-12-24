import json
import os
import time
import sqlite3
import uuid
from pathlib import Path

import httpx
from pydantic import ValidationError

from .domain import Actor, Order, Policy, Request, registry, authorize
from .ledger import Ledger, Destination, digest, transaction
from .model import Decision, PROMPT_VERSION, decide, MODELS
from .telemetry import Telemetry

TERMINAL = {"completed", "blocked", "failed", "cancelled"}
TRANSITIONS = {
    "queued": {"running", "cancelled", "paused", "failed"},
    "paused": {"queued", "cancelled", "failed"},
    "running": {
        "queued",
        "retrying",
        "waiting",
        "committing",
        "completed",
        "blocked",
        "failed",
        "cancelled",
        "paused",
    },
    "retrying": {"running", "cancelled", "paused", "failed"},
    "waiting": {"queued", "blocked", "cancelled", "failed"},
    "committing": {"completed", "blocked", "outcome_unknown", "failed"},
    "outcome_unknown": {"completed", "retrying", "blocked", "failed"},
}


def transition(run, state):
    if state not in TRANSITIONS.get(run["state"], set()):
        raise ValueError("invalid transition")
    run["state"] = state


class Runtime:
    def __init__(
        self,
        root,
        model=MODELS[0],
        inference=decide,
        enabled=True,
        fault=None,
        tools=None,
        redact_fields=frozenset(),
    ):
        self.ledger = Ledger(root)
        self.path = self.ledger.path
        self.dest = Destination(Path(root) / "sandbox.sqlite")
        self.model = model
        self.inference = inference
        self.telemetry = Telemetry(self.ledger.traces, enabled)
        self.fault = fault
        self.tools = tools or registry()
        self.redact_fields = frozenset(redact_fields)

    def inject(self, point):
        if point == self.fault:
            os._exit(71)

    def seed(self, order: Order):
        with transaction(self.path) as db:
            db.execute(
                "INSERT INTO orders VALUES(?,?,?)",
                (order.tenant, order.order, order.model_dump_json()),
            )

    def configure(self, policy: Policy):
        with transaction(self.path) as db:
            if policy.version <= self.policy(db).version:
                raise ValueError("policy version must advance")
            db.execute("INSERT OR REPLACE INTO settings VALUES(1,?)", (policy.model_dump_json(),))

    def policy(self, db):
        row = db.execute("SELECT body FROM settings WHERE id=1").fetchone()
        return Policy.model_validate_json(row[0]) if row else Policy()

    def order(self, db, r):
        row = db.execute(
            "SELECT body FROM orders WHERE tenant=? AND id=?", (r["tenant"], r["order"])
        ).fetchone()
        return Order.model_validate_json(row[0]) if row else None

    def read(self, db, actor, id, write=False):
        row = db.execute(
            "SELECT body FROM runs WHERE id=? AND tenant=?", (id, actor.tenant)
        ).fetchone()
        if not row:
            raise PermissionError("run unavailable")
        r = json.loads(row[0])
        if (
            actor.role == "operator"
            and r["actor"] != actor.name
            or write
            and actor.role != "operator"
        ):
            raise PermissionError("run access")
        if actor.role not in ("operator", "reviewer", "auditor"):
            raise PermissionError("role")
        return r

    def save(self, db, r, event, details=None, decision=None, actor=None):
        if r["state"] in {"cancelled", "blocked", "failed"} and r.get("approval", {}).get(
            "status"
        ) in {"approved", "pending"}:
            r["approval"]["status"] = "revoked"
        self.ledger.append(
            db, r, event, actor or r["actor"], dict(state=r["state"], **(details or {})), decision
        )
        self.inject("event")

    def submit(self, actor: Actor, request: Request, origin=None):
        if actor.role != "operator":
            raise PermissionError("operator required")
        id = uuid.uuid4().hex
        r = dict(
            id=id,
            tenant=actor.tenant,
            actor=actor.name,
            role=actor.role,
            **request.model_dump(),
            state="queued",
            seq=0,
            head="0" * 64,
            stage="intake",
            agent="intake" if request.mode == "multi" else "generalist",
            calls=0,
            tools=0,
            deadline=time.time() + 180,
            owner=None,
            model=self.model,
            prompt=PROMPT_VERSION,
            origin=origin,
            context=dict(order=request.order, request=request.text),
        )
        with self.telemetry.span(r, "run") as span:
            sc = span.get_span_context()
            r.update(
                trace=f"{sc.trace_id:032x}" if sc.is_valid else None, root=f"{sc.span_id:016x}"
            )
            with transaction(self.path) as db:
                self.save(
                    db,
                    r,
                    "submitted",
                    dict(
                        order=r["order"],
                        model=self.model,
                        prompt=PROMPT_VERSION,
                        mode=r["mode"],
                        origin=origin,
                    ),
                )
        self.ledger.checkpoint(id)
        return id

    def report(self, actor, id):
        with transaction(self.path) as db:
            r = self.read(db, actor, id)
            public = {
                k: v for k, v in r.items() if k not in ("context", "text", "customer", "owner")
            }
            return dict(run=public, **self.ledger.report(db, id))

    def list_runs(self, actor):
        with transaction(self.path) as db:
            rows = db.execute(
                "SELECT id,body FROM runs WHERE tenant=? ORDER BY rowid DESC", (actor.tenant,)
            )
            result = []
            for id, body in rows:
                data = json.loads(body)
                if actor.role == "operator" and data["actor"] != actor.name:
                    continue
                r = self.read(db, actor, id)
                result.append({k: r[k] for k in ("id", "state", "order", "agent", "mode", "seq")})
            return result

    def control(self, actor, id, state):
        if state not in ("paused", "queued", "cancelled"):
            raise ValueError("invalid control")
        with transaction(self.path) as db:
            r = self.read(db, actor, id, True)
            if state == "queued" and r["state"] != "paused":
                raise ValueError("not paused")
            transition(r, state)
            r["owner"] = None
            self.save(db, r, state)
        self.ledger.checkpoint(id)

    def claim(self, actor, id):
        with transaction(self.path) as db:
            r = self.read(db, actor, id, True)
            if r["state"] == "waiting" and r["approval"]["expires"] <= time.time():
                transition(r, "blocked")
                r["approval"]["status"] = "expired"
                self.save(db, r, "expired")
                return
            if r["state"] not in ("queued", "retrying"):
                return
            if (
                time.time() >= r["deadline"]
                or (r["calls"] >= 6 and not r.get("proposal"))
                or r["tools"] >= 4
            ):
                transition(r, "failed")
                self.save(db, r, "budget")
                return
            transition(r, "running")
            r.update(owner=uuid.uuid4().hex, lease=time.time() + 55)
            if not r.get("proposal"):
                r["calls"] += 1
            self.save(db, r, "claimed", dict(stage=r["stage"], calls=r["calls"]))
        self.ledger.checkpoint(id)
        return r

    def infer(self, r):
        if r.get("proposal"):
            return Decision.model_validate(r["proposal"]), {}
        with self.telemetry.span(
            r,
            "chat " + r["model"],
            **{
                "gen_ai.operation.name": "chat",
                "gen_ai.provider.name": "ollama",
                "gen_ai.request.model": r["model"],
            },
        ) as span:
            decision, usage = self.inference(
                r["model"], r["stage"], r["context"], min(45, max(0.1, r["deadline"] - time.time()))
            )
            for key in ("input", "output"):
                if usage.get(key) is not None:
                    span.set_attribute(f"gen_ai.usage.{key}_tokens", usage[key])
            self.inject("model")
            return Decision.model_validate(decision), usage

    def step(self, actor, id):
        r = self.claim(actor, id)
        if r:
            with self.telemetry.span(
                r,
                "invoke_agent " + r["agent"],
                **{"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": r["agent"]},
            ):
                try:
                    proposal, usage = self.infer(r)
                except (
                    ValidationError,
                    httpx.HTTPError,
                    ValueError,
                    KeyError,
                    TimeoutError,
                    TypeError,
                ) as error:
                    with transaction(self.path) as db:
                        current = self.read(db, actor, id, True)
                        if current["owner"] == r["owner"]:
                            retry = (
                                isinstance(error, httpx.TransportError)
                                and r["calls"] < 6
                                and time.time() < r["deadline"]
                            )
                            transition(current, "retrying" if retry else "failed")
                            self.save(
                                db,
                                current,
                                "invalid_attempt"
                                if isinstance(error, ValidationError)
                                else "model_error",
                                dict(error=type(error).__name__),
                            )
                else:
                    self.propose(actor, r, proposal, usage)
        self.ledger.checkpoint(id)
        return self.report(actor, id)["run"]["state"]

    def run(self, actor, id):
        while (state := self.step(actor, id)) in ("queued", "retrying"):
            pass
        return state

    def evaluate(self, db, r, d):
        policy = self.policy(db)
        tool = self.tools.tools.get(d.tool)
        order = self.order(db, r)
        outcome, rule = authorize(r, order, d, tool, policy)
        if time.time() >= r["deadline"]:
            outcome, rule = "DENY", "deadline"
        data = dict(
            rule=rule,
            version=policy.version,
            tool=d.tool,
            tool_version=tool.version if tool else None,
            arguments=d.model_dump(),
            stage=r["stage"],
            threshold=policy.threshold,
            limit=policy.limit,
        )
        if order and rule != "scope":
            data["evidence"] = {
                k: v
                for k, v in order.model_dump().items()
                if k in {"paid_cents", "delivery"} and k not in self.redact_fields
            }
        self.save(db, r, "policy", data, outcome)
        return outcome, policy, tool, order

    def binding(self, r, d, policy, tool):
        return digest(
            dict(
                run=r["id"],
                agent=r["agent"],
                tenant=r["tenant"],
                customer=r["customer"],
                arguments=d.model_dump(),
                tool_version=tool.version,
                policy=policy.model_dump(),
                expires=r["approval"]["expires"],
                reviewer=policy.reviewer,
            )
        )

    def intent(self, r, d):
        return dict(
            key=digest([r["tenant"], r["order"], "refund"]),
            args=dict(tenant=r["tenant"], order=d.order, cents=d.cents),
        )

    def propose(self, actor, claimed, d, usage):
        id = claimed["id"]
        with self.telemetry.span(claimed, "policy.evaluate"), transaction(self.path) as db:
            r = self.read(db, actor, id, True)
            if r["owner"] != claimed["owner"]:
                return
            if time.time() >= r["lease"]:
                transition(r, "retrying")
                r["owner"] = None
                self.save(db, r, "lease_expired")
                return
            r["proposal"] = d.model_dump()
            self.save(db, r, "attempt", dict(arguments=r["proposal"], usage=usage))
            outcome, p, t, order = self.evaluate(db, r, d)
            if outcome == "DENY":
                transition(r, "blocked")
                self.save(db, r, "denied")
                return
            if outcome == "REQUIRE_APPROVAL" and not r.get("approval"):
                transition(r, "waiting")
                r["approval"] = dict(
                    id=uuid.uuid4().hex,
                    expires=min(time.time() + 120, r["deadline"]),
                    reviewer=p.reviewer,
                    version=p.version,
                    status="pending",
                    created=time.time(),
                )
                r["approval"]["binding"] = self.binding(r, d, p, t)
                self.save(db, r, "approval_requested", r["approval"])
                return
            if t.mutating:
                transition(r, "committing")
                r["intent"] = self.intent(r, d)
                self.save(db, r, "intent", r["intent"])
        if not t.mutating:
            with (
                self.telemetry.span(
                    r,
                    "execute_tool " + t.name,
                    **{"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": t.name},
                ),
                transaction(self.path) as db,
            ):
                r = self.read(db, actor, id, True)
                if r["owner"] != claimed["owner"]:
                    return
                outcome, p, t, order = self.evaluate(db, r, d)
                if outcome != "ALLOW":
                    transition(r, "blocked")
                    self.save(db, r, "denied")
                    return
                self.execute_read(db, r, t, order, d)
            return
        self.ledger.checkpoint(id)
        self.inject("before_tool")
        self.commit(actor, r)

    def execute_read(self, db, r, tool, order, d):
        start = time.monotonic()
        try:
            result = tool.output_schema.model_validate(tool.function(order))
        except (ValidationError, ValueError, TypeError, TimeoutError):
            transition(r, "failed")
            self.save(db, r, "tool_error")
            return
        if time.monotonic() - start > tool.timeout:
            transition(r, "failed")
            self.save(db, r, "tool_timeout")
            return
        r["tools"] += 1
        r["context"].update(result.model_dump(exclude_none=True))
        r.pop("proposal")
        if d.handoff == "finish":
            transition(r, "completed")
            r["result"] = result.value
        else:
            transition(r, "queued")
            r["stage"] = d.handoff
        self.save(
            db,
            r,
            "tool",
            dict(
                tool=d.tool,
                result=result.value,
                duration_ns=int((time.monotonic() - start) * 1e9),
                output={
                    k: v
                    for k, v in result.model_dump(exclude_none=True).items()
                    if k in {"delivery", "paid_cents"} and k not in self.redact_fields
                },
            ),
        )
        if d.handoff != "finish":
            if r["mode"] == "multi":
                self.save(db, r, "handoff", dict(target=d.handoff))
                r["agent"] = d.handoff
            r["owner"] = None
            self.save(db, r, "checkpoint")

    def review(self, actor, id, approval_id, approve):
        if actor.role != "reviewer":
            raise PermissionError("reviewer required")
        with transaction(self.path) as db:
            r = self.read(db, actor, id)
            a = r.get("approval", {})
            if a.get("reviewer") != actor.name or actor.name == r["actor"]:
                raise PermissionError("reviewer mismatch")
            if r["state"] != "waiting" or a["id"] != approval_id or a["status"] != "pending":
                raise ValueError("stale approval")
            status = (
                "expired" if time.time() >= a["expires"] else "approved" if approve else "rejected"
            )
            a["status"] = status
            transition(r, "queued" if status == "approved" else "blocked")
            self.save(
                db,
                r,
                status,
                dict(approval=approval_id, wait_ms=round((time.time() - a["created"]) * 1000)),
                actor=actor.name,
            )
            self.inject("approval")
        self.ledger.checkpoint(id)
        return status

    def commit(self, actor, claimed):
        id = claimed["id"]
        with (
            self.telemetry.span(
                claimed,
                "execute_tool refund",
                **{"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": "refund"},
            ),
            transaction(self.path) as db,
        ):
            r = self.read(db, actor, id, True)
            if r["owner"] != claimed["owner"] or r["state"] != "committing":
                return
            d = Decision.model_validate(r["proposal"])
            outcome, p, t, order = self.evaluate(db, r, d)
            a = r.get("approval")
            if (
                r["intent"] != self.intent(r, d)
                or outcome == "DENY"
                or (
                    a
                    and (
                        a["status"] != "approved"
                        or a["expires"] <= time.time()
                        or a["binding"] != self.binding(r, d, p, t)
                    )
                )
                or (not a and outcome != "ALLOW")
            ):
                transition(r, "blocked")
                self.save(db, r, "revalidation_failed")
                return
            r["tools"] += 1
            self.inject("during_tool")
            try:
                result = t.output_schema.model_validate(t.function(order))
                if time.time() >= r["deadline"] or (a and time.time() >= a["expires"]):
                    transition(r, "blocked")
                    self.save(db, r, "expired_before_commit")
                    return
                receipt = self.dest.submit(**r["intent"])
                if a:
                    a["status"] = "consumed"
                self.inject("after_commit")
            except (OSError, ValueError, TimeoutError, sqlite3.Error):
                transition(r, "outcome_unknown")
                self.save(db, r, "uncertain")
                return
            transition(r, "completed")
            r.update(result=result.value, receipt=receipt)
            self.save(db, r, "effect", dict(receipt=receipt, tool=d.tool))

    def recover(self, actor, id):
        with transaction(self.path) as db:
            r = self.read(db, actor, id, True)
            if r["state"] == "running" and r["lease"] <= time.time():
                transition(r, "retrying")
                r["owner"] = None
                self.save(db, r, "retry")
            elif r["state"] in ("committing", "outcome_unknown"):
                if r["state"] == "committing":
                    transition(r, "outcome_unknown")
                    r["owner"] = None
                    self.save(db, r, "uncertain")
            else:
                raise ValueError("not recoverable")
        self.ledger.checkpoint(id)
        if r["state"] == "outcome_unknown":
            with transaction(self.path) as db:
                r = self.read(db, actor, id, True)
                if r["state"] != "outcome_unknown":
                    raise ValueError("already reconciled")
                if r["intent"] != self.intent(r, Decision.model_validate(r["proposal"])):
                    raise ValueError("intent mismatch")
                receipt = self.dest.lookup(**r["intent"])
                transition(r, "completed" if receipt else "retrying")
                if receipt:
                    if r.get("approval"):
                        r["approval"]["status"] = "consumed"
                    r["tools"] += 1
                    r.update(receipt=receipt, result="refunded")
                self.save(db, r, "reconciled", dict(receipt=receipt))
            self.ledger.checkpoint(id)
        return r["state"]

    def replay(self, actor, id):
        with transaction(self.path) as db:
            original = self.read(db, actor, id, True)
            order = self.order(db, original)
            request = Request.model_validate({k: original[k] for k in Request.model_fields})
        isolated = Runtime(
            self.ledger.root / "replays" / uuid.uuid4().hex,
            model=original["model"],
            inference=self.inference,
        )
        if order:
            isolated.seed(order)
        new = isolated.submit(actor, request, origin=id)
        isolated.run(actor, new)
        return dict(original=self.report(actor, id), replay=isolated.report(actor, new))
