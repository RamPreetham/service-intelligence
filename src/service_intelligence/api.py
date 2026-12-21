"""HTTP ingestion and read API for service health and release context."""

import hmac
import os
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, Header, HTTPException, Query

from service_intelligence.contracts import (
    DeploymentEvent,
    ServiceObservation,
    ServiceStatus,
)
from service_intelligence.store import EventStore


DATABASE_PATH = os.getenv("SERVICE_INTEL_DATA_PATH", "./data/service-intelligence.db")
API_TOKEN = os.getenv("SERVICE_INTEL_API_TOKEN", "")
STALE_AFTER_SECONDS = int(os.getenv("SERVICE_INTEL_STALE_AFTER_SECONDS", "60"))
store = EventStore(DATABASE_PATH)
app = FastAPI(
    title="Service Intelligence API",
    version="0.1.0",
    description="Accept service health observations and CI/CD deployment events.",
)


def require_token(authorization: str | None) -> None:
    if not API_TOKEN:
        return
    expected = f"Bearer {API_TOKEN}"
    if authorization is None or not hmac.compare_digest(authorization, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing bearer token")


def _status_for(instances: list[dict[str, Any]]) -> ServiceStatus:
    statuses = [instance["status"] for instance in instances]
    if ServiceStatus.DOWN in statuses:
        return ServiceStatus.DOWN
    if ServiceStatus.DEGRADED in statuses:
        return ServiceStatus.DEGRADED
    if ServiceStatus.HEALTHY in statuses:
        return ServiceStatus.HEALTHY
    return ServiceStatus.UNKNOWN


def _snapshot(service_name: str, environment: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    now = datetime.now(UTC)
    instances: list[dict[str, Any]] = []
    for row in rows:
        received_at = datetime.fromisoformat(row["received_at"])
        age_seconds = max(0, int((now - received_at).total_seconds()))
        event = row["observation"]
        status = event["status"] if age_seconds <= STALE_AFTER_SECONDS else ServiceStatus.UNKNOWN
        instances.append(
            {
                "instance_id": row["instance_id"],
                "status": status,
                "reported_status": event["status"],
                "summary": event.get("summary"),
                "version": event.get("version"),
                "git_sha": event.get("git_sha"),
                "observed_at": event["observed_at"],
                "received_at": row["received_at"],
                "age_seconds": age_seconds,
                "components": event.get("components", []),
            }
        )
    return {
        "service_name": service_name,
        "environment": environment,
        "status": _status_for(instances),
        "instance_count": len(instances),
        "instances": instances,
        "generated_at": now.isoformat(),
        "stale_after_seconds": STALE_AFTER_SECONDS,
    }


def _group_instances(
    rows: list[dict[str, Any]],
    service_name: str | None = None,
    environment: str | None = None,
) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        if service_name is not None and row["service_name"] != service_name:
            continue
        if environment is not None and row["environment"] != environment:
            continue
        key = (row["service_name"], row["environment"])
        groups.setdefault(key, []).append(row)
    return [
        _snapshot(name, env, instances)
        for (name, env), instances in sorted(groups.items())
    ]


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/observations", status_code=202)
def ingest_observation(
    observation: ServiceObservation,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    require_token(authorization)
    inserted = store.record_observation(observation)
    return {"accepted": inserted, "observation_id": observation.observation_id}


@app.post("/v1/deployments", status_code=202)
def ingest_deployment(
    event: DeploymentEvent,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    require_token(authorization)
    inserted = store.record_deployment(event)
    return {"accepted": inserted, "event_id": event.event_id}


@app.get("/v1/services")
def list_services(
    environment: str | None = None,
    authorization: str | None = Header(default=None),
) -> dict[str, list[dict[str, Any]]]:
    require_token(authorization)
    return {"services": _group_instances(store.list_current_instances(), environment=environment)}


@app.get("/v1/services/{service_name}")
def get_service(
    service_name: str,
    environment: str = "production",
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    require_token(authorization)
    matches = _group_instances(
        store.list_current_instances(), service_name=service_name, environment=environment
    )
    if not matches:
        raise HTTPException(status_code=404, detail="Service has not reported an observation")
    service = matches[0]
    service["recent_deployments"] = store.list_deployments(
        service_name=service_name,
        environment=environment,
        limit=10,
    )
    service["evidence_note"] = (
        "This response contains observed status and release events. Timing association does not establish cause."
    )
    return service


@app.get("/v1/deployments")
def list_deployments(
    service_name: str | None = None,
    environment: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    authorization: str | None = Header(default=None),
) -> dict[str, list[dict[str, Any]]]:
    require_token(authorization)
    return {
        "deployments": store.list_deployments(
            service_name=service_name,
            environment=environment,
            limit=limit,
        )
    }

