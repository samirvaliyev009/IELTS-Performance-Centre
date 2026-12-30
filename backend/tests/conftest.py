"""Tests run against a real, disposable PostgreSQL database:
TEST_DATABASE_URL=postgresql://user:password@127.0.0.1:5432/ielts_test python -m pytest backend/tests
All data in that database is deleted."""
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
os.environ["IELTS_DATA_DIR"] = tempfile.mkdtemp(prefix="ielts-test-")
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql://nobody@127.0.0.1:1/none")


@pytest.fixture(scope="session")
def app():
    if "TEST_DATABASE_URL" not in os.environ:
        pytest.skip("TEST_DATABASE_URL is not set")
    from sqlalchemy import text

    from app.database import engine
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    engine.dispose()
    from fastapi.testclient import TestClient

    from app.main import app as application
    with TestClient(application) as running:
        yield running


@pytest.fixture(scope="module")
def client(app, request):
    """A signed-in learner; every test module has its own account."""
    from fastapi.testclient import TestClient
    name = request.module.__name__.replace("test_", "")
    session = TestClient(app.app)
    response = session.post("/api/auth/register", json={"username": f"user-{name}", "display_name": "Test Learner", "password": "correct horse"})
    assert response.status_code == 201, response.text
    return session


@pytest.fixture
def db(app):
    from app.database import session_scope
    with session_scope() as session:
        yield session
