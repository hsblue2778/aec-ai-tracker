"""HTTP client wrappers for GitHub REST search and GraphQL."""
from __future__ import annotations

import time
from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from .config import GITHUB_GRAPHQL_URL, GITHUB_REST_BASE, GITHUB_TOKEN


class GitHubClientError(RuntimeError):
    pass


def _auth_headers() -> dict[str, str]:
    if not GITHUB_TOKEN:
        raise GitHubClientError(
            "GITHUB_TOKEN is not set. Add it to .env or the environment."
        )
    return {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "aec-ai-tracker/0.1",
    }


def _respect_rate_limit(resp: httpx.Response) -> None:
    """If primary rate limit is exhausted, sleep until reset."""
    remaining = resp.headers.get("X-RateLimit-Remaining")
    reset = resp.headers.get("X-RateLimit-Reset")
    if remaining is not None and reset is not None and int(remaining) == 0:
        wait_for = max(int(reset) - int(time.time()), 1) + 1
        time.sleep(min(wait_for, 120))  # cap at 2 minutes


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=1, min=2, max=20))
def search_repositories_page(
    *, query: str, page: int, per_page: int = 100
) -> dict[str, Any]:
    """REST search/repositories one page."""
    with httpx.Client(timeout=30, headers=_auth_headers()) as client:
        resp = client.get(
            f"{GITHUB_REST_BASE}/search/repositories",
            params={"q": query, "sort": "stars", "order": "desc",
                    "per_page": per_page, "page": page},
        )
        if resp.status_code == 403:
            _respect_rate_limit(resp)
            resp.raise_for_status()
        if resp.status_code == 422:
            # Search API caps at 1000 results; 422 means we've gone past.
            return {"items": [], "incomplete_results": False, "total_count": 0}
        resp.raise_for_status()
        _respect_rate_limit(resp)
        return resp.json()


_NON_RETRYABLE_ERROR_TYPES = {"NOT_FOUND", "FORBIDDEN", "RESOURCE_LIMITS_EXCEEDED"}


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=1, min=2, max=30))
def graphql(query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
    """Single GraphQL POST.

    Partial-error policy: if every error in the response is one of
    NOT_FOUND / FORBIDDEN / RESOURCE_LIMITS_EXCEEDED, we return whatever data
    came back and let the caller use the populated nodes. Other errors retry.
    """
    import logging
    log = logging.getLogger(__name__)
    with httpx.Client(timeout=60, headers=_auth_headers()) as client:
        resp = client.post(
            GITHUB_GRAPHQL_URL,
            json={"query": query, "variables": variables or {}},
        )
        if resp.status_code == 403:
            _respect_rate_limit(resp)
        resp.raise_for_status()
        body = resp.json()
        if "errors" in body and body["errors"]:
            errors = body["errors"]
            error_types = {e.get("type") for e in errors}
            all_non_retryable = error_types.issubset(_NON_RETRYABLE_ERROR_TYPES)
            has_data = bool(body.get("data"))
            if all_non_retryable and has_data:
                log.warning(
                    "GraphQL partial response (%d errors, types=%s); using returned data.",
                    len(errors), error_types,
                )
                return body
            if not all_non_retryable:
                raise GitHubClientError(f"GraphQL errors: {errors[:3]}")
        return body
