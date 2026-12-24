from pathlib import Path
import hashlib
import json
import zipfile
from agentledger.ledger import verify
from agentledger.domain import Order, Policy, authorize, registry
from agentledger.model import Decision


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def main():
    for version, suffix in [("ops-2", ""), ("ops-3", "-v2")]:
        protocol = read(f"evidence/protocol{suffix}.json")
        with zipfile.ZipFile(f"evidence/{version}.zip") as archive:
            for filename, sha in protocol["sources"].items():
                assert hashlib.sha256(archive.read(filename)).hexdigest() == sha
    for path in ["evidence/live-test.json", "evidence/recovery.json"]:
        report = read(path)
        assert verify(report["events"], report["anchor"])
        assert report["run"]["receipt"]
    assert all(r["expected"] == r["decision"] for r in read("evidence/security.json"))
    security = read("evidence/security-protocol.json")
    for case in security["cases"]:
        d = Decision.model_validate(case["arguments"])
        result, _ = authorize(
            case["run"],
            Order(**case["order"]),
            d,
            registry().tools[d.tool],
            Policy(**security["policy"]),
        )
        assert result == case["expected"], case["name"]
    assert read("evidence/recovery.json")["effects"] == 1
    assert read("evidence/benchmark-v2.json")["concurrent"]["receipts"] == 1
    assert all(
        not c["overflow"] and not c["violations"] for c in read("evidence/browser.json")["checks"]
    )
    mismatches = []
    for line in Path("evidence/manifest.sha256").read_text().splitlines():
        digest, file = line.split("  ", 1)
        actual = hashlib.sha256(Path(file).read_bytes()).hexdigest()
        if actual != digest:
            mismatches.append((file, digest, actual))
    if mismatches:
        for file, expected, actual in mismatches:
            print(f"Evidence digest mismatch: {file}: expected={expected} actual={actual}")
        raise AssertionError(f"{len(mismatches)} evidence digest mismatch(es)")
    print("Evidence manifests, archived sources, recovery and local audit verified")


if __name__ == "__main__":
    main()
