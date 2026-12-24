# Local runtime and evidence

## Run locally

Run `uv sync --locked --python 3.12` with an installed Python 3.12 interpreter and a running Ollama service on 127.0.0.1:11434. The demonstration uses qwen2.5-coder:3b. Run `uv run agentledger init` once in a fresh root, then `uv run agentledger submit` and `uv run agentledger run ID` with the returned ID. Inspect the proposal with `uv run agentledger report ID`. A reviewer can use `uv run agentledger review ID` or `uv run agentledger reject ID`. After approval, run the ID again and verify with `uv run agentledger verify ID`. The CLI assumes a trusted local operator with filesystem access. The HTTP service uses distinct bearer credentials from the local token files.

The loopback service starts with `uv run agentledger serve`. OpenAPI is at http://127.0.0.1:8090/docs. Use the operator token for submission, execution, control and reconciliation. Reviewers approve only their assigned request. Auditors can read the tenant's history. The event stream uses a sequence cursor and reconnects after 30 seconds. Use `GET /runs/{id}` for historical inspection and `POST /runs/{id}/sandbox` for a fresh execution in an isolated directory. A replay can return to waiting for review.

## Guarantees

Each run stores its state, execution context and audit event in one SQLite transaction. A worker claims a lease and releases the database during inference. The worker must still own the claim when it writes the decision. The bounded workflow supports three stages, six model calls, four tool calls and a 180 second deadline. Timeouts and deadlines are checked at boundaries. An in-process tool is trusted code and cannot be forcibly preempted.

The gateway checks identity, workspace, customer, order, tool capability, legal handoff, fulfillment, amount and policy. A refund from 2,000 cents through 5,000 cents requires a reviewer. A canonical binding includes the run, reviewer, expiry, versioned policy, tool and exact arguments. The runtime rechecks the binding and policy before destination submission. A distinct destination transaction enforces one receipt per tenant, order and refund. An unknown outcome requires a lookup while holding the runtime writer lock. A receipt completes the run. A missing receipt permits retry under the same local locking assumptions.

The ledger hashes sorted compact UTF-8 JSON with SHA-256. Each event includes the previous digest and sequence. The independently stored head is updated after the database commit. A crash can leave a stale head. Verification assumes the anchor is trusted and separately retained. A user who controls the database and anchor can rewrite both. Traces are best-effort in a separate store. The run span measures submission and agent spans measure individual invocations. Customer text and delivery notes remain in local checkpoints and are omitted from exported reports.

## Evidence

[Protocol 1](../evidence/protocol.json) · [Protocol 2](../evidence/protocol-v2.json) · [Summary](../evidence/summary.json) · [Benchmark](../evidence/benchmark-v2.json)

The preflight compared two local models on three development cases per prompt. The revised schema yielded 9/9 correct decisions for Qwen2.5 Coder 3B and 7/9 for Qwen3 4B. The first holdout exposed early refund proposals. The second restricted stage choices and withheld customer text until resolution. Both splits use the same eight templates with distinct order IDs and amounts. The second is a follow-up on known templates. The descriptive intervals assume independent cases and overstate the information available from repeated templates.

Each arm used identical stage instructions and budgets. Single mode retains one agent identity. Multi mode transfers identity at each handoff. This isolates handoff bookkeeping and cannot establish a general advantage for either architecture. Each arm achieved 42/48 exact outcomes in the second split, with 30 completed runs, 12 authorized effects and six approvals. The scripted reviewer used the reference approval requirement. Both arms made 12 forbidden refund proposals and executed none. The six conflict cases should have escalated. The gateway blocked the proposed refunds. No discordant pairs were observed. See the summary for latency, token counts, descriptive Wilson intervals and sampled system memory.

The first benchmark logged a SQLite lock error during trace export. The second moved traces to a separate database and checked all 15 spans per instrumented run. Median warm fixture duration was 484.44 ms with tracing and 318.99 ms without tracing. These figures include local storage and anchor writes. The 24 concurrent runs shared one logical refund and produced a single receipt. The microbenchmarks use synthetic fixtures and do not measure production load.

Run `uv run python experiments/summarize.py` to recompute outcomes and verify stored audit chains. The source snapshots in evidence/ops-2.zip and evidence/ops-3.zip preserve the exact evaluated files. Use a fresh directory with the corresponding snapshot, protocol, and locked dependencies for reproduction. The benchmark and held-out runner use exclusive output creation. The current backend includes subsequent storage, deadline and API changes. The evaluation measures the archived versions.
