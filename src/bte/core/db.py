"""SQLite storage layer for BTE.

All module data lives in a single SQLite database. Modules read/write through
this layer. State changes in the DB serve as implicit events between modules.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from pydantic import BaseModel

DEFAULT_DB_PATH = Path.home() / ".bte" / "bte.db"


def get_connection(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Get a SQLite connection, creating the DB and parent dirs if needed."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Create core tables if they don't exist."""
    conn.executescript(_SCHEMA)
    conn.commit()


def store_model(conn: sqlite3.Connection, table: str, model: BaseModel) -> None:
    """Store a Pydantic model as a JSON blob keyed by id."""
    data = model.model_dump_json()
    model_id = getattr(model, "id", None)
    if model_id is None:
        raise ValueError(f"Model has no 'id' field: {model}")
    conn.execute(
        f"INSERT OR REPLACE INTO {table} (id, data) VALUES (?, ?)",
        (model_id, data),
    )
    conn.commit()


def load_model[T: BaseModel](
    conn: sqlite3.Connection, table: str, model_id: str, model_class: type[T]
) -> T | None:
    """Load a Pydantic model by id from a table."""
    row = conn.execute(f"SELECT data FROM {table} WHERE id = ?", (model_id,)).fetchone()
    if row is None:
        return None
    return model_class.model_validate_json(row["data"])


def list_models[T: BaseModel](
    conn: sqlite3.Connection, table: str, model_class: type[T]
) -> list[T]:
    """Load all models from a table."""
    rows = conn.execute(f"SELECT data FROM {table}").fetchall()
    return [model_class.model_validate_json(row["data"]) for row in rows]


_SCHEMA = """
CREATE TABLE IF NOT EXISTS domain_candidates (
    id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pain_points (
    id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS experiments (
    id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS signals (
    id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS contacts (
    id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pitch_materials (
    experiment_id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS config (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS score_snapshots (
    id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS scrape_cache (
    url TEXT PRIMARY KEY,
    content TEXT NOT NULL,
    content_type TEXT,
    status_code INTEGER,
    fetched_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS review_decisions (
    id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);
"""
