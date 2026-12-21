import json

from service_intelligence import adapter
from service_intelligence.contracts import ComponentCheck, ServiceStatus


def test_overall_status_uses_worst_component() -> None:
    checks = [
        ComponentCheck(name="database", status=ServiceStatus.HEALTHY),
        ComponentCheck(name="queue", status=ServiceStatus.DEGRADED),
    ]

    assert adapter.overall_status(checks) == ServiceStatus.DEGRADED
    assert adapter.overall_status(
        checks + [ComponentCheck(name="cache", status=ServiceStatus.DOWN)]
    ) == ServiceStatus.DOWN


def test_empty_checks_are_unknown() -> None:
    assert adapter.overall_status([]) == ServiceStatus.UNKNOWN


def test_reporter_posts_normalized_observation(monkeypatch) -> None:
    captured = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self) -> bytes:
            return b'{"observation_id":"accepted-id"}'

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return Response()

    monkeypatch.setattr(adapter, "urlopen", fake_urlopen)
    reporter = adapter.ServiceReporter(
        collector_url="https://collector.example/",
        service_name="orders-api",
        environment="production",
        instance_id="orders-1",
        token="test-token",
        timeout_seconds=3,
    )

    result = reporter.report(
        [ComponentCheck(name="database", status=ServiceStatus.HEALTHY)],
        summary="Ready",
        version="1.2.3",
        git_sha="abc1234",
    )

    request = captured["request"]
    payload = json.loads(request.data)
    assert result == "accepted-id"
    assert request.full_url == "https://collector.example/v1/observations"
    assert request.get_header("Authorization") == "Bearer test-token"
    assert captured["timeout"] == 3
    assert payload["service_name"] == "orders-api"
    assert payload["status"] == "healthy"
    assert payload["components"][0]["name"] == "database"
    assert payload["git_sha"] == "abc1234"

