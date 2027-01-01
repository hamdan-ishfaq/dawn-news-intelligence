"""Writes dashboards/news_intelligence.lvdash.json. Edit this file, not the JSON."""

import json
from pathlib import Path
from typing import Any

OUTPUT = Path(__file__).resolve().parents[1] / "dashboards" / "news_intelligence.lvdash.json"

DATASETS = {
    "totals": """
        SELECT count(*) AS articles, count(DISTINCT published_date) AS days,
               max(published_at) AS latest_published
        FROM silver_articles""",
    "volume": "SELECT day, section, articles FROM gold_daily_volume",
    "briefs": """
        SELECT week_start, summary, themes FROM weekly_briefs
        ORDER BY week_start DESC LIMIT 4""",
    "topics": "SELECT day, topic, articles FROM gold_daily_topics",
    "sentiment": """
        SELECT day, topic,
               stack(3, 'positive', positive, 'neutral', neutral, 'negative', negative)
                 AS (sentiment, articles)
        FROM gold_daily_sentiment""",
    "spikes": """
        SELECT day, section, articles, round(baseline_mean, 1) AS baseline_mean,
               round(score, 2) AS score
        FROM gold_spikes WHERE is_spike ORDER BY day DESC""",
    "scores": "SELECT day, section, score FROM gold_spikes WHERE score IS NOT NULL",
    "freshness": """
        SELECT source, raw_rows, articles, latest_published, latest_fetched,
               round((unix_timestamp() - unix_timestamp(latest_fetched)) / 3600, 1)
                 AS hours_since_fetch
        FROM gold_source_freshness""",
    "quarantine": "SELECT source, reason, rows FROM gold_quarantine ORDER BY rows DESC",
    "checks": "SELECT check_name, passed, detail FROM dq_results",
    "models": """
        SELECT version, promoted, round(accuracy, 4) AS accuracy,
               round(macro_f1, 4) AS macro_f1, round(majority_accuracy, 4) AS majority_accuracy,
               holdout_rows
        FROM model_metrics ORDER BY cast(version AS INT) DESC""",
    "agreement": "SELECT metric, round(value, 4) AS value, n FROM eval_results",
}


def _widget(
    name: str, dataset: str, fields: dict[str, str], spec: dict[str, Any], aggregate: bool
) -> dict[str, Any]:
    query = {
        "datasetName": dataset,
        "fields": [{"name": n, "expression": e} for n, e in fields.items()],
        "disaggregated": not aggregate,
    }
    return {"name": name, "queries": [{"name": "main_query", "query": query}], "spec": spec}


def _frame(title: str) -> dict[str, Any]:
    return {"title": title, "showTitle": True}


def _plain(columns: list[str]) -> dict[str, str]:
    return {c: f"`{c}`" for c in columns}


def counter(name: str, dataset: str, column: str, title: str) -> dict[str, Any]:
    spec = {
        "version": 2,
        "widgetType": "counter",
        "encodings": {"value": {"fieldName": column, "displayName": title}},
        "frame": _frame(title),
    }
    return _widget(name, dataset, _plain([column]), spec, aggregate=False)


def table(name: str, dataset: str, columns: list[str], title: str) -> dict[str, Any]:
    spec = {
        "version": 2,
        "widgetType": "table",
        "encodings": {"columns": [{"fieldName": c, "displayName": c} for c in columns]},
        "frame": _frame(title),
    }
    return _widget(name, dataset, _plain(columns), spec, aggregate=False)


def chart(
    name: str, kind: str, dataset: str, x: str, y: str, color: str, title: str
) -> dict[str, Any]:
    total = f"sum({y})"
    spec = {
        "version": 3,
        "widgetType": kind,
        "encodings": {
            "x": {
                "fieldName": x,
                "scale": {"type": "temporal" if x == "day" else "categorical"},
                "displayName": x,
            },
            "y": {"fieldName": total, "scale": {"type": "quantitative"}, "displayName": y},
            "color": {
                "fieldName": color,
                "scale": {"type": "categorical"},
                "displayName": color,
            },
        },
        "frame": _frame(title),
    }
    fields = {**_plain([x, color]), total: f"SUM(`{y}`)"}
    return _widget(name, dataset, fields, spec, aggregate=True)


def text(name: str, line: str) -> dict[str, Any]:
    return {"name": name, "multilineTextboxSpec": {"lines": [line]}}


def page(name: str, title: str, rows: list[list[tuple[dict[str, Any], int, int]]]) -> dict:
    """Rows of (widget, width, height) on the six-column grid."""
    layout, y = [], 0
    for row in rows:
        x = 0
        for widget, width, height in row:
            position = {"x": x, "y": y, "width": width, "height": height}
            layout.append({"widget": widget, "position": position})
            x += width
        y += max(height for _, _, height in row)
    return {"name": name, "displayName": title, "pageType": "PAGE_TYPE_CANVAS", "layout": layout}


def build() -> dict[str, Any]:
    pages = [
        page(
            "overview",
            "Overview",
            [
                [(text("overview_title", "## Dawn headlines"), 6, 1)],
                [
                    (counter("total", "totals", "articles", "Articles"), 2, 3),
                    (counter("days", "totals", "days", "Days with data"), 2, 3),
                    (counter("latest", "totals", "latest_published", "Latest article"), 2, 3),
                ],
                [
                    (
                        chart(
                            "daily",
                            "bar",
                            "volume",
                            "day",
                            "articles",
                            "section",
                            "Articles per day (UTC)",
                        ),
                        6,
                        6,
                    )
                ],
                [
                    (
                        table(
                            "brief",
                            "briefs",
                            ["week_start", "summary", "themes"],
                            "Weekly brief (written by an LLM)",
                        ),
                        6,
                        6,
                    )
                ],
            ],
        ),
        page(
            "topics",
            "Topics and spikes",
            [
                [
                    (
                        chart(
                            "topic_days",
                            "bar",
                            "topics",
                            "day",
                            "articles",
                            "topic",
                            "Predicted topic per day",
                        ),
                        6,
                        6,
                    )
                ],
                [
                    (
                        chart(
                            "tone",
                            "bar",
                            "sentiment",
                            "topic",
                            "articles",
                            "sentiment",
                            "Headline tone by topic (VADER lexicon)",
                        ),
                        6,
                        6,
                    )
                ],
                [
                    (
                        chart(
                            "spike_scores",
                            "line",
                            "scores",
                            "day",
                            "score",
                            "section",
                            "Spike score (3 or more is a spike)",
                        ),
                        6,
                        5,
                    )
                ],
                [
                    (
                        table(
                            "spike_days",
                            "spikes",
                            ["day", "section", "articles", "baseline_mean", "score"],
                            "Spike days",
                        ),
                        6,
                        5,
                    )
                ],
            ],
        ),
        page(
            "health",
            "Data health",
            [
                [
                    (
                        table(
                            "fresh",
                            "freshness",
                            [
                                "source",
                                "raw_rows",
                                "articles",
                                "latest_published",
                                "latest_fetched",
                                "hours_since_fetch",
                            ],
                            "Source freshness",
                        ),
                        6,
                        4,
                    )
                ],
                [
                    (
                        table(
                            "dq",
                            "checks",
                            ["check_name", "passed", "detail"],
                            "Quality checks (last silver run)",
                        ),
                        3,
                        5,
                    ),
                    (
                        table(
                            "rejected",
                            "quarantine",
                            ["source", "reason", "rows"],
                            "Quarantined rows",
                        ),
                        3,
                        5,
                    ),
                ],
                [
                    (
                        table(
                            "model",
                            "models",
                            [
                                "version",
                                "promoted",
                                "accuracy",
                                "macro_f1",
                                "majority_accuracy",
                                "holdout_rows",
                            ],
                            "Model on the open holdout",
                        ),
                        6,
                        4,
                    )
                ],
                [
                    (
                        table(
                            "agree",
                            "agreement",
                            ["metric", "value", "n"],
                            "Agreement on Dawn headlines (not accuracy)",
                        ),
                        6,
                        4,
                    )
                ],
            ],
        ),
    ]
    datasets = [
        {"name": name, "displayName": name, "queryLines": [query.strip()]}
        for name, query in DATASETS.items()
    ]
    return {"datasets": datasets, "pages": pages}


def render() -> str:
    return json.dumps(build(), indent=2) + "\n"


if __name__ == "__main__":
    OUTPUT.write_text(render())
    print(OUTPUT)
