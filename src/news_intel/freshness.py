"""Fails the run when the feeds have stopped giving new rows.

A blocked or empty feed does not break the other steps: they run on the rows already there and
succeed. Without this check, nobody would notice until they read the dashboard.
"""

from datetime import UTC, datetime, timedelta

from pyspark.sql import functions as F

from news_intel.lake import Lake

# Dawn publishes all day, so a day with no new headline means collection is broken.
MAX_QUIET = timedelta(hours=24)


class StaleSourceError(RuntimeError):
    pass


def require_fresh(last_new_row: str | None, now: datetime) -> None:
    """`last_new_row` is the newest `fetched_at` of an RSS row, as ISO text."""
    if last_new_row is None:
        raise StaleSourceError("no RSS row has ever arrived")
    quiet = now - datetime.fromisoformat(last_new_row)
    if quiet > MAX_QUIET:
        hours = quiet.total_seconds() / 3600
        raise StaleSourceError(f"no new RSS row for {hours:.0f} hours, since {last_new_row}")


def check(lake: Lake) -> None:
    rss = lake.read("bronze_articles").filter("source = 'rss'")
    row = rss.agg(F.max("fetched_at").alias("last")).first()
    last = None if row is None else row["last"]
    require_fresh(last, datetime.now(UTC))
    print(f"freshness: newest RSS row arrived {last}")
