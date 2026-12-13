from dataclasses import replace

from fastapi.testclient import TestClient

from intelligent_email_service.app import create_app
from intelligent_email_service.db import connect


def test_ollama_is_the_default_model_with_no_api_keys_saved(client):
    response = client.get("/settings/model")

    assert response.status_code == 200
    assert response.json() == {
        "provider": "ollama",
        "model": "qwen2.5:7b",
        "api_keys": {"anthropic": False, "openai": False},
    }


def test_active_model_is_kept_across_restarts(tmp_path, deps):
    path = str(tmp_path / "app.sqlite3")

    with TestClient(create_app(replace(deps, db=connect(path)))) as first:
        response = first.put(
            "/settings/model", json={"provider": "ollama", "model": "llama3.1:8b"}
        )
        assert response.status_code == 200
        assert response.json()["model"] == "llama3.1:8b"

    with TestClient(create_app(replace(deps, db=connect(path)))) as second:
        active = second.get("/settings/model").json()

    assert (active["provider"], active["model"]) == ("ollama", "llama3.1:8b")


def test_api_key_is_saved_to_the_keychain_and_never_returned_or_stored(
    client, keychain, deps
):
    response = client.put(
        "/settings/api-keys/anthropic", json={"api_key": "sk-ant-secret"}
    )

    assert response.status_code == 204
    assert response.content == b""
    assert keychain.entries == {"anthropic-api-key": "sk-ant-secret"}
    settings = client.get("/settings/model")
    assert settings.json()["api_keys"] == {"anthropic": True, "openai": False}
    assert "sk-ant-secret" not in settings.text
    assert not any("sk-ant-secret" in line for line in deps.db.iterdump())


def test_switching_to_a_paid_provider_needs_its_api_key_first(client):
    choice = {"provider": "openai", "model": "gpt-6-luna"}

    refused = client.put("/settings/model", json=choice)
    assert refused.status_code == 409
    assert client.get("/settings/model").json()["provider"] == "ollama"

    client.put("/settings/api-keys/openai", json={"api_key": "sk-openai"})
    accepted = client.put("/settings/model", json=choice)

    assert accepted.status_code == 200
    assert accepted.json()["provider"] == "openai"
    assert accepted.json()["model"] == "gpt-6-luna"


def test_unknown_provider_or_blank_model_is_rejected(client):
    assert (
        client.put(
            "/settings/model", json={"provider": "gemini", "model": "x"}
        ).status_code
        == 422
    )
    assert (
        client.put(
            "/settings/model", json={"provider": "ollama", "model": " "}
        ).status_code
        == 422
    )


def test_switching_models_does_not_reclassify_anything(client, deps, llm):
    with deps.db:
        deps.db.execute(
            "INSERT INTO conversations (id, topic, priority, first_sender,"
            " subject, snippet, first_received_at, latest_received_at,"
            " email_count, classified_at) VALUES ('c1', 'receipts', 'low',"
            " 'shop@example.com', 'Your order', 'Thanks',"
            " '2026-12-08T10:00:00+00:00', '2026-12-08T10:00:00+00:00', 1,"
            " '2026-12-09T12:00:00+00:00')"
        )
    before = client.get("/topics").json()

    client.put("/settings/model", json={"provider": "ollama", "model": "llama3.1:8b"})

    assert client.get("/topics").json() == before
    assert llm.calls == []


def test_api_keys_are_only_accepted_for_anthropic_and_openai(client):
    assert (
        client.put("/settings/api-keys/ollama", json={"api_key": "x"}).status_code
        == 404
    )
    assert (
        client.put("/settings/api-keys/openai", json={"api_key": ""}).status_code == 422
    )
