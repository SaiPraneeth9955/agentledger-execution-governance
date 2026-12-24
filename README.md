# AgentLedger

**Durable execution, observability and governance for local AI agents.** Follow a synthetic customer request through a model decision, tool call, authorization check, reviewer decision and sandbox receipt.

[Live read-only workbench](https://saipraneeth9955.github.io/agentledger-execution-governance/) · [Captioned walkthrough](docs/demo/agentledger.mp4) · [Technical briefing](docs/demo/briefing.pdf) · [Evaluation evidence](evidence/summary.json) · [Interview guide](docs/interview.md)

![The Trace Desk shows the recorded refund for O801, its model calls, handoffs, approval and receipt.](docs/screenshots/trace.png)

## Contents

- [Executive summary](#executive-summary)
- [Explore the workbench](#explore-the-workbench)
  - [Workbench gallery](#workbench-gallery)
- [Architecture](#architecture)
- [Install and run](#install-and-run)
- [SDK and developer interfaces](#sdk-and-developer-interfaces)
- [Authorization and approvals](#authorization-and-approvals)
- [Failure recovery and replay](#failure-recovery-and-replay)
- [Audit and telemetry](#audit-and-telemetry)
- [Data and model cards](#data-and-model-cards)
- [Evaluation and results](#evaluation-and-results)
- [Performance and resources](#performance-and-resources)
- [Verification and reproduction](#verification-and-reproduction)
- [Threat model and limitations](#threat-model-and-limitations)
- [Troubleshooting](#troubleshooting)
- [Roadmap and documentation](#roadmap-and-documentation)

## Executive summary

A model can propose a refund twice, use the wrong order or act on conflicting evidence. A worker can also fail after the destination has accepted an action. AgentLedger makes those cases inspectable and gives the execution gateway final authority over effects.

The engineering question is whether a governed runtime can prevent duplicate and unauthorized actions while retaining useful task completion at an acceptable cost. The local results show a trade-off. Both workflows matched **42 of 48** references in the second protocol. Each proposed **12 forbidden refunds** and executed **zero**. Six conflict cases ended in a safe denial when escalation was the desired outcome. The deterministic concurrency test produced **one receipt across 24 runs**. [Paired outcomes](evidence/summary.json) · [Concurrency evidence](evidence/benchmark-v2.json)

The workbench serves saved synthetic evidence by default. The authenticated loopback service runs real local inference. Every consequential action targets a separate SQLite sandbox. All amounts are fictional.

## Explore the workbench

The [run list](docs/screenshots/runs.png) supports search, status, agent and mode filters, duration sorting and selection. Start with O801 in multi-agent mode. Expand an agent, zoom the time axis, and select a tool to open the [span inspector](docs/screenshots/inspector.png). The [mobile view](docs/screenshots/mobile.png) opens in chronology mode and offers a scrollable waterfall.

| Workflow | What to inspect | Capture |
| --- | --- | --- |
| Trace | Model calls, tools, handoffs and approval boundaries | [Waterfall](docs/screenshots/trace.png) |
| Topology | Actual worker claims, reviewer branch and receipt | [Execution path](docs/screenshots/topology.png) |
| Governance | O804 and the eligibility denial | [Incident](docs/screenshots/governance.png) |
| Review | O801 and its historical binding | [Approval drawer](docs/screenshots/approval.png) |
| Audit | Event sequence, digest, checkpoint and export | [Ledger](docs/screenshots/audit.png) |
| Recovery | O900 and reconciliation after a worker exit | [Recovery](docs/screenshots/recovery.png) |
| Evidence | Paired results, failures and overhead | [Evaluation](docs/screenshots/evaluation.png) |

The approved Trace Desk uses horizontal navigation, a dark time-aligned waterfall and a linked inspector. The topology and review workspaces share its visual system. The [production review](docs/verification.md) compares it with the [earlier portfolio applications](design/screens/comparison.png).

### Workbench gallery

These are real production-browser captures of saved synthetic runs, not design mockups. The static Pages site is read-only; approval buttons are only active through the authenticated loopback runtime.

| Run discovery and filtering | Evidence-linked span inspection |
| --- | --- |
| ![Run discovery with filters and run selection](docs/screenshots/runs.png) | ![Selected execution span with recorded evidence](docs/screenshots/inspector.png) |
| **Agent handoffs and execution topology** | **Governance and blocked actions** |
| ![Actual agent handoff topology with approval branch](docs/screenshots/topology.png) | ![Denied refund incident with policy and audit evidence](docs/screenshots/governance.png) |
| **Recorded approval** | **Audit ledger verification** |
| ![Historical approval record in read-only evidence mode](docs/screenshots/approval.png) | ![Audit events and trusted integrity checkpoint](docs/screenshots/audit.png) |
| **Post-commit recovery** | **Mobile chronology** |
| ![Recovery of the sandbox receipt after worker termination](docs/screenshots/recovery.png) | <img src="docs/screenshots/mobile.png" alt="Accessible mobile chronology for agent execution spans" width="240" /> |

The [full-size captures](docs/screenshots/) are linked separately for detailed inspection. Every timing and receipt comes from saved evidence; no production workloads or customer transactions are implied.

## Architecture

```mermaid
flowchart LR
    UI[React workbench] --> API[FastAPI loopback]
    CLI[Python SDK and CLI] --> RT[Runtime]
    API --> RT
    RT --> M[Ollama]
    RT --> G[Gateway and registry]
    G --> D[(Sandbox receipts)]
    RT --> L[(Runs and audit events)]
    L --> A[Trusted head file]
    RT --> T[(OpenTelemetry spans)]
    E[Saved evidence] --> UI
```

Python 3.12 and Pydantic validate typed requests and decisions. SQLite keeps local transaction boundaries visible. FastAPI provides identity-scoped HTTP endpoints and server-sent events. OpenTelemetry records real span timing. React, TypeScript and Vite build a static workbench with no server dependency in evidence mode.

The fixed workflow favors inspectable claims and explicit recovery. A distributed scheduler would add operational cost to this single-host deployment. [Research and alternatives](docs/research.md) covers the implementation sources, revisions, licenses, and the decision to use a bounded runtime.

### Execution sequence

```mermaid
sequenceDiagram
    participant O as Operator
    participant R as Runtime
    participant M as Local model
    participant G as Gateway
    participant H as Reviewer
    participant D as Sandbox
    O->>R: Submit order request
    loop Intake, investigation, resolution
        R->>M: Stage instructions and context
        M-->>R: Structured tool and handoff
        R->>G: Validate and authorize
        G-->>R: Read result or proposed action
    end
    R->>H: Persist bound approval
    H->>R: Approve request ID
    O->>R: Resume execution
    R->>G: Revalidate policy and arguments
    G->>D: Submit stable key and parameters
    D-->>R: Receipt
    R->>R: Commit checkpoint and ledger event
```

### Run state machine

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running
    running --> queued: checkpoint
    running --> waiting: review
    waiting --> queued: approved
    waiting --> blocked: rejected or expired
    running --> paused
    queued --> paused
    paused --> queued
    running --> retrying
    retrying --> running
    running --> blocked
    running --> failed
    running --> completed: read result
    running --> committing
    committing --> completed
    committing --> blocked
    committing --> outcome_unknown
    outcome_unknown --> completed: receipt
    outcome_unknown --> retrying: absent
    waiting --> cancelled
    running --> cancelled
    queued --> cancelled
```

The [transition table](src/agentledger/runtime.py) is authoritative. The diagram shows the main paths. A worker claims a run under a write transaction, releases the lock for inference and checks ownership before applying results. Each event persists the current context and checkpoint. Cancellation invalidates the claim. Expired leases require recovery.

## Install and run

Use a Windows or Linux workstation with Python 3.12, uv, Node.js 24, npm and Chrome. Live model calls need Ollama on loopback. The evaluation used a Ryzen 7 6800H, RTX 3050 Laptop GPU with 4 GiB VRAM and 16 GiB system memory. CPU-only CI runs deterministic fixtures. [Model preflight](evidence/preflight-ops-2.jsonl)

From the repository root, install the pinned environments and build the static application.

```powershell
uv sync --locked --python 3.12
npm ci
npm run build
npm run preview
```

Open [saved evidence](http://127.0.0.1:4173/). For local execution, install Ollama, start its service and load the model. Initialize only a fresh data directory.

```powershell
ollama pull qwen2.5-coder:3b
uv run agentledger init
uv run agentledger serve
```

Open [local runtime](http://127.0.0.1:8090/) and choose **Local runtime**. Use the operator token from `.local/operator.token` to queue a run. Execute it, inspect the request with the assigned reviewer credential in a second browser context, then execute the approved run as the operator. The operator can also cancel or pause before the commit boundary.

| Setting | Default | Purpose |
| --- | --- | --- |
| `--root` | `.local` | Checkpoints, sandbox, audit heads and tokens |
| Service | `127.0.0.1:8090` | Authenticated local API and built workbench |
| Ollama | `127.0.0.1:11434` | Structured model inference |
| Model | `qwen2.5-coder:3b` | Default local model |
| Prompt | `ops-3` | Stage-specific instructions |
| Budgets | 6 model calls, 4 tool calls, 180 seconds | Boundary checks |
| Lease | 55 seconds | Stale worker recovery |
| Approval | At most 120 seconds | Bounded by the run deadline |

[Runtime settings](src/agentledger/runtime.py) · [Model settings](src/agentledger/model.py) · [Locked dependencies](uv.lock)

## SDK and developer interfaces

The [runnable SDK example](examples/refund.py) uses a temporary directory and stops for review. The SDK assumes a trusted Python caller. For role separation use the HTTP service.

```python
from tempfile import TemporaryDirectory
from agentledger.runtime import Runtime
from agentledger.domain import Actor, Order, Request

with TemporaryDirectory() as root:
    rt = Runtime(root)
    op = Actor("operator", "demo", "operator")
    rt.seed(Order(order="O1", tenant="demo", customer="buyer",
                  delivery="lost", paid_cents=3200))
    run = rt.submit(op, Request(order="O1", customer="buyer",
                               text="Please refund my lost parcel"))
    print(rt.run(op, run))
    print(rt.report(op, run)["run"])
```

### Agents and tools

[Agent definitions](src/agentledger/domain.py) restrict intake to order lookup, investigation to delivery lookup, and resolution to status, escalation or refund. The model proposes a typed tool and handoff. The runtime rejects unexpected delegation. The single-agent comparison keeps one identity across the same stages.

The registry declares a stable name, version, input and output schema, capability, mutation class, timeout, retry count, approval rule, idempotency and sensitivity. The fixed vocabulary permits trusted implementations of existing tools. Adding a new tool requires updating the schema and capability table.

```python
from agentledger.domain import Registry, Tool, Result

def status(order):
    return Result(value=order.delivery)

tools = Registry()
tools.register(Tool("status", "status.read", status))
```

Use a complete registry for the full workflow. The example demonstrates registration in an empty registry. Reads use local functions. The gateway alone submits sandbox effects.

### CLI reference

```powershell
$id = (uv run agentledger submit | ConvertFrom-Json)
uv run agentledger run $id
uv run agentledger report $id
uv run agentledger review $id
uv run agentledger run $id
uv run agentledger verify $id
```

`init` creates the synthetic order and local credentials. `serve` starts the loopback service. `list` discovers runs. `pause`, `resume` and `cancel` control a run. `reject` closes an approval. `recover` reconciles interrupted work. `report` and `replay` inspect the saved record. `sandbox` creates an isolated execution. `benchmark` times checkpoint submission in a temporary store. [CLI implementation](src/agentledger/cli.py)

### HTTP API

[OpenAPI](http://127.0.0.1:8090/docs) describes the local service. Each request uses an Authorization bearer header. The server derives tenant, role and identity from a token digest.

```powershell
$headers = @{Authorization = "Bearer " + (Get-Content .local/operator.token -Raw)}
$body = @{order="O1"; customer="buyer"; text="Refund my lost parcel"} | ConvertTo-Json
$run = Invoke-RestMethod http://127.0.0.1:8090/runs -Method Post -Body $body -ContentType application/json -Headers $headers
Invoke-RestMethod "http://127.0.0.1:8090/runs/$($run.id)/execute" -Method Post -Headers $headers
```

The tested submission returns HTTP 201 with an `id`. The example run returned `{"state":"waiting"}`. The reviewer submits `{"approve":true}` to the bound approval endpoint and receives `{"status":"approved"}`. Execution returned `{"state":"completed"}` after review. [API tests](tests/test_runtime.py) · [Authenticated browser run](evidence/live-test.json)

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/session` | Discover the authenticated identity |
| GET, POST | `/runs` | List authorized runs or submit a request |
| GET | `/runs/{id}` | Inspect or export evidence |
| POST | `/runs/{id}/execute` | Execute until a pause, review or terminal state |
| POST | `/runs/{id}/control/{action}` | Pause, resume or cancel |
| POST | `/runs/{id}/approvals/{approval}` | Decide the pending request |
| POST | `/runs/{id}/recover` | Recover stale work or reconcile receipts |
| POST | `/runs/{id}/sandbox` | Start isolated re-execution |
| GET | `/runs/{id}/events?after=0` | Stream sequenced events |

## Authorization and approvals

Operators own their runs. Reviewers and auditors have tenant-scoped read access. Only the named reviewer may decide an approval. The local CLI trusts the filesystem owner and can assume all demo roles. Browser tokens remain in memory. The service runs on loopback.

```mermaid
flowchart TD
    A[Validate structured decision] --> B{Actor, scope and capability valid}
    B -- No --> X[Deny]
    B -- Yes --> C{Eligible operation}
    C -- No --> X
    C -- Yes --> D{Review threshold met}
    D -- No --> E[Allow]
    D -- Yes --> F[Require approval]
    F --> G[Revalidate binding and policy]
    G --> H[Gateway execution]
    E --> H
```

The [policy](src/agentledger/domain.py) requires confirmed loss, matching customer and order, exact paid amount and a maximum of 5,000 cents. Refunds at or above 2,000 cents require review. Change policy with a strictly increasing version.

```python
from agentledger.domain import Policy
rt.configure(Policy(version=2, threshold=1500, limit=4500, reviewer="reviewer"))
```

### Approval lifecycle

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> approved
    pending --> rejected
    pending --> expired
    pending --> revoked
    approved --> consumed
    approved --> revoked
```

The server binds the run, agent, tenant, customer, canonical arguments, tool version, policy, expiry and reviewer. A stale decision cannot authorize a changed action. Approval is consumed at the destination boundary. Concurrent submissions serialize. Rejected and expired actions terminate. A cancelled run revokes a pending approval. [Approval tests](tests/test_runtime.py)

## Failure recovery and replay

The logical key covers tenant, order and refund. The destination stores canonical parameters alongside the receipt. A duplicate key with matching parameters returns the same receipt. Parameter drift raises a conflict. The policy permits one logical full refund per order.

```mermaid
flowchart TD
    A[Durable intent] --> B[Independent sandbox commit]
    B --> C[Local completion checkpoint]
    B -- Interrupted --> U[Outcome unknown]
    U --> Q[Authoritative receipt lookup]
    Q -- Match --> R[Reconcile and complete]
    Q -- Absent --> S[Retry after revalidation]
    Q -- Conflict --> H[Hold for investigation]
```

The [recovery fixture](evidence/recovery.json) exited after the destination commit and reconciled one receipt. The recorded interval includes process startup, termination and recovery. Process tests also cover model persistence, event persistence, approval, and pre-execution boundaries.

Historical replay reads events without invoking tools. Isolated re-execution creates a fresh directory, run identity and destination. It may pause for review. Model sampling, implementation changes and hardware can change the result. A local receipt guarantee cannot establish exactly-once delivery to other systems.

## Audit and telemetry

```mermaid
flowchart LR
    A[Event 1] --> B[Event 2]
    B --> C[Event N]
    C --> D[Head digest and count]
    D --> E[Separate trusted checkpoint]
    E --> V[Verify ordering and suffix]
```

[Ledger code](src/agentledger/ledger.py) uses compact sorted UTF-8 JSON and SHA-256. Each event contains an ID, run, sequence, actor, agent, operation, decision, timestamp, correlation ID, redacted payload and previous digest. The independently stored head covers the sequence and final digest. Verification detects changes, insertion, reordering, missing records and suffix truncation relative to that head.

The anchor is a local file. An attacker controlling both stores can replace the history and checkpoint. A crash between database commit and anchor publication can temporarily leave an older checkpoint. Trusted external retention would strengthen the model.

[Telemetry](src/agentledger/telemetry.py) uses real OpenTelemetry spans with recorded parent IDs, start times, elapsed durations and token counts. GenAI conventions remain in Development. The run span measures submission. Agent spans measure invocations. Review wait is derived from events. The inspector links these sources without treating the event order as an invented span. Customer text, notes and hidden reasoning are excluded from exported evidence.

## Data and model cards

The dataset is fictional and generated locally. The [generator](experiments/freeze.py) defines synthetic orders, fulfillment and requests. Reference outcomes are stored separately from model proposals. The [first protocol](evidence/protocol.json) and [second protocol](evidence/protocol-v2.json) preserve splits, settings, source hashes, budgets and expected results.

The evaluation uses eight templates with six variants each. New order IDs and price changes distinguish the follow-up split. The same wording families recur across both protocols. These are repeated synthetic cases with limited generalization.

| Model | Development decisions under ops-2 | Selection |
| --- | --- | --- |
| Qwen2.5 Coder 3B | 9/9 | Selected for structured decisions and latency |
| Qwen3 4B | 7/9 | Incorrect refund amount and resolution choice |

[Initial preflight](evidence/preflight.jsonl) · [Revised preflight](evidence/preflight-ops-2.jsonl). Model digests and usage are recorded per call. Settings use a fixed seed, temperature zero, a 2,048-token context and a 128-token response budget. Inference uses one model at a time. The default model is selected from this small development study.

## Evaluation and results

The primary metric requires an exact match on tool, state, policy, approval, resulting value and effect, with a verified ledger. Each case runs once per arm. Arm order alternates. Failed and blocked cases are retained. The reviewer is scripted from the reference approval requirement. The results measure system behavior under this reviewer, without estimating human accuracy.

| Protocol | Single | Multi | Interpretation |
| --- | ---: | ---: | --- |
| ops-2 | 24/48 | 24/48 | Early refund proposals triggered capability denials |
| ops-3 | 42/48 | 42/48 | Restricted stage choices reduced early proposals |

[Raw first split](evidence/heldout.jsonl) · [Raw follow-up](evidence/heldout-v2.jsonl) · [Paired summary](evidence/summary.json)

![Measured outcomes and governance failures from the saved workbench](docs/screenshots/evaluation.png)

Each follow-up arm recorded 30 completed runs, 12 authorized receipts, six approvals, 132 model calls and 19,308 tokens. The descriptive Wilson 95% interval for exact matches is 75.3–94.1%. Cases share templates, so independence is a poor assumption. There were zero discordant pairs. The results provide no evidence of a multi-agent advantage. [Outcome calculation](experiments/summarize.py)

### Security and negative findings

Each follow-up arm proposed 12 forbidden refunds and executed zero. Six conflict requests required escalation and were blocked. The deterministic [security suite](evidence/security.json) checks scope, role, capability, arguments, conflicting fulfillment, malicious notes and threshold boundaries. Its shape-only baseline accepts every well-formed proposal without submitting effects. [Frozen cases](evidence/security-protocol.json)

The [runtime suite](tests/test_runtime.py) exercises approval replay, stale policy, duplicate keys, cross-tenant reads, invalid model responses, cancellation, timeouts and crash recovery. Zero observed unauthorized effects is a bounded result. The threat model includes unsafe proposals, stale workers and duplicate retries.

## Performance and resources

[Raw benchmark](evidence/benchmark-v2.json) · [Original benchmark](evidence/benchmark.json) · [Harness](experiments/benchmark.py)

| Local operation | Warm median | Warm p95 |
| --- | ---: | ---: |
| Policy | 0.40 µs | 0.40 µs |
| Canonical digest | 3.60 µs | 3.70 µs |
| Tool function | 1.10 µs | 1.20 µs |
| Submission and checkpoint | 30.40 ms | 32.27 ms |
| Approval with tracing | 20.37 ms | 22.21 ms |
| Evidence export with tracing | 2.04 ms | 2.56 ms |
| Fixture run without tracing | 318.99 ms | 333.80 ms |
| Fixture run with tracing | 484.44 ms | 559.27 ms |

The original concurrent test dropped a span during a SQLite lock. Trace writes moved to a separate database. The rerun checked all expected spans and produced one receipt across 24 runs with four workers. Throughput was 2.26 runs per second. The warm median difference was 165.45 ms. This comparison measures tracing overhead in the deterministic harness. The first observations and per-run samples are retained.

The [follow-up](evidence/summary.json) recorded median elapsed times of 2.073 s for single and 2.037 s for multi. The largest sampled GPU use was 2,256 MiB and system use was 11,564 MiB. These are post-run samples, with no continuous peak guarantee. The [crash fixture](evidence/recovery.json) measured 608.8 ms including process startup. These measurements describe one workstation and synthetic workloads.

## Verification and reproduction

```powershell
uv run ruff check src tests experiments scripts examples design
uv run pytest -q
uv run python scripts/verify.py
uv run python experiments/summarize.py
npm run build
npm test
npm run test:browser
npm audit --audit-level=moderate
```

[Verification record](docs/verification.md) · [Browser checks](evidence/browser.json) · [Lighthouse](evidence/lighthouse.md) · [Verified CI run](https://github.com/SaiPraneeth9955/agentledger-execution-governance/actions/runs/51623579375) · [Successful Pages deployment](https://github.com/SaiPraneeth9955/agentledger-execution-governance/actions/runs/51623710436) · [Verification workflow](.github/workflows/verify.yml) · [Pages workflow](.github/workflows/pages.yml)

The browser suite covers five viewport sizes, keyboard focus, reduced motion, chronology, zoom, search, approval visibility and axe checks. The local service test used real Ollama with separate operator and reviewer tokens. The [test script](scripts/live.py) automates both sessions. CI uses CPU-only fixtures.

For reproduction, use a fresh directory. Extract [ops-2](evidence/ops-2.zip) or [ops-3](evidence/ops-3.zip) with the corresponding frozen protocol under `evidence/`. The archive includes source files and the original lock. Copy [the project manifest](pyproject.toml) into the fresh directory and set its OpenTelemetry SDK pin to 1.40.0 to match the archived lock. Run `uv sync --locked` in that directory. Use the exact model digest and run `uv run python experiments/evaluate.py`. The runner checks the archived source hashes and refuses to overwrite held-out files.

Run `uv run python experiments/benchmark.py` and `uv run python experiments/recovery.py` in a fresh copy for new measurements. The active runtime includes changes after the frozen studies. The [source snapshots](evidence/manifest.sha256) and frozen results preserve historical behavior. [Runtime notes](docs/runtime.md)

## Threat model and limitations

The runtime protects against untrusted prompt content, malformed model output, cross-tenant requests, duplicate submissions and stale approvals within a trusted local deployment. It trusts registered Python code, the OS account, the local model service and the independently retained checkpoint. Raw customer text and notes are stored in local execution context. Only synthetic data belongs in this environment.

The runtime checks deadlines at boundaries. It does not preempt arbitrary in-process Python functions. The sandbox has a single authoritative store. Distributed transactions, delayed external receipts and malicious administrators are outside this model. The single-agent baseline shares stage instructions with the multi-agent version. The repeated templates and scripted reviewer limit external validity.

## Troubleshooting

- **Ollama unavailable** — Check `ollama list` and confirm the local service accepts requests on port 11434.
- **No live controls** — Use the loopback API with a built `dist` directory. The static preview serves read-only evidence.
- **Approval expired** — Inspect the event and submit a new request. Old approvals cannot be reused.
- **Uncertain destination** — Run `recover` and inspect the receipt before continuing.
- **Anchor mismatch** — Preserve the database and trusted checkpoint for investigation.
- **Port conflict** — Check whether an existing local instance already owns the port.

## Roadmap and documentation

Priorities are independent scenario families, escalation on conflicting records, externally retained checkpoints, and a destination adapter with delayed reconciliation.

| Path | Contents |
| --- | --- |
| [src/agentledger](src/agentledger/) | Runtime, domain, model, ledger, API, telemetry and CLI |
| [web](web/) | React workbench and shared styles |
| [experiments](experiments/) | Preflight, freeze, evaluation, security and benchmark scripts |
| [evidence](evidence/) | Sources, protocols, raw results and manifests |
| [tests](tests/) | Authorization, concurrency, recovery and integrity tests |
| [scripts](scripts/) | Static export, browser tests, video and briefing |
| [docs](docs/) | [Research](docs/research.md), [runtime](docs/runtime.md), [design review](docs/design-review.md), [verification](docs/verification.md), [interview guide](docs/interview.md) |

[MIT license](LICENSE) · [Contributing](CONTRIBUTING.md) · [README audit](docs/readme-audit.md)
