"""Versioned wire contracts shared by adapters and the collector API."""

from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(UTC)


class ServiceStatus(StrEnum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    DOWN = "down"
    UNKNOWN = "unknown"


class DeploymentStatus(StrEnum):
    STARTED = "started"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


class ComponentCheck(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    status: ServiceStatus
    message: str | None = Field(default=None, max_length=500)


class ServiceObservation(BaseModel):
    observation_id: str = Field(default_factory=lambda: str(uuid4()))
    service_name: str = Field(min_length=1, max_length=160)
    environment: str = Field(default="production", min_length=1, max_length=80)
    instance_id: str = Field(min_length=1, max_length=160)
    observed_at: datetime = Field(default_factory=utc_now)
    status: ServiceStatus
    summary: str | None = Field(default=None, max_length=500)
    version: str | None = Field(default=None, max_length=160)
    git_sha: str | None = Field(default=None, max_length=80)
    components: list[ComponentCheck] = Field(default_factory=list, max_length=100)


class DeploymentEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    service_name: str = Field(min_length=1, max_length=160)
    environment: str = Field(default="production", min_length=1, max_length=80)
    status: DeploymentStatus
    version: str = Field(min_length=1, max_length=160)
    git_sha: str | None = Field(default=None, max_length=80)
    pipeline_url: str | None = Field(default=None, max_length=1000)
    triggered_by: str | None = Field(default=None, max_length=160)
    occurred_at: datetime = Field(default_factory=utc_now)

