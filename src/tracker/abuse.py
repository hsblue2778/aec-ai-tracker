"""Star-buy abuse detection. Only inspects repos with star_delta >= ABUSE_DELTA_MIN."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

from . import db
from .config import (
    ABUSE_DELTA_MIN,
    ABUSE_FLAG_RATIO,
    ABUSE_NEW_ACCOUNT_DAYS,
    ABUSE_STARGAZER_SAMPLE,
)
from .github_client import graphql

log = logging.getLogger(__name__)


_QUERY = """
query($owner: String!, $name: String!, $first: Int!) {
  repository(owner: $owner, name: $name) {
    stargazers(first: $first, orderBy: {field: STARRED_AT, direction: DESC}) {
      edges {
        starredAt
        node {
          login
          createdAt
          contributionsCollection {
            totalCommitContributions
            totalIssueContributions
            totalPullRequestContributions
          }
        }
      }
    }
  }
}
"""


def _is_suspicious(node: dict, edge: dict) -> bool:
    created = node.get("createdAt")
    if not created:
        return True
    try:
        created_dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
    except ValueError:
        return True
    age_days = (datetime.now(timezone.utc) - created_dt).days
    if age_days < ABUSE_NEW_ACCOUNT_DAYS:
        return True
    contrib = node.get("contributionsCollection") or {}
    total = (
        (contrib.get("totalCommitContributions") or 0)
        + (contrib.get("totalIssueContributions") or 0)
        + (contrib.get("totalPullRequestContributions") or 0)
    )
    return total == 0


def run_abuse(check_date: date | None = None) -> int:
    """Inspect today's spike repos. Returns number of repos flagged."""
    check_date = check_date or date.today()
    db.init_schema()
    flagged = 0

    with db.connect() as conn:
        rows = list(
            conn.execute(
                """
                SELECT s.repo_id, s.star_delta, r.full_name
                FROM scores s
                JOIN repos r ON r.repo_id = s.repo_id
                WHERE s.date = ? AND s.star_delta >= ?
                """,
                (check_date.isoformat(), ABUSE_DELTA_MIN),
            )
        )
        log.info("%d candidate repos for abuse check", len(rows))
        for row in rows:
            owner, name = row["full_name"].split("/", 1)
            body = graphql(
                _QUERY,
                {"owner": owner, "name": name, "first": ABUSE_STARGAZER_SAMPLE},
            )
            data = body.get("data") or {}
            repo_data = data.get("repository") or {}
            edges = ((repo_data.get("stargazers") or {}).get("edges")) or []
            if not edges:
                continue
            suspicious_logins: list[str] = []
            for e in edges:
                node = e.get("node") or {}
                if _is_suspicious(node, e):
                    if node.get("login"):
                        suspicious_logins.append(node["login"])
            ratio = len(suspicious_logins) / max(len(edges), 1)
            if ratio >= ABUSE_FLAG_RATIO:
                note = (
                    f"별 매수 의심: 최근 별 누른 {len(edges)}명 중 "
                    f"{len(suspicious_logins)}명({ratio*100:.0f}%)이 신생/저활동 계정."
                )
                db.insert_abuse_flag(
                    conn,
                    flag_date=check_date,
                    repo_id=row["repo_id"],
                    suspicious_count=len(suspicious_logins),
                    sample_logins=suspicious_logins[:10],
                    note=note,
                )
                log.info("Flagged %s (%s)", row["full_name"], note)
                flagged += 1
    return flagged
