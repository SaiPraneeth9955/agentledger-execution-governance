# Technical interview guide

## Résumé bullets

- Built a Python and SQLite runtime for local Qwen agents with typed tools, durable handoffs, reviewer-bound approvals and sandbox receipt reconciliation.
- Evaluated two workflows on repeated synthetic templates. Each matched 42 of 48 references and executed zero of 12 forbidden refund proposals in the second protocol. [Results](../evidence/summary.json)
- Built a React and TypeScript trace workbench with a searchable run list, interactive topology, approval records and audit export. Verified five viewport sizes with Playwright and axe. [Browser checks](../evidence/browser.json)

## Questions to practice

**Why a bounded runtime?** A fixed three-stage workflow fits a single process and a small schema. SQLite makes the ownership and destination boundaries visible. A larger graph or distributed workload would justify adopting a workflow engine.

**What happens if the process dies after a refund?** The persisted intent identifies the destination operation. Recovery first marks uncertainty, then checks the independent receipt store under the writer lock. A matching receipt settles the run. A different payload is a conflict. [Crash evidence](../evidence/recovery.json)

**What did governance cost?** The tracing comparison measures the incremental cost of instrumentation over the same governed fixture. It does not estimate the entire cost of governance. The first concurrent measurement lost a span and prompted a separate trace database.

**Why did both modes tie?** The same instructions and stage budgets isolate identity and handoffs. These runs do not compare a free-form generalist against specialized agents. Repeated templates further limit inference.

**What would you change next?** Resolve contradictory delivery records with an explicit escalation rule, hold out new language families, and test a destination that can return delayed or ambiguous results. Add externally retained checkpoints and per-tenant credentials before expanding the trust boundary.
