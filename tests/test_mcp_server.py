import json

from service_intelligence import mcp_server


def test_service_briefing_escapes_service_name(monkeypatch) -> None:
    captured = {}

    def fake_get_json(path, query):
        captured["path"] = path
        captured["query"] = query
        return {"service_name": "orders/api", "status": "healthy"}

    monkeypatch.setattr(mcp_server, "_get_json", fake_get_json)

    result = json.loads(mcp_server.get_service_briefing("orders/api", "production"))

    assert captured["path"] == "/v1/services/orders%2Fapi"
    assert captured["query"] == {"environment": "production"}
    assert result["status"] == "healthy"


def test_deployment_limit_is_bounded(monkeypatch) -> None:
    captured = {}

    def fake_get_json(path, query):
        captured["path"] = path
        captured["query"] = query
        return {"deployments": []}

    monkeypatch.setattr(mcp_server, "_get_json", fake_get_json)

    result = mcp_server.list_deployments(limit=1000)

    assert captured["path"] == "/v1/deployments"
    assert captured["query"] == {"limit": 100}
    assert result == '{\n  "deployments": []\n}'

