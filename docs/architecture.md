# Architecture

## Goal

Give developers one evidence-backed interface for service health, component checks, and release history across services and servers. MCP is the AI-facing query interface; it is not the telemetry collector or a source of truth by itself.

## Components

```text
Application services                 CI/CD pipelines
  health/component checks              deployment lifecycle events
  Python adapter or custom adapter     POST /v1/deployments
             \                              /
              \                            /
               HTTPS push to collector API
                         |
                         v
               Collector API + store
          normalize, timestamp, dedupe, retain
                         |
                 REST query endpoints
                         |
                         v
                   MCP server
      list_services / get_service_briefing / list_deployments
                         |
                         v
          IDE, assistant, or operations agent
```

## Why services push observations

Services on separate hosts can make outbound HTTPS requests to the collector. This avoids opening an inbound management port on every service host. A deployment can instead run a local agent that reads a service's existing health endpoint and sends the normalized event.

Each observation identifies a service, environment, instance, timestamp, overall status, and component checks. The collector uses its receive time to detect stale heartbeats. A stale instance becomes `unknown`; a service aggregate is `down` if any current instance reports down, `degraded` if none are down and one is degraded, `healthy` if at least one is healthy, and otherwise `unknown`.

## Data sources

The starter accepts two event types:

1. **Health observations** from a service adapter, including database, cache, queue, or other component checks.
2. **Deployment events** from CI/CD, including start, success, failure, and rollback states with version, commit, actor, and pipeline link.

Logs, metrics, traces, Kubernetes events, and cloud provider status are future adapters. OpenTelemetry can be added as a standard telemetry input rather than making every service depend on this project's internal types.

## MCP surface

- `list_services(environment?)` returns aggregate service status.
- `get_service_briefing(service_name, environment)` returns per-instance health, component results, timestamps, and the latest releases.
- `list_deployments(service_name?, environment?, limit?)` returns release history.

The MCP tools are read-only. They should give an AI host evidence to summarize. A deployment close to an incident is a time relationship, not proof that the deployment caused it.

## Storage and scaling path

SQLite keeps the starter easy to run locally. `EventStore` is a small persistence boundary. A hosted deployment should replace it with PostgreSQL or a time-series/event store, add retention and tenant scoping, and place ingestion behind TLS and an identity-aware API gateway. For higher event volume, add a durable queue between ingestion and persistence.

## Security boundaries

- Use TLS for every network hop outside localhost.
- Set a long random `SERVICE_INTEL_API_TOKEN` for the starter; use per-service credentials and rotation in a shared deployment.
- Scope API credentials to a tenant and only to ingestion or read access as needed.
- Treat service summaries and component messages as untrusted input. Do not send secrets, customer data, or raw credentials in health events.
- Keep MCP read-only until authorization and approval are designed for any operational actions.

