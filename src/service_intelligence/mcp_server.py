"""Read-only MCP tools over the collector's HTTP API."""

import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen

from mcp.server import MCPServer


API_URL = os.getenv("SERVICE_INTEL_API_URL", "http://127.0.0.1:8080").rstrip("/")
API_TOKEN = os.getenv("SERVICE_INTEL_API_TOKEN", "")
server = MCPServer(
    "service-intelligence",
    version="0.1.0",
    instructions=(
        "Read current service health and deployment history from the configured collector. "
        "Report evidence and timestamps. Do not present a nearby deployment as proven cause."
    ),
)


def _get_json(path: str, query: dict[str, Any] | None = None) -> dict[str, Any]:
    url = f"{API_URL}{path}"
    if query:
        url = f"{url}?{urlencode(query)}"
    headers = {"Accept": "application/json"}
    if API_TOKEN:
        headers["Authorization"] = f"Bearer {API_TOKEN}"
    request = Request(url, headers=headers, method="GET")
    try:
        with urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Collector returned HTTP {error.code}: {detail}") from error
    except (URLError, TimeoutError) as error:
        raise RuntimeError(f"Could not reach Service Intelligence API: {error}") from error


def _format(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, sort_keys=True)


@server.tool()
def list_services(environment: str | None = None) -> str:
    """List known services and their current aggregate health status."""
    query = {"environment": environment} if environment else None
    return _format(_get_json("/v1/services", query))


@server.tool()
def get_service_briefing(service_name: str, environment: str = "production") -> str:
    """Get service and per-instance status, component checks, and recent releases."""
    path = f"/v1/services/{quote(service_name, safe='')}"
    return _format(_get_json(path, {"environment": environment}))


@server.tool()
def list_deployments(
    service_name: str | None = None,
    environment: str | None = None,
    limit: int = 20,
) -> str:
    """List recent CI/CD deployment events, optionally filtered by service/environment."""
    query: dict[str, Any] = {"limit": max(1, min(limit, 100))}
    if service_name:
        query["service_name"] = service_name
    if environment:
        query["environment"] = environment
    return _format(_get_json("/v1/deployments", query))


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()

