import httpx
import pytest

from app.notify import send, shortcut_link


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


def test_send_fails_loudly_when_ntfy_refuses():
    with pytest.raises(httpx.HTTPStatusError):
        send(fake_ntfy([], status=429), "bus-abc123", "Plan changed", "Leave at 06:30")


def test_shortcut_link_escapes_the_name():
    link = shortcut_link("Bus alarm (morning)")
    assert link == "shortcuts://run-shortcut?name=Bus%20alarm%20%28morning%29"
