"""Score computation: today vs yesterday delta normalized by 30d moving average."""
from __future__ import annotations

import logging
from datetime import date, timedelta

from . import db
from .config import SMOOTHING, WINDOW_LONG_DAYS, WINDOW_SHORT_DAYS

log = logging.getLogger(__name__)


def _discussion_value(row) -> int:
    """Aggregate discussion volume from a snapshot row."""
    return (
        row["issue_comments_30d"]
        + row["pr_comments_30d"]
        + row["unique_participants_30d"]
    )


def _avg_daily_delta(values: list[int]) -> float:
    """Mean of day-over-day deltas. Negative deltas clamped to 0."""
    if len(values) < 2:
        return 0.0
    deltas = []
    for prev, cur in zip(values, values[1:]):
        deltas.append(max(cur - prev, 0))
    if not deltas:
        return 0.0
    return sum(deltas) / len(deltas)


def normalize(today_delta: int, avg_delta: float, smoothing: float = SMOOTHING) -> float:
    """today_delta / (avg + smoothing). avg_delta capped at >= 0."""
    return today_delta / (max(avg_delta, 0.0) + smoothing)


def compute_for_date(score_date: date) -> int:
    """Compute scores for `score_date` for every repo with a snapshot on that date."""
    db.init_schema()
    yesterday = score_date - timedelta(days=1)
    long_start = score_date - timedelta(days=WINDOW_LONG_DAYS)
    short_start = score_date - timedelta(days=WINDOW_SHORT_DAYS)

    written = 0
    with db.connect() as conn:
        repo_ids = db.repos_with_snapshot_on(conn, score_date)
        for repo_id in repo_ids:
            today_row = db.get_snapshot(conn, score_date, repo_id)
            yesterday_row = db.get_snapshot(conn, yesterday, repo_id)
            # History EXCLUDES today's snapshot — averages should reflect baseline,
            # not the day being measured.
            history_long = db.snapshots_for_repo_in_range(
                conn, repo_id, long_start, yesterday
            )

            if not yesterday_row:
                # First-day case for this repo. We can record but mark insufficient_data.
                db.insert_score(
                    conn,
                    score_date=score_date,
                    repo_id=repo_id,
                    star_delta=0,
                    discussion_delta=0,
                    star_score=0.0,
                    discussion_score=0.0,
                    final_score=0.0,
                    insufficient_data=True,
                )
                written += 1
                continue

            star_delta = max(today_row["stars"] - yesterday_row["stars"], 0)
            discussion_delta = max(
                _discussion_value(today_row) - _discussion_value(yesterday_row), 0
            )

            star_history = [r["stars"] for r in history_long]
            discussion_history = [_discussion_value(r) for r in history_long]

            # Use 30d if we have full history; fall back to short window otherwise.
            if len(history_long) >= WINDOW_LONG_DAYS:
                star_avg = _avg_daily_delta(star_history)
                discussion_avg = _avg_daily_delta(discussion_history)
                insufficient = False
            elif len(history_long) >= WINDOW_SHORT_DAYS:
                short_history_star = [
                    r["stars"]
                    for r in history_long
                    if date.fromisoformat(r["date"]) >= short_start
                ]
                short_history_disc = [
                    _discussion_value(r)
                    for r in history_long
                    if date.fromisoformat(r["date"]) >= short_start
                ]
                star_avg = _avg_daily_delta(short_history_star)
                discussion_avg = _avg_daily_delta(short_history_disc)
                insufficient = False
            else:
                # Not enough history -> still produce a raw score using just smoothing.
                star_avg = 0.0
                discussion_avg = 0.0
                insufficient = True

            star_score = normalize(star_delta, star_avg)
            discussion_score = normalize(discussion_delta, discussion_avg)
            final_score = 0.5 * star_score + 0.5 * discussion_score

            db.insert_score(
                conn,
                score_date=score_date,
                repo_id=repo_id,
                star_delta=star_delta,
                discussion_delta=discussion_delta,
                star_score=star_score,
                discussion_score=discussion_score,
                final_score=final_score,
                insufficient_data=insufficient,
            )
            written += 1
    log.info("Wrote %d score rows for %s", written, score_date)
    return written
