"""Data quality checks. A failed check stops the job before silver is replaced."""

from dataclasses import dataclass

MAX_BAD_SHARE = 0.2
# The share is taken over the newest rows only. Over all of bronze, old good rows would hide
# a feed that has just broken, and old bad rows (bronze is never edited) could block for ever.
RECENT_ROWS = 100


@dataclass(frozen=True)
class SilverStats:
    bronze_rows: int
    quarantined_rows: int
    valid_rows: int
    articles: int
    distinct_ids: int
    null_fields: int
    future_articles: int
    recent_rows: int  # newest Dawn rows; rows from other sites are not counted
    recent_bad_rows: int


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str


class DataQualityError(RuntimeError):
    pass


def checks(s: SilverStats) -> list[Check]:
    share = s.recent_bad_rows / s.recent_rows if s.recent_rows else 0.0
    return [
        Check("articles_not_empty", s.articles > 0, f"{s.articles} articles"),
        Check("article_id_unique", s.articles == s.distinct_ids, f"{s.distinct_ids} ids"),
        Check("required_fields_present", s.null_fields == 0, f"{s.null_fields} nulls"),
        Check("no_future_published", s.future_articles == 0, f"{s.future_articles} future"),
        Check(
            "rows_reconcile",
            s.bronze_rows == s.quarantined_rows + s.valid_rows,
            f"{s.bronze_rows} = {s.quarantined_rows} quarantined + {s.valid_rows} valid",
        ),
        Check(
            "quarantine_share",
            share <= MAX_BAD_SHARE,
            f"{share:.3f} of the newest {s.recent_rows} Dawn rows",
        ),
    ]


def require(results: list[Check]) -> None:
    failed = [f"{c.name} ({c.detail})" for c in results if not c.passed]
    if failed:
        raise DataQualityError("data quality checks failed: " + "; ".join(failed))
