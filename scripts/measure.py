"""Print the numbers recorded in docs/RESULTS.md from the local tables.

Run: uv run python scripts/measure.py
"""

from pyspark.sql import functions as F

from news_intel.config import Settings
from news_intel.lake import Lake
from news_intel.spark import start

TABLES = (
    "bronze_articles",
    "silver_articles",
    "silver_quarantine",
    "article_scores",
    "gold_daily_volume",
    "gold_daily_topics",
    "gold_spikes",
    "gold_weekly_inputs",
    "eval_sample",
)


def main() -> None:
    settings = Settings()
    lake = Lake(start(settings), settings)
    for name in TABLES:
        frame = lake.read(name)
        print(f"rows {name}: {frame.count()}")
    articles = lake.read("silver_articles")
    articles.agg(
        F.min("published_at").alias("first"),
        F.max("published_at").alias("last"),
        F.countDistinct("published_date").alias("days"),
        F.countDistinct("article_id").alias("distinct_ids"),
    ).show(truncate=False)
    articles.groupBy("published_date").count().orderBy("published_date").show(100)
    articles.groupBy("section").count().orderBy(F.desc("count")).show()
    for name in ("silver_quarantine",):
        lake.read(name).groupBy("source", "reason").count().show()
    for name in ("gold_source_freshness", "dq_results", "model_metrics", "eval_results"):
        lake.read(name).show(truncate=False)
    spikes = lake.read("gold_spikes")
    print(f"days with a spike score: {spikes.filter('score is not null').count()}")
    print(f"spikes: {spikes.filter('is_spike').count()}")
    lake.read("article_scores").groupBy("topic").count().orderBy(F.desc("count")).show()
    lake.read("article_scores").groupBy("sentiment").count().show()


if __name__ == "__main__":
    main()
