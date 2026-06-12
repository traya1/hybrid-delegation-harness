"""OTel setup for orchestrator processes (WS1 observability foundation).

Centralizes all ``agent_framework.observability`` usage so changes to that
(pre-1.0-stable) surface touch exactly one module.  Driven entirely by
environment variables:

- ``ENABLE_INSTRUMENTATION=true`` — explicit opt-in for standalone runs
  (typically via ``.env``; Agent Framework does not auto-load it).
- ``OTEL_EXPORTER_OTLP_ENDPOINT`` — set automatically by the Aspire AppHost;
  its presence also enables telemetry so AppHost-managed runs light up with
  zero extra configuration.
- ``OTEL_SERVICE_NAME`` — defaulted per entry point (``orchestrator`` /
  ``devui``) when unset.

``ENABLE_SENSITIVE_DATA`` is deliberately not handled here: prompt/response
capture stays an explicit, manual opt-in for debugging sessions only.
"""

from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)

_TRUTHY = {"1", "true", "yes", "on"}


def telemetry_enabled() -> bool:
    """True when instrumentation is opted in or an OTLP endpoint is present."""
    if os.environ.get("ENABLE_INSTRUMENTATION", "").strip().lower() in _TRUTHY:
        return True
    return bool(os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip())


def configure_observability(default_service_name: str = "orchestrator") -> bool:
    """Configure OTel trace/metric/log providers once at process startup.

    Returns True when providers were configured, False when telemetry is
    disabled.  ``configure_otel_providers()`` reads the standard
    ``OTEL_EXPORTER_OTLP_*`` environment variables for exporter wiring.
    """
    if not telemetry_enabled():
        return False

    os.environ.setdefault("OTEL_SERVICE_NAME", default_service_name)

    from agent_framework.observability import configure_otel_providers

    configure_otel_providers()
    logger.info(
        "OTel providers configured (service=%s, endpoint=%s)",
        os.environ.get("OTEL_SERVICE_NAME"),
        os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "(unset)"),
    )
    return True


def flush_telemetry() -> None:
    """Force-flush and shut down the global OTel providers.

    The orchestrator is a short-lived one-task process; without an explicit
    flush on exit the final spans and metrics of a run are silently lost.
    Safe to call when telemetry was never configured (no-op providers simply
    lack the methods).
    """
    from opentelemetry import metrics, trace
    from opentelemetry._logs import get_logger_provider

    providers = (
        trace.get_tracer_provider(),
        metrics.get_meter_provider(),
        get_logger_provider(),
    )
    for provider in providers:
        for method_name in ("force_flush", "shutdown"):
            method = getattr(provider, method_name, None)
            if not callable(method):
                continue
            try:
                method()
            except Exception:  # noqa: BLE001 — flush is best-effort on exit
                logger.exception(
                    "OTel provider %s failed during %s",
                    type(provider).__name__,
                    method_name,
                )
