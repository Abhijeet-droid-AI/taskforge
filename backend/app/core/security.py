"""Password hashing, JWT handling and auth cookie helpers."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from argon2.low_level import Type
from fastapi import Response

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError

# Argon2id with the RFC 9106 low-memory recommended parameters (64 MiB, 3 passes).
_password_hasher = PasswordHasher(
    type=Type.ID,
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)

TOKEN_TYPE = "access"


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def create_access_token(
    user_id: uuid.UUID,
    expires_delta: timedelta | None = None,
) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires_at = now + (
        expires_delta if expires_delta is not None else timedelta(minutes=settings.access_token_expire_minutes)
    )
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "type": TOKEN_TYPE,
        "iat": now,
        "exp": expires_at,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    user_id: uuid.UUID
    jti: str
    expires_at: datetime


def decode_access_token_claims(token: str) -> AccessTokenClaims:
    """Validate signature, expiry and claims. Returns the token claims."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "iat", "sub", "jti"]},
        )
    except jwt.ExpiredSignatureError:
        raise AuthenticationError(
            "Your session has expired. Please sign in again.",
            code="token_expired",
        ) from None
    except jwt.InvalidTokenError:
        raise AuthenticationError("Invalid authentication token.") from None

    if payload.get("type") != TOKEN_TYPE:
        raise AuthenticationError("Invalid authentication token.")
    jti = payload.get("jti")
    if not isinstance(jti, str) or not jti:
        raise AuthenticationError("Invalid authentication token.")
    try:
        user_id = uuid.UUID(str(payload["sub"]))
        expires_at = datetime.fromtimestamp(float(payload["exp"]), tz=timezone.utc)
    except (ValueError, TypeError, OverflowError):
        raise AuthenticationError("Invalid authentication token.") from None
    return AccessTokenClaims(user_id=user_id, jti=jti, expires_at=expires_at)


def decode_access_token(token: str) -> uuid.UUID:
    """Validate signature, expiry and claims. Returns the user ID."""
    return decode_access_token_claims(token).user_id


def set_access_token_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        max_age=settings.access_token_expire_minutes * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )


def clear_access_token_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.cookie_name,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
