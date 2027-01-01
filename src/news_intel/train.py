"""The train step: fit on the open dataset, register, gate, record."""

from news_intel import registry, topics
from news_intel.lake import Lake

METRICS_SCHEMA = (
    "version string, promoted boolean, accuracy double, macro_f1 double, "
    "majority_accuracy double, holdout_rows long, train_rows long"
)


def run(lake: Lake) -> registry.Result:
    training, holdout = topics.load(topics.ensure_dataset(lake.settings.reference_dir))
    model = topics.train(training)
    result = registry.register(
        lake.settings,
        model,
        holdout,
        {"model": "tfidf+logreg", "train_rows": len(training), "C": 2.0},
    )
    row = (
        result.version,
        result.promoted,
        result.metrics["accuracy"],
        result.metrics["macro_f1"],
        result.metrics["majority_accuracy"],
        len(holdout),
        len(training),
    )
    lake.merge_insert("model_metrics", lake.spark.createDataFrame([row], METRICS_SCHEMA), "version")
    return result
