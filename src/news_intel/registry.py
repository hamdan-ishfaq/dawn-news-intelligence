"""Training runs in MLflow and the @champion gate."""

from dataclasses import dataclass

import mlflow
import pandas as pd
from mlflow import MlflowClient
from mlflow.exceptions import MlflowException
from mlflow.models import infer_signature
from sklearn.pipeline import Pipeline

from news_intel import topics
from news_intel.config import Settings

EXPERIMENT = "dawn-news-intelligence"
GATE_METRIC = "macro_f1"


@dataclass(frozen=True)
class Result:
    version: str
    promoted: bool
    metrics: dict[str, float]
    champion_score: float | None


def should_promote(challenger: float, champion: float | None) -> bool:
    """Promote only a strictly better model. A tie keeps the current champion."""
    return champion is None or challenger > champion


def configure(settings: Settings) -> None:
    if settings.databricks:
        mlflow.set_tracking_uri("databricks")
        mlflow.set_registry_uri("databricks-uc")
        mlflow.set_experiment(f"/Shared/{EXPERIMENT}")
        return
    root = settings.data_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    uri = f"sqlite:///{root / 'mlflow.db'}"
    mlflow.set_tracking_uri(uri)
    mlflow.set_registry_uri(uri)
    if mlflow.get_experiment_by_name(EXPERIMENT) is None:
        mlflow.create_experiment(EXPERIMENT, artifact_location=(root / "mlartifacts").as_uri())
    mlflow.set_experiment(EXPERIMENT)


def champion_version(client: MlflowClient, name: str) -> str | None:
    try:
        return str(client.get_model_version_by_alias(name, "champion").version)
    except MlflowException:
        return None


def load_champion(settings: Settings) -> tuple[Pipeline, str]:
    configure(settings)
    version = champion_version(MlflowClient(), settings.model_name)
    if version is None:
        raise RuntimeError("no @champion model yet; run the train step first")
    return mlflow.sklearn.load_model(f"models:/{settings.model_name}/{version}"), version


def register(
    settings: Settings, model: Pipeline, holdout: pd.DataFrame, params: dict[str, object]
) -> Result:
    """Log and register the model, then promote it if it beats the champion on `holdout`."""
    configure(settings)
    name = settings.model_name
    client = MlflowClient()
    metrics = topics.evaluate(model, holdout)
    current = champion_version(client, name)
    champion_score = None
    if current is not None:
        champion = mlflow.sklearn.load_model(f"models:/{name}/{current}")
        champion_score = topics.evaluate(champion, holdout)[GATE_METRIC]
    example = holdout["headline"].head(3)
    with mlflow.start_run():
        mlflow.log_params(params)
        mlflow.log_metrics(metrics)
        info = mlflow.sklearn.log_model(
            model,
            name="model",
            signature=infer_signature(example, model.predict(example)),
            registered_model_name=name,
            serialization_format="cloudpickle",
        )
    version = str(info.registered_model_version)
    client.set_registered_model_alias(name, "challenger", version)
    promoted = should_promote(metrics[GATE_METRIC], champion_score)
    if promoted:
        client.set_registered_model_alias(name, "champion", version)
    return Result(version, promoted, metrics, champion_score)
