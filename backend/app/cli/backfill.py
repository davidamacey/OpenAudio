"""Run analysis steps on recordings that are already in the library, as one batch job.

Usage (in the backend container): `python -m app.cli.backfill --steps fingerprint,quality,embed`
`[--originals-only] [--dry-run]`. Each ready recording gets the steps (with what they depend on,
such as VAD for quality) as one analyze chain under a single `batch` parent, so progress and
failures show in the Jobs page like any batch.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from typing import cast, get_args

from sqlalchemy.orm import Session

from app.db.enums import JobKind, RequestedVia
from app.db.session import session_scope
from app.jobs import flow
from app.jobs.params import BatchParams
from app.repositories import recordings as rec_repo
from app.schemas.recordings import AnalysisStep, AnalyzeOptions
from app.services.work import build_analyze_chain

PAGE = 500


def parse_steps(raw: str) -> list[AnalysisStep]:
    known = get_args(AnalysisStep)
    steps = [s.strip() for s in raw.split(",") if s.strip()]
    unknown = [s for s in steps if s not in known]
    if unknown or not steps:
        raise ValueError(f"unknown steps {unknown or raw!r}; choose from {', '.join(known)}")
    return [cast(AnalysisStep, s) for s in dict.fromkeys(steps)]


def queue(db: Session, steps: Sequence[AnalysisStep], *, originals_only: bool) -> tuple[str, int]:
    """One batch parent with an analyze chain per ready recording; returns (job id, count)."""
    parent = flow.create(
        db,
        JobKind.batch,
        BatchParams(operation="analyze", params={"steps": list(steps)}),
        via=RequestedVia.ui,
    )
    count, after = 0, 0
    while page := rec_repo.ready_page(
        db, after_id=after, limit=PAGE, originals_only=originals_only
    ):
        for rec in page:
            build_analyze_chain(
                db, rec.id, steps, AnalyzeOptions(), via=RequestedVia.ui, parent=parent
            )
        count += len(page)
        after = page[-1].id
    if count:
        flow.start_children(db, parent)
    else:
        db.delete(parent)
    return str(parent.public_id), count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--steps", required=True, help="comma-separated, e.g. fingerprint,quality,embed"
    )
    parser.add_argument("--originals-only", action="store_true", help="skip derived recordings")
    parser.add_argument("--dry-run", action="store_true", help="count, queue nothing")
    args = parser.parse_args(argv)
    try:
        steps = parse_steps(args.steps)
    except ValueError as exc:
        parser.error(str(exc))
    with session_scope() as db:
        job_id, count = queue(db, steps, originals_only=args.originals_only)
        if args.dry_run:
            db.rollback()
            sys.stdout.write(f"would queue {', '.join(steps)} for {count} recordings\n")
            return 0
    if count == 0:
        sys.stdout.write("no ready recordings; nothing queued\n")
        return 0
    sys.stdout.write(f"queued {', '.join(steps)} for {count} recordings as batch job {job_id}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
