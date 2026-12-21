import sqlite3

# A table of its own, not a column in users: users already exists on the
# server, and CREATE TABLE IF NOT EXISTS can't add a column to it.
SCHEMA = """
CREATE TABLE IF NOT EXISTS names (
    user_id TEXT PRIMARY KEY,
    name TEXT NOT NULL
)"""


def name_for(conn: sqlite3.Connection, user_id: str) -> str | None:
    row = conn.execute(
        "SELECT name FROM names WHERE user_id = ?", (user_id,)
    ).fetchone()
    return row[0] if row else None


def save_name(conn: sqlite3.Connection, user_id: str, name: str | None) -> None:
    """Save the name someone wants to be shown, or forget it if it's None."""
    with conn:
        if name is None:
            conn.execute("DELETE FROM names WHERE user_id = ?", (user_id,))
        else:
            conn.execute(
                """INSERT INTO names (user_id, name) VALUES (?, ?)
                ON CONFLICT (user_id) DO UPDATE SET name = excluded.name""",
                (user_id, name),
            )
