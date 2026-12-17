"""Dashboard routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.dashboard import service as dashboard_service
from app.schemas.dashboard import DashboardStats

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

DbSession = Annotated[Session, Depends(get_db)]


@router.get(
    "",
    response_model=DashboardStats,
    summary="Get project and task statistics for the signed-in user",
)
def get_dashboard(current_user: CurrentUser, db: DbSession) -> DashboardStats:
    return dashboard_service.get_dashboard_stats(db, current_user)
