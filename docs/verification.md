# Verification record

The [Playwright and axe results](../evidence/browser.json) cover Trace, Topology, Approval, Audit, Runs, Governance and Evidence at 1920 × 1080, 1440 × 900, 1280 × 720, 1024 × 768 and 390 × 844. Checks include keyboard focus, reduced motion, zoom, fold controls, overflow, historical approval restrictions and search. The [Chrome Lighthouse reports](../evidence/lighthouse.md) scored 100 for accessibility and best practices on desktop and mobile after correcting the expand target. SEO and agentic discovery checks had failures. Those reports preceded the final mobile navigation spacing and approval timing adjustments.

The [operator and reviewer integration](../evidence/live-test.json) exercised real local inference and separate credentials in Chrome. The reviewer action was automated. The first test locator matched both a notification and a status label. The corrected locator verifies the run's status. The [crash case](../evidence/recovery.json) uses deterministic inference and a real process exit. The [policy cases](../evidence/security.json) compare authorization with a shape-only decision baseline, without executing baseline effects.

The first Python audit flagged CVE-2026-114603 and CVE-2026-126360 in OpenTelemetry API 1.40.0. The active lockfile now pins the SDK and API to 1.46.2. The pinned Python dependency audit and npm audit returned zero known vulnerabilities. The two frozen evaluation snapshots retain the old versions. The original benchmark recorded one export lock failure. The corrected concurrency check asserted 15 spans per run.

## Visual review

The production [trace](screenshots/trace.png) retains the approved horizontal navigation, slate surfaces, blue agent spans, purple inference and compact technical typography. The [topology](screenshots/topology.png) adds an ordered claim path and approval branches. The [governance workspace](screenshots/governance.png) uses the same frame with a denial headline and inline event stream. [Phone chronology](screenshots/mobile.png) provides a readable list and an optional independently scrollable waterfall.

The [earlier portfolio comparison](../design/screens/comparison.png) shows permanent workspace rails, prominent titles and a summary-first hierarchy. The production shell gives the run ID, status and trace first priority. Its inspector follows the trace and the topology uses actual claim order. A keyboard-accessible event list provides an alternative to the visual map. The review covers these three available workbenches. The inferred QueryPilot and CodeAtlas URLs returned 404.

## Release status

Local tests, browser checks and media verification are distinct from GitHub Actions. GitHub publication, Pages, hosted README inspection and remote CI require a repository with write access. The target returned 404 during setup. The [verification workflow](../.github/workflows/verify.yml) includes secret scanning and dependency audits. The [deployment workflow](../.github/workflows/pages.yml) publishes only the static build.
