"""Pydantic schemas used across modules."""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field


class Repo(BaseModel):
    repo_id: int
    full_name: str
    description: str = ""
    topics: list[str] = Field(default_factory=list)
    stars: int = 0
    category: Optional[str] = None
    classified_at: Optional[datetime] = None
    first_seen_date: Optional[date] = None


class SnapshotRow(BaseModel):
    date: date
    repo_id: int
    stars: int
    open_issues: int
    issue_comments_30d: int
    pr_count_30d: int
    pr_comments_30d: int
    unique_participants_30d: int
    last_commit_at: Optional[datetime] = None
    hot_items: list["HotItem"] = Field(default_factory=list)


class HotItem(BaseModel):
    """Top issue or PR title for context in Korean summaries."""

    kind: str  # "issue" | "pr"
    number: int
    title: str
    comments: int


class ScoreRow(BaseModel):
    date: date
    repo_id: int
    star_delta: int
    discussion_delta: int
    star_score: float
    discussion_score: float
    final_score: float
    insufficient_data: bool = False


class Summary(BaseModel):
    repo_id: int
    generated_for_date: date
    summary_md: str
    why_hot_md: str
    hot_items_md: str
    model: str


class AbuseFlag(BaseModel):
    date: date
    repo_id: int
    suspicious_count: int
    sample_logins: list[str]
    note: str = ""


SnapshotRow.model_rebuild()
