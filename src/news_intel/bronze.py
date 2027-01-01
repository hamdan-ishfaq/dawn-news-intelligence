"""Bronze: every raw row once, as it arrived."""

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

from news_intel.lake import Lake
from news_intel.rawfiles import FIELDS

RAW_SCHEMA = ", ".join(f"{name} STRING" for name in FIELDS)


def with_row_key(raw: DataFrame) -> DataFrame:
    """Key on source, URL and title, so a changed title is kept as a new version."""
    key = F.sha2(
        F.concat_ws(
            "\u001f", *[F.coalesce(F.col(c), F.lit("")) for c in ("source", "url", "title")]
        ),
        256,
    )
    first = Window.partitionBy("row_key").orderBy("fetched_at", "published", "section")
    return (
        raw.withColumn("row_key", key)
        .withColumn("_n", F.row_number().over(first))
        .filter("_n = 1")
        .drop("_n")
    )


def load(lake: Lake) -> int:
    """Merge all raw files into bronze_articles. Returns the number of new rows."""
    raw_dir = lake.settings.raw_dir
    if not any(raw_dir.glob("*/*.json")):
        raise FileNotFoundError(f"no raw files under {raw_dir}; run the fetch steps first")
    raw = lake.spark.read.schema(RAW_SCHEMA).json(f"{raw_dir.resolve()}/*/*.json")
    return lake.merge_insert("bronze_articles", with_row_key(raw), "row_key")
