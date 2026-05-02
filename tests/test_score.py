"""Score normalization unit tests."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from tracker import db, score
from tracker.config import SMOOTHING


def _make_db(tmp_path):
    db_path = tmp_path / "test.db"
    db.init_schema(db_path)
    return db_path


def _seed_repo(conn, repo_id=1, full_name="o/r"):
    conn.execute(
        "INSERT INTO repos (repo_id, full_name, description, topics_json) VALUES (?, ?, '', '[]')",
        (repo_id, full_name),
    )


def test_normalize_smoothing_prevents_blowup():
    # Inactive repo with sudden +10 stars: avg=0, denom=SMOOTHING.
    s = score.normalize(today_delta=10, avg_delta=0.0)
    assert s == pytest.approx(10 / SMOOTHING)


def test_normalize_steady_repo():
    # Repo gaining ~5 per day, today gains 5 -> score ~ 5/(5+SMOOTHING).
    s = score.normalize(today_delta=5, avg_delta=5.0)
    assert s == pytest.approx(5 / (5 + SMOOTHING))


def test_first_day_marks_insufficient_data(tmp_path, monkeypatch):
    db_path = _make_db(tmp_path)
    monkeypatch.setattr("tracker.score.db.DB_PATH", db_path)
    monkeypatch.setattr("tracker.db.DB_PATH", db_path)

    today = date(2026, 5, 1)
    with db.connect(db_path) as conn:
        _seed_repo(conn)
        db.insert_snapshot(
            conn,
            snap_date=today, repo_id=1, stars=100, open_issues=0,
            issue_comments_30d=0, pr_count_30d=0, pr_comments_30d=0,
            unique_participants_30d=0, last_commit_at=None, hot_items=[],
        )

    score.compute_for_date(today)

    with db.connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM scores WHERE repo_id=1 AND date=?", (today.isoformat(),)
        ).fetchone()
    assert row is not None
    assert row["insufficient_data"] == 1
    assert row["final_score"] == 0.0


def test_score_with_history(tmp_path, monkeypatch):
    """Repo with 7 days of history gaining 1 star/day, today +10 -> visible spike."""
    db_path = _make_db(tmp_path)
    monkeypatch.setattr("tracker.score.db.DB_PATH", db_path)
    monkeypatch.setattr("tracker.db.DB_PATH", db_path)

    end = date(2026, 5, 1)
    days = 8  # 7 prior + today
    with db.connect(db_path) as conn:
        _seed_repo(conn)
        for i in range(days):
            d = end - timedelta(days=days - 1 - i)
            stars = 100 + i  # +1 per day, then jump
            if i == days - 1:
                stars = 100 + (days - 2) + 10  # today: +10
            db.insert_snapshot(
                conn,
                snap_date=d, repo_id=1, stars=stars, open_issues=0,
                issue_comments_30d=0, pr_count_30d=0, pr_comments_30d=0,
                unique_participants_30d=0, last_commit_at=None, hot_items=[],
            )

    score.compute_for_date(end)

    with db.connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM scores WHERE repo_id=1 AND date=?", (end.isoformat(),)
        ).fetchone()
    assert row is not None
    assert row["star_delta"] == 10
    assert row["insufficient_data"] == 0
    # avg ~ 1/day, today=10 -> ~ 10/(1+SMOOTHING) = 10/3 ≈ 3.33; final = 0.5 * star_score
    assert row["star_score"] == pytest.approx(10 / (1 + SMOOTHING), rel=1e-3)
    assert row["final_score"] == pytest.approx(0.5 * row["star_score"], rel=1e-6)


def test_negative_delta_clamped(tmp_path, monkeypatch):
    """Star count drop (unstar) shouldn't produce negative score."""
    db_path = _make_db(tmp_path)
    monkeypatch.setattr("tracker.score.db.DB_PATH", db_path)
    monkeypatch.setattr("tracker.db.DB_PATH", db_path)

    today = date(2026, 5, 1)
    yesterday = today - timedelta(days=1)
    with db.connect(db_path) as conn:
        _seed_repo(conn)
        db.insert_snapshot(
            conn, snap_date=yesterday, repo_id=1, stars=100, open_issues=0,
            issue_comments_30d=0, pr_count_30d=0, pr_comments_30d=0,
            unique_participants_30d=0, last_commit_at=None, hot_items=[],
        )
        db.insert_snapshot(
            conn, snap_date=today, repo_id=1, stars=98, open_issues=0,
            issue_comments_30d=0, pr_count_30d=0, pr_comments_30d=0,
            unique_participants_30d=0, last_commit_at=None, hot_items=[],
        )

    score.compute_for_date(today)
    with db.connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM scores WHERE repo_id=1 AND date=?", (today.isoformat(),)
        ).fetchone()
    assert row["star_delta"] == 0
    assert row["final_score"] == 0.0
