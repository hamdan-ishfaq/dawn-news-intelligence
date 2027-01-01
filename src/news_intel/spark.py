"""The Spark session: the serverless one on Databricks, a capped local one elsewhere."""

import os
import sys
from pathlib import Path

from pyspark.sql import SparkSession

from news_intel.config import Settings

# The jdk4py runtime is trimmed and lacks this optional SIMD module, but Spark 4 always
# asks for it and the JVM refuses to start. The wrapper drops that one argument.
JAVA_WRAPPER = """#!/usr/bin/env bash
args=()
for a in "$@"; do [[ $a == --add-modules=jdk.incubator.vector ]] || args+=("$a"); done
exec "{java}" "${{args[@]}}"
"""


def start(settings: Settings) -> SparkSession:
    if settings.databricks:
        spark = SparkSession.builder.getOrCreate()
        spark.conf.set("spark.sql.session.timeZone", "UTC")
        return spark
    return _local(settings.data_dir)


def _local(data_dir: Path) -> SparkSession:
    import jdk4py
    from delta import configure_spark_with_delta_pip

    scratch = (data_dir / "spark-tmp").resolve()
    java = scratch / "java" / "bin" / "java"
    java.parent.mkdir(parents=True, exist_ok=True)
    java.write_text(JAVA_WRAPPER.format(java=jdk4py.JAVA))
    java.chmod(0o755)
    os.environ["JAVA_HOME"] = str(java.parent.parent)
    os.environ["PYSPARK_PYTHON"] = sys.executable
    os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
    builder = (
        SparkSession.builder.master("local[4]")
        .appName("news-intel")
        .config("spark.driver.memory", os.environ.get("NEWS_INTEL_SPARK_MEMORY", "3g"))
        .config("spark.local.dir", str(scratch))
        .config("spark.sql.shuffle.partitions", "8")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.enabled", "false")
        .config("spark.ui.showConsoleProgress", "false")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config(
            "spark.sql.catalog.spark_catalog",
            "org.apache.spark.sql.delta.catalog.DeltaCatalog",
        )
    )
    # Adds the Delta jar from Maven Central, cached after the first run.
    spark = configure_spark_with_delta_pip(builder).getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
    return spark
