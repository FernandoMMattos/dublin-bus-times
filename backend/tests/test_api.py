from app.auth import create_user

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


def test_health_needs_no_token(anon_client):
    assert anon_client.get("/health").status_code == 200


def test_reading_needs_a_token(anon_client):
    response = anon_client.get("/schedule", params=WEEK)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_writing_needs_a_token(anon_client, conn):
    response = anon_client.put("/schedule", json={"days": {"2026-12-14": "off"}})

    assert response.status_code == 401
    assert conn.execute("SELECT COUNT(*) FROM schedule").fetchone() == (0,)


def test_wrong_token_is_rejected(anon_client):
    response = anon_client.get(
        "/schedule", params=WEEK, headers={"Authorization": "Bearer not-a-real-token"}
    )

    assert response.status_code == 401


def test_users_cannot_see_each_others_schedules(client, anon_client, conn):
    client.put("/schedule", json={"days": {"2026-12-14": "morning"}})
    friend_token = create_user(conn, "friend")

    response = anon_client.get(
        "/schedule", params=WEEK, headers={"Authorization": f"Bearer {friend_token}"}
    )

    assert response.json() == {"days": {}}
