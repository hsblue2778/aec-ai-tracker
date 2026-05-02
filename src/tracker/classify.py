"""LLM category classification (Haiku 4.5). Cached per repo."""
from __future__ import annotations

import json
import logging
from typing import Optional

import anthropic

from . import db
from .config import ANTHROPIC_API_KEY, CATEGORIES, MODEL_CLASSIFY

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You label GitHub repositories at the intersection of AEC (architecture, engineering, construction) and AI into exactly one of these six categories:

- structural_ml: structural analysis, FEA surrogates, topology optimization with ML
- bim_llm: BIM, IFC parsing, drawing/spec automation with LLMs
- generative_design: diffusion-based floorplans, parametric automation, generative architecture
- construction_cv: jobsite computer vision, safety monitoring, progress tracking, point clouds
- hvac_energy_rl: HVAC, building energy simulation, reinforcement learning for control
- robotics_3dprint: construction robotics, autonomous construction, 3D printing for buildings

Reply with a single JSON object: {"category": "<one of the six ids above>"}. If none fit well, pick the closest. No commentary."""


def _client() -> anthropic.Anthropic:
    if not ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY is not set.")
    return anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)


def _classify_one(client: anthropic.Anthropic, full_name: str, description: str, topics: list[str]) -> Optional[str]:
    user_msg = (
        f"Repository: {full_name}\n"
        f"Description: {description or '(none)'}\n"
        f"Topics: {', '.join(topics) if topics else '(none)'}\n"
    )
    try:
        resp = client.messages.create(
            model=MODEL_CLASSIFY,
            max_tokens=100,
            system=[
                {
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=[{"role": "user", "content": user_msg}],
        )
    except anthropic.APIError as e:
        log.warning("Classify failed for %s: %s", full_name, e)
        return None

    text = "".join(block.text for block in resp.content if block.type == "text")
    text = text.strip()
    # Strip code fences if present
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()
    try:
        data = json.loads(text)
        cat = data.get("category", "")
    except json.JSONDecodeError:
        cat = text.strip().strip('"')
    if cat not in CATEGORIES:
        log.warning("Unrecognized category for %s: %r", full_name, cat)
        return None
    return cat


def run_classify(limit: int | None = None) -> int:
    db.init_schema()
    client = _client()
    written = 0
    with db.connect() as conn:
        rows = db.repos_needing_classification(conn, limit=limit)
        log.info("Classifying %d repos", len(rows))
        for row in rows:
            topics = json.loads(row["topics_json"]) if row["topics_json"] else []
            category = _classify_one(client, row["full_name"], row["description"], topics)
            if category:
                db.set_category(conn, row["repo_id"], category)
                written += 1
    return written
