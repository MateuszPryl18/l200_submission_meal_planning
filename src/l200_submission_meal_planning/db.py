"""SQLite storage: read-only global foods and per-user local foods."""

import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEED_PATH = ROOT / "specs" / "fixtures" / "seed_foods.json"
DB_PATH = ROOT / "data" / "nutrition.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS global_foods (
    food_name TEXT NOT NULL,
    state TEXT NOT NULL,
    kcal_per_100g REAL NOT NULL,
    PRIMARY KEY (food_name, state)
);
CREATE TABLE IF NOT EXISTS user_foods (
    user_id TEXT NOT NULL,
    food_name TEXT NOT NULL,
    state TEXT NOT NULL,
    kcal_per_100g REAL NOT NULL,
    source TEXT NOT NULL,
    source_url TEXT,
    PRIMARY KEY (user_id, food_name, state)
);
"""


def normalize(text: str) -> str:
    return " ".join(text.lower().split())


def connect() -> sqlite3.Connection:
    """Opens the nutrition DB, keeping global_foods in sync with the seed file."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    seed = {
        (normalize(f["food_name"]), normalize(f["state"]), float(f["kcal_per_100g"]))
        for f in json.loads(SEED_PATH.read_text())
    }
    if {tuple(row) for row in conn.execute("SELECT * FROM global_foods")} != seed:
        with conn:
            conn.execute("DELETE FROM global_foods")
            conn.executemany("INSERT INTO global_foods VALUES (?, ?, ?)", seed)
    return conn


def find_foods(user_id: str, food_name: str, state: str | None = None) -> list[dict]:
    """Returns one match per state; a user's own entry hides the global one."""
    conn = connect()
    try:
        rows = conn.execute(
            """
            SELECT food_name, state, kcal_per_100g, source, source_url
            FROM user_foods
            WHERE user_id = :user_id AND food_name = :food_name
              AND (:state IS NULL OR state = :state)
            UNION ALL
            SELECT food_name, state, kcal_per_100g, 'global_v1', NULL
            FROM global_foods AS g
            WHERE food_name = :food_name AND (:state IS NULL OR state = :state)
              AND NOT EXISTS (
                SELECT 1 FROM user_foods AS u
                WHERE u.user_id = :user_id AND u.food_name = g.food_name
                  AND u.state = g.state
              )
            """,
            {"user_id": user_id, "food_name": food_name, "state": state},
        ).fetchall()
    finally:
        conn.close()
    return [dict(row) for row in rows]


def save_user_food(user_id: str, food: dict, overwrite: bool) -> dict | None:
    """Saves the food, or returns the existing entry if it may not be overwritten."""
    conn = connect()
    try:
        with conn:
            existing = conn.execute(
                "SELECT food_name, state, kcal_per_100g, source, source_url FROM user_foods"
                " WHERE user_id = ? AND food_name = ? AND state = ?",
                (user_id, food["food_name"], food["state"]),
            ).fetchone()
            if existing and not overwrite:
                return dict(existing)
            conn.execute(
                "INSERT OR REPLACE INTO user_foods VALUES (?, ?, ?, ?, ?, ?)",
                (
                    user_id,
                    food["food_name"],
                    food["state"],
                    food["kcal_per_100g"],
                    food["source"],
                    food["source_url"],
                ),
            )
    finally:
        conn.close()
    return None
