from datetime import UTC, datetime

import pytest

from news_intel import bronze, parse, quality, rawfiles, silver
from news_intel.lake import Lake

FETCHED = "2027-01-01T12:00:00+00:00"


def test_canonical_url_ignores_slug_host_and_query() -> None:
    a = parse.canonical_url("http://dawn.com/news/12/old-slug?utm=1")
    b = parse.canonical_url("https://www.dawn.com/news/12/new-slug#top")
    assert a == b == ("https://www.dawn.com/news/12", None)


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        ("https://www.afterdawn.com/news/1", "not_dawn"),
        ("https://www.dawn.com/authors/1", "not_article"),
        ("https://aurora.dawn.com/news/1", "not_article"),
    ],
)
def test_other_urls_are_rejected(url: str, reason: str) -> None:
    assert parse.canonical_url(url) == (None, reason)


def test_section_and_entities() -> None:
    assert parse.split_section("Rupee gains - Business - DAWN.COM") == ("Rupee gains", "Business")
    assert parse.split_section("Talks - but no deal") == ("Talks - but no deal", None)
    assert parse.clean_text("PSL&amp;#039;s  record&nbsp;bid") == "PSL's record bid"


def test_times_become_utc() -> None:
    expected = datetime(2027, 1, 1, 12, 40, tzinfo=UTC)
    assert parse.parse_time("Fri, 01 Jan 2027 17:40:00 +0500") == expected
    assert parse.parse_time("20270101T124000Z") == expected
    assert parse.parse_time("Fri, 01 Jan 2027 17:40:00") is None
    assert parse.parse_time("yesterday") is None


@pytest.mark.parametrize(
    ("title", "url", "published", "reason"),
    [
        ("t", None, "20270101T000000Z", "missing_url"),
        (" - Business", "https://www.dawn.com/news/1", "20270101T000000Z", "missing_title"),
        ("t", "https://www.dawn.com/news/1", "", "bad_time"),
        ("t", "https://www.dawn.com/news/1", "20270301T000000Z", "future_time"),
    ],
)
def test_quarantine_reasons(title: str, url: str | None, published: str, reason: str) -> None:
    assert parse.clean(title, url, published, None, FETCHED).reason == reason


def record(source: str, title: str, url: str, published: str, section: str | None = None):
    return {
        "source": source,
        "title": title,
        "url": url,
        "published": published,
        "section": section,
        "fetched_at": FETCHED,
    }


def test_silver_merges_sources_and_quarantines(lake: Lake) -> None:
    rows = [
        record(
            "rss",
            "Rupee gains",
            "https://www.dawn.com/news/1/a",
            "Fri, 01 Jan 2027 10:00:00 +0500",
        ),
        record("gdelt", "Rupee gains - Business", "https://dawn.com/news/1/b", "20270101T090000Z"),
        record("gdelt", "Other site", "https://www.afterdawn.com/news/2", "20270101T090000Z"),
        record("gdelt", "Match - Sport", "https://www.dawn.com/news/3", "20261231T090000Z"),
    ]
    rawfiles.write(lake.settings.raw_dir / "rss" / "one.json", rows)
    bronze.load(lake)
    stats = silver.build(lake)
    assert (stats.articles, stats.valid_rows, stats.quarantined_rows) == (2, 3, 1)
    got = {r["url"][-1]: r for r in lake.read("silver_articles").collect()}
    assert got["1"]["section"] == "Business"
    assert got["1"]["sources"] == ["gdelt", "rss"]
    assert got["1"]["published_at"].astimezone(UTC).hour == 5
    assert got["3"]["section"] == "Sport"
    first = lake.read("silver_articles").orderBy("article_id").collect()
    silver.build(lake)
    assert lake.read("silver_articles").orderBy("article_id").collect() == first


def test_failed_check_raises_and_keeps_old_silver(lake: Lake) -> None:
    rawfiles.write(
        lake.settings.raw_dir / "rss" / "bad.json",
        [record("rss", "t", "https://www.dawn.com/news/1", "nonsense")],
    )
    bronze.load(lake)
    with pytest.raises(quality.DataQualityError, match="articles_not_empty"):
        silver.build(lake)
    assert not lake.exists("silver_articles")
    assert lake.read("dq_results").filter("not passed").count() > 0


def batch(name: str, fetched_at: str, numbers: range, published: str, lake: Lake) -> None:
    rows = [
        record("rss", f"t{n}", f"https://www.dawn.com/news/{n}", published)
        | {"fetched_at": fetched_at}
        for n in numbers
    ]
    rawfiles.write(lake.settings.raw_dir / "rss" / f"{name}.json", rows)


def test_a_broken_feed_is_not_hidden_by_older_good_rows(lake: Lake) -> None:
    batch("old", "2026-12-01T00:00:00+00:00", range(200), "20261201T000000Z", lake)
    bronze.load(lake)
    silver.build(lake)
    # 30 of the newest rows have no readable time: 13% of all rows, 30% of the recent ones.
    batch("good", "2026-12-02T00:00:00+00:00", range(200, 270), "20261202T000000Z", lake)
    batch("bad", "2026-12-03T00:00:00+00:00", range(270, 300), "nonsense", lake)
    bronze.load(lake)
    with pytest.raises(quality.DataQualityError, match="quarantine_share"):
        silver.build(lake)
    assert lake.read("silver_articles").count() == 200
    # Once the feed is healthy again the same bad rows no longer block silver.
    batch("fixed", "2026-12-04T00:00:00+00:00", range(300, 400), "20261204T000000Z", lake)
    bronze.load(lake)
    assert silver.build(lake).articles == 370
