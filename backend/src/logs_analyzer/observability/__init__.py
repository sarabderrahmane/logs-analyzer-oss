"""T-B-21 / T-B-22 — observabilité (metrics + tracing).

Sous-modules :
- ``metrics``  : Prometheus counters / histograms + endpoint /metrics.
- ``otel``     : OpenTelemetry tracing (phase 4.6) — API + Celery, gaté
  par ``Settings.otel_enabled``, exporteur OTLP.
"""
