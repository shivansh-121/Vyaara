"""Prometheus request metrics for API observability."""

from prometheus_client import Counter, Gauge, Histogram

REQUEST_COUNT = Counter(
    "vyaara_http_requests_total",
    "HTTP requests handled",
    ["method", "route", "status"],
)
REQUEST_LATENCY = Histogram(
    "vyaara_http_request_duration_seconds",
    "HTTP request duration",
    ["method", "route"],
)
ACTIVE_REQUESTS = Gauge(
    "vyaara_http_requests_in_progress",
    "HTTP requests currently in progress",
)


def record_request(method: str, route: str, status_code: int, duration_seconds: float) -> None:
    REQUEST_COUNT.labels(method=method, route=route, status=str(status_code)).inc()
    REQUEST_LATENCY.labels(method=method, route=route).observe(duration_seconds)
