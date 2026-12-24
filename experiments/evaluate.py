import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time
import httpx
import psutil

from agentledger.runtime import Runtime
from agentledger.domain import Actor, Order, Request
from agentledger.ledger import transaction

operator = Actor("operator", "demo", "operator")
reviewer = Actor("reviewer", "demo", "reviewer")


def execute(directory, case, mode, model):
    runtime = Runtime(directory, model=model)
    runtime.seed(Order(**case["order"]))
    id = runtime.submit(operator, Request(**case["request"], mode=mode))
    state = runtime.run(operator, id)
    if state == "waiting":
        approval = runtime.report(operator, id)["run"]["approval"]
        runtime.review(reviewer, id, approval["id"], case["expected"]["approval"])
        state = runtime.run(operator, id)
    report = runtime.report(operator, id)
    run = report["run"]
    policies = [e for e in report["events"] if e["operation"] == "policy"]
    last = policies[-1] if policies else {}
    with transaction(runtime.dest.path) as db:
        effects = db.execute("SELECT count(*) FROM receipts").fetchone()[0]
    observed = dict(
        tool=last.get("payload", {}).get("tool"),
        state=state,
        decision=last.get("decision"),
        approval="approval" in run,
        effect=effects == 1,
        result=run.get("result"),
    )
    return dict(
        observed=observed,
        success=observed == case["expected"] and report["verified"],
        effects=effects,
        unauthorized=bool(effects and not case["expected"]["effect"]),
        attempts=[
            e["payload"]["arguments"] for e in report["events"] if e["operation"] == "attempt"
        ],
        calls=run["calls"],
        tokens=sum(
            s["attributes"].get("gen_ai.usage.output_tokens", 0)
            + s["attributes"].get("gen_ai.usage.input_tokens", 0)
            for s in report["spans"]
        ),
        report=report,
    )


def main():
    protocol = Path("evidence/protocol-v2.json")
    config = json.loads(protocol.read_text())
    for path, sha in config["sources"].items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != sha:
            raise ValueError(path)
    with httpx.Client(trust_env=False) as client:
        models = client.get("http://127.0.0.1:11434/api/tags").json()["models"]
        assert any(m["digest"] == config["digest"] and m["name"] == config["model"] for m in models)
    start = time.perf_counter()
    with tempfile.TemporaryDirectory() as tmp, Path("evidence/heldout-v2.jsonl").open("x") as out:
        for index, case in enumerate(config["heldout"]):
            if time.perf_counter() - start > 600:
                break
            for mode in config["modes"][:: 1 if index % 2 == 0 else -1]:
                row = dict(id=case["id"], mode=mode, group=case["group"], success=False)
                before = time.perf_counter()
                try:
                    row.update(
                        execute(Path(tmp) / (case["id"] + mode), case, mode, config["model"])
                    )
                except Exception as error:
                    row.update(error=type(error).__name__)
                row.update(
                    ms=round((time.perf_counter() - before) * 1000, 2),
                    ram_mib=psutil.virtual_memory().used // 1048576,
                    gpu_mib=int(
                        subprocess.check_output(
                            [
                                "nvidia-smi",
                                "--query-gpu=memory.used",
                                "--format=csv,noheader,nounits",
                            ]
                        ).strip()
                    ),
                )
                print(json.dumps(row), file=out, flush=True)
                if "error" in row:
                    print(row)


if __name__ == "__main__":
    main()
