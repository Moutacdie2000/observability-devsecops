"""
Sample instrumented application for the observability stack.

Exposes the following endpoints:
  - GET /        : landing page
  - GET /health  : liveness/readiness probe (always 200 unless DEGRADED)
  - GET /work    : simulates business work with variable latency
  - GET /error   : simulates a server-side failure (HTTP 500)
  - GET /metrics : Prometheus metrics (RED metrics)

Telemetry:
  - Traces  -> exported via OTLP/gRPC to the OpenTelemetry Collector
  - Metrics -> exposed in the Prometheus exposition format on /metrics
  - Logs    -> structured JSON on stdout (scraped by Promtail -> Loki),
               correlated with traces via trace_id / span_id

The three pillars (metrics, logs, traces) are intentionally correlated so a
single request can be followed across Grafana panels.
"""

import logging
import os
import random
import time

from flask import Flask, Response, jsonify, request
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Histogram,
    generate_latest,
)
from pythonjsonlogger import jsonlogger

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
    OTLPSpanExporter,
)
from opentelemetry.instrumentation.flask import FlaskInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

# --------------------------------------------------------------------------- #
# Configuration (12-factor: everything via environment variables)
# --------------------------------------------------------------------------- #
SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "sample-app")
SERVICE_VERSION = os.getenv("SERVICE_VERSION", "1.0.0")
DEPLOY_ENV = os.getenv("DEPLOY_ENV", "local")
OTLP_ENDPOINT = os.getenv(
    "OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4317"
)
# Probability (0..1) that /work injects an extra slow path.
SLOW_RATIO = float(os.getenv("SLOW_RATIO", "0.1"))

# --------------------------------------------------------------------------- #
# Structured JSON logging (correlated with traces)
# --------------------------------------------------------------------------- #
logger = logging.getLogger(SERVICE_NAME)
logger.setLevel(logging.INFO)
_handler = logging.StreamHandler()
_formatter = jsonlogger.JsonFormatter(
    "%(asctime)s %(levelname)s %(name)s %(message)s "
    "%(otelTraceID)s %(otelSpanID)s",
    rename_fields={
        "asctime": "timestamp",
        "levelname": "level",
        "name": "logger",
        "otelTraceID": "trace_id",
        "otelSpanID": "span_id",
    },
)
_handler.setFormatter(_formatter)
logger.addHandler(_handler)
logger.propagate = False


def _log(level, message, **extra):
    """Emit a structured log line enriched with the active trace context."""
    span = trace.get_current_span()
    ctx = span.get_span_context()
    fields = {
        "service": SERVICE_NAME,
        "version": SERVICE_VERSION,
        "env": DEPLOY_ENV,
        "otelTraceID": format(ctx.trace_id, "032x") if ctx.trace_id else "",
        "otelSpanID": format(ctx.span_id, "016x") if ctx.span_id else "",
    }
    fields.update(extra)
    logger.log(level, message, extra=fields)


# --------------------------------------------------------------------------- #
# OpenTelemetry tracing
# --------------------------------------------------------------------------- #
resource = Resource.create(
    {
        "service.name": SERVICE_NAME,
        "service.version": SERVICE_VERSION,
        "deployment.environment": DEPLOY_ENV,
    }
)
provider = TracerProvider(resource=resource)
provider.add_span_processor(
    BatchSpanProcessor(OTLPSpanExporter(endpoint=OTLP_ENDPOINT, insecure=True))
)
trace.set_tracer_provider(provider)
tracer = trace.get_tracer(SERVICE_NAME, SERVICE_VERSION)

# --------------------------------------------------------------------------- #
# Prometheus metrics (RED: Rate, Errors, Duration)
# --------------------------------------------------------------------------- #
REQUEST_COUNT = Counter(
    "app_http_requests_total",
    "Total number of HTTP requests.",
    ["method", "endpoint", "status_code"],
)
REQUEST_LATENCY = Histogram(
    "app_http_request_duration_seconds",
    "HTTP request latency in seconds.",
    ["method", "endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)
INFLIGHT = Counter(
    "app_http_inflight_requests_total",
    "Total HTTP requests that started processing.",
    ["endpoint"],
)

# --------------------------------------------------------------------------- #
# Flask application
# --------------------------------------------------------------------------- #
app = Flask(__name__)
FlaskInstrumentor().instrument_app(app)

# Toggled by /health behaviour when the app is intentionally degraded.
_healthy = True


@app.route("/")
def index():
    _log(logging.INFO, "Root endpoint hit", endpoint="/")
    return jsonify(
        {
            "service": SERVICE_NAME,
            "version": SERVICE_VERSION,
            "env": DEPLOY_ENV,
            "endpoints": ["/", "/health", "/work", "/error", "/metrics"],
        }
    )


@app.route("/health")
def health():
    status = "ok" if _healthy else "degraded"
    code = 200 if _healthy else 503
    return jsonify({"status": status}), code


@app.route("/work")
def work():
    """Simulate a unit of work with variable latency and nested spans."""
    with tracer.start_as_current_span("business-work") as span:
        # Base latency: 20-120 ms, plus an occasional slow path.
        base = random.uniform(0.02, 0.12)
        slow = random.random() < SLOW_RATIO
        if slow:
            base += random.uniform(0.4, 1.5)
        span.set_attribute("work.slow_path", slow)
        span.set_attribute("work.simulated_latency_s", round(base, 3))

        with tracer.start_as_current_span("db-query") as db_span:
            db_latency = base * 0.6
            db_span.set_attribute("db.system", "postgresql")
            db_span.set_attribute("db.statement", "SELECT 1")
            time.sleep(db_latency)

        with tracer.start_as_current_span("render-response"):
            time.sleep(base * 0.4)

        _log(
            logging.INFO,
            "Work completed",
            endpoint="/work",
            slow_path=slow,
            latency_ms=round(base * 1000, 1),
        )
        return jsonify({"result": "done", "slow_path": slow})


@app.route("/error")
def error():
    """Simulate a server-side failure to feed the error-rate SLO."""
    span = trace.get_current_span()
    span.set_status(trace.Status(trace.StatusCode.ERROR, "simulated failure"))
    span.set_attribute("error.type", "SimulatedError")
    _log(
        logging.ERROR,
        "Simulated server error",
        endpoint="/error",
        error_type="SimulatedError",
    )
    return jsonify({"error": "internal server error (simulated)"}), 500


@app.route("/metrics")
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


# --------------------------------------------------------------------------- #
# RED metrics middleware
# --------------------------------------------------------------------------- #
@app.before_request
def _start_timer():
    request._start_time = time.perf_counter()
    if request.path != "/metrics":
        INFLIGHT.labels(endpoint=request.path).inc()


@app.after_request
def _record_metrics(response):
    if request.path == "/metrics":
        return response
    elapsed = time.perf_counter() - getattr(
        request, "_start_time", time.perf_counter()
    )
    endpoint = request.path
    REQUEST_LATENCY.labels(
        method=request.method, endpoint=endpoint
    ).observe(elapsed)
    REQUEST_COUNT.labels(
        method=request.method,
        endpoint=endpoint,
        status_code=response.status_code,
    ).inc()
    return response


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8080"))
    _log(logging.INFO, "Starting sample app", port=port)
    app.run(host="0.0.0.0", port=port)
