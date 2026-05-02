"""Korean summary generation (Sonnet 4.6). Triggered for new entries or score spikes."""
from __future__ import annotations

import json
import logging
import re
from datetime import date

import anthropic

from . import db
from .config import (
    ANTHROPIC_API_KEY,
    MODEL_SUMMARIZE,
    SUMMARY_TRIGGER_SCORE,
)

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You write concise Korean briefs about GitHub repositories at the intersection of AEC (architecture, engineering, construction) and AI for a Korean reader who is technical but not a domain insider.

Output exactly three sections, each marked by a header in Korean. Use Markdown.

## 요약
3 lines max. What this repository does.

## 화제 사유
1-2 lines. Why it is trending today, citing concrete numbers (e.g. "별 +320, 평소 대비 8배. 이슈 #142에서 IFC 파싱 정확도 논쟁 진행 중") if signals are provided. If an abuse_warning is set, mention it briefly.

## 주요 항목
For each provided issue/PR, output one line: `- #번호: <Korean translation of title>`.

Terminology policy: keep BIM, IFC, FEA, HVAC, CFD, RL, LLM as English; on first appearance, add a brief Korean clarification in parentheses (e.g., "BIM(건축정보모델링)"). Do not add any sections beyond the three above. No preamble."""


def _client() -> anthropic.Anthropic:
    if not ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY is not set.")
    return anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)


def _split_sections(text: str) -> tuple[str, str, str]:
    """Split the model output into (summary, why, hot_items) by Korean headers."""
    pattern = re.compile(r"^##\s*(요약|화제 사유|주요 항목)\s*$", re.MULTILINE)
    matches = list(pattern.finditer(text))
    if len(matches) < 3:
        return text.strip(), "", ""
    sections: dict[str, str] = {}
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        sections[m.group(1)] = text[start:end].strip()
    return (
        sections.get("요약", "").strip(),
        sections.get("화제 사유", "").strip(),
        sections.get("주요 항목", "").strip(),
    )


def _generate(
    client: anthropic.Anthropic,
    *,
    full_name: str,
    description: str,
    topics: list[str],
    category: str,
    star_delta: int,
    discussion_delta: int,
    star_score: float,
    discussion_score: float,
    final_score: float,
    hot_items: list[dict],
    abuse_warning: str | None,
) -> str:
    user_msg = json.dumps(
        {
            "repository": full_name,
            "description": description,
            "topics": topics,
            "category": category,
            "today_signals": {
                "star_delta": star_delta,
                "discussion_delta": discussion_delta,
                "star_score": round(star_score, 2),
                "discussion_score": round(discussion_score, 2),
                "final_score": round(final_score, 2),
            },
            "hot_items": hot_items,
            "abuse_warning": abuse_warning or "",
        },
        ensure_ascii=False,
        indent=2,
    )
    resp = client.messages.create(
        model=MODEL_SUMMARIZE,
        max_tokens=800,
        system=[
            {
                "type": "text",
                "text": SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        messages=[{"role": "user", "content": user_msg}],
    )
    return "".join(block.text for block in resp.content if block.type == "text")


def run_summarize(for_date: date | None = None, limit: int | None = None) -> int:
    """Generate Korean summaries for repos that newly classified or scored above threshold today.

    Cached: skips repos that already have a summary for the given date.
    """
    for_date = for_date or date.today()
    db.init_schema()
    client = _client()
    written = 0
    with db.connect() as conn:
        # Candidates: today's score rows above threshold OR repos with category but no summary yet.
        score_rows = list(
            conn.execute(
                """
                SELECT s.repo_id, s.star_delta, s.discussion_delta,
                       s.star_score, s.discussion_score, s.final_score,
                       r.full_name, r.description, r.topics_json, r.category,
                       snap.hot_items_json
                FROM scores s
                JOIN repos r ON r.repo_id = s.repo_id
                LEFT JOIN snapshots snap ON snap.repo_id = s.repo_id AND snap.date = s.date
                WHERE s.date = ?
                  AND r.category IS NOT NULL
                  AND (s.final_score >= ? OR NOT EXISTS (
                        SELECT 1 FROM summaries x WHERE x.repo_id = s.repo_id))
                ORDER BY s.final_score DESC
                """,
                (for_date.isoformat(), SUMMARY_TRIGGER_SCORE),
            )
        )
        if limit:
            score_rows = score_rows[:limit]

        for r in score_rows:
            if db.has_summary(conn, r["repo_id"], for_date):
                continue
            topics = json.loads(r["topics_json"]) if r["topics_json"] else []
            hot_items = json.loads(r["hot_items_json"]) if r["hot_items_json"] else []
            abuse = db.abuse_flag_on(conn, for_date, r["repo_id"])
            abuse_warning = abuse["note"] if abuse else None

            text = _generate(
                client,
                full_name=r["full_name"],
                description=r["description"],
                topics=topics,
                category=r["category"],
                star_delta=r["star_delta"],
                discussion_delta=r["discussion_delta"],
                star_score=r["star_score"],
                discussion_score=r["discussion_score"],
                final_score=r["final_score"],
                hot_items=hot_items,
                abuse_warning=abuse_warning,
            )
            summary_md, why_md, hot_md = _split_sections(text)
            db.insert_summary(
                conn,
                repo_id=r["repo_id"],
                for_date=for_date,
                summary_md=summary_md,
                why_hot_md=why_md,
                hot_items_md=hot_md,
                model=MODEL_SUMMARIZE,
            )
            written += 1
    log.info("Generated %d summaries for %s", written, for_date)
    return written
