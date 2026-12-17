"""Authentication routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, TooManyRequestsError
from app.core.rate_limit import login_limiter
from app.core.security import (
    clear_access_token_cookie,
    create_access_token,
    decode_access_token_claims,
    set_access_token_cookie,
)
from app.database.session import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.service import authenticate_user, register_user, revoke_token
from app.modules.users.service import normalize_email
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest
from app.schemas.user import UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user and start a session",
)
def register(
    payload: RegisterRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> AuthResponse:
    user = register_user(db, payload)
    set_access_token_cookie(response, create_access_token(user.id))
    return AuthResponse(user=UserRead.model_validate(user))


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Log in and set the auth cookie",
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> AuthResponse:
    settings = get_settings()
    client_host = request.client.host if request.client else "unknown"
    key = f"{client_host}:{normalize_email(str(payload.email))}"
    if not login_limiter.hit(
        key,
        limit=settings.login_rate_limit,
        window_seconds=settings.login_rate_limit_window_seconds,
    ):
        raise TooManyRequestsError("Too many login attempts. Please try again later.")
    user = authenticate_user(db, payload)
    set_access_token_cookie(response, create_access_token(user.id))
    return AuthResponse(user=UserRead.model_validate(user))


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Clear the auth cookie",
)
def logout(
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> None:
    token = request.cookies.get(get_settings().cookie_name)
    if token:
        try:
            claims = decode_access_token_claims(token)
        except AuthenticationError:
            claims = None
        if claims is not None:
            revoke_token(db, claims.jti, claims.expires_at)
    clear_access_token_cookie(response)


@router.get(
    "/me",
    response_model=UserRead,
    summary="Return the logged-in user",
)
def me(current_user: CurrentUser) -> UserRead:
    return UserRead.model_validate(current_user)
