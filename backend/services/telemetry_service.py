# backend/services/telemetry_service.py

import logging
import structlog
from typing import Any, Dict

from opentelemetry import trace, metrics
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

# --- CRITICAL FIX: OTLPMetricExporter is now explicitly imported here ---
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter 
# ----------------------------------------------------------------------

from opentelemetry.sdk.resources import Resource
from backend.config import settings

logger = structlog.get_logger(__name__)


def configure_kitchen_monitoring() -> None:
    """
    Sets up OpenTelemetry tracing and metrics exporting via OTLP.
    This function has been moved from main.py to improve modularity.
    """
    if not settings.OTEL_EXPORTER_OTLP_ENDPOINT:
        return
    resource = Resource(attributes={"service.name": "kitchen-aura-api"})

    # --- Tracing Setup ---
    tracer_provider = TracerProvider(resource=resource)
    otlp_span_exporter = OTLPSpanExporter(
        # FIX: Append OTLP path for traces
        endpoint=settings.OTEL_EXPORTER_OTLP_ENDPOINT + "/v1/traces"
    )
    tracer_provider.add_span_processor(BatchSpanProcessor(otlp_span_exporter))
    trace.set_tracer_provider(tracer_provider)

    # --- Metrics Setup ---
    otlp_metric_exporter = OTLPMetricExporter(
        # FIX: Append OTLP path for metrics
        endpoint=settings.OTEL_EXPORTER_OTLP_ENDPOINT + "/v1/metrics"
    )
    metric_reader = PeriodicExportingMetricReader(otlp_metric_exporter)
    meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])
    metrics.set_meter_provider(meter_provider)

    logger.info(
        "🍳 Kitchen monitoring systems configured.",
        otlp_endpoint=settings.OTEL_EXPORTER_OTLP_ENDPOINT or "Not configured (check OTEL_EXPORTER_OTLP_ENDPOINT env var)"
    )
