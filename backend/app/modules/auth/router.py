"""Authentication routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.security import (
    clear_access_token_cookie,
    create_access_token,
    set_access_token_cookie,
)
from app.database.session import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.service import authenticate_user, register_user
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
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> AuthResponse:
    user = authenticate_user(db, payload)
    set_access_token_cookie(response, create_access_token(user.id))
    return AuthResponse(user=UserRead.model_validate(user))


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Clear the auth cookie",
)
def logout(response: Response) -> None:
    clear_access_token_cookie(response)


@router.get(
    "/me",
    response_model=UserRead,
    summary="Return the logged-in user",
)
def me(current_user: CurrentUser) -> UserRead:
    return UserRead.model_validate(current_user)
