"""Data quality checks. A failed check stops the job before silver is replaced."""

from dataclasses import dataclass

MAX_BAD_SHARE = 0.2


@dataclass(frozen=True)
class SilverStats:
    bronze_rows: int
    quarantined_rows: int
    not_dawn_rows: int
    valid_rows: int
    articles: int
    distinct_ids: int
    null_fields: int
    future_articles: int


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str


class DataQualityError(RuntimeError):
    pass


def checks(s: SilverStats) -> list[Check]:
    # Rows from other sites are an expected part of the GDELT domain match, so they are
    # left out of the share of Dawn rows that could not be used.
    dawn_rows = s.bronze_rows - s.not_dawn_rows
    bad = s.quarantined_rows - s.not_dawn_rows
    share = bad / dawn_rows if dawn_rows else 0.0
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
        Check("quarantine_share", share <= MAX_BAD_SHARE, f"{share:.3f} of Dawn rows"),
    ]


def require(results: list[Check]) -> None:
    failed = [f"{c.name} ({c.detail})" for c in results if not c.passed]
    if failed:
        raise DataQualityError("data quality checks failed: " + "; ".join(failed))
