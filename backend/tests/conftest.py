import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.db import get_db
from app.main import app
from app.schedule import init_db


@pytest.fixture
def conn():
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    init_db(conn)
    yield conn
    conn.close()


@pytest.fixture
def client(conn):
    app.dependency_overrides[get_db] = lambda: conn
    yield TestClient(app)
    app.dependency_overrides.clear()