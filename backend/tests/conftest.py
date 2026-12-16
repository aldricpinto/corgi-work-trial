"""Each integration test uses a disposable schema in the local Compose database."""
from datetime import date
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema


@pytest.fixture
def database():
    from app.database import local_url
    from seed import seed

    # Never migrate or clean a configured deployment DATABASE_URL in tests.
    schema = f"test_{uuid4().hex}"
    admin = create_engine(local_url())
    with admin.begin() as conn:
        conn.execute(CreateSchema(schema))
    engine = create_engine(local_url(), connect_args={"options": f"-csearch_path={schema}"})
    try:
        config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
        with engine.begin() as conn:
            config.attributes["connection"] = conn
            command.upgrade(config, "head")
        with Session(engine) as session, session.begin():
            seed(session)
        yield engine
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        admin.dispose()


@pytest.fixture
def client(database, monkeypatch):
    from app.database import get_session
    from app.main import app

    def test_session():
        with Session(database) as session:
            yield session

    # Replay historical workflows as of the original issuance date.
    monkeypatch.setattr("app.routes.policies.issuance_today", lambda: date(2026, 1, 1))
    app.dependency_overrides[get_session] = test_session
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def disable_sandbox(monkeypatch):
    from app.main import app  # Load .env before removing live configuration.
    monkeypatch.setenv("QBO_REDIRECT_URI", "")
    monkeypatch.setenv("QBO_CLIENT_SECRET", "")
    monkeypatch.setenv("QBO_REFRESH_TOKEN", "")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_fixture")
