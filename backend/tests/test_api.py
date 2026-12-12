WEEK = {"start": "2026-12-14", "end": "2026-12-20"}


def test_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_put_then_get_schedule(client):
    body = {"days": {"2026-12-14": "morning", "2026-12-15": "evening"}}

    put = client.put("/schedule", json=body)
    assert put.status_code == 200

    get = client.get("/schedule", params=WEEK)
    assert get.json() == body


def test_changing_one_day_keeps_the_rest(client):
    client.put(
        "/schedule", json={"days": {"2026-12-14": "morning", "2026-12-15": "off"}}
    )

    client.put("/schedule", json={"days": {"2026-12-15": "evening"}})

    response = client.get("/schedule", params=WEEK)
    assert response.json() == {
        "days": {"2026-12-14": "morning", "2026-12-15": "evening"}
    }


def test_invalid_plan_is_rejected(client):
    response = client.put("/schedule", json={"days": {"2026-12-14": "lunch"}})

    assert response.status_code == 422


def test_invalid_date_is_rejected(client):
    response = client.put("/schedule", json={"days": {"2026-13-45": "morning"}})

    assert response.status_code == 422


def test_end_before_start_is_rejected(client):
    response = client.get(
        "/schedule", params={"start": "2026-12-20", "end": "2026-12-14"}
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "end must not be before start"}
