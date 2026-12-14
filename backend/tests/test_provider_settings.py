from backend.tests.conftest import login, logout, register


def save_own_key(client, key="sk-user-abcd1234", base_url="https://api.deepseek.com"):
    return client.put(
        "/api/v1/settings/providers",
        json={
            "mode": "own",
            "provider": "deepseek",
            "providers": {
                "deepseek": {
                    "api_key": key,
                    "model": "deepseek-chat",
                    "base_url": base_url,
                }
            },
        },
    )


def test_defaults_are_builtin_and_do_not_expose_keys(client):
    response = client.get("/api/v1/settings/providers")

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "builtin"
    assert body["provider"] is None
    assert body["builtin"]["available"] is True
    assert body["builtin"]["provider"] == "deepseek"
    assert body["builtin"]["daily_limit"] == 1000
    assert body["builtin"]["usage"]["daily_used"] == 0
    assert body["providers"]["deepseek"]["api_key_configured"] is False
    assert body["providers"]["groq"]["api_key_configured"] is False
    assert body["providers"]["ollama"]["api_key_configured"] is False


def test_settings_require_authentication(anon_client):
    assert anon_client.get("/api/v1/settings/providers").status_code == 401
    assert anon_client.put("/api/v1/settings/providers", json={"mode": "builtin"}).status_code == 401


def test_own_key_is_encrypted_masked_and_persisted(client):
    response = save_own_key(client)

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "own"
    assert body["provider"] == "deepseek"
    assert body["providers"]["deepseek"]["api_key_configured"] is True
    assert body["providers"]["deepseek"]["api_key_hint"] == "…1234"
    assert "sk-user-abcd1234" not in response.text
    assert "sk-test-builtin-1234" not in response.text

    user_id = client.get("/api/v1/auth/me").json()["id"]
    document = client.app.state.store.database.provider_settings.find_one({"user_id": user_id})
    assert document is not None
    entry = document["providers"]["deepseek"]
    assert entry["encrypted_api_key"] != "sk-user-abcd1234"
    assert "sk-user-abcd1234" not in str(document)
    assert client.app.state.cipher.decrypt(entry["encrypted_api_key"]) == "sk-user-abcd1234"


def test_omitted_key_keeps_the_existing_key(client):
    assert save_own_key(client).status_code == 200

    response = client.put(
        "/api/v1/settings/providers",
        json={
            "mode": "own",
            "provider": "deepseek",
            "providers": {"deepseek": {"model": "deepseek-chat"}},
        },
    )

    assert response.status_code == 200
    assert response.json()["providers"]["deepseek"]["api_key_configured"] is True


def test_empty_key_clears_the_saved_key(client):
    assert save_own_key(client).status_code == 200

    response = client.put(
        "/api/v1/settings/providers",
        json={
            "mode": "builtin",
            "providers": {"deepseek": {"api_key": ""}},
        },
    )

    assert response.status_code == 200
    assert response.json()["mode"] == "builtin"
    assert response.json()["providers"]["deepseek"]["api_key_configured"] is False


def test_own_mode_without_key_uses_platform_fallback(client):
    response = client.put(
        "/api/v1/settings/providers",
        json={"mode": "own", "provider": "deepseek"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "own"
    assert body["provider"] == "deepseek"
    assert body["providers"]["deepseek"]["api_key_configured"] is False


def test_own_mode_without_key_is_rejected_when_platform_key_is_missing(client):
    client.app.state.settings.deepseek_api_key = None

    response = client.put(
        "/api/v1/settings/providers",
        json={"mode": "own", "provider": "deepseek"},
    )

    assert response.status_code == 422


def test_invalid_mode_provider_and_base_url_are_rejected(client):
    assert client.put("/api/v1/settings/providers", json={"mode": "nope"}).status_code == 422
    assert client.put("/api/v1/settings/providers", json={"mode": "own", "provider": "unknown"}).status_code == 422
    assert save_own_key(client, base_url="ftp://invalid").status_code == 422


def test_provider_settings_are_per_user(client):
    assert save_own_key(client).status_code == 200

    logout(client)
    register(client, "bob")

    bob_settings = client.get("/api/v1/settings/providers").json()
    assert bob_settings["mode"] == "builtin"
    assert bob_settings["providers"]["deepseek"]["api_key_configured"] is False

    logout(client)
    login(client, "alice")

    alice_settings = client.get("/api/v1/settings/providers").json()
    assert alice_settings["mode"] == "own"
    assert alice_settings["providers"]["deepseek"]["api_key_configured"] is True


def test_builtin_usage_is_reported(client):
    user_id = client.get("/api/v1/auth/me").json()["id"]
    client.app.state.rate_limiter.reserve_builtin(user_id)

    usage = client.get("/api/v1/settings/providers").json()["builtin"]["usage"]

    assert usage["daily_used"] == 1
    assert usage["daily_remaining"] == 999
