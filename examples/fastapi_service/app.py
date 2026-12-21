"""Example service with readiness checks and a periodic reporter adapter."""

import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress
from typing import AsyncIterator

from fastapi import FastAPI

from service_intelligence.adapter import ServiceReporter
from service_intelligence.contracts import ComponentCheck, ServiceStatus


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("sample-service")
DATABASE_STATUS = ServiceStatus(os.getenv("SAMPLE_DATABASE_MODE", "healthy").lower())
SERVICE_VERSION = os.getenv("SERVICE_VERSION", "0.1.0")
GIT_SHA = os.getenv("GIT_SHA")


def current_checks() -> list[ComponentCheck]:
    return [
        ComponentCheck(
            name="database",
            status=DATABASE_STATUS,
            message="Configured database probe result for this sample service.",
        ),
        ComponentCheck(name="cache", status=ServiceStatus.HEALTHY),
    ]


def check_status(checks: list[ComponentCheck]) -> ServiceStatus:
    if any(check.status == ServiceStatus.DOWN for check in checks):
        return ServiceStatus.DOWN
    if any(check.status == ServiceStatus.DEGRADED for check in checks):
        return ServiceStatus.DEGRADED
    return ServiceStatus.HEALTHY


async def publish_heartbeats(reporter: ServiceReporter) -> None:
    while True:
        checks = current_checks()
        try:
            await asyncio.to_thread(
                reporter.report,
                checks,
                f"Readiness checks report {check_status(checks).value}.",
                SERVICE_VERSION,
                GIT_SHA,
            )
        except Exception:
            logger.exception("Unable to send health observation to collector")
        await asyncio.sleep(15)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    collector_url = os.getenv("SERVICE_INTEL_API_URL")
    heartbeat_task: asyncio.Task[None] | None = None
    if collector_url:
        reporter = ServiceReporter(
            collector_url=collector_url,
            service_name=os.getenv("SERVICE_NAME", "sample-api"),
            environment=os.getenv("SERVICE_ENVIRONMENT", "development"),
            instance_id=os.getenv("SERVICE_INSTANCE_ID"),
            token=os.getenv("SERVICE_INTEL_API_TOKEN"),
        )
        heartbeat_task = asyncio.create_task(publish_heartbeats(reporter))
    yield
    if heartbeat_task:
        heartbeat_task.cancel()
        with suppress(asyncio.CancelledError):
            await heartbeat_task


app = FastAPI(title="Sample service", version=SERVICE_VERSION, lifespan=lifespan)


@app.get("/health/live")
def liveness() -> dict[str, str]:
    return {"status": "healthy"}


@app.get("/health/ready")
def readiness() -> dict[str, object]:
    checks = current_checks()
    return {
        "status": check_status(checks),
        "components": [check.model_dump(mode="json") for check in checks],
    }


@app.get("/")
def home() -> dict[str, str]:
    return {"service": os.getenv("SERVICE_NAME", "sample-api"), "version": SERVICE_VERSION}

