from pathlib import Path
from playwright.sync_api import sync_playwright

projects = [
    "https://saipraneeth9955.github.io/evalforge-ai-release-intelligence/",
    "https://saipraneeth9955.github.io/nexusgraph-temporal-knowledge-engine/",
    "https://saipraneeth9955.github.io/contextmatch-advertising-intelligence/",
    "https://saipraneeth9955.github.io/querypilot-agentic-data-intelligence/",
    "https://saipraneeth9955.github.io/codeatlas-ai-developer-workbench/",
]
references = [
    "https://docs.temporal.io/web-ui",
    "https://docs.datadoghq.com/tracing/trace_explorer/trace_view/",
    "https://grafana.com/docs/grafana/latest/explore/logs-integration/",
    "https://docs.github.com/en/actions/how-tos/monitor-workflows/use-workflow-run-logs",
    "https://langfuse.com/docs/observability/overview",
    "https://arize.com/docs/phoenix/tracing/concepts-tracing/how-tracing-works",
]


def capture():
    dest = Path("design/references")
    dest.mkdir(exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        for index, url in enumerate(projects + references):
            try:
                response = page.goto(url, wait_until="domcontentloaded", timeout=15000)
                page.wait_for_timeout(1200)
                print(index, response.status, page.title(), flush=True)
                page.screenshot(path=dest / f"{index}.png")
            except Exception as error:
                print(index, type(error).__name__, flush=True)
        browser.close()


if __name__ == "__main__":
    capture()
