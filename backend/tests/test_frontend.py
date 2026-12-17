import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.frontend import frontend_router
from app.main import app


@pytest.fixture
def site(tmp_path):
    """The real API together with a tiny fake build of the frontend."""
    (tmp_path / "index.html").write_text("<h1>My week</h1>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "index-abc123.js").write_text("")

    site = FastAPI()
    site.include_router(frontend_router(tmp_path))
    site.include_router(app.router)
    return TestClient(site)


def test_home_page_is_the_frontend(site):
    response = site.get("/")
    assert response.status_code == 200
    assert "My week" in response.text


def test_page_only_loads_our_own_files(site):
    policy = site.get("/").headers["Content-Security-Policy"]
    assert "default-src 'self'" in policy


def test_page_is_never_stale_after_a_deploy(site):
    assert site.get("/").headers["Cache-Control"] == "no-cache"


def test_hashed_files_are_cached_for_good(site):
    response = site.get("/assets/index-abc123.js")
    assert "immutable" in response.headers["Cache-Control"]


def test_api_still_answers(site):
    assert site.get("/health").json() == {"status": "ok"}


def test_unknown_paths_are_not_found(site):
    assert site.get("/nope").status_code == 404
