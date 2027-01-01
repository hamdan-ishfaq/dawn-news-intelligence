"""Silver to gold with a small champion model, on the committed fixture."""

import shutil
from pathlib import Path

import pandas as pd

from news_intel import bronze, gold, llm, registry, score, silver, topics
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
