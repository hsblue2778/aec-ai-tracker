"""Daily GraphQL snapshot of all candidate repos."""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timezone
from typing import Any

from . import db
from .config import (
    SNAPSHOT_BATCH_SIZE,
    SNAPSHOT_DIR,
    SNAPSHOT_RECENT_LIMIT,
)
from .github_client import GitHubClientError, graphql

log = logging.getLogger(__name__)


def _build_query(batch: list[tuple[int, str]]) -> str:
    """Build a GraphQL query with one repository(...) alias per repo.

    NOTE: We deliberately do NOT request `participants` per issue/PR — that field
    is by far the most expensive in node-count terms, and it routinely triggers
    GitHub's RESOURCE_LIMITS_EXCEEDED on batches of meaningful size. Instead we
    rely on issue+PR comment counts as the activity proxy.
    """
    pieces = []
    for idx, (_repo_id, full_name) in enumerate(batch):
        owner, name = full_name.split("/", 1)
        pieces.append(
            f'r{idx}: repository(owner: "{_gql_escape(owner)}", name: "{_gql_escape(name)}") {{\n'
            f"  databaseId\n"
            f"  nameWithOwner\n"
            f"  stargazerCount\n"
            f"  issues(states: OPEN) {{ totalCount }}\n"
            f"  recentIssues: issues(last: {SNAPSHOT_RECENT_LIMIT}, states: [OPEN, CLOSED], orderBy: {{ field: UPDATED_AT, direction: DESC }}) {{\n"
            f"    nodes {{ number title comments {{ totalCount }} }}\n"
            f"  }}\n"
            f"  recentPRs: pullRequests(last: {SNAPSHOT_RECENT_LIMIT}, orderBy: {{ field: UPDATED_AT, direction: DESC }}) {{\n"
            f"    nodes {{ number title comments {{ totalCount }} }}\n"
            f"  }}\n"
            f"  defaultBranchRef {{\n"
            f"    target {{ ... on Commit {{ history(first: 1) {{ nodes {{ committedDate }} }} }} }}\n"
            f"  }}\n"
            f"}}"
        )
    return "query Batch {\n" + "\n".join(pieces) + "\n}"


def _gql_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _safe_int(d: dict | None, key: str) -> int:
    """Return d[key] coerced to int, or 0 if missing/None."""
    if not d:
        return 0
    val = d.get(key)
    return int(val) if val is not None else 0


def _parse_repo_node(node: dict[str, Any] | None) -> dict[str, Any] | None:
    """Parse a single repo node, tolerating None values from partial-error responses."""
    if not node:
        return None

    issues_container = node.get("recentIssues") or {}
    issues = [i for i in (issues_container.get("nodes") or []) if i is not None]

    prs_container = node.get("recentPRs") or {}
    prs = [p for p in (prs_container.get("nodes") or []) if p is not None]

    issue_comments = sum(_safe_int(i.get("comments"), "totalCount") for i in issues)
    pr_comments = sum(_safe_int(p.get("comments"), "totalCount") for p in prs)

    last_commit_at: datetime | None = None
    branch = node.get("defaultBranchRef") or {}
    target = branch.get("target") or {}
    history = target.get("history") or {}
    history_nodes = [h for h in (history.get("nodes") or []) if h is not None]
    if history_nodes:
        ts = history_nodes[0].get("committedDate")
        if ts:
            try:
                last_commit_at = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            except ValueError:
                last_commit_at = None

    combined: list[dict[str, Any]] = []
    for i in issues:
        num = i.get("number")
        if num is None:
            continue
        combined.append({
            "kind": "issue",
            "number": num,
            "title": i.get("title") or "",
            "comments": _safe_int(i.get("comments"), "totalCount"),
        })
    for p in prs:
        num = p.get("number")
        if num is None:
            continue
        combined.append({
            "kind": "pr",
            "number": num,
            "title": p.get("title") or "",
            "comments": _safe_int(p.get("comments"), "totalCount"),
        })
    combined.sort(key=lambda x: x["comments"], reverse=True)

    return {
        "stars": node.get("stargazerCount") or 0,
        "open_issues": _safe_int(node.get("issues"), "totalCount"),
        "issue_comments_30d": issue_comments,
        "pr_count_30d": len(prs),
        "pr_comments_30d": pr_comments,
        # Participants intentionally omitted; using comment volume as the activity signal.
        "unique_participants_30d": 0,
        "last_commit_at": last_commit_at,
        "hot_items": combined[:5],
    }


def run_snapshot(snap_date: date | None = None) -> int:
    """Capture snapshot for all known repos. Skips repos already snapshotted today
    (idempotent and resumable). Returns count of repos snapshotted in THIS run."""
    snap_date = snap_date or date.today()
    db.init_schema()
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)

    with db.connect() as conn:
        rows = list(conn.execute("SELECT repo_id, full_name FROM repos"))
        already_done = set(db.repos_with_snapshot_on(conn, snap_date))
    if not rows:
        log.warning("No repos in DB. Run `tracker seed` first.")
        return 0

    targets = [
        (r["repo_id"], r["full_name"])
        for r in rows
        if r["repo_id"] not in already_done
    ]
    if not targets:
        log.info("All %d repos already have a snapshot for %s. Nothing to do.",
                 len(rows), snap_date)
        return 0
    log.info(
        "Snapshotting %d repos in batches of %d (%d already done, skipping)",
        len(targets), SNAPSHOT_BATCH_SIZE, len(already_done),
    )

    raw_dump_path = SNAPSHOT_DIR / f"{snap_date.isoformat()}.json"
    raw_dump: dict[str, Any] = {"date": snap_date.isoformat(), "repos": []}
    if raw_dump_path.exists():
        try:
            with open(raw_dump_path, "r", encoding="utf-8") as f:
                raw_dump = json.load(f)
        except (json.JSONDecodeError, OSError):
            pass

    count = 0
    for start in range(0, len(targets), SNAPSHOT_BATCH_SIZE):
        batch = targets[start : start + SNAPSHOT_BATCH_SIZE]
        query = _build_query(batch)
        try:
            body = graphql(query)
        except GitHubClientError as e:
            log.error("Batch %d-%d failed: %s. Skipping.", start, start + len(batch), e)
            continue

        data = body.get("data") or {}
        with db.connect() as conn:
            for idx, (repo_id, full_name) in enumerate(batch):
                node = data.get(f"r{idx}")
                if not node:
                    log.warning("No data for %s (deleted/renamed/over-limit)", full_name)
                    continue
                parsed = _parse_repo_node(node)
                if parsed is None:
                    continue
                db.insert_snapshot(
                    conn,
                    snap_date=snap_date,
                    repo_id=repo_id,
                    stars=parsed["stars"],
                    open_issues=parsed["open_issues"],
                    issue_comments_30d=parsed["issue_comments_30d"],
                    pr_count_30d=parsed["pr_count_30d"],
                    pr_comments_30d=parsed["pr_comments_30d"],
                    unique_participants_30d=parsed["unique_participants_30d"],
                    last_commit_at=parsed["last_commit_at"],
                    hot_items=parsed["hot_items"],
                )
                raw_dump["repos"].append(
                    {
                        "repo_id": repo_id,
                        "full_name": full_name,
                        **{
                            k: (v.isoformat() if isinstance(v, datetime) else v)
                            for k, v in parsed.items()
                        },
                    }
                )
                count += 1
        log.info("Batch %d-%d committed (%d repos done so far)", start, start + len(batch), count)

        raw_dump["captured_at"] = datetime.now(timezone.utc).isoformat()
        with open(raw_dump_path, "w", encoding="utf-8") as f:
            json.dump(raw_dump, f, ensure_ascii=False, indent=2)

    log.info("Snapshot complete. %d new rows for %s. Raw dump: %s",
             count, snap_date, raw_dump_path)
    return count
