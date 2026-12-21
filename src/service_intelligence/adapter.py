"""Small dependency-light reporter that services can call from health checks."""

import json
import socket
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from service_intelligence.contracts import ComponentCheck, ServiceObservation, ServiceStatus


def overall_status(components: list[ComponentCheck]) -> ServiceStatus:
    statuses = {component.status for component in components}
    if ServiceStatus.DOWN in statuses:
        return ServiceStatus.DOWN
    if ServiceStatus.DEGRADED in statuses:
        return ServiceStatus.DEGRADED
    if ServiceStatus.HEALTHY in statuses:
        return ServiceStatus.HEALTHY
    return ServiceStatus.UNKNOWN


class ServiceReporter:
    """Report one health snapshot to a Service Intelligence collector."""

    def __init__(
        self,
        collector_url: str,
        service_name: str,
        environment: str = "production",
        instance_id: str | None = None,
        token: str | None = None,
        timeout_seconds: float = 5,
    ) -> None:
        self.collector_url = collector_url.rstrip("/")
        self.service_name = service_name
        self.environment = environment
        self.instance_id = instance_id or socket.gethostname()
        self.token = token
        self.timeout_seconds = timeout_seconds

    def report(
        self,
        components: list[ComponentCheck],
        summary: str | None = None,
        version: str | None = None,
        git_sha: str | None = None,
    ) -> str:
        observation = ServiceObservation(
            service_name=self.service_name,
            environment=self.environment,
            instance_id=self.instance_id,
            status=overall_status(components),
            components=components,
            summary=summary,
            version=version,
            git_sha=git_sha,
        )
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = Request(
            f"{self.collector_url}/v1/observations",
            data=observation.model_dump_json().encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                result = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError) as error:
            raise RuntimeError(f"Could not report service health: {error}") from error
        return str(result["observation_id"])

