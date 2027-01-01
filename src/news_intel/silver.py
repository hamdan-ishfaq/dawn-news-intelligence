"""Silver: cleaned articles, one per canonical URL, plus the rows that were rejected."""

from dataclasses import asdict

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

from news_intel import parse, quality
from news_intel.lake import Lake

CLEANED = (
    "article_id string, url string, title string, published_at timestamp, "
    "section string, reason string"
)
INPUTS = ("title", "url", "published", "section", "fetched_at")


def cleaned_rows(bronze: DataFrame) -> DataFrame:
    clean = F.udf(lambda *values: asdict(parse.clean(*values)), CLEANED)
    return bronze.withColumn("c", clean(*INPUTS)).select(
        "row_key", "source", "fetched_at", "url", "title", "c"
    )


def split(cleaned: DataFrame) -> tuple[DataFrame, DataFrame, DataFrame]:
    """(valid rows, quarantined rows, one row per article)."""
    quarantine = cleaned.filter("c.reason is not null").select(
        "row_key", "source", "url", "title", F.col("c.reason").alias("reason")
    )
    valid = cleaned.filter("c.reason is null").select("row_key", "source", "fetched_at", "c.*")
    # RSS carries the real publish time; GDELT only the time it saw the page.
    by_article = Window.partitionBy("article_id")
    rank = F.when(F.col("source") == "rss", 0).otherwise(1)
    newest = by_article.orderBy(rank, F.col("fetched_at").desc(), "published_at", "row_key")
    whole = newest.rowsBetween(Window.unboundedPreceding, Window.unboundedFollowing)
    articles = (
        valid.withColumn("_n", F.row_number().over(newest))
        .withColumn("section", F.first("section", ignorenulls=True).over(whole))
        .withColumn(
            "published_at",
            F.coalesce(
                F.min(F.when(F.col("source") == "rss", F.col("published_at"))).over(by_article),
                F.min("published_at").over(by_article),
            ),
        )
        .withColumn("sources", F.array_sort(F.collect_set("source").over(by_article)))
        .filter("_n = 1")
        .select(
            "article_id",
            "url",
            "title",
            "published_at",
            F.to_date("published_at").alias("published_date"),
            F.coalesce("section", F.lit("Unknown")).alias("section"),
            "sources",
        )
    )
    return valid, quarantine, articles


def recent_rows(cleaned: DataFrame) -> tuple[int, int]:
    """(rows, rejected rows) among the newest Dawn rows. Rows of one read are kept together."""
    dawn = cleaned.select("fetched_at", F.col("c.reason").alias("reason")).filter(
        "reason is null or reason != 'not_dawn'"
    )
    newest = dawn.orderBy(F.col("fetched_at").desc()).limit(quality.RECENT_ROWS).collect()
    if len(newest) == quality.RECENT_ROWS:
        dawn = dawn.filter(F.col("fetched_at") >= newest[-1]["fetched_at"])
    return dawn.count(), dawn.filter("reason is not null").count()


def measure(
    bronze: DataFrame,
    cleaned: DataFrame,
    valid: DataFrame,
    quarantine: DataFrame,
    articles: DataFrame,
) -> quality.SilverStats:
    required = ("article_id", "url", "title", "published_at")
    nulls = F.sum(
        sum(
            (F.col(c).isNull().cast("int") for c in required[1:]),
            F.col(required[0]).isNull().cast("int"),
        )
    )
    row = articles.agg(
        F.count("*").alias("n"),
        F.countDistinct("article_id").alias("ids"),
        nulls.alias("nulls"),
        F.count(
            F.when(F.col("published_at") > F.current_timestamp() + F.expr("INTERVAL 1 DAY"), 1)
        ).alias("future"),
    ).first()
    assert row is not None
    recent, recent_bad = recent_rows(cleaned)
    return quality.SilverStats(
        bronze_rows=bronze.count(),
        quarantined_rows=quarantine.count(),
        valid_rows=valid.count(),
        articles=row["n"],
        distinct_ids=row["ids"],
        null_fields=row["nulls"] or 0,
        future_articles=row["future"],
        recent_rows=recent,
        recent_bad_rows=recent_bad,
    )


def build(lake: Lake) -> quality.SilverStats:
    bronze = lake.read("bronze_articles")
    cleaned = cleaned_rows(bronze)
    valid, quarantine, articles = split(cleaned)
    stats = measure(bronze, cleaned, valid, quarantine, articles)
    results = quality.checks(stats)
    lake.overwrite("silver_quarantine", quarantine)
    lake.overwrite(
        "dq_results",
        lake.spark.createDataFrame(
            [(c.name, c.passed, c.detail) for c in results],
            "check_name string, passed boolean, detail string",
        ),
    )
    quality.require(results)
    lake.overwrite("silver_articles", articles)
    return stats
