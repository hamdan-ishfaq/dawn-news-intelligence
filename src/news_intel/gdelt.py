"""Headline history from the GDELT DOC 2.0 API, resumable and rate limited.

Each request covers a time window and returns at most 250 rows. A full window is split in
two until it fits. A finished window leaves a file behind, so a rerun skips it.
"""

import json
import time
import urllib.parse
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from news_intel import http, rawfiles

API = "https://api.gdeltproject.org/api/v2/doc/doc"
MAX_ROWS = 250
PAUSE_SECONDS = 6.5
MIN_WINDOW = timedelta(minutes=15)
STAMP = "%Y%m%d%H%M%S"
# After this many days in a row fail, the API is unreachable and waiting longer is useless.
MAX_FAILED_IN_A_ROW = 3


def url_for(start: datetime, end: datetime) -> str:
    query = {
        "query": "domain:dawn.com",
        "mode": "artlist",
        "maxrecords": MAX_ROWS,
        "format": "json",
        "sort": "datedesc",
        "startdatetime": start.strftime(STAMP),
        "enddatetime": end.strftime(STAMP),
    }
    return f"{API}?{urllib.parse.urlencode(query)}"


def day_windows(first: datetime, last: datetime) -> list[tuple[datetime, datetime]]:
    """Whole UTC days from `first` up to `last`, newest first."""
    start = first.replace(hour=0, minute=0, second=0, microsecond=0)
    windows = []
    while start < last:
        end = start + timedelta(days=1)
        windows.append((start, min(end, last)))
        start = end
    return windows[::-1]


def parse_response(body: bytes, fetched_at: str) -> list[dict[str, str | None]]:
    # GDELT answers errors in plain text with status 200, so a parse failure is an error.
    # Titles sometimes contain raw control characters, hence strict=False.
    articles = json.loads(body.decode("utf-8", errors="replace"), strict=False).get("articles", [])
    return [
        {
            "source": "gdelt",
            "title": a.get("title"),
            "url": a.get("url"),
            "published": a.get("seendate"),
            "section": None,
            "fetched_at": fetched_at,
        }
        for a in articles
    ]


def _request(url: str) -> bytes:
    body = http.get(url)
    if not body.lstrip().startswith(b"{"):
        raise TimeoutError(f"GDELT did not return JSON: {body[:120]!r}")
    return body


class History:
    def __init__(
        self,
        raw_dir: Path,
        get: Callable[[str], bytes] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.folder = raw_dir / "gdelt"
        self.get = get or (lambda url: http.get_with_backoff(url, fetch=_request))
        self.sleep = sleep
        self.requests = 0
        self.truncated = 0

    def window(self, start: datetime, end: datetime, now: datetime) -> int:
        """Fetch one window, splitting it if it is full. Returns rows written."""
        name = f"{start.strftime(STAMP)}_{end.strftime(STAMP)}"
        path = self.folder / f"{name}.json"
        marker = self.folder / f"{name}.split"
        if path.exists():
            return 0
        if not marker.exists():
            if self.requests:
                self.sleep(PAUSE_SECONDS)
            self.requests += 1
            records = parse_response(self.get(url_for(start, end)), now.isoformat())
            full = len(records) >= MAX_ROWS
            if not full or end - start <= MIN_WINDOW:
                self.truncated += full
                # A window that ends in the last day can still grow: keep it under
                # a name that does not block the next run from asking again.
                if now - end < timedelta(days=1):
                    path = self.folder / f"open_{name}.json"
                written = rawfiles.write(path, records)
                print(f"{name}: {written} rows", flush=True)
                return written
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.touch()
        middle = (start + (end - start) / 2).replace(microsecond=0)
        return self.window(start, middle, now) + self.window(
            middle + timedelta(seconds=1), end, now
        )


def fetch(
    raw_dir: Path, days: int = 92, now: datetime | None = None, history: History | None = None
) -> int:
    now = (now or datetime.now(UTC)).replace(microsecond=0)
    history = history or History(raw_dir)
    total = in_a_row = 0
    failed = []
    for start, end in day_windows(now - timedelta(days=days), now):
        try:
            total += history.window(start, end, now)
            in_a_row = 0
        except (http.FetchError, ValueError) as error:
            failed.append(start.date().isoformat())
            print(f"window {start.date()} failed: {error}", flush=True)
            in_a_row += 1
            if in_a_row >= MAX_FAILED_IN_A_ROW:
                break
    print(f"requests={history.requests} rows={total} full_windows={history.truncated}")
    if failed:
        raise http.FetchError(f"{len(failed)} days failed, run again to resume: {failed}")
    return total
