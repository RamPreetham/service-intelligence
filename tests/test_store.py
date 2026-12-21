from service_intelligence.contracts import (
    DeploymentEvent,
    DeploymentStatus,
    ServiceObservation,
    ServiceStatus,
)
from service_intelligence.store import EventStore


def test_observations_are_deduplicated_and_current_state_is_kept(tmp_path) -> None:
    store = EventStore(tmp_path / "events.db")
    observation = ServiceObservation(
        observation_id="observation-1",
        service_name="checkout-api",
        environment="production",
        instance_id="checkout-1",
        status=ServiceStatus.DEGRADED,
        summary="Queue is lagging",
    )

    assert store.record_observation(observation) is True
    assert store.record_observation(observation) is False

    current = store.list_current_instances()
    assert len(current) == 1
    assert current[0]["service_name"] == "checkout-api"
    assert current[0]["observation"]["status"] == "degraded"


def test_deployments_can_be_filtered_by_service_and_environment(tmp_path) -> None:
    store = EventStore(tmp_path / "events.db")
    store.record_deployment(
        DeploymentEvent(
            event_id="deploy-1",
            service_name="checkout-api",
            environment="production",
            status=DeploymentStatus.SUCCEEDED,
            version="2.0.0",
        )
    )
    store.record_deployment(
        DeploymentEvent(
            event_id="deploy-2",
            service_name="checkout-api",
            environment="staging",
            status=DeploymentStatus.FAILED,
            version="2.1.0-rc1",
        )
    )

    production = store.list_deployments("checkout-api", "production")
    all_events = store.list_deployments(service_name="checkout-api", limit=20)

    assert [event["event_id"] for event in production] == ["deploy-1"]
    assert len(all_events) == 2

