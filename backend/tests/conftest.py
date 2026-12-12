import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.auth import create_user
from app.db import get_db, init_db
from app.main import app


@pytest.fixture
def conn():
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    init_db(conn)
    yield conn
    conn.close()


@pytest.fixture
def test_db(conn):
    """Point the app at the in-memory test database."""
    app.dependency_overrides[get_db] = lambda: conn
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def anon_client(test_db):
    return TestClient(app)


@pytest.fixture
def client(test_db, conn):
    token = create_user(conn, "me")
    return TestClient(app, headers={"Authorization": f"Bearer {token}"})
