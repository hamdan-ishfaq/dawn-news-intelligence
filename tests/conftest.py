from collections.abc import Iterator
from pathlib import Path

import pytest
from pyspark.sql import SparkSession

from news_intel.config import Settings
from news_intel.lake import Lake
from news_intel.spark import start


@pytest.fixture(scope="session")
def spark(tmp_path_factory: pytest.TempPathFactory) -> Iterator[SparkSession]:
    session = start(Settings(data_dir=tmp_path_factory.mktemp("spark")))
    yield session
    session.stop()


@pytest.fixture
def lake(spark: SparkSession, tmp_path: Path) -> Lake:
    made = Lake(spark, Settings(data_dir=tmp_path))
    made.ensure()
    return made
