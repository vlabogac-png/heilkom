"""Prometheus metrics helpers."""

from __future__ import annotations

import os

try:
    from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
except ModuleNotFoundError:
    CONTENT_TYPE_LATEST = "text/plain; version=0.0.4"

    class _NoopMetric:
        def __init__(self, metric_name: str) -> None:
            self.metric_name = metric_name
            self.value = 0.0

        def labels(self, **_labels: str) -> "_NoopMetric":
            return self

        def inc(self, amount: float = 1.0) -> None:
            self.value += amount

        def observe(self, amount: float) -> None:
            self.value += amount

        def set(self, amount: float) -> None:
            self.value = amount

    def Counter(name: str, *_args: object, namespace: str = "", **_kwargs: object) -> _NoopMetric:  # type: ignore[misc]
        metric_name = f"{namespace}_{name}" if namespace else name
        return _NoopMetric(metric_name)

    def Histogram(name: str, *_args: object, namespace: str = "", **_kwargs: object) -> _NoopMetric:  # type: ignore[misc]
        metric_name = f"{namespace}_{name}" if namespace else name
        return _NoopMetric(metric_name)

    def Gauge(name: str, *_args: object, namespace: str = "", **_kwargs: object) -> _NoopMetric:  # type: ignore[misc]
        metric_name = f"{namespace}_{name}" if namespace else name
        return _NoopMetric(metric_name)

    def generate_latest() -> bytes:  # type: ignore[misc]
        return b""


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    normalized = raw.strip().lower()
    if normalized == "":
        return default
    return normalized in {"1", "true", "yes", "on"}


_NAMESPACE = (os.getenv("HEILKOM_METRICS_NAMESPACE", "heilkom") or "heilkom").strip() or "heilkom"

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total number of HTTP requests",
    labelnames=("method", "path", "status"),
    namespace=_NAMESPACE,
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    labelnames=("method", "path"),
    namespace=_NAMESPACE,
)

WS_CONNECTIONS = Gauge(
    "ws_connections",
    "Active WebSocket connections",
    namespace=_NAMESPACE,
)

WS_EVENTS_TOTAL = Counter(
    "ws_events_total",
    "WebSocket events by direction and type",
    labelnames=("direction", "type"),
    namespace=_NAMESPACE,
)


def enabled() -> bool:
    return _env_bool("HEILKOM_METRICS_ENABLED", False)


def observe_http_request(method: str, path: str, status: int, duration_seconds: float) -> None:
    if not enabled():
        return
    method_label = (method or "UNKNOWN").upper()
    path_label = path or "unknown"
    status_label = str(status)
    HTTP_REQUESTS_TOTAL.labels(method=method_label, path=path_label, status=status_label).inc()
    HTTP_REQUEST_DURATION_SECONDS.labels(method=method_label, path=path_label).observe(
        max(0.0, duration_seconds)
    )


def set_ws_connections(count: int) -> None:
    if not enabled():
        return
    WS_CONNECTIONS.set(max(0, int(count)))


def observe_ws_event(direction: str, event_type: str) -> None:
    if not enabled():
        return
    direction_label = direction if direction in {"send", "recv"} else "unknown"
    event_label = (event_type or "unknown").strip()[:64] or "unknown"
    WS_EVENTS_TOTAL.labels(direction=direction_label, type=event_label).inc()


def render_metrics() -> tuple[bytes, str]:
    payload = generate_latest()
    if not payload:
        fallback_lines = [
            f"# HELP {HTTP_REQUESTS_TOTAL.metric_name} Total number of HTTP requests",  # type: ignore[attr-defined]
            f"# TYPE {HTTP_REQUESTS_TOTAL.metric_name} counter",  # type: ignore[attr-defined]
            f"{HTTP_REQUESTS_TOTAL.metric_name} {getattr(HTTP_REQUESTS_TOTAL, 'value', 0.0)}",  # type: ignore[attr-defined]
            f"# HELP {WS_CONNECTIONS.metric_name} Active WebSocket connections",  # type: ignore[attr-defined]
            f"# TYPE {WS_CONNECTIONS.metric_name} gauge",  # type: ignore[attr-defined]
            f"{WS_CONNECTIONS.metric_name} {getattr(WS_CONNECTIONS, 'value', 0.0)}",  # type: ignore[attr-defined]
        ]
        payload = ("\n".join(fallback_lines) + "\n").encode("utf-8")
    return payload, CONTENT_TYPE_LATEST
