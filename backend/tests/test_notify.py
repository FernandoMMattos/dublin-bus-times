import re
import traceback

import httpx
import pytest

from app.notify import NotifyError, new_topic, send, shortcut_link, topic_for


def fake_ntfy(requests: list[httpx.Request], status: int = 200) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(status)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_send_posts_the_message_to_the_topic():
    requests = []
    send(fake_ntfy(requests), "bus-abc123", "Plan changed", "Leave at 06:30")

    [request] = requests
    assert request.method == "POST"
    assert str(request.url) == "https://ntfy.sh/bus-abc123"
    assert request.headers["Title"] == "Plan changed"
    assert request.content == b"Leave at 06:30"
    assert "Click" not in request.headers


def test_send_can_open_a_link_when_tapped():
    requests = []
    send(
        fake_ntfy(requests),
        "bus-abc123",
        "Plan changed",
        "Leave at 06:30",
        click="https://example.com",
    )
    assert requests[0].headers["Click"] == "https://example.com"


def test_send_is_high_priority_unless_told_otherwise():
    requests = []
    client = fake_ntfy(requests)

    send(client, "bus-abc123", "Plan changed", "Leave at 06:30")
    send(client, "bus-abc123", "Refresh failed", "Old timetable", priority="default")

    assert [request.headers["Priority"] for request in requests] == ["high", "default"]


# In a variable, like in the real code: a traceback shows the lines of code it
# went through, so a topic typed into the call would show up in it.
SECRET_TOPIC = "bus-abc123"


def in_the_logs(error: BaseException) -> str:
    """What logger.exception would write for this error, traceback and all."""
    return "".join(traceback.format_exception(error))


def test_send_fails_loudly_when_ntfy_refuses():
    with pytest.raises(NotifyError) as error:
        send(fake_ntfy([], status=429), SECRET_TOPIC, "Plan changed", "Leave now")

    assert "429" in str(error.value)
    # The topic is a secret, so it must not end up in the logs.
    assert SECRET_TOPIC not in in_the_logs(error.value)


def test_send_fails_loudly_when_ntfy_is_unreachable():
    def no_network(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"can't connect to {request.url}", request=request)

    client = httpx.Client(transport=httpx.MockTransport(no_network))
    with pytest.raises(NotifyError) as error:
        send(client, SECRET_TOPIC, "Plan changed", "Leave now")

    assert str(error.value) == "couldn't reach ntfy: ConnectError"
    assert SECRET_TOPIC not in in_the_logs(error.value)


def test_shortcut_link_escapes_the_name():
    link = shortcut_link("Bus alarm (morning)")
    assert link == "shortcuts://run-shortcut?name=Bus%20alarm%20%28morning%29"


def test_nobody_has_a_topic_at_first(conn):
    assert topic_for(conn, "me") is None


def test_a_new_topic_is_long_and_random(conn):
    topic = new_topic(conn, "me")

    assert re.fullmatch(r"bus-alarm-[A-Za-z0-9_-]{24}", topic)
    assert topic_for(conn, "me") == topic


def test_a_new_topic_replaces_the_old_one(conn):
    old = new_topic(conn, "me")
    new = new_topic(conn, "me")

    assert new != old
    assert topic_for(conn, "me") == new


def test_everyone_gets_their_own_topic(conn):
    mine = new_topic(conn, "me")
    theirs = new_topic(conn, "friend")

    assert mine != theirs
    assert topic_for(conn, "friend") == theirs
