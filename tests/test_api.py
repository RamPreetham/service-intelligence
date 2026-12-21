from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException

from service_intelligence import api
from service_intelligence.contracts import ServiceObservation, ServiceStatus
from service_intelligence.store import EventStore


def test_ingest_and_get_service_briefing(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(api, "store", EventStore(tmp_path / "api.db"))
    monkeypatch.setattr(api, "API_TOKEN", "test-token")
    observation = ServiceObservation(
        observation_id="api-observation-1",
        service_name="orders-api",
        environment="production",
        instance_id="orders-1",
        status=ServiceStatus.DEGRADED,
        summary="Database latency is elevated",
    )

    accepted = api.ingest_observation(observation, "Bearer test-token")
    briefing = api.get_service("orders-api", "production", "Bearer test-token")

    assert accepted == {"accepted": True, "observation_id": "api-observation-1"}
    assert briefing["status"] == ServiceStatus.DEGRADED
    assert briefing["instances"][0]["summary"] == "Database latency is elevated"
    assert briefing["recent_deployments"] == []


def test_api_rejects_missing_or_wrong_bearer_token(monkeypatch) -> None:
    monkeypatch.setattr(api, "API_TOKEN", "test-token")

    with pytest.raises(HTTPException) as missing:
        api.require_token(None)
    with pytest.raises(HTTPException) as wrong:
        api.require_token("Bearer incorrect")

    assert missing.value.status_code == 401
    assert wrong.value.status_code == 401


def test_stale_instance_is_unknown() -> None:
    received_at = (datetime.now(UTC) - timedelta(seconds=120)).isoformat()
    rows = [
        {
            "service_name": "billing-api",
            "environment": "production",
            "instance_id": "billing-1",
            "received_at": received_at,
            "observation": {
                "status": "healthy",
                "summary": None,
                "version": "1.0.0",
                "git_sha": None,
                "observed_at": received_at,
                "components": [],
            },
        }
    ]

    snapshot = api._snapshot("billing-api", "production", rows)

    assert snapshot["status"] == ServiceStatus.UNKNOWN
    assert snapshot["instances"][0]["reported_status"] == "healthy"
    assert snapshot["instances"][0]["status"] == ServiceStatus.UNKNOWN

