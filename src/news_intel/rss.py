"""Dawn RSS feeds. The description and article body in the feed are dropped here."""

import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

from news_intel import http, rawfiles

FEEDS = ("home", "business", "pakistan", "sport", "world")
FEED_URL = "https://www.dawn.com/feeds/{}"
# Short: the job runs again in six hours.
GET = partial(http.get_with_backoff, delays=(5, 20))


def parse_feed(xml: bytes, feed: str, fetched_at: str) -> list[dict[str, str | None]]:
    records: list[dict[str, str | None]] = []
    for item in ET.fromstring(xml).iter("item"):
        category = (item.findtext("category") or "").strip()
        records.append(
            {
                "source": "rss",
                "title": (item.findtext("title") or "").strip(),
                "url": (item.findtext("link") or "").strip(),
                "published": (item.findtext("pubDate") or "").strip(),
                # The item's own category; the feed name if it has none.
                "section": category or (None if feed == "home" else feed.title()),
                "fetched_at": fetched_at,
            }
        )
    return records


def fetch(raw_dir: Path, get: Callable[[str], bytes] = GET) -> int:
    """Fetch every feed into its own raw file. One broken feed does not stop the rest."""
    now = datetime.now(UTC)
    total = 0
    failures: list[str] = []
    for feed in FEEDS:
        try:
            records = parse_feed(get(FEED_URL.format(feed)), feed, now.isoformat())
        except (http.FetchError, ET.ParseError) as error:
            failures.append(f"{feed}: {error}")
            continue
        total += rawfiles.write(raw_dir / "rss" / f"{now:%Y%m%dT%H%M%S}_{feed}.json", records)
    for failure in failures:
        print(f"feed failed: {failure}")
    if len(failures) == len(FEEDS):
        raise http.FetchError("every RSS feed failed")
    return total
