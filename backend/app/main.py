"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.authorization import get_policy_engine
from app.core.config import get_settings
from app.core.exceptions import AppError, register_exception_handlers
from app.core.logging import configure_logging
from app.database.session import engine
from app.middleware.request_id import RequestIDMiddleware
from app.modules.auth.router import router as auth_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.projects.router import router as projects_router
from app.modules.tasks.router import router as tasks_router

API_VERSION = "0.1.0"


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version=API_VERSION,
        description="TaskForge project management API with policy-based access control.",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        debug=False,
    )

    # Order matters: middleware added last runs first. CORS runs outermost so
    # error responses also carry CORS headers.
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    # Validate the policy file at startup. A bad policy file stops the app.
    get_policy_engine()

    @app.get("/health", tags=["health"], summary="Liveness and database check")
    def health() -> dict[str, str]:
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except SQLAlchemyError:
            raise AppError(
                "The database is not available.",
                code="service_unavailable",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from None
        return {"status": "ok"}

    app.include_router(auth_router, prefix=settings.api_v1_prefix)
    app.include_router(dashboard_router, prefix=settings.api_v1_prefix)
    app.include_router(projects_router, prefix=settings.api_v1_prefix)
    app.include_router(tasks_router, prefix=settings.api_v1_prefix)

    return app


app = create_app()
