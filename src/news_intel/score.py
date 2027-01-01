"""Topic (the @champion model) and sentiment (the VADER lexicon) for every article.

VADER is rule based and English only. It reads the tone of the words in a headline, not
whether the news is good or bad, and it has not been validated on Dawn.
"""

from typing import Any

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from news_intel import registry
from news_intel.lake import Lake

SCORES_SCHEMA = (
    "article_id string, topic string, topic_confidence double, sentiment string, "
    "sentiment_score double, model_version string"
)


def sentiment_label(score: float) -> str:
    if score >= 0.05:
        return "positive"
    return "negative" if score <= -0.05 else "neutral"


def run(lake: Lake) -> int:
    model, version = registry.load_champion(lake.settings)
    # Headlines are small (a few MB for tens of thousands), so the driver scores them.
    articles: Any = lake.read("silver_articles").select("article_id", "title").toPandas()
    probabilities = model.predict_proba(articles["title"])
    analyzer = SentimentIntensityAnalyzer()
    rows = []
    for article_id, title, row in zip(
        articles["article_id"], articles["title"], probabilities, strict=True
    ):
        best = int(row.argmax())
        score = float(analyzer.polarity_scores(title)["compound"])
        rows.append(
            (
                article_id,
                str(model.classes_[best]),
                float(row[best]),
                sentiment_label(score),
                score,
                version,
            )
        )
    lake.overwrite("article_scores", lake.spark.createDataFrame(rows, SCORES_SCHEMA))
    return len(rows)
