import os

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import Counter, Histogram

SERVICE = "p38-test-replay-and-regression-suite"
tracer = trace.get_tracer(SERVICE, "1.0.0")
checks = Counter(
    "p38_checks", "Replay and regression checks by kind and verdict", ["kind", "verdict"]
)
divergences = Counter("p38_divergences", "Divergences found by category", ["category"])
tool_attempts = Counter(
    "p38_tool_attempts", "Tool attempts by tool and outcome", ["tool", "outcome"]
)
policy_denials = Counter("p38_policy_denials", "Proposal gate refusals", ["code"])
check_duration = Histogram(
    "p38_check_duration_seconds",
    "Wall time for one replay or regression check",
    ["kind"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
)


def configure_tracing() -> TracerProvider:
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    provider = TracerProvider(resource=Resource.create({"service.name": SERVICE}))
    trace.set_tracer_provider(provider)
    if not endpoint:
        return provider
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces"))
    )
    return provider
