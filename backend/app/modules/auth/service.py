"""Authentication business logic."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import hash_password, verify_password
from app.models.revoked_token import RevokedToken
from app.models.user import User
from app.modules.users.service import get_user_by_email, normalize_email
from app.schemas.auth import LoginRequest, RegisterRequest

# Verified against when an email is unknown so that a missing account takes
# about the same time to reject as a wrong password.
_DUMMY_PASSWORD_HASH = hash_password("taskforge-dummy-password")


def _invalid_credentials() -> AuthenticationError:
    return AuthenticationError("Invalid email or password.")


def register_user(db: Session, data: RegisterRequest) -> User:
    email = normalize_email(str(data.email))
    if get_user_by_email(db, email) is not None:
        raise ConflictError("An account with this email already exists.")

    user = User(email=email, name=data.name, password_hash=hash_password(data.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # Covers a concurrent registration for the same email.
        db.rollback()
        raise ConflictError("An account with this email already exists.") from None
    db.refresh(user)
    return user


def authenticate_user(db: Session, data: LoginRequest) -> User:
    user = get_user_by_email(db, str(data.email))
    if user is None:
        verify_password(data.password, _DUMMY_PASSWORD_HASH)
        raise _invalid_credentials()
    if not verify_password(data.password, user.password_hash):
        raise _invalid_credentials()
    return user


def revoke_token(db: Session, jti: str, expires_at: datetime) -> None:
    """Add a token ID to the logout denylist and remove expired entries."""
    if db.get(RevokedToken, jti) is None:
        db.add(RevokedToken(jti=jti, expires_at=expires_at))
    db.execute(delete(RevokedToken).where(RevokedToken.expires_at < datetime.now(timezone.utc)))
    try:
        db.commit()
    except IntegrityError:
        # The same token was revoked by a concurrent logout request.
        db.rollback()
