"""Constants and tunables for the tracker."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
SNAPSHOT_DIR = ROOT_DIR / "snapshots"
OUTPUT_DIR = ROOT_DIR / "output"
TEMPLATES_DIR = ROOT_DIR / "templates"
DB_PATH = DATA_DIR / "tracker.db"

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

GITHUB_REST_BASE = "https://api.github.com"
GITHUB_GRAPHQL_URL = "https://api.github.com/graphql"

SEED_TOPICS: list[str] = [
    "bim",
    "ifc",
    "cad",
    "revit",
    "grasshopper3d",
    "rhino3d",
    "structural-engineering",
    "finite-element-analysis",
    "cfd",
    "openfoam",
    "hvac",
    "building-energy",
    "digital-twin",
    "point-cloud",
    "generative-design",
    "parametric-design",
    "construction",
    "architecture",
]

AI_KEYWORDS: list[str] = [
    "ml",
    "machine-learning",
    "deep-learning",
    "neural",
    "llm",
    "diffusion",
    "reinforcement-learning",
    "computer-vision",
    "transformer",
]

# Per-topic page size for GitHub search. Capped per-page=100, max 10 pages -> 1000.
SEED_PER_TOPIC_LIMIT = 200
STAR_MIN = 50

# Score smoothing constant (denominator floor)
SMOOTHING = 2.0

# Window sizes for moving averages
WINDOW_SHORT_DAYS = 7
WINDOW_LONG_DAYS = 30

# Korean summary trigger threshold
SUMMARY_TRIGGER_SCORE = 3.0

# Abuse detection: only check repos with star_delta >= this
ABUSE_DELTA_MIN = 50
ABUSE_STARGAZER_SAMPLE = 100  # how many recent stargazers to inspect
ABUSE_NEW_ACCOUNT_DAYS = 30
ABUSE_FLAG_RATIO = 0.5  # >= 50% suspicious -> flag

# Models
MODEL_CLASSIFY = "claude-haiku-4-5-20251001"
MODEL_SUMMARIZE = "claude-haiku-4-5-20251001"

# 6 canonical categories (also used by classifier)
CATEGORIES: list[str] = [
    "structural_ml",
    "bim_llm",
    "generative_design",
    "construction_cv",
    "hvac_energy_rl",
    "robotics_3dprint",
]

CATEGORY_LABELS_KO: dict[str, str] = {
    "structural_ml": "구조해석 + ML",
    "bim_llm": "BIM + LLM",
    "generative_design": "생성형 설계",
    "construction_cv": "건설현장 컴퓨터비전",
    "hvac_energy_rl": "HVAC/에너지 + RL",
    "robotics_3dprint": "로보틱스/자동시공/3D프린팅",
}

# Snapshot batching
SNAPSHOT_BATCH_SIZE = 10  # GraphQL aliases per request (kept small to avoid node-limit errors)
SNAPSHOT_RECENT_LIMIT = 15  # how many recent issues/PRs to fetch per repo
SNAPSHOT_PARTICIPANTS_LIMIT = 15  # how many participants per issue/PR
