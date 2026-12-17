"""Authentication dependencies for protected routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError
from app.core.security import decode_access_token_claims
from app.database.session import get_db
from app.models.revoked_token import RevokedToken
from app.models.user import User
from app.modules.users.service import get_user_by_id


def get_current_user(request: Request, db: Annotated[Session, Depends(get_db)]) -> User:
    """Resolve the logged-in user from the HttpOnly auth cookie.

    Checks the cookie presence, token signature, expiry and claims, then loads
    the user from the database so deleted accounts cannot keep access.
    """
    token = request.cookies.get(get_settings().cookie_name)
    if not token:
        raise AuthenticationError("Authentication is required.")
    claims = decode_access_token_claims(token)
    if db.get(RevokedToken, claims.jti) is not None:
        raise AuthenticationError("Invalid authentication token.")
    user = get_user_by_id(db, claims.user_id)
    if user is None:
        raise AuthenticationError("Authentication is required.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
