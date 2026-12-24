from tempfile import TemporaryDirectory
from agentledger.runtime import Runtime
from agentledger.domain import Actor, Order, Request

with TemporaryDirectory() as root:
    engine = Runtime(root)
    operator = Actor("operator", "demo", "operator")
    reviewer = Actor("reviewer", "demo", "reviewer")
    engine.seed(
        Order(tenant="demo", customer="buyer", order="O1", paid_cents=3200, delivery="lost")
    )
    run = engine.submit(
        operator, Request(order="O1", customer="buyer", text="Please refund my lost package")
    )
    print(engine.run(operator, run))
    print(engine.report(reviewer, run)["run"])
    # Human review is a separate, explicit call to engine.review.
