"""Command-line entry points."""
from __future__ import annotations

import logging
from datetime import date as date_cls
from typing import Optional

import typer

from . import abuse as abuse_mod
from . import classify as classify_mod
from . import render as render_mod
from . import score as score_mod
from . import seed as seed_mod
from . import snapshot as snapshot_mod
from . import summarize as summarize_mod

app = typer.Typer(help="AEC + AI GitHub trending tracker")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


def _parse_date(s: Optional[str]) -> Optional[date_cls]:
    return date_cls.fromisoformat(s) if s else None


@app.command(name="seed")
def cmd_seed():
    """Discover candidate repositories from configured topics."""
    count = seed_mod.run_seed()
    typer.echo(f"Seeded {count} candidate repos.")


@app.command(name="snapshot")
def cmd_snapshot(date: Optional[str] = typer.Option(None, help="YYYY-MM-DD; defaults to today")):
    """Capture today's snapshot for all candidate repos."""
    count = snapshot_mod.run_snapshot(_parse_date(date))
    typer.echo(f"Snapshotted {count} repos.")


@app.command(name="score")
def cmd_score(date: Optional[str] = typer.Option(None, help="YYYY-MM-DD; defaults to today")):
    """Compute today's scores from snapshot deltas."""
    count = score_mod.compute_for_date(_parse_date(date) or date_cls.today())
    typer.echo(f"Wrote {count} score rows.")


@app.command(name="classify")
def cmd_classify(limit: Optional[int] = typer.Option(None, help="cap classifier calls")):
    """Label any unclassified repos via Haiku 4.5."""
    count = classify_mod.run_classify(limit=limit)
    typer.echo(f"Classified {count} repos.")


@app.command(name="summarize")
def cmd_summarize(
    date: Optional[str] = typer.Option(None, help="YYYY-MM-DD; defaults to today"),
    limit: Optional[int] = typer.Option(None, help="cap summary calls"),
):
    """Generate Korean summaries for new entries and score spikes via Sonnet 4.6."""
    count = summarize_mod.run_summarize(for_date=_parse_date(date), limit=limit)
    typer.echo(f"Generated {count} summaries.")


@app.command(name="abuse")
def cmd_abuse(date: Optional[str] = typer.Option(None, help="YYYY-MM-DD; defaults to today")):
    """Inspect today's star-spike repos for abuse."""
    count = abuse_mod.run_abuse(_parse_date(date))
    typer.echo(f"Flagged {count} repos.")


@app.command(name="render")
def cmd_render(date: Optional[str] = typer.Option(None, help="YYYY-MM-DD; defaults to today")):
    """Render the static HTML dashboard."""
    path = render_mod.run_render(_parse_date(date))
    typer.echo(f"Wrote {path}")


@app.command(name="daily")
def cmd_daily(date: Optional[str] = typer.Option(None, help="YYYY-MM-DD; defaults to today")):
    """Run the full daily pipeline: snapshot -> score -> classify -> abuse -> summarize -> render.

    Note: `seed` is a separate one-shot/periodic command, not part of `daily`.
    """
    target = _parse_date(date)
    snap_count = snapshot_mod.run_snapshot(target)
    typer.echo(f"snapshot: {snap_count}")
    score_count = score_mod.compute_for_date(target or date_cls.today())
    typer.echo(f"score: {score_count}")
    cls_count = classify_mod.run_classify()
    typer.echo(f"classify: {cls_count}")
    abuse_count = abuse_mod.run_abuse(target)
    typer.echo(f"abuse: {abuse_count}")
    sum_count = summarize_mod.run_summarize(for_date=target)
    typer.echo(f"summarize: {sum_count}")
    path = render_mod.run_render(target)
    typer.echo(f"render: {path}")


if __name__ == "__main__":
    app()
