"""Seed list discovery: collect candidate repos from configured topics, filter by AI keywords."""
from __future__ import annotations

import logging
import re
from datetime import date

from . import db
from .config import (
    AI_KEYWORDS,
    SEED_PER_TOPIC_LIMIT,
    SEED_TOPICS,
    STAR_MIN,
)
from .github_client import search_repositories_page

log = logging.getLogger(__name__)

_AI_TOKEN_RE = re.compile(r"[a-z0-9\-]+")


def _matches_ai_keywords(description: str, topics: list[str]) -> bool:
    haystack_tokens = set(t.lower() for t in topics)
    haystack_tokens.update(_AI_TOKEN_RE.findall((description or "").lower()))
    return any(kw in haystack_tokens for kw in AI_KEYWORDS)


def _fetch_topic(topic: str, limit: int) -> list[dict]:
    """Top repos for a single topic, paginating up to `limit`."""
    per_page = 100
    pages = (limit + per_page - 1) // per_page
    items: list[dict] = []
    for page in range(1, pages + 1):
        body = search_repositories_page(
            query=f"topic:{topic}", page=page, per_page=per_page
        )
        page_items = body.get("items", [])
        items.extend(page_items)
        if len(page_items) < per_page:
            break
    return items[:limit]


def collect_seeds() -> list[dict]:
    """Union over all topics, dedupe by repo id."""
    seen: dict[int, dict] = {}
    for topic in SEED_TOPICS:
        log.info("Fetching topic:%s", topic)
        items = _fetch_topic(topic, SEED_PER_TOPIC_LIMIT)
        for it in items:
            seen[it["id"]] = it
    return list(seen.values())


def filter_candidates(items: list[dict]) -> list[dict]:
    out = []
    for it in items:
        if (it.get("stargazers_count") or 0) < STAR_MIN:
            continue
        topics = it.get("topics") or []
        description = it.get("description") or ""
        if not _matches_ai_keywords(description, topics):
            continue
        out.append(it)
    return out


def run_seed() -> int:
    """Discover candidates and upsert into DB. Returns count."""
    db.init_schema()
    raw = collect_seeds()
    log.info("Collected %d unique repos before filtering", len(raw))
    filtered = filter_candidates(raw)
    log.info("After AI keyword + star filter: %d", len(filtered))

    today = date.today()
    with db.connect() as conn:
        for it in filtered:
            db.upsert_repo(
                conn,
                repo_id=it["id"],
                full_name=it["full_name"],
                description=it.get("description") or "",
                topics=it.get("topics") or [],
                today=today,
            )
    return len(filtered)
