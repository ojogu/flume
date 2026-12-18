"""Fill jobs.user_id and uploads.user_id on existing rows from the owner of their API key.

Run from the backend container (it uses the app's own settings and database):

    python -m scripts.backfill_user_id            # dry run: changes nothing
    python -m scripts.backfill_user_id --apply    # make the changes

What it does, for each of `jobs` and `uploads`:
1. Counts the rows, and how many already have user_id.
2. Finds rows with user_id empty and api_key_id set. These are the ones it fills.
3. With --apply: sets user_id = api_keys.user_id for those rows, in one transaction.
4. Re-checks in the same transaction: no row with a key still has an empty user_id, and no
   row's user_id differs from its key's owner. If a check fails, that table is rolled back
   and reported as failed.

Safe to re-run: rows that already have user_id are skipped (WHERE user_id IS NULL). Run it
again after the code that writes user_id is deployed, to catch rows the old code created.

It only ever writes user_id. It never changes api_key_id, updated_at or any other column
(raw SQL, so updated_at is not bumped and the dashboard ordering stays as it is).
Rows with neither api_key_id nor user_id are reported as skipped and left alone.
The dry run reads only and writes nothing.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

TABLES = ("jobs", "uploads")  # fixed list, never user input: names go into the SQL below
SAMPLE_IDS = 10


@dataclass
class Report:
    """What the run found and did. Any failure makes the exit code non-zero."""

    dry_run: bool = True
    total: int = 0
    already_done: int = 0
    changed: int = 0  # "changed now" on apply, "would change" on a dry run
    skipped: list[str] = field(default_factory=list)  # "<item>: <reason>", not errors
    failed: list[str] = field(default_factory=list)  # "<item>: <reason>"
    elapsed: float = 0.0

    @property
    def ok(self) -> bool:
        return not self.failed

    def lines(self) -> list[str]:
        mode = "DRY RUN (nothing changed)" if self.dry_run else "APPLIED"
        out = [
            f"== backfill user_id on jobs and uploads: {mode} ==",
            f"rows found:                        {self.total}",
            f"  already done:                    {self.already_done}",
            f"  changed now / would change:      {self.changed}",
            f"  skipped:                         {len(self.skipped)}",
            f"  failed:                          {len(self.failed)}",
            f"elapsed:                           {self.elapsed:.1f}s",
        ]
        out.extend(f"  SKIPPED {item}" for item in self.skipped)
        out.extend(f"  FAILED {item}" for item in self.failed)
        return out


async def _scalar(session: AsyncSession, sql: str) -> int:
    return (await session.execute(text(sql))).scalar_one()


async def _backfill_table(session: AsyncSession, table: str, report: Report, apply: bool) -> None:
    total = await _scalar(session, f"SELECT count(*) FROM {table}")
    done = await _scalar(session, f"SELECT count(*) FROM {table} WHERE user_id IS NOT NULL")
    fillable = await _scalar(
        session,
        f"SELECT count(*) FROM {table} WHERE user_id IS NULL AND api_key_id IS NOT NULL",
    )
    report.total += total
    report.already_done += done

    orphans = (
        await session.execute(
            text(
                f"SELECT id FROM {table} WHERE user_id IS NULL AND api_key_id IS NULL "
                f"ORDER BY created_at LIMIT {SAMPLE_IDS + 1}"
            )
        )
    ).scalars().all()
    if orphans:
        shown = ", ".join(str(i) for i in orphans[:SAMPLE_IDS])
        more = "..." if len(orphans) > SAMPLE_IDS else ""
        report.skipped.append(f"{table}: rows with no api_key_id and no user_id, no owner to copy ({shown}{more})")

    if not apply:
        report.changed += fillable
        return

    updated = (
        await session.execute(
            text(
                f"UPDATE {table} AS t SET user_id = ak.user_id "
                f"FROM api_keys AS ak WHERE t.api_key_id = ak.id AND t.user_id IS NULL"
            )
        )
    ).rowcount

    still_empty = await _scalar(
        session, f"SELECT count(*) FROM {table} WHERE api_key_id IS NOT NULL AND user_id IS NULL"
    )
    mismatched = await _scalar(
        session,
        f"SELECT count(*) FROM {table} AS t JOIN api_keys AS ak ON t.api_key_id = ak.id "
        f"WHERE t.user_id IS DISTINCT FROM ak.user_id",
    )
    if still_empty or mismatched:
        await session.rollback()
        report.failed.append(
            f"{table}: verification failed, rolled back "
            f"({still_empty} rows with a key still have no user_id, {mismatched} have the wrong user_id). "
            f"If rows were being created during the run, run it again"
        )
        return

    await session.commit()
    report.changed += updated


async def run(session: AsyncSession, *, apply: bool = False) -> Report:
    """Do the work. Pure and testable: the session is passed in. ``apply`` False = dry run."""
    started = time.perf_counter()
    report = Report(dry_run=not apply)

    for table in TABLES:
        try:
            await _backfill_table(session, table, report, apply)
        except Exception as exc:  # one bad table must not stop the other
            await session.rollback()
            report.failed.append(f"{table}: {type(exc).__name__}: {exc}")

    if not apply:
        await session.rollback()  # the dry run only read; end its transaction cleanly
    report.elapsed = time.perf_counter() - started
    return report


async def main(apply: bool) -> int:
    from src.utils.db import async_session

    async with async_session() as session:
        report = await run(session, apply=apply)
    print("\n".join(report.lines()))
    return 0 if report.ok else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--apply", action="store_true", help="write the changes (default: dry run)")
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.apply)))
