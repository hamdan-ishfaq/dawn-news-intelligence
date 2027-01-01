"""Silver to gold with a small champion model, on the committed fixture."""

import json
import shutil
from pathlib import Path

import pandas as pd
import pytest

from news_intel import (
    bronze,
    freshness,
    gold,
    llm,
    rawfiles,
    registry,
    score,
    silver,
    topics,
    train,
)
from news_intel.lake import Lake

FIXTURE = Path(__file__).parent / "fixtures" / "headlines.json"
TABLES = (
    "bronze_articles",
    "silver_articles",
    "article_scores",
    "gold_daily_volume",
    "gold_daily_topics",
    "gold_spikes",
    "gold_weekly_inputs",
)


def test_pipeline_runs_twice_without_duplicates(lake: Lake) -> None:
    folder = lake.settings.raw_dir / "fixture"
    folder.mkdir(parents=True)
    shutil.copy(FIXTURE, folder / "headlines.json")
    toy = pd.DataFrame(
        {
            "headline": ["goal match win", "bank rupee rate"] * 20,
            "topic": ["sport", "business"] * 20,
        }
    )
    registry.register(lake.settings, topics.train(toy, min_df=1), toy, {})
    lake.spark.createDataFrame(
        [("1", True, 1.0, 1.0, 0.5, 40, 40)], train.METRICS_SCHEMA
    ).write.format("delta").save(str(lake.settings.data_dir / "lake" / "model_metrics"))

    counts = []
    for _ in range(2):
        bronze.load(lake)
        silver.build(lake)
        score.run(lake)
        gold.build(lake)
        llm.label(lake)
        llm.evaluate(lake)
        counts.append({t: lake.read(t).count() for t in TABLES})
    assert counts[0] == counts[1]
    assert counts[0]["article_scores"] == counts[0]["silver_articles"] > 100
    assert lake.read("eval_sample").count() == min(200, counts[0]["silver_articles"])
    assert not lake.exists("llm_labels")

    # Every dashboard query runs against the tables the pipeline made.
    for name in (
        "silver_articles",
        "gold_daily_volume",
        "weekly_briefs",
        "gold_daily_topics",
        "gold_daily_sentiment",
        "gold_spikes",
        "gold_source_freshness",
        "gold_quarantine",
        "dq_results",
        "model_metrics",
        "eval_results",
    ):
        lake.read(name).createOrReplaceTempView(name)
    dashboard = Path(__file__).parents[1] / "dashboards" / "news_intelligence.lvdash.json"
    for dataset in json.loads(dashboard.read_text())["datasets"]:
        lake.spark.sql("".join(dataset["queryLines"])).collect()


def test_first_read_of_a_feed_raises_no_spike(lake: Lake) -> None:
    fetched = "2026-12-15T12:00:00+00:00"
    days = [1 + i for i in range(14)] + [15] * 30
    rows: list[dict[str, str | None]] = [
        {
            "source": "rss",
            "title": f"headline {n}",
            "url": f"https://www.dawn.com/news/{n}",
            "published": f"202612{day:02d}T090000Z",
            "fetched_at": fetched,
        }
        for n, day in enumerate(days)
    ]
    rawfiles.write(lake.settings.raw_dir / "rss" / "one.json", rows)
    bronze.load(lake)
    silver.build(lake)
    scores = [
        (r["article_id"], "world", 1.0, "neutral", 0.0, "1")
        for r in lake.read("silver_articles").collect()
    ]
    lake.overwrite("article_scores", lake.spark.createDataFrame(scores, score.SCORES_SCHEMA))
    gold.build(lake)
    assert lake.read("gold_spikes").filter("is_spike").count() == 0
    # The same rows read as stale: nothing new has arrived since that day.
    with pytest.raises(freshness.StaleSourceError, match="2026-12-15"):
        freshness.check(lake)
