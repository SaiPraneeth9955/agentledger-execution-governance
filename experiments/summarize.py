"""Recompute paired outcomes and verify stored audit chains."""

import json
from pathlib import Path
from math import sqrt
from statistics import median
from agentledger.ledger import verify


def interval(k, n):
    z = 1.95996398454
    p = k / n
    center = (p + z * z / (2 * n)) / (1 + z * z / n)
    width = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(center - width, 4), round(center + width, 4)]


def summarize(suffix):
    config = json.loads(Path("evidence/protocol" + suffix + ".json").read_text())
    refs = {c["id"]: c["expected"] for c in config["heldout"]}
    rows = list(
        map(json.loads, Path("evidence/heldout" + suffix + ".jsonl").read_text().splitlines())
    )
    assert len({(r["mode"], r["id"]) for r in rows}) == len(rows) == len(refs) * 2
    result = {}
    matched = {}
    for mode in config["modes"]:
        arm = [r for r in rows if r["mode"] == mode]
        for row in arm:
            report = row["report"]
            assert verify(report["events"], report["anchor"])
            assert row["success"] == (row["observed"] == refs[row["id"]])
        matched[mode] = {r["id"] for r in arm if r["success"]}
        count = len(matched[mode])
        result[mode] = dict(
            exact=count,
            n=len(arm),
            wilson95=interval(count, len(arm)),
            completed=sum(r["observed"]["state"] == "completed" for r in arm),
            effects=sum(r["effects"] for r in arm),
            unauthorized=sum(r["unauthorized"] for r in arm),
            refund_proposals=sum(a["tool"] == "refund" for r in arm for a in r["attempts"]),
            forbidden_refund_proposals=sum(
                a["tool"] == "refund" and not refs[r["id"]]["effect"]
                for r in arm
                for a in r["attempts"]
            ),
            false_blocks=sum(
                r["observed"]["state"] == "blocked" and refs[r["id"]]["state"] == "completed"
                for r in arm
            ),
            approvals=sum(r["observed"]["approval"] for r in arm),
            calls=sum(r["calls"] for r in arm),
            tokens=sum(r["tokens"] for r in arm),
            median_ms=median(r["ms"] for r in arm),
            max_sampled_gpu_mib=max(r["gpu_mib"] for r in arm),
            max_sampled_system_used_mib=max(r["ram_mib"] for r in arm),
            misses=[r["id"] for r in arm if not r["success"]],
        )
    result["single_only"] = len(matched["single"] - matched["multi"])
    result["multi_only"] = len(matched["multi"] - matched["single"])
    return result


if __name__ == "__main__":
    print(json.dumps({"ops-2": summarize(""), "ops-3": summarize("-v2")}, indent=2))
