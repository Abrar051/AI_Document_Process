from datetime import datetime, timedelta, timezone

from backend.app.security.sessions import hash_session_token


def register(client, username="alice", password="correct-horse"):
    return client.post("/api/v1/auth/register", json={"username": username, "password": password})


def test_register_sets_http_only_session_cookie(anon_client):
    response = register(anon_client)

    assert response.status_code == 201
    assert response.json()["username"] == "alice"
    set_cookie = response.headers.get("set-cookie", "").lower()
    assert "di_session=" in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie
    assert "path=/" in set_cookie

    raw_token = anon_client.cookies.get("di_session")
    assert raw_token
    session = anon_client.app.state.store.database.sessions.find_one({})
    assert session is not None
    assert session["token_hash"] == hash_session_token(raw_token)
    assert session["token_hash"] != raw_token

    user = anon_client.app.state.store.database.users.find_one({"username_key": "alice"})
    assert user is not None
    assert user["password_hash"] != "correct-horse"
    assert user["password_hash"].startswith("$2")

    me = anon_client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["username"] == "alice"


def test_duplicate_username_is_case_insensitive(anon_client):
    assert register(anon_client, "alice").status_code == 201

    duplicate = register(anon_client, "Alice", "another-password")

    assert duplicate.status_code == 409


def test_login_unknown_user_and_wrong_password_have_same_message(anon_client):
    register(anon_client, "alice")
    anon_client.post("/api/v1/auth/logout")

    wrong_password = anon_client.post("/api/v1/auth/login", json={"username": "alice", "password": "wrong-password"})
    unknown_user = anon_client.post("/api/v1/auth/login", json={"username": "nobody", "password": "wrong-password"})

    assert wrong_password.status_code == 401
    assert unknown_user.status_code == 401
    assert wrong_password.json()["detail"] == unknown_user.json()["detail"]


def test_login_after_logout_works_and_logout_revokes_session(anon_client):
    register(anon_client, "alice")

    logout = anon_client.post("/api/v1/auth/logout")
    assert logout.status_code == 204
    assert anon_client.get("/api/v1/auth/me").status_code == 401
    assert anon_client.app.state.store.database.sessions.count_documents({}) == 0

    login = anon_client.post("/api/v1/auth/login", json={"username": "alice", "password": "correct-horse"})
    assert login.status_code == 200
    assert anon_client.get("/api/v1/auth/me").status_code == 200


def test_logout_without_cookie_is_idempotent(anon_client):
    response = anon_client.post("/api/v1/auth/logout")

    assert response.status_code == 204


def test_expired_session_is_rejected(anon_client):
    register(anon_client, "alice")
    anon_client.app.state.store.database.sessions.update_many(
        {},
        {"$set": {"expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)}},
    )

    response = anon_client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_invalid_registration_inputs_are_rejected(anon_client):
    short_password = register(anon_client, "alice", "short")
    long_password = register(anon_client, "bob", "a" * 73)
    bad_username = register(anon_client, "ab", "correct-horse")

    assert short_password.status_code == 422
    assert long_password.status_code == 422
    assert bad_username.status_code == 422


def test_health_stays_public(anon_client):
    response = anon_client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
