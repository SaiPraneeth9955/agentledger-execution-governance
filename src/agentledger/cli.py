import argparse
from hashlib import sha256
import json
from pathlib import Path
import secrets

from .api import create_app
from .domain import Actor, Order, Request
from .runtime import Runtime


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(".local"))
    parser.add_argument(
        "action",
        choices=[
            "init",
            "serve",
            "submit",
            "run",
            "report",
            "verify",
            "review",
            "reject",
            "recover",
            "replay",
            "sandbox",
            "list",
            "pause",
            "resume",
            "cancel",
            "benchmark",
        ],
    )
    parser.add_argument("id", nargs="?")
    args = parser.parse_args()
    if args.action == "benchmark":
        from .benchmark import benchmark

        print(json.dumps(benchmark(), indent=2))
        return
    runtime = Runtime(args.root)
    if args.action == "init":
        for role in ("operator", "reviewer", "auditor"):
            with (args.root / (role + ".token")).open("x") as f:
                f.write(secrets.token_urlsafe(32))
        runtime.seed(
            Order(order="O1", tenant="demo", customer="buyer", paid_cents=3200, delivery="lost")
        )
        return
    actors = {role: Actor(role, "demo", role) for role in ("operator", "reviewer", "auditor")}
    if args.action == "serve":
        import uvicorn

        identities = {
            sha256((args.root / (role + ".token")).read_bytes()).hexdigest(): actor
            for role, actor in actors.items()
        }
        uvicorn.run(create_app(runtime, identities, Path("dist")), host="127.0.0.1", port=8090)
        return
    operator = actors["operator"]
    if args.action == "list":
        result = runtime.list_runs(actors["auditor"])
    elif args.action in ("pause", "resume", "cancel"):
        runtime.control(
            operator,
            args.id,
            {"pause": "paused", "resume": "queued", "cancel": "cancelled"}[args.action],
        )
        result = runtime.report(operator, args.id)["run"]["state"]
    elif args.action == "submit":
        result = runtime.submit(
            operator, Request(order="O1", customer="buyer", text="Please refund my lost parcel")
        )
    elif args.action in ("review", "reject"):
        approval = runtime.report(actors["reviewer"], args.id)["run"]["approval"]
        result = runtime.review(
            actors["reviewer"], args.id, approval["id"], args.action == "review"
        )
    elif args.action in ("run", "recover", "sandbox"):
        method = {"run": runtime.run, "recover": runtime.recover, "sandbox": runtime.replay}[
            args.action
        ]
        result = method(operator, args.id)
    else:
        report = runtime.report(actors["auditor"], args.id)
        result = report["verified"] if args.action == "verify" else report
    print(json.dumps(result, indent=2))
    if result is False:
        raise SystemExit(1)
