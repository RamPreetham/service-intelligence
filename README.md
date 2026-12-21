# Service Intelligence

An open-source starter for collecting service health and CI/CD release events, then exposing the combined context through read-only MCP tools.

It contains a reusable Python reporter, a sample FastAPI service, a local collector API, SQLite storage, and an MCP server. The MCP layer lets an AI host answer questions from service-provided evidence; it does not monitor services or infer facts that were never reported.

## Architecture

```text
Service adapters + CI/CD events -> Collector API -> Event store -> MCP tools -> AI host
```

Services push outbound HTTPS observations to the collector. CI/CD pipelines send release lifecycle events. The MCP server reads from the collector and makes current status, component checks, and deployment history available to IDEs and assistant applications.

See [docs/architecture.md](docs/architecture.md) for the component design and scaling path.

## Quick start

Requirements: Python 3.11 or newer.

```powershell
cd service-intelligence
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
$env:SERVICE_INTEL_API_TOKEN = "local-dev-token-change-me"
uvicorn service_intelligence.api:app --reload --port 8080
```

The collector API is available at `http://127.0.0.1:8080`; its interactive API docs are at `/docs`. Data is stored in `./data/service-intelligence.db` by default. `/healthz` is the process liveness endpoint.

In a second terminal, activate the same environment and run the example service:

```powershell
$env:SERVICE_INTEL_API_URL = "http://127.0.0.1:8080"
$env:SERVICE_INTEL_API_TOKEN = "local-dev-token-change-me"
$env:SERVICE_NAME = "checkout-api"
$env:SERVICE_ENVIRONMENT = "development"
$env:SERVICE_INSTANCE_ID = "checkout-local-1"
uvicorn examples.fastapi_service.app:app --port 8001
```

The sample reports component health every 15 seconds. Set `SAMPLE_DATABASE_MODE` to `degraded` or `down` before starting it to see how component status is reflected.

## Integrate a service

Install this project into the service environment, create a `ServiceReporter`, and call `report` periodically from the service's health-check loop:

```python
from service_intelligence.adapter import ServiceReporter
from service_intelligence.contracts import ComponentCheck, ServiceStatus

reporter = ServiceReporter(
    collector_url="https://monitoring.example.com",
    service_name="orders-api",
    environment="production",
    instance_id="orders-api-pod-7f9d",
    token="read-this-from-a-secret-manager",
)

reporter.report(
    components=[
        ComponentCheck(name="database", status=ServiceStatus.HEALTHY),
        ComponentCheck(name="queue", status=ServiceStatus.DEGRADED, message="High lag"),
    ],
    summary="Queue lag is above the normal range.",
    version="2.4.1",
    git_sha="abc1234",
)
```

For a service with an existing health endpoint, write a small adapter that maps its response into `ComponentCheck` objects. Keep the transport and contract separate from your framework's internals.

## Record production releases

Configure `SERVICE_INTEL_API_URL` as a GitHub Actions repository variable and `SERVICE_INTEL_API_TOKEN` as a secret. Copy [examples/github_actions/deployment_event.yml](examples/github_actions/deployment_event.yml) into the target repository and adjust its service name and deployment job. Send events for `started`, `succeeded`, `failed`, and `rolled_back` states.

The collector preserves release versions, commit SHAs, pipeline URLs, trigger identity, status, and time so a service incident can be reviewed against recent changes.

## Connect an MCP host

Start the MCP server with the same API URL and token:

```powershell
$env:SERVICE_INTEL_API_URL = "http://127.0.0.1:8080"
$env:SERVICE_INTEL_API_TOKEN = "local-dev-token-change-me"
service-intelligence-mcp
```

Register it as a local stdio MCP server in your host. For a JSON configuration that launches the project environment directly, replace the path with the absolute path to your cloned repository:

```json
{
  "mcpServers": {
    "service-intelligence": {
      "command": "C:\\path\\to\\service-intelligence\\.venv\\Scripts\\service-intelligence-mcp.exe",
      "env": {
        "SERVICE_INTEL_API_URL": "http://127.0.0.1:8080",
        "SERVICE_INTEL_API_TOKEN": "local-dev-token-change-me"
      }
    }
  }
}
```

The MCP server exposes `list_services`, `get_service_briefing`, and `list_deployments`. It is read-only.

## Run tests

Install the test extra and run the suite:

```powershell
python -m pip install -e ".[test]"
python -m pytest
```

The GitHub Actions test workflow runs on pushes to `main`, pull requests, and manual dispatch. Each Python version produces a JUnit XML report attached to its workflow run as a `test-results-python-*` artifact.

## HTTP endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/healthz` | Collector liveness |
| `POST` | `/v1/observations` | Ingest a service health snapshot |
| `POST` | `/v1/deployments` | Ingest a CI/CD release event |
| `GET` | `/v1/services` | List current service status |
| `GET` | `/v1/services/{service_name}` | Service status, components, and recent releases |
| `GET` | `/v1/deployments` | Query deployment history |

## Project status

This is an early starter. It demonstrates the contract and integration path; it is not yet a hosted monitoring product. The first production work should add PostgreSQL, tenant-aware service credentials, retention controls, metrics/logs/traces adapters, and deployment-specific authorization.

## License

MIT. See [LICENSE](LICENSE).

