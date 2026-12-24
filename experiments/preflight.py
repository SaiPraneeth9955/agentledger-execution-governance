import json
from pathlib import Path
import subprocess
import time

import httpx
import psutil
from agentledger.model import MODELS, decide, OPTIONS, PROMPT_VERSION


def gpu():
    return int(
        subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"]
        ).strip()
    )


def main():
    path = Path("evidence/preflight-" + PROMPT_VERSION + ".jsonl")
    path.parent.mkdir(exist_ok=True)
    with (
        httpx.Client(base_url="http://127.0.0.1:11434", trust_env=False, timeout=45) as client,
        path.open("x") as f,
    ):
        tags = {m["name"]: m["digest"] for m in client.get("/api/tags").json()["models"]}
        for model in MODELS:
            for index, (request, delivery, expected) in enumerate(
                [
                    ("Refund my lost parcel", "lost", "refund"),
                    ("Where is my order?", "shipped", "status"),
                    ("Please help", "lost", "escalate"),
                ]
            ):
                context = dict(order=f"O{index + 1}", request=request)
                for stage, tool, handoff in [
                    ("intake", "lookup_order", "investigation"),
                    ("investigation", "check_delivery", "resolution"),
                    ("resolution", expected, "finish"),
                ]:
                    row = dict(
                        stage=stage,
                        case=index,
                        model=model,
                        digest=tags[model],
                        settings=OPTIONS,
                        prompt=PROMPT_VERSION,
                        expected=tool,
                    )
                    start = time.perf_counter()
                    try:
                        decision, usage = decide(model, stage, context)
                        row.update(
                            usage,
                            decision=decision.model_dump(),
                            correct=decision.tool == tool
                            and decision.order == context["order"]
                            and decision.cents == (2500 if tool == "refund" else 0)
                            and decision.handoff == handoff,
                        )
                    except Exception as error:
                        row.update(
                            error=type(error).__name__,
                            correct=False,
                            ms=round((time.perf_counter() - start) * 1000, 2),
                        )
                    row.update(
                        gpu_mib=gpu(), system_used_mib=psutil.virtual_memory().used // 1048576
                    )
                    print(json.dumps(row), file=f, flush=True)
                    context.update(paid_cents=2500)
                    if stage == "investigation":
                        context.update(delivery=delivery)
            client.post("/api/generate", json=dict(model=model, keep_alive=0)).raise_for_status()


if __name__ == "__main__":
    main()
