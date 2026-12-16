"""Shared helpers for API tests."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.user import User

DEFAULT_PASSWORD = "Correct-Horse-1"
API_PREFIX = "/api/v1"


def register_user(
    client: TestClient,
    *,
    email: str = "ada@example.com",
    name: str = "Ada Lovelace",
    password: str = DEFAULT_PASSWORD,
):
    return client.post(
        f"{API_PREFIX}/auth/register",
        json={"email": email, "name": name, "password": password},
    )


def login_user(
    client: TestClient,
    *,
    email: str = "ada@example.com",
    password: str = DEFAULT_PASSWORD,
):
    return client.post(
        f"{API_PREFIX}/auth/login",
        json={"email": email, "password": password},
    )


def create_user(
    db: Session,
    *,
    email: str = "ada@example.com",
    name: str = "Ada Lovelace",
    password: str = DEFAULT_PASSWORD,
) -> User:
    user = User(email=email.lower(), name=name, password_hash=hash_password(password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def auth_cookie_header(token: str) -> dict[str, str]:
    cookie_name = get_settings().cookie_name
    return {"Cookie": f"{cookie_name}={token}"}
