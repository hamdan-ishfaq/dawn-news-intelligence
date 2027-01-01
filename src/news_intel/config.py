"""Settings shared by every step. The same code runs on a laptop and on Databricks."""

import os
from dataclasses import dataclass
from pathlib import Path


def on_databricks() -> bool:
    return "DATABRICKS_RUNTIME_VERSION" in os.environ


@dataclass(frozen=True)
class Settings:
    catalog: str = "workspace"
    schema: str = "news_intel"
    volume: str = "raw_files"
    data_dir: Path = Path("data")
    llm_endpoint: str = "databricks-meta-llama-3-3-70b-instruct"
    eval_sample: int = 200
    databricks: bool = False

    @property
    def volume_root(self) -> Path:
        """Where raw and reference files live: a Unity Catalog volume, or a local folder."""
        if self.databricks:
            return Path("/Volumes") / self.catalog / self.schema / self.volume
        return self.data_dir / "volume"

    @property
    def raw_dir(self) -> Path:
        return self.volume_root / "raw"

    @property
    def reference_dir(self) -> Path:
        return self.volume_root / "reference"

    @property
    def model_name(self) -> str:
        if self.databricks:
            return f"{self.catalog}.{self.schema}.topic_model"
        return "news_intel_topic_model"
