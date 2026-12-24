"""Exercise production assets against an ephemeral authenticated local service."""

from hashlib import sha256
import json
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
from threading import Thread
import time

import uvicorn
from playwright.sync_api import sync_playwright

from agentledger.api import create_app
from agentledger.domain import Actor, Order
from agentledger.runtime import Runtime


def main():
    with TemporaryDirectory() as root, sync_playwright() as pw:
        rt = Runtime(root)
        rt.seed(
            Order(order="O1", customer="buyer", tenant="demo", delivery="lost", paid_cents=3200)
        )
        tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "reviewer")}
        identities = {
            sha256(token.encode()).hexdigest(): Actor(role, "demo", role)
            for role, token in tokens.items()
        }
        app = create_app(rt, identities, Path("dist"))
        server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=8090, log_level="warning")
        )
        worker = Thread(target=server.run, daemon=True)
        worker.start()
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.1)
        assert server.started
        browser = pw.chromium.launch(channel="chrome")

        def connect(role):
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto("http://127.0.0.1:8090/")
            page.get_by_text("Local runtime", exact=True).click()
            page.get_by_label("Local bearer token").fill(tokens[role])
            page.get_by_text("Connect", exact=True).click()
            page.get_by_text("Run discovery").wait_for()
            return page

        try:
            operator = connect("operator")
            operator.get_by_text("New run +").click()
            operator.get_by_text("Queue run").click()
            operator.get_by_text("Execute", exact=True).click()
            operator.locator(".run-head .status").filter(has_text="Waiting").wait_for(timeout=60000)
            reviewer = connect("reviewer")
            reviewer.locator("button.run-row").click()
            reviewer.get_by_text("Governance", exact=True).click()
            reviewer.get_by_text("Review request ↗").click()
            reviewer.get_by_text("Approve refund").click()
            reviewer.get_by_text("Recorded decision. This request is closed.").wait_for()
            operator.get_by_text("Execute", exact=True).click()
            operator.locator(".run-head .status").filter(has_text="Completed").wait_for()
            operator.get_by_text("Audit", exact=True).click()
            operator.get_by_text("Verified", exact=True).wait_for()
            data = rt.report(
                Actor("operator", "demo", "operator"),
                rt.list_runs(Actor("operator", "demo", "operator"))[0]["id"],
            )
            assert data["verified"] and data["run"]["receipt"]
            data["review_source"] = "automated browser integration test"
            Path(".local").mkdir(exist_ok=True)
            Path(".local/live-test.json").write_text(json.dumps(data, indent=2))
            print("Local operator, reviewer, SSE and receipt verified")
        finally:
            browser.close()
            server.should_exit = True
            worker.join(10)


if __name__ == "__main__":
    main()
