import httpx

NTFY_URL = "https://ntfy.sh"


def send(
    client: httpx.Client, topic: str, title: str, message: str, click: str | None = None
) -> None:
    headers = {"Title": title, "Tags": "bus", "Priority": "high"}
    if click:
        headers["Click"] = click
    response = client.post(f"{NTFY_URL}/{topic}", content=message, headers=headers)
    response.raise_for_status()
