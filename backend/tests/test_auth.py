"""Authentication tests: registration, login, session, logout and token checks."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token, verify_password
from app.models.user import User
from tests.helpers import (
    API_PREFIX,
    DEFAULT_PASSWORD,
    auth_cookie_header,
    create_user,
    login_user,
    register_user,
)

AUTH = f"{API_PREFIX}/auth"


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def test_register_creates_user_sets_httponly_cookie_and_logs_in(
    client: TestClient, db_session: Session
) -> None:
    response = register_user(client)

    assert response.status_code == 201
    body = response.json()
    assert set(body.keys()) == {"user"}
    user = body["user"]
    assert user["email"] == "ada@example.com"
    assert user["name"] == "Ada Lovelace"
    uuid.UUID(user["id"])
    assert "password" not in response.text
    assert "password_hash" not in response.text

    set_cookie = response.headers.get("set-cookie", "")
    lowered = set_cookie.lower()
    assert f"{get_settings().cookie_name}=" in set_cookie
    assert "httponly" in lowered
    assert "samesite=lax" in lowered
    assert "path=/" in lowered

    # The cookie from registration works for protected calls.
    me = client.get(f"{AUTH}/me")
    assert me.status_code == 200
    assert me.json()["id"] == user["id"]


def test_register_hashes_password_with_argon2id(client: TestClient, db_session: Session) -> None:
    register_user(client, password="Sup3r-Secret-Password")

    stored = db_session.scalar(select(User).where(User.email == "ada@example.com"))
    assert stored is not None
    assert stored.password_hash != "Sup3r-Secret-Password"
    assert stored.password_hash.startswith("$argon2id$")
    assert verify_password("Sup3r-Secret-Password", stored.password_hash)
    assert not verify_password("wrong-password", stored.password_hash)


def test_same_password_gets_different_salts(client: TestClient, db_session: Session) -> None:
    register_user(client, email="one@example.com")
    client.cookies.clear()
    register_user(client, email="two@example.com")

    hashes = list(db_session.scalars(select(User.password_hash)))
    assert len(hashes) == 2
    assert hashes[0] != hashes[1]


def test_register_token_contains_expected_claims(client: TestClient) -> None:
    response = register_user(client)
    token = client.cookies.get(get_settings().cookie_name)
    assert token

    settings = get_settings()
    payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    assert payload["sub"] == response.json()["user"]["id"]
    assert payload["type"] == "access"
    assert payload["exp"] > payload["iat"]


def test_register_normalizes_email(client: TestClient) -> None:
    response = register_user(client, email="Ada@Example.COM")
    assert response.status_code == 201
    assert response.json()["user"]["email"] == "ada@example.com"


def test_register_duplicate_email_returns_conflict(client: TestClient, db_session: Session) -> None:
    assert register_user(client).status_code == 201
    client.cookies.clear()

    duplicate = register_user(client, email="ADA@example.com")
    assert duplicate.status_code == 409
    body = duplicate.json()
    assert body["error"]["code"] == "conflict"
    assert "request_id" in body
    assert db_session.scalar(select(func.count()).select_from(User)) == 1


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"email": "not-an-email", "name": "Ada", "password": DEFAULT_PASSWORD}, "email"),
        ({"email": "ada@example.com", "name": "Ada", "password": "short"}, "password"),
        ({"email": "ada@example.com", "name": "Ada", "password": "x" * 129}, "password"),
        ({"email": "ada@example.com", "name": "   ", "password": DEFAULT_PASSWORD}, "name"),
        ({"email": "ada@example.com", "password": DEFAULT_PASSWORD}, "name"),
        ({"email": "ada@example.com", "name": "x" * 101, "password": DEFAULT_PASSWORD}, "name"),
    ],
)
def test_register_rejects_invalid_input(
    client: TestClient, db_session: Session, payload: dict, field: str
) -> None:
    response = client.post(f"{AUTH}/register", json=payload)

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_failed"
    assert body["error"]["details"]
    assert any(detail["field"] == field for detail in body["error"]["details"])
    assert "request_id" in body
    assert db_session.scalar(select(func.count()).select_from(User)) == 0


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------


def test_login_sets_cookie_and_returns_user(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session)

    response = login_user(client, email="ADA@Example.com")

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["id"] == str(user.id)
    assert "password_hash" not in response.text
    assert "httponly" in response.headers.get("set-cookie", "").lower()
    assert client.get(f"{AUTH}/me").json()["id"] == str(user.id)


def test_login_with_wrong_password_returns_401(client: TestClient, db_session: Session) -> None:
    create_user(db_session)

    response = login_user(client, password="Wrong-Password-99")

    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"] == "authentication_failed"
    assert body["error"]["message"] == "Invalid email or password."
    assert "set-cookie" not in response.headers
    assert client.get(f"{AUTH}/me").status_code == 401


def test_login_with_unknown_email_returns_same_401(client: TestClient) -> None:
    response = login_user(client, email="nobody@example.com")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_failed"
    # Same message as a wrong password, so emails cannot be enumerated.
    assert response.json()["error"]["message"] == "Invalid email or password."
    assert "set-cookie" not in response.headers


def test_login_rejects_invalid_payload(client: TestClient) -> None:
    response = client.post(f"{AUTH}/login", json={"email": "bad", "password": ""})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_failed"


# ---------------------------------------------------------------------------
# Current user and token validation
# ---------------------------------------------------------------------------


def test_me_returns_current_user(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session)
    token = create_access_token(user.id)

    response = client.get(f"{AUTH}/me", headers=auth_cookie_header(token))

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(user.id)
    assert body["email"] == "ada@example.com"
    assert body["name"] == "Ada Lovelace"
    assert "password_hash" not in body


def test_me_without_cookie_returns_401(client: TestClient) -> None:
    response = client.get(f"{AUTH}/me")
    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"] == "authentication_failed"
    assert "request_id" in body


def test_me_with_garbage_token_returns_401(client: TestClient) -> None:
    response = client.get(f"{AUTH}/me", headers=auth_cookie_header("not-a-jwt"))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_failed"


def test_me_with_tampered_token_returns_401(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session)
    header, payload, signature = create_access_token(user.id).split(".")
    replacement = "A" if signature[0] != "A" else "B"
    tampered = f"{header}.{payload}.{replacement}{signature[1:]}"

    response = client.get(f"{AUTH}/me", headers=auth_cookie_header(tampered))

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_failed"


def test_me_with_token_signed_by_other_secret_returns_401(
    client: TestClient, db_session: Session
) -> None:
    user = create_user(db_session)
    now = datetime.now(timezone.utc)
    forged = jwt.encode(
        {
            "sub": str(user.id),
            "type": "access",
            "iat": now,
            "exp": now + timedelta(minutes=30),
        },
        "a-different-secret-that-is-not-ours-0123456789",
        algorithm="HS256",
    )

    response = client.get(f"{AUTH}/me", headers=auth_cookie_header(forged))

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_failed"


def test_me_with_expired_token_returns_401(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session)
    expired = create_access_token(user.id, expires_delta=timedelta(seconds=-5))

    response = client.get(f"{AUTH}/me", headers=auth_cookie_header(expired))

    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"] == "token_expired"
    assert "expired" in body["error"]["message"].lower()


def test_me_with_token_for_unknown_user_returns_401(client: TestClient) -> None:
    token = create_access_token(uuid.uuid4())
    response = client.get(f"{AUTH}/me", headers=auth_cookie_header(token))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_failed"


def test_me_rejects_token_without_expiry(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session)
    settings = get_settings()
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": str(user.id), "type": "access", "iat": now},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )

    response = client.get(f"{AUTH}/me", headers=auth_cookie_header(token))
    assert response.status_code == 401


def test_me_rejects_token_with_non_access_type(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session)
    settings = get_settings()
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": str(user.id),
            "type": "refresh",
            "iat": now,
            "exp": now + timedelta(minutes=30),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )

    response = client.get(f"{AUTH}/me", headers=auth_cookie_header(token))
    assert response.status_code == 401


def test_me_rejects_token_with_bad_subject(client: TestClient) -> None:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": "not-a-uuid",
            "type": "access",
            "iat": now,
            "exp": now + timedelta(minutes=30),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )

    response = client.get(f"{AUTH}/me", headers=auth_cookie_header(token))
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# Logout
# ---------------------------------------------------------------------------


def test_logout_clears_cookie_and_ends_session(client: TestClient) -> None:
    assert register_user(client).status_code == 201
    assert client.get(f"{AUTH}/me").status_code == 200

    response = client.post(f"{AUTH}/logout")

    assert response.status_code == 204
    assert response.content == b""
    set_cookie = response.headers.get("set-cookie", "").lower()
    assert "max-age=0" in set_cookie
    assert "httponly" in set_cookie
    assert client.get(f"{AUTH}/me").status_code == 401


def test_logout_without_session_is_still_204(client: TestClient) -> None:
    response = client.post(f"{AUTH}/logout")
    assert response.status_code == 204


def test_logout_revokes_the_token_server_side(client: TestClient) -> None:
    assert register_user(client).status_code == 201
    token = client.cookies.get(get_settings().cookie_name)
    assert token

    assert client.post(f"{AUTH}/logout").status_code == 204

    # The old token must stop working even if it is sent again.
    replay = client.get(f"{AUTH}/me", headers=auth_cookie_header(token))
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "authentication_failed"


def test_login_is_rate_limited(client: TestClient, db_session: Session) -> None:
    create_user(db_session)
    for _ in range(5):
        assert login_user(client, password="Wrong-Password-99").status_code == 401

    blocked = login_user(client, password="Wrong-Password-99")
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "too_many_requests"


def test_production_requires_secure_cookie() -> None:
    from pydantic import ValidationError

    from app.core.config import Settings

    with pytest.raises(ValidationError, match="COOKIE_SECURE"):
        Settings(environment="production", jwt_secret_key="s" * 40, cookie_secure=False)

    settings = Settings(environment="production", jwt_secret_key="s" * 40, cookie_secure=True)
    assert settings.is_production is True
