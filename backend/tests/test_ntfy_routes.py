import pytest

from app import ntfy_routes
from app.auth import create_user
from app.notify import NotifyError, topic_for
from app.ntfy_routes import NO_TOPIC, NTFY_DOWN


def test_no_topic_yet(client):
    response = client.get("/ntfy/topic")

    assert response.status_code == 200
    assert response.json() == {"topic": None}


def test_make_a_topic(client, conn):
    topic = client.post("/ntfy/topic").json()["topic"]

    assert topic.startswith("bus-alarm-")
    assert topic_for(conn, "me") == topic
    assert client.get("/ntfy/topic").json() == {"topic": topic}


def test_a_new_topic_replaces_the_old_one(client, conn):
    old = client.post("/ntfy/topic").json()["topic"]

    new = client.post("/ntfy/topic").json()["topic"]

    assert new != old
    assert topic_for(conn, "me") == new


def test_users_cannot_see_each_others_topics(client, sign_in, conn):
    client.post("/ntfy/topic")
    create_user(conn, "friend")

    assert sign_in("friend").get("/ntfy/topic").json() == {"topic": None}


def test_topics_need_signing_in(anon_client):
    assert anon_client.get("/ntfy/topic").status_code == 401
    assert anon_client.post("/ntfy/topic").status_code == 401
    assert anon_client.post("/ntfy/test").status_code == 401


@pytest.fixture
def sent(monkeypatch):
    """Keep the test alerts instead of sending them to ntfy.sh."""
    topics = []
    monkeypatch.setattr(
        ntfy_routes, "send_test", lambda client, topic: topics.append(topic)
    )
    return topics


def test_send_a_test_alert(client, sent):
    topic = client.post("/ntfy/topic").json()["topic"]

    response = client.post("/ntfy/test")

    assert response.status_code == 204
    assert sent == [topic]


def test_a_test_alert_needs_a_topic(client, sent):
    response = client.post("/ntfy/test")

    assert response.status_code == 404
    assert response.json() == {"detail": NO_TOPIC}
    assert sent == []


def test_a_test_alert_when_ntfy_is_down(client, monkeypatch):
    def ntfy_down(client, topic):
        raise NotifyError("couldn't reach ntfy: ConnectError")

    monkeypatch.setattr(ntfy_routes, "send_test", ntfy_down)
    client.post("/ntfy/topic")

    response = client.post("/ntfy/test")

    assert response.status_code == 502
    assert response.json() == {"detail": NTFY_DOWN}
