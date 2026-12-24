from contextlib import contextmanager
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult

from .ledger import canonical, transaction


class Exporter(SpanExporter):
    def __init__(self, path):
        self.path = path

    def export(self, spans):
        with transaction(self.path) as db:
            for span in spans:
                attrs = dict(span.attributes)
                record = dict(
                    name=span.name,
                    trace=f"{span.context.trace_id:032x}",
                    id=f"{span.context.span_id:016x}",
                    parent=f"{span.parent.span_id:016x}" if span.parent else None,
                    start_ns=span.start_time,
                    duration_ns=span.end_time - span.start_time,
                    status=span.status.status_code.name,
                    attributes=attrs,
                )
                db.execute("INSERT INTO spans VALUES(?,?)", (attrs["run.id"], canonical(record)))
        return SpanExportResult.SUCCESS


class Telemetry:
    def __init__(self, path, enabled=True):
        self.enabled = enabled
        self.provider = TracerProvider(shutdown_on_exit=False)
        self.provider.add_span_processor(SimpleSpanProcessor(Exporter(path)))
        self.tracer = self.provider.get_tracer("agentledger", "0.1.0")

    @contextmanager
    def span(self, run, name, **attrs):
        if not self.enabled:
            yield trace.INVALID_SPAN
            return
        context = None
        if run.get("trace") and not trace.get_current_span().get_span_context().is_valid:
            parent = trace.SpanContext(
                int(run["trace"], 16), int(run["root"], 16), True, trace.TraceFlags(1)
            )
            context = trace.set_span_in_context(trace.NonRecordingSpan(parent))
        with self.tracer.start_as_current_span(
            name, context=context, attributes={"run.id": run["id"], **attrs}, record_exception=False
        ) as span:
            yield span
