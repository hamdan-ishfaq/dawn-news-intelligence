"""Gold: the tables the dashboard, Genie and the weekly brief read."""

from datetime import date

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

from news_intel import spikes
from news_intel.lake import Lake
from news_intel.llm import BRIEFS_SCHEMA

SPIKES_SCHEMA = (
    "day date, section string, articles long, baseline_mean double, "
    "baseline_std double, score double, is_spike boolean"
)
HEADLINES_PER_TOPIC = 15


def daily_volume(articles: DataFrame) -> DataFrame:
    return articles.groupBy(F.col("published_date").alias("day"), "section").agg(
        F.count("*").alias("articles")
    )


def collected_days(bronze: DataFrame) -> set[date]:
    """UTC days on which an RSS read brought at least one new row."""
    days = bronze.filter("source = 'rss'").select(F.substring("fetched_at", 1, 10).alias("day"))
    return {date.fromisoformat(r["day"]) for r in days.distinct().collect()}


def spike_rows(volume: DataFrame, collected: set[date]) -> list[tuple[object, ...]]:
    rows = volume.collect()
    observed = {r["day"] for r in rows}
    series: dict[str, dict] = {"All sections": {}}
    for r in rows:
        series.setdefault(r["section"], {})[r["day"]] = r["articles"]
        series["All sections"][r["day"]] = series["All sections"].get(r["day"], 0) + r["articles"]
    return [
        (d.day, section, d.articles, d.baseline_mean, d.baseline_std, d.score, d.is_spike)
        for section, counts in sorted(series.items())
        for d in spikes.detect(counts, observed, collected)
    ]


def weekly_inputs(scored: DataFrame) -> DataFrame:
    keys = ("week_start", "topic")
    newest = Window.partitionBy(*keys).orderBy(F.col("published_at").desc(), "article_id")
    ranked = scored.withColumn(
        "week_start", F.to_date(F.date_trunc("week", "published_at"))
    ).withColumn("_n", F.row_number().over(newest))
    return ranked.groupBy(*keys).agg(
        F.count("*").alias("articles"),
        F.count(F.when(F.col("sentiment") == "negative", 1)).alias("negative"),
        F.transform(
            F.array_sort(
                F.collect_list(F.when(F.col("_n") <= HEADLINES_PER_TOPIC, F.struct("_n", "title")))
            ),
            lambda item: item["title"],
        ).alias("headlines"),
    )


def build(lake: Lake) -> None:
    articles = lake.read("silver_articles")
    scored = articles.join(lake.read("article_scores"), "article_id")
    day = F.col("published_date").alias("day")

    volume = daily_volume(articles)
    lake.overwrite("gold_daily_volume", volume)
    lake.overwrite(
        "gold_daily_topics", scored.groupBy(day, "topic").agg(F.count("*").alias("articles"))
    )
    counts = [
        F.count(F.when(F.col("sentiment") == name, 1)).alias(name)
        for name in ("positive", "neutral", "negative")
    ]
    lake.overwrite(
        "gold_daily_sentiment",
        scored.groupBy(day, "topic").agg(*counts, F.avg("sentiment_score").alias("mean_score")),
    )
    collected = collected_days(lake.read("bronze_articles"))
    lake.overwrite(
        "gold_spikes", lake.spark.createDataFrame(spike_rows(volume, collected), SPIKES_SCHEMA)
    )
    lake.overwrite("gold_weekly_inputs", weekly_inputs(scored))
    # The dashboard reads this table even before the first brief exists.
    if not lake.exists("weekly_briefs"):
        lake.overwrite("weekly_briefs", lake.spark.createDataFrame([], BRIEFS_SCHEMA))

    bronze = (
        lake.read("bronze_articles")
        .groupBy("source")
        .agg(
            F.count("*").alias("raw_rows"),
            F.max(F.to_timestamp("fetched_at")).alias("last_new_row"),
        )
    )
    silver = (
        articles.select(F.explode("sources").alias("source"), "published_at")
        .groupBy("source")
        .agg(
            F.count("*").alias("articles"),
            F.max("published_at").alias("latest_published"),
        )
    )
    lake.overwrite("gold_source_freshness", bronze.join(silver, "source", "left"))
    lake.overwrite(
        "gold_quarantine",
        lake.read("silver_quarantine").groupBy("source", "reason").agg(F.count("*").alias("rows")),
    )
