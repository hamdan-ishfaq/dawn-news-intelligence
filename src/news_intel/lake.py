"""Delta tables by short name: Unity Catalog tables on Databricks, folders locally."""

from delta.tables import DeltaTable
from pyspark.sql import DataFrame, SparkSession

from news_intel.config import Settings


class Lake:
    def __init__(self, spark: SparkSession, settings: Settings) -> None:
        self.spark = spark
        self.settings = settings

    def ensure(self) -> None:
        """Create the schema and volume on Databricks, or the folders locally."""
        s = self.settings
        if s.databricks:
            self.spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{s.catalog}`.`{s.schema}`")
            self.spark.sql(f"CREATE VOLUME IF NOT EXISTS `{s.catalog}`.`{s.schema}`.`{s.volume}`")
        s.raw_dir.mkdir(parents=True, exist_ok=True)
        s.reference_dir.mkdir(parents=True, exist_ok=True)

    def _name(self, table: str) -> str:
        return f"`{self.settings.catalog}`.`{self.settings.schema}`.`{table}`"

    def _path(self, table: str) -> str:
        return str((self.settings.data_dir / "lake" / table).resolve())

    def exists(self, table: str) -> bool:
        if self.settings.databricks:
            return self.spark.catalog.tableExists(self._name(table))
        return DeltaTable.isDeltaTable(self.spark, self._path(table))

    def read(self, table: str) -> DataFrame:
        if self.settings.databricks:
            return self.spark.table(self._name(table))
        return self.spark.read.format("delta").load(self._path(table))

    def overwrite(self, table: str, frame: DataFrame) -> None:
        writer = frame.write.format("delta").mode("overwrite").option("overwriteSchema", "true")
        if self.settings.databricks:
            writer.saveAsTable(self._name(table))
        else:
            writer.save(self._path(table))

    def merge_insert(self, table: str, frame: DataFrame, key: str) -> int:
        """Insert the rows whose key is new. Returns how many were added."""
        if not self.exists(table):
            self.overwrite(table, frame)
            return self.read(table).count()
        before = self.read(table).count()
        target = (
            DeltaTable.forName(self.spark, self._name(table))
            if self.settings.databricks
            else DeltaTable.forPath(self.spark, self._path(table))
        )
        (
            target.alias("t")
            .merge(frame.alias("s"), f"t.{key} = s.{key}")
            .whenNotMatchedInsertAll()
            .execute()
        )
        return self.read(table).count() - before
