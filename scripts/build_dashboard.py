"""Writes dashboards/news_intelligence.lvdash.json. Edit this file, not the JSON."""

import json
from pathlib import Path
from typing import Any

OUTPUT = Path(__file__).resolve().parents[1] / "dashboards" / "news_intelligence.lvdash.json"

OVERVIEW = (
    "Headlines from the public RSS feeds of Dawn, a Pakistani newspaper, collected and cleaned "
    "on Databricks. A feed lists only recent items, so the days before collection started look "
    "quieter than they were."
)
TOPICS = (
    "A model trained on US headlines guesses each topic, so it puts many Pakistani politics and "
    "cricket stories under world. Tone comes from a word list. A spike is a day far above "
    "the collected days of the 28 before it. Both spike panels stay empty until 14 such days "
    "exist."
)
HEALTH = (
    "When each source last delivered, which quality checks passed, which rows were rejected and "
    "why, how the model scored on headlines it had not seen, and how often two methods agree."
)

DATASETS = {
    "totals": """
        SELECT count(*) AS articles, count(DISTINCT published_date) AS days,
               max(published_at) AS latest_published
        FROM silver_articles""",
    "volume": "SELECT day, section, articles FROM gold_daily_volume",
    "briefs": """
        SELECT week_start, split_part(line, ': ', 1) AS theme,
               substring(line, locate(': ', line) + 2) AS detail
        FROM (SELECT * FROM weekly_briefs ORDER BY week_start DESC LIMIT 1)
        LATERAL VIEW posexplode(concat(array(concat('Summary: ', summary)), split(themes, '\\n')))
          AS position, line
        ORDER BY position""",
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
        SELECT source, raw_rows, articles, latest_published, last_new_row,
               round((unix_timestamp() - unix_timestamp(last_new_row)) / 3600, 1)
                 AS hours_since_new_row
        FROM gold_source_freshness""",
    "quarantine": "SELECT source, reason, rows FROM gold_quarantine ORDER BY rows DESC",
    "checks": "SELECT check_name, passed, detail FROM dq_results",
    "models": """
        SELECT version, promoted, round(accuracy, 4) AS accuracy,
               round(macro_f1, 4) AS macro_f1, round(majority_accuracy, 4) AS majority_accuracy,
               holdout_rows
        FROM model_metrics ORDER BY cast(version AS INT) DESC""",
    "agreement": """
        SELECT CASE metric
                 WHEN 'section_proxy_topic_agreement' THEN 'Topic model and Dawn section name'
                 WHEN 'llm_topic_agreement' THEN 'Topic model and LLM'
                 WHEN 'llm_sentiment_agreement' THEN 'Word-list tone and LLM'
                 ELSE metric END AS compared,
               concat(round(100 * value, 1), '%') AS agree, n AS headlines
        FROM eval_results""",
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


def _label(column: str) -> str:
    return column.replace("_", " ").capitalize().replace("Macro f1", "Macro F1")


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
        "encodings": {"columns": [{"fieldName": c, "displayName": _label(c)} for c in columns]},
        "frame": _frame(title),
    }
    return _widget(name, dataset, _plain(columns), spec, aggregate=False)


def _colors(field: str) -> dict[str, Any]:
    """Fixed colours where the values have a meaning."""
    tones = {"positive": "#00A972", "neutral": "#919191", "negative": "#D1495B"}
    if field != "sentiment":
        return {}
    return {"mappings": [{"value": value, "color": color} for value, color in tones.items()]}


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
                "displayName": _label(x),
            },
            "y": {"fieldName": total, "scale": {"type": "quantitative"}, "displayName": _label(y)},
            "color": {
                "fieldName": color,
                "scale": {"type": "categorical", **_colors(color)},
                "displayName": _label(color),
            },
        },
        "frame": _frame(title),
    }
    fields = {**_plain([x, color]), total: f"SUM(`{y}`)"}
    return _widget(name, dataset, fields, spec, aggregate=True)


def text(name: str, heading: str, body: str) -> dict[str, Any]:
    lines = [f"## {heading}\n", "\n", body]
    return {"name": name, "multilineTextboxSpec": {"lines": lines}}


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
                [(text("overview_title", "What Dawn is reporting", OVERVIEW), 6, 2)],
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
                            ["week_start", "theme", "detail"],
                            "Latest weekly brief (written by an LLM from headlines only)",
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
                [(text("topics_title", "What the headlines are about", TOPICS), 6, 2)],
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
                [(text("health_title", "Can you trust these numbers?", HEALTH), 6, 2)],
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
                                "last_new_row",
                                "hours_since_new_row",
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
                            ["compared", "agree", "headlines"],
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
