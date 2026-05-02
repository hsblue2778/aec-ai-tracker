"""Render output/index.html from DB state."""
from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import db
from .config import (
    CATEGORIES,
    CATEGORY_LABELS_KO,
    OUTPUT_DIR,
    TEMPLATES_DIR,
)

log = logging.getLogger(__name__)

RANGES = ["daily", "weekly", "monthly"]
RANGE_LABELS = {"daily": "일간", "weekly": "주간", "monthly": "월간"}
RANGE_DAYS = {"daily": 1, "weekly": 7, "monthly": 30}


def _md_to_html(text: str) -> str:
    """Tiny markdown-ish formatter: converts `- item` lines to <ul><li>."""
    if not text:
        return ""
    lines = text.splitlines()
    out: list[str] = []
    in_list = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{stripped[2:]}</li>")
        else:
            if in_list:
                out.append("</ul>")
                in_list = False
            if stripped:
                out.append(f"<p>{stripped}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def _build_card(conn, repo_id: int, score_row, snap_row, target_date: date) -> dict[str, Any]:
    repo = db.get_repo(conn, repo_id)
    summary_row = conn.execute(
        """
        SELECT * FROM summaries
        WHERE repo_id = ? AND generated_for_date <= ?
        ORDER BY generated_for_date DESC LIMIT 1
        """,
        (repo_id, target_date.isoformat()),
    ).fetchone()
    abuse = db.abuse_flag_on(conn, target_date, repo_id)
    return {
        "full_name": repo["full_name"] if repo else "(unknown)",
        "description": repo["description"] if repo else "",
        "stars": snap_row["stars"] if snap_row else 0,
        "star_delta": score_row["star_delta"],
        "discussion_delta": score_row["discussion_delta"],
        "final_score": score_row["final_score"],
        "insufficient_data": bool(score_row["insufficient_data"]),
        "summary_md": summary_row["summary_md"] if summary_row else "",
        "why_hot_md": summary_row["why_hot_md"] if summary_row else "",
        "hot_items_md": _md_to_html(summary_row["hot_items_md"]) if summary_row else "",
        "abuse_note": abuse["note"] if abuse else "",
    }


def _collect_for_range(conn, target_date: date, days: int, top_n: int = 20) -> dict[str, list[dict]]:
    """Group top cards per category for a given range."""
    start = target_date - timedelta(days=days - 1)
    if days == 1:
        rows = list(
            conn.execute(
                """
                SELECT s.*, r.category FROM scores s
                JOIN repos r ON r.repo_id = s.repo_id
                WHERE s.date = ? AND r.category IS NOT NULL
                ORDER BY s.final_score DESC
                """,
                (target_date.isoformat(),),
            )
        )
        per_cat: dict[str, list[dict]] = {c: [] for c in CATEGORIES}
        for r in rows:
            cat = r["category"]
            if cat not in per_cat:
                continue
            if len(per_cat[cat]) >= top_n:
                continue
            snap = db.get_snapshot(conn, target_date, r["repo_id"])
            per_cat[cat].append(_build_card(conn, r["repo_id"], r, snap, target_date))
        return per_cat

    # Aggregated range: sum final_score within window
    rows = list(
        conn.execute(
            """
            SELECT s.repo_id,
                   SUM(s.final_score) AS total_score,
                   SUM(s.star_delta) AS total_star_delta,
                   SUM(s.discussion_delta) AS total_disc_delta,
                   MAX(s.insufficient_data) AS insufficient_data,
                   r.category
            FROM scores s
            JOIN repos r ON r.repo_id = s.repo_id
            WHERE s.date >= ? AND s.date <= ? AND r.category IS NOT NULL
            GROUP BY s.repo_id, r.category
            ORDER BY total_score DESC
            """,
            (start.isoformat(), target_date.isoformat()),
        )
    )
    per_cat = {c: [] for c in CATEGORIES}
    for r in rows:
        cat = r["category"]
        if cat not in per_cat or len(per_cat[cat]) >= top_n:
            continue
        snap = db.get_snapshot(conn, target_date, r["repo_id"])
        synthetic = {
            "repo_id": r["repo_id"],
            "star_delta": r["total_star_delta"] or 0,
            "discussion_delta": r["total_disc_delta"] or 0,
            "final_score": r["total_score"] or 0.0,
            "insufficient_data": bool(r["insufficient_data"]),
        }
        per_cat[cat].append(_build_card(conn, r["repo_id"], synthetic, snap, target_date))
    return per_cat


def _latest_score_date(conn) -> date | None:
    row = conn.execute("SELECT MAX(date) AS d FROM scores").fetchone()
    if not row or not row["d"]:
        return None
    return date.fromisoformat(row["d"])


def run_render(target_date: date | None = None, top_n: int = 20) -> str:
    db.init_schema()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "j2"]),
    )
    template = env.get_template("index.html.j2")

    with db.connect() as conn:
        # If caller didn't specify a date OR the requested date has no scores,
        # fall back to the most recent date that does. This avoids "empty page"
        # when render runs on a day after the last daily pipeline.
        if target_date is None:
            target_date = date.today()
        has_today = conn.execute(
            "SELECT 1 FROM scores WHERE date = ? LIMIT 1", (target_date.isoformat(),)
        ).fetchone()
        if not has_today:
            latest = _latest_score_date(conn)
            if latest is not None:
                log.info("No scores for %s; falling back to latest available date %s",
                         target_date, latest)
                target_date = latest
        total_repos = conn.execute("SELECT COUNT(*) AS c FROM repos").fetchone()["c"]
        data = {
            r: _collect_for_range(conn, target_date, RANGE_DAYS[r], top_n) for r in RANGES
        }

    html = template.render(
        today=target_date.isoformat(),
        total_repos=total_repos,
        categories=CATEGORIES,
        category_labels=CATEGORY_LABELS_KO,
        ranges=RANGES,
        range_labels=RANGE_LABELS,
        data=data,
    )
    out_path = OUTPUT_DIR / "index.html"
    out_path.write_text(html, encoding="utf-8")
    log.info("Wrote %s", out_path)
    return str(out_path)
