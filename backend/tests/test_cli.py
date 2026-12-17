import pytest

from app import cli
from app.gtfs import NoTripsError


@pytest.fixture
def refresh(monkeypatch, tmp_path):
    def run(result):
        def fake_refresh(*args, **kwargs):
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(cli, "DB_PATH", tmp_path / "test.db")
        monkeypatch.setattr(cli, "refresh_feeds", fake_refresh)
        monkeypatch.setattr("sys.argv", ["cli", "refresh-gtfs", "profiles", "data"])
        cli.main()

    return run


def test_refresh_shows_what_it_loaded(refresh, capsys):
    refresh({"GTFS_LUAS": 12})
    assert "GTFS_LUAS: 12 trips" in capsys.readouterr().out


def test_refresh_with_unchanged_timetables(refresh, capsys):
    refresh(None)
    assert "unchanged" in capsys.readouterr().out


def test_refresh_without_trips_explains_the_problem(refresh, capsys):
    with pytest.raises(SystemExit) as error:
        refresh(NoTripsError())
    assert error.value.code == 1
    assert "No trips found" in capsys.readouterr().err
