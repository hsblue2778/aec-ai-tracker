"""SQLite schema, connection, and helper functions."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Iterator

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS repos (
    repo_id INTEGER PRIMARY KEY,
    full_name TEXT UNIQUE NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    topics_json TEXT NOT NULL DEFAULT '[]',
    category TEXT,
    classified_at TEXT,
    first_seen_date TEXT
);

CREATE TABLE IF NOT EXISTS snapshots (
    date TEXT NOT NULL,
    repo_id INTEGER NOT NULL,
    stars INTEGER NOT NULL,
    open_issues INTEGER NOT NULL,
    issue_comments_30d INTEGER NOT NULL,
    pr_count_30d INTEGER NOT NULL,
    pr_comments_30d INTEGER NOT NULL,
    unique_participants_30d INTEGER NOT NULL,
    last_commit_at TEXT,
    hot_items_json TEXT NOT NULL DEFAULT '[]',
    PRIMARY KEY (date, repo_id),
    FOREIGN KEY (repo_id) REFERENCES repos(repo_id)
);

CREATE INDEX IF NOT EXISTS idx_snapshots_repo_date ON snapshots(repo_id, date);

CREATE TABLE IF NOT EXISTS scores (
    date TEXT NOT NULL,
    repo_id INTEGER NOT NULL,
    star_delta INTEGER NOT NULL,
    discussion_delta INTEGER NOT NULL,
    star_score REAL NOT NULL,
    discussion_score REAL NOT NULL,
    final_score REAL NOT NULL,
    insufficient_data INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (date, repo_id),
    FOREIGN KEY (repo_id) REFERENCES repos(repo_id)
);

CREATE INDEX IF NOT EXISTS idx_scores_date_score ON scores(date, final_score DESC);

CREATE TABLE IF NOT EXISTS summaries (
    repo_id INTEGER NOT NULL,
    generated_for_date TEXT NOT NULL,
    summary_md TEXT NOT NULL,
    why_hot_md TEXT NOT NULL,
    hot_items_md TEXT NOT NULL,
    model TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (repo_id, generated_for_date),
    FOREIGN KEY (repo_id) REFERENCES repos(repo_id)
);

CREATE TABLE IF NOT EXISTS abuse_flags (
    date TEXT NOT NULL,
    repo_id INTEGER NOT NULL,
    suspicious_count INTEGER NOT NULL,
    sample_logins_json TEXT NOT NULL DEFAULT '[]',
    note TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (date, repo_id),
    FOREIGN KEY (repo_id) REFERENCES repos(repo_id)
);
"""


def _ensure_dir(path: Path | str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)


@contextmanager
def connect(path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    resolved = path if path is not None else DB_PATH
    _ensure_dir(resolved)
    conn = sqlite3.connect(resolved)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_schema(path: Path | str | None = None) -> None:
    with connect(path) as conn:
        conn.executescript(SCHEMA)


# ---------- repos ----------

def upsert_repo(
    conn: sqlite3.Connection,
    *,
    repo_id: int,
    full_name: str,
    description: str,
    topics: list[str],
    today: date,
) -> None:
    conn.execute(
        """
        INSERT INTO repos (repo_id, full_name, description, topics_json, first_seen_date)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(repo_id) DO UPDATE SET
            full_name=excluded.full_name,
            description=excluded.description,
            topics_json=excluded.topics_json
        """,
        (repo_id, full_name, description, json.dumps(topics), today.isoformat()),
    )


def all_repo_ids(conn: sqlite3.Connection) -> list[int]:
    return [row["repo_id"] for row in conn.execute("SELECT repo_id FROM repos")]


def repos_needing_classification(conn: sqlite3.Connection, limit: int | None = None) -> list[sqlite3.Row]:
    sql = "SELECT repo_id, full_name, description, topics_json FROM repos WHERE category IS NULL"
    params: tuple = ()
    if limit is not None:
        sql += " LIMIT ?"
        params = (limit,)
    return list(conn.execute(sql, params))


def set_category(conn: sqlite3.Connection, repo_id: int, category: str) -> None:
    conn.execute(
        "UPDATE repos SET category = ?, classified_at = ? WHERE repo_id = ?",
        (category, datetime.utcnow().isoformat(timespec="seconds"), repo_id),
    )


def get_repo(conn: sqlite3.Connection, repo_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM repos WHERE repo_id = ?", (repo_id,)
    ).fetchone()


# ---------- snapshots ----------

def insert_snapshot(
    conn: sqlite3.Connection,
    *,
    snap_date: date,
    repo_id: int,
    stars: int,
    open_issues: int,
    issue_comments_30d: int,
    pr_count_30d: int,
    pr_comments_30d: int,
    unique_participants_30d: int,
    last_commit_at: datetime | None,
    hot_items: list[dict],
) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO snapshots
        (date, repo_id, stars, open_issues, issue_comments_30d, pr_count_30d,
         pr_comments_30d, unique_participants_30d, last_commit_at, hot_items_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            snap_date.isoformat(),
            repo_id,
            stars,
            open_issues,
            issue_comments_30d,
            pr_count_30d,
            pr_comments_30d,
            unique_participants_30d,
            last_commit_at.isoformat() if last_commit_at else None,
            json.dumps(hot_items),
        ),
    )


def get_snapshot(
    conn: sqlite3.Connection, snap_date: date, repo_id: int
) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM snapshots WHERE date = ? AND repo_id = ?",
        (snap_date.isoformat(), repo_id),
    ).fetchone()


def snapshots_for_repo_in_range(
    conn: sqlite3.Connection, repo_id: int, start: date, end: date
) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            "SELECT * FROM snapshots WHERE repo_id = ? AND date >= ? AND date <= ? ORDER BY date",
            (repo_id, start.isoformat(), end.isoformat()),
        )
    )


def repos_with_snapshot_on(conn: sqlite3.Connection, snap_date: date) -> list[int]:
    rows = conn.execute(
        "SELECT repo_id FROM snapshots WHERE date = ?", (snap_date.isoformat(),)
    )
    return [r["repo_id"] for r in rows]


# ---------- scores ----------

def insert_score(
    conn: sqlite3.Connection,
    *,
    score_date: date,
    repo_id: int,
    star_delta: int,
    discussion_delta: int,
    star_score: float,
    discussion_score: float,
    final_score: float,
    insufficient_data: bool,
) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO scores
        (date, repo_id, star_delta, discussion_delta, star_score, discussion_score,
         final_score, insufficient_data)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            score_date.isoformat(),
            repo_id,
            star_delta,
            discussion_delta,
            star_score,
            discussion_score,
            final_score,
            1 if insufficient_data else 0,
        ),
    )


def scores_on(conn: sqlite3.Connection, score_date: date) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            "SELECT * FROM scores WHERE date = ? ORDER BY final_score DESC",
            (score_date.isoformat(),),
        )
    )


def aggregate_scores(
    conn: sqlite3.Connection, start: date, end: date
) -> dict[int, float]:
    """Sum final_score per repo over [start, end]. Used for weekly/monthly views."""
    rows = conn.execute(
        """
        SELECT repo_id, SUM(final_score) AS total
        FROM scores
        WHERE date >= ? AND date <= ?
        GROUP BY repo_id
        """,
        (start.isoformat(), end.isoformat()),
    )
    return {r["repo_id"]: r["total"] for r in rows}


# ---------- summaries ----------

def has_summary(conn: sqlite3.Connection, repo_id: int, for_date: date) -> bool:
    row = conn.execute(
        "SELECT 1 FROM summaries WHERE repo_id = ? AND generated_for_date = ?",
        (repo_id, for_date.isoformat()),
    ).fetchone()
    return row is not None


def insert_summary(
    conn: sqlite3.Connection,
    *,
    repo_id: int,
    for_date: date,
    summary_md: str,
    why_hot_md: str,
    hot_items_md: str,
    model: str,
) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO summaries
        (repo_id, generated_for_date, summary_md, why_hot_md, hot_items_md, model, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            repo_id,
            for_date.isoformat(),
            summary_md,
            why_hot_md,
            hot_items_md,
            model,
            datetime.utcnow().isoformat(timespec="seconds"),
        ),
    )


def latest_summary(conn: sqlite3.Connection, repo_id: int) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT * FROM summaries
        WHERE repo_id = ?
        ORDER BY generated_for_date DESC
        LIMIT 1
        """,
        (repo_id,),
    ).fetchone()


# ---------- abuse ----------

def insert_abuse_flag(
    conn: sqlite3.Connection,
    *,
    flag_date: date,
    repo_id: int,
    suspicious_count: int,
    sample_logins: list[str],
    note: str,
) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO abuse_flags
        (date, repo_id, suspicious_count, sample_logins_json, note)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            flag_date.isoformat(),
            repo_id,
            suspicious_count,
            json.dumps(sample_logins),
            note,
        ),
    )


def abuse_flag_on(conn: sqlite3.Connection, flag_date: date, repo_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM abuse_flags WHERE date = ? AND repo_id = ?",
        (flag_date.isoformat(), repo_id),
    ).fetchone()
