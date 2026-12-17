"""Pytest fixtures.

The test run uses a dedicated PostgreSQL database (default: the configured
database name with a "_test" suffix, or TEST_DATABASE_URL). The database is
recreated, migrated with Alembic, and each test runs inside a transaction that
is rolled back afterwards.
"""

from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _derive_test_database_url() -> str:
    configured = os.environ.get("TEST_DATABASE_URL") or get_settings().test_database_url
    if configured:
        return configured
    base = make_url(get_settings().database_url)
    if not base.database:
        raise RuntimeError("DATABASE_URL must include a database name for tests.")
    return base.set(database=f"{base.database}_test").render_as_string(hide_password=False)


TEST_DATABASE_URL = _derive_test_database_url()

# Set the environment before any app module creates an engine or reads settings.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["ENVIRONMENT"] = "test"
os.environ["COOKIE_SECURE"] = "false"
get_settings.cache_clear()

from fastapi.testclient import TestClient  # noqa: E402

from app.database.session import engine, get_db  # noqa: E402
from app.main import app  # noqa: E402


def _run_migrations() -> None:
    from alembic import command
    from alembic.config import Config

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.attributes["configure_logging"] = False
    command.upgrade(config, "head")


def _admin_connection():
    url = make_url(TEST_DATABASE_URL)
    admin_url = url.set(database="postgres")
    return create_engine(admin_url, isolation_level="AUTOCOMMIT")


def _quoted_database_name() -> str:
    name = make_url(TEST_DATABASE_URL).database
    assert name, "Test database name is missing."
    return '"' + name.replace('"', '""') + '"'


@pytest.fixture(scope="session")
def _database() -> Generator[None, None, None]:
    quoted = _quoted_database_name()
    admin = _admin_connection()
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {quoted} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {quoted}"))
    admin.dispose()

    _run_migrations()
    yield

    engine.dispose()
    admin = _admin_connection()
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {quoted} WITH (FORCE)"))
    admin.dispose()


@pytest.fixture(autouse=True)
def _reset_rate_limiter() -> Generator[None, None, None]:
    from app.core.rate_limit import login_limiter

    login_limiter.reset()
    yield
    login_limiter.reset()


@pytest.fixture
def db_session(_database: None) -> Generator[Session, None, None]:
    """Session bound to one outer transaction that is rolled back after the test."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
