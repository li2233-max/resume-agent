from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator

from .config import settings


def _sqlite_path_from_url(database_url: str) -> Path:
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        raise ValueError("DATABASE_URL must start with sqlite:/// for R1 baseline")
    raw_path = database_url[len(prefix) :]
    return Path(raw_path)


def init_database() -> None:
    db_path = _sqlite_path_from_url(settings.database_url)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS analysis_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                jd_text TEXT NOT NULL,
                resume_text TEXT,
                request_payload TEXT NOT NULL,
                response_payload TEXT,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS workflow_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trace_id TEXT NOT NULL UNIQUE,
                source_trace_id TEXT,
                status TEXT NOT NULL,
                current_node TEXT,
                current_phase TEXT,
                checkpoint TEXT NOT NULL,
                retry_count INTEGER NOT NULL DEFAULT 0,
                last_error TEXT,
                request_payload TEXT NOT NULL,
                response_payload TEXT,
                state_snapshot TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS batch_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_id TEXT NOT NULL UNIQUE,
                jd_text TEXT NOT NULL,
                status TEXT NOT NULL,
                total_count INTEGER NOT NULL DEFAULT 0,
                completed_count INTEGER NOT NULL DEFAULT 0,
                failed_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS batch_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_id TEXT NOT NULL,
                item_index INTEGER NOT NULL,
                candidate_name TEXT,
                record_id INTEGER,
                trace_id TEXT,
                overall_score INTEGER,
                review_status TEXT,
                status TEXT NOT NULL,
                error_message TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        _ensure_analysis_record_columns(conn)
        conn.commit()


def _ensure_analysis_record_columns(conn: sqlite3.Connection) -> None:
    rows = conn.execute("PRAGMA table_info(analysis_records);").fetchall()
    existing = {row[1] for row in rows}
    alters = [
        ("candidate_name", "TEXT"),
        ("role_title", "TEXT"),
        ("overall_score", "INTEGER"),
        ("trace_id", "TEXT"),
        ("review_status", "TEXT"),
        ("reviewer", "TEXT"),
        ("review_note", "TEXT"),
        ("reviewed_at", "TEXT"),
    ]
    for column, col_type in alters:
        if column in existing:
            continue
        conn.execute(f"ALTER TABLE analysis_records ADD COLUMN {column} {col_type};")


@contextmanager
def get_connection() -> Generator[sqlite3.Connection, None, None]:
    db_path = _sqlite_path_from_url(settings.database_url)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        conn.row_factory = sqlite3.Row
        yield conn
    finally:
        conn.close()
