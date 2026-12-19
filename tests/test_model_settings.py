from fastapi.testclient import TestClient

from app.agent.model_gateway import ModelGateway
from app.main import agent, app


def test_frontend_can_switch_to_any_openai_compatible_relay():
    original_gateway = agent.model_gateway
    replacement = ModelGateway(
        api_key="original-key",
        base_url="https://ps.air-outer.com/v1",
        model="deepseek-v4.1-flash",
        api_mode="responses",
        default_headers={"originator": "codex_cli_rs"},
    )
    agent.model_gateway = replacement

    try:
        with TestClient(app) as client:
            saved = client.put(
                "/api/settings/model",
                json={
                    "base_url": "https://relay.example.com/v1",
                    "model": "custom-model",
                    "api_mode": "chat_completions",
                    "api_key": "new-key",
                },
            )
            settings = client.get("/api/settings/model")
    finally:
        agent.model_gateway = original_gateway

    assert saved.status_code == 200
    assert saved.json() == {"ok": True, "has_api_key": True}
    assert settings.status_code == 200
    assert settings.json() == {
        "base_url": "https://relay.example.com/v1",
        "model": "custom-model",
        "api_mode": "chat_completions",
        "has_api_key": True,
    }
    assert replacement._client is None
    assert replacement._default_headers == {}


def test_switching_relay_requires_a_new_key_when_none_is_available():
    original_gateway = agent.model_gateway
    replacement = ModelGateway(
        api_key="",
        base_url="https://relay-a.example.com/v1",
        model="model-a",
        api_mode="auto",
    )
    agent.model_gateway = replacement

    try:
        with TestClient(app) as client:
            response = client.put(
                "/api/settings/model",
                json={
                    "base_url": "https://relay-b.example.com/v1",
                    "model": "model-b",
                    "api_mode": "auto",
                    "api_key": "",
                },
            )
    finally:
        agent.model_gateway = original_gateway

    assert response.status_code == 422
    assert "密钥" in response.json()["detail"]
