"""SQLite event store for the runnable local starter."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterator

from service_intelligence.contracts import DeploymentEvent, ServiceObservation


class EventStore:
    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        with self._connection() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS observations (
                    observation_id TEXT PRIMARY KEY,
                    service_name TEXT NOT NULL,
                    environment TEXT NOT NULL,
                    instance_id TEXT NOT NULL,
                    received_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS observations_lookup
                    ON observations(service_name, environment, received_at DESC);

                CREATE TABLE IF NOT EXISTS current_instances (
                    service_name TEXT NOT NULL,
                    environment TEXT NOT NULL,
                    instance_id TEXT NOT NULL,
                    received_at TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    PRIMARY KEY(service_name, environment, instance_id)
                );

                CREATE TABLE IF NOT EXISTS deployments (
                    event_id TEXT PRIMARY KEY,
                    service_name TEXT NOT NULL,
                    environment TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS deployments_lookup
                    ON deployments(service_name, environment, occurred_at DESC);
                """
            )

    def record_observation(self, observation: ServiceObservation) -> bool:
        received_at = datetime.now(UTC).isoformat()
        payload = observation.model_dump_json()
        with self._connection() as connection:
            cursor = connection.execute(
                """INSERT OR IGNORE INTO observations
                   (observation_id, service_name, environment, instance_id, received_at, payload)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    observation.observation_id,
                    observation.service_name,
                    observation.environment,
                    observation.instance_id,
                    received_at,
                    payload,
                ),
            )
            if cursor.rowcount == 0:
                return False
            connection.execute(
                """INSERT INTO current_instances
                   (service_name, environment, instance_id, received_at, payload)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(service_name, environment, instance_id) DO UPDATE SET
                     received_at = excluded.received_at,
                     payload = excluded.payload
                   WHERE excluded.received_at >= current_instances.received_at""",
                (
                    observation.service_name,
                    observation.environment,
                    observation.instance_id,
                    received_at,
                    payload,
                ),
            )
            return True

    def list_current_instances(self) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT service_name, environment, instance_id, received_at, payload
                   FROM current_instances
                   ORDER BY service_name, environment, instance_id"""
            ).fetchall()
        return [
            {
                "service_name": row["service_name"],
                "environment": row["environment"],
                "instance_id": row["instance_id"],
                "received_at": row["received_at"],
                "observation": json.loads(row["payload"]),
            }
            for row in rows
        ]

    def list_deployments(
        self,
        service_name: str | None = None,
        environment: str | None = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        filters: list[str] = []
        parameters: list[Any] = []
        if service_name is not None:
            filters.append("service_name = ?")
            parameters.append(service_name)
        if environment is not None:
            filters.append("environment = ?")
            parameters.append(environment)
        where_clause = f"WHERE {' AND '.join(filters)}" if filters else ""
        parameters.append(limit)
        with self._connection() as connection:
            rows = connection.execute(
                f"""SELECT payload FROM deployments {where_clause}
                    ORDER BY occurred_at DESC LIMIT ?""",
                parameters,
            ).fetchall()
        return [json.loads(row["payload"]) for row in rows]

    def record_deployment(self, event: DeploymentEvent) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                """INSERT OR IGNORE INTO deployments
                   (event_id, service_name, environment, occurred_at, payload)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    event.event_id,
                    event.service_name,
                    event.environment,
                    event.occurred_at.isoformat(),
                    event.model_dump_json(),
                ),
            )
            return cursor.rowcount > 0

