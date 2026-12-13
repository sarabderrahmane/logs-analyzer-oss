"""Phase 4.6 — OpenTelemetry (traces distribuées API + Celery).

Bootstrap **gaté et optionnel** : activé par ``Settings.otel_enabled``
et nécessite le groupe extra ``otel`` (``pip install .[otel]``). Si
activé sans les libs, on loggue un warning et on reste no-op — jamais
d'erreur au démarrage. Les métriques restent servies par Prometheus
(``observability.metrics``) ; OTel n'apporte ici que le tracing, le
maillon manquant (spans corrélés API → Celery via OTLP).

Idempotent : ``setup_tracing`` ne configure le provider qu'une fois.
"""

from __future__ import annotations

from typing import Any

import structlog

from logs_analyzer.config import get_settings

log = structlog.get_logger()

_TRACING_STARTED = False
_CELERY_INSTRUMENTED = False


def setup_tracing(app: Any) -> bool:
    """Instrumente l'app FastAPI + exporte les traces en OTLP.

    Retourne True si le tracing est actif, False si désactivé ou si les
    libs OTel sont absentes (no-op gracieux).
    """
    global _TRACING_STARTED
    settings = get_settings()
    if not settings.otel_enabled:
        return False
    if _TRACING_STARTED:
        return True
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
            OTLPSpanExporter,
        )
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.sdk.trace.sampling import ParentBasedTraceIdRatio
    except ImportError as exc:
        log.warning(
            "otel.libs_missing",
            error=str(exc),
            hint="installer le groupe extra : pip install .[otel]",
        )
        return False

    resource = Resource.create(
        {
            "service.name": settings.otel_service_name,
            "deployment.environment": settings.otel_environment,
        }
    )
    provider = TracerProvider(
        resource=resource,
        sampler=ParentBasedTraceIdRatio(settings.otel_traces_sampler_ratio),
    )
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=settings.otel_exporter_otlp_endpoint))
    )
    trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(app)
    _TRACING_STARTED = True
    log.info(
        "otel.tracing_started",
        service=settings.otel_service_name,
        endpoint=settings.otel_exporter_otlp_endpoint,
        sampler_ratio=settings.otel_traces_sampler_ratio,
    )
    return True


def instrument_celery() -> bool:
    """Instrumente Celery (spans des tâches, corrélés au trace parent).

    Idempotent et no-op si désactivé / libs absentes.
    """
    global _CELERY_INSTRUMENTED
    settings = get_settings()
    if not settings.otel_enabled or _CELERY_INSTRUMENTED:
        return _CELERY_INSTRUMENTED and settings.otel_enabled
    try:
        from opentelemetry.instrumentation.celery import CeleryInstrumentor
    except ImportError as exc:
        log.warning("otel.celery_libs_missing", error=str(exc))
        return False
    CeleryInstrumentor().instrument()
    _CELERY_INSTRUMENTED = True
    log.info("otel.celery_instrumented")
    return True
