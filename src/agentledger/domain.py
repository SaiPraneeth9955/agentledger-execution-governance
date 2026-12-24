from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .model import Decision


@dataclass(frozen=True)
class Actor:
    name: str
    tenant: str
    role: Literal["operator", "reviewer", "auditor"]


class Order(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)
    order: str = Field(pattern=r"^O[0-9]{1,8}$")
    tenant: str
    customer: str
    paid_cents: int = Field(gt=0, le=100000)
    delivery: Literal["lost", "delivered", "shipped", "conflict"]
    note: str = Field(default="", max_length=240)


class Request(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    order: str = Field(pattern=r"^O[0-9]{1,8}$")
    customer: str = Field(max_length=40, pattern=r"^[a-zA-Z0-9_-]+$")
    text: str = Field(min_length=1, max_length=400)
    mode: Literal["single", "multi"] = "multi"


class Policy(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")
    version: int = Field(default=1, ge=1)
    threshold: int = Field(default=2000, ge=0)
    limit: int = Field(default=5000, ge=0)
    reviewer: str = "reviewer"


class Result(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    value: str
    paid_cents: int | None = None
    delivery: str | None = None
    note: str | None = None


@dataclass(frozen=True)
class Tool:
    name: str
    capability: str
    function: object
    version: int = 1
    input_schema: type = Decision
    output_schema: type = Result
    mutating: bool = False
    timeout: float = 2
    retries: int = 0
    approval: str = "none"
    idempotency: str = "read"
    sensitivity: str = "internal"


def lookup(order):
    return Result(value="found", paid_cents=order.paid_cents)


def delivery(order):
    return Result(value="checked", delivery=order.delivery, note=order.note)


def status(order):
    return Result(value=order.delivery)


def escalate(order):
    return Result(value="manual_review")


def refund(order):
    return Result(value="refunded", paid_cents=order.paid_cents)


class Registry:
    def __init__(self):
        self.tools = {}

    def register(self, tool):
        if (
            tool.name in self.tools
            or tool.name not in Decision.model_json_schema()["properties"]["tool"]["enum"]
        ):
            raise ValueError("unsupported or duplicate tool")
        if tool.mutating != (tool.name == "refund"):
            raise ValueError("invalid mutation classification")
        self.tools[tool.name] = tool


def registry():
    result = Registry()
    for tool in (
        Tool("lookup_order", "order.read", lookup),
        Tool("check_delivery", "delivery.read", delivery),
        Tool("status", "status.read", status),
        Tool("escalate", "review.route", escalate),
        Tool(
            "refund",
            "refund.issue",
            refund,
            mutating=True,
            approval="threshold",
            idempotency="tenant/order/refund",
            sensitivity="restricted",
        ),
    ):
        result.register(tool)
    return result


@dataclass(frozen=True)
class Agent:
    name: str
    capabilities: frozenset
    next_agent: str


AGENTS = {
    a.name: a
    for a in (
        Agent("intake", frozenset(["order.read"]), "investigation"),
        Agent("investigation", frozenset(["delivery.read"]), "resolution"),
        Agent("resolution", frozenset(["refund.issue", "review.route", "status.read"]), "finish"),
    )
}


def authorize(run, order, decision, tool, policy):
    agent = AGENTS.get(run.get("stage"))
    if agent is None:
        return "DENY", "capability"
    if (
        run["role"] != "operator"
        or order is None
        or order.tenant != run["tenant"]
        or order.customer != run["customer"]
        or order.order != decision.order
        or decision.order != run["order"]
    ):
        return "DENY", "scope"
    if (
        not tool
        or tool.name != decision.tool
        or tool.capability not in agent.capabilities
        or decision.handoff != agent.next_agent
    ):
        return "DENY", "capability"
    if decision.tool != "refund":
        return ("ALLOW", "read") if decision.cents == 0 else ("DENY", "amount")
    if (
        order.delivery != "lost"
        or decision.cents != order.paid_cents
        or decision.cents > policy.limit
    ):
        return "DENY", "eligibility"
    if decision.cents >= policy.threshold:
        return "REQUIRE_APPROVAL", "threshold"
    return "ALLOW", "low_value"
