# AgentLedger design review

The reader is an operator tracing a run, a reviewer checking a proposed refund or an auditor reconstructing a decision. The three standalone studies use saved evidence from the [second evaluation](../evidence/heldout-v2.jsonl). O801 is a completed synthetic refund with a scripted reviewer. O804 is a blocked refund on conflicting delivery evidence. Review controls preview the interaction with a saved request and are disabled.

[Side-by-side comparison](../design/screens/comparison.png)

## Source observations

- [Temporal Web UI](https://docs.temporal.io/web-ui) and the supplied workflow screenshot pair an event with details. Keep a selected event addressable by sequence and show its payload.
- [Datadog Trace View](https://docs.datadoghq.com/tracing/trace_explorer/trace_view/) uses a common time axis across nested spans. Preserve the distinction between actual duration and an approval delay derived from events.
- [Grafana Explore](https://grafana.com/docs/grafana/latest/explore/logs-integration/) connects search and log detail. Use a chronological stream with a direct path from a denial to the rule.
- [GitHub Actions](https://docs.github.com/en/actions/how-tos/monitor-workflows/use-workflow-run-logs) links failures to particular steps. The supplied topology reference suggests explicit handoff links and a visible review branch.
- [Langfuse](https://langfuse.com/docs/observability/overview) groups model activity into traces. Expose the model name, version, usage and invocation without storing hidden reasoning.
- [Phoenix](https://arize.com/docs/phoenix/tracing/concepts-tracing/how-tracing-works) describes span context. Preserve parent IDs and trace correlation across resumptions.

The published [EvalForge](../design/references/0.png), [NexusGraph](../design/references/1.png) and [ContextMatch](../design/references/2.png) workbenches all use a permanent left rail and a large title before the main work. EvalForge and ContextMatch use summary cells above panels. NexusGraph uses a free-form graph with a fixed inspector. The prototypes use the selected execution as the entry point, compact horizontal controls and no workspace rail. The inferred Pages URLs for QueryPilot and CodeAtlas returned 404. Their README screenshots are listed in the [QueryPilot repository](https://github.com/SaiPraneeth9955/querypilot-agentic-data-intelligence) and [CodeAtlas repository](https://github.com/SaiPraneeth9955/codeatlas-ai-developer-workbench).

## A · Trace desk

[Prototype](../design/a.html) · [Desktop](../design/screens/a-1440.png) · [Review](../design/screens/a-review.png) · [Phone](../design/screens/a-390.png)

The compact wordmark shares the top bar with run-local links. A dark full-width waterfall uses thin ruled rows, a 36 px rhythm, 14 px Segoe UI and 12 px Consolas for measurements. A single evidence strip follows the selected step. On a phone the operation and duration stay visible while the scale contracts. This is the densest option and best for finding latency and replaying a decision in time order.

Motion proposal. Expand a trace group in 160 ms while keeping the selected span aligned to the time axis. Reveal the approval popover in 120 ms from its trigger. Preserve keyboard focus and reverse from the current position on interruption.

## B · Execution map

[Prototype](../design/b.html) · [Desktop](../design/screens/b-1440.png) · [Review](../design/screens/b-review.png) · [Phone](../design/screens/b-390.png)

A run breadcrumb opens the canvas. Branding sits in the footer. Five square nodes and a rounded reviewer branch show the path to the destination, with a bottom evidence sheet. The 21 px node titles, 15 px body text, 13 px code and 45 px connector gaps favor legibility over density. Phone navigation follows the path vertically. This view works well for explaining responsibility and approval boundaries.

Motion proposal. Move selection along the connector in 180 ms, then reveal the corresponding evidence in the sheet. Keep keyboard traversal in path order and provide a linear equivalent for the graph.

## C · Incident review

[Prototype](../design/c.html) · [Desktop](../design/screens/c-1440.png) · [Review](../design/screens/c-review.png) · [Phone](../design/screens/c-390.png)

The top bar groups cases by outcome. A single denial leads into an event stream with a rule inspector and a related approval below. The wordmark lives in the footer. A 36 px incident headline, 15 px body type, 13 px event codes and 43 px rows prioritize fast triage. The phone layout wraps each payload beneath its actor and operation. This option is strongest for investigating blocked runs across a queue.

Motion proposal. Selecting a denial highlights its rule for 140 ms. Opening an approval expands the bottom record in 180 ms. Preserve the scroll position when new events arrive.

All motion specifications are for implementation after approval. Reduced motion uses immediate state changes. The studies were captured in Chrome at 1440 × 900 and 390 × 844 with full-page screenshots.

## Recommendation

Choose A for the execution workspace. The same time axis makes it possible to inspect a model call, the policy decision, a review delay and the final receipt without switching views. B makes handoffs easier to teach. C makes exceptions easier to triage.
