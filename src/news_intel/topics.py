"""The topic label set and the model trained on the News Category Dataset.

Dataset: Rishabh Misra, "News Category Dataset", arXiv:2209.11429, CC BY 4.0.
https://www.kaggle.com/datasets/rmisra/news-category-dataset
"""

import hashlib
import json
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.pipeline import Pipeline

from news_intel import http

DATASET_URL = "https://huggingface.co/datasets/heegyu/news-category-dataset/resolve/main/data.json"
DATASET_FILE = "news_category.json"

# Dataset categories that map clearly to a news desk. The others (parenting, travel,
# style and similar, plus the US-only "U.S. NEWS") are left out of training.
CATEGORY_MAP = {
    "POLITICS": "politics",
    "BUSINESS": "business",
    "MONEY": "business",
    "WORLD NEWS": "world",
    "WORLDPOST": "world",
    "THE WORLDPOST": "world",
    "SPORTS": "sport",
    "ENTERTAINMENT": "entertainment",
    "ARTS": "entertainment",
    "ARTS & CULTURE": "entertainment",
    "CULTURE & ARTS": "entertainment",
    "COMEDY": "entertainment",
    "TECH": "science_tech",
    "SCIENCE": "science_tech",
    "WELLNESS": "health",
    "HEALTHY LIVING": "health",
    "ENVIRONMENT": "environment",
    "GREEN": "environment",
    "CRIME": "crime",
}
LABELS = tuple(sorted(set(CATEGORY_MAP.values())))

# Dawn sections that name a topic. Used only to check predictions, never to train.
SECTION_TOPICS = {"Business": "business", "Sport": "sport", "World": "world"}


def ensure_dataset(folder: Path) -> Path:
    """The dataset file, downloading it if needed. It is never committed."""
    path = folder / DATASET_FILE
    if path.exists():
        return path
    folder.mkdir(parents=True, exist_ok=True)
    try:
        body = http.get(DATASET_URL, timeout=600)
    except OSError as error:
        raise FileNotFoundError(
            f"cannot download the training data ({error}). Put {DATASET_URL} at {path} "
            "yourself; on Databricks use `databricks fs cp`."
        ) from error
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(body)
    temporary.replace(path)
    return path


def is_holdout(headline: str) -> bool:
    """A fixed fifth of headlines, chosen by content so it never moves between runs."""
    return int(hashlib.sha256(headline.lower().encode()).hexdigest()[:8], 16) % 5 == 0


def load(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(training rows, holdout rows) with columns headline and topic."""
    with path.open(encoding="utf-8") as lines:
        rows = [json.loads(line) for line in lines if line.strip()]
    frame = pd.DataFrame(
        [
            (r["headline"].strip(), CATEGORY_MAP[r["category"]])
            for r in rows
            if r["category"] in CATEGORY_MAP and r["headline"].strip()
        ],
        columns=["headline", "topic"],
    ).drop_duplicates("headline")
    held = frame["headline"].map(is_holdout)
    return frame[~held], frame[held]


def train(rows: pd.DataFrame, min_df: int = 3) -> Pipeline:
    model = Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    ngram_range=(1, 2), min_df=min_df, max_features=200_000, sublinear_tf=True
                ),
            ),
            ("logreg", LogisticRegression(C=2.0, max_iter=1000, class_weight="balanced")),
        ]
    )
    model.fit(rows["headline"], rows["topic"])
    return model


def evaluate(model: Pipeline, holdout: pd.DataFrame) -> dict[str, float]:
    predicted = model.predict(holdout["headline"])
    names = sorted(set(holdout["topic"]))
    scores = f1_score(holdout["topic"], predicted, labels=names, average=None)
    return {
        **{f"f1_{name}": float(score) for name, score in zip(names, scores, strict=True)},
        "accuracy": float(accuracy_score(holdout["topic"], predicted)),
        "macro_f1": float(f1_score(holdout["topic"], predicted, average="macro")),
        "majority_accuracy": float(holdout["topic"].value_counts(normalize=True).iloc[0]),
        "holdout_rows": float(len(holdout)),
    }
