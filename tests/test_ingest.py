import json
import urllib.error
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from news_intel import bronze, gdelt, http, rawfiles, rss
from news_intel.lake import Lake

FEED = b"""<rss version="2.0"><channel><item>
<title>Rupee gains</title><link>https://www.dawn.com/news/1/rupee-gains</link>
<description>BODY TEXT</description><category>Business</category>
<pubDate>Fri, 01 Jan 2027 17:40:00 +0500</pubDate></item></channel></rss>"""


def test_rss_drops_description_and_body(tmp_path: Path) -> None:
    assert rss.fetch(tmp_path, get=lambda url: FEED) == len(rss.FEEDS)
    stored = "".join(p.read_text() for p in (tmp_path / "rss").glob("*.json"))
    assert "BODY TEXT" not in stored
    assert set(json.loads(stored.splitlines()[0])) == set(rawfiles.FIELDS)


def test_backoff_retries_then_gives_up() -> None:
    waits: list[float] = []

    def fail(url: str) -> bytes:
        raise urllib.error.URLError("down")

    with pytest.raises(http.FetchError):
        http.get_with_backoff("u", fetch=fail, sleep=waits.append, delays=(1, 2))
    assert waits == [1, 2]


def test_full_window_is_split_and_resume_skips_done_windows(tmp_path: Path) -> None:
    calls: list[str] = []

    def get(url: str) -> bytes:
        calls.append(url)
        rows = 250 if len(calls) == 1 else 2
        return json.dumps({"articles": [{"title": "t", "url": "u"}] * rows}).encode()

    start = datetime(2026, 10, 1, tzinfo=UTC)
    later = datetime(2026, 12, 1, tzinfo=UTC)
    history = gdelt.History(tmp_path, get=get, sleep=lambda s: None)
    assert history.window(start, start + timedelta(days=1), later) == 4
    assert len(calls) == 3
    assert history.window(start, start + timedelta(days=1), later) == 0
    assert len(calls) == 3


def test_day_windows_are_newest_first() -> None:
    windows = gdelt.day_windows(
        datetime(2026, 12, 30, 5, tzinfo=UTC), datetime(2027, 1, 1, 12, tzinfo=UTC)
    )
    assert [w[0].day for w in windows] == [1, 31, 30]
    assert windows[0][1].hour == 12


def test_bronze_merge_adds_nothing_twice(lake: Lake) -> None:
    row: dict[str, str | None] = {"source": "rss", "title": "A", "url": "u1", "published": "p"}
    nameless: dict[str, str | None] = {"source": "rss", "title": None, "url": None}
    rawfiles.write(lake.settings.raw_dir / "rss" / "one.json", [row, row, nameless])
    assert bronze.load(lake) == 2
    assert bronze.load(lake) == 0
    rawfiles.write(lake.settings.raw_dir / "rss" / "two.json", [row, {**row, "title": "B"}])
    assert bronze.load(lake) == 1
    assert lake.read("bronze_articles").count() == 3


def test_history_gives_up_when_the_api_is_unreachable(tmp_path: Path) -> None:
    calls: list[str] = []

    def get(url: str) -> bytes:
        calls.append(url)
        raise http.FetchError("down")

    history = gdelt.History(tmp_path, get=get, sleep=lambda s: None)
    with pytest.raises(http.FetchError, match="run again to resume"):
        gdelt.fetch(tmp_path, days=30, history=history)
    assert len(calls) == gdelt.MAX_FAILED_IN_A_ROW
