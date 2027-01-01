"""Command line entry point, also used by the Databricks jobs."""

import argparse
from pathlib import Path

from news_intel import bronze, gdelt, rss, silver
from news_intel.config import Settings, on_databricks
from news_intel.lake import Lake
from news_intel.spark import start

FETCH_STEPS = ("fetch-rss", "fetch-history")
STEPS = (*FETCH_STEPS, "bronze", "silver")


def parse_args(argv: list[str] | None = None) -> tuple[list[str], Settings, int]:
    defaults = Settings()
    parser = argparse.ArgumentParser(prog="news-intel")
    parser.add_argument("steps", nargs="+", choices=STEPS)
    parser.add_argument("--catalog", default=defaults.catalog)
    parser.add_argument("--schema", default=defaults.schema)
    parser.add_argument("--volume", default=defaults.volume)
    parser.add_argument("--data-dir", type=Path, default=defaults.data_dir)
    parser.add_argument("--llm-endpoint", default=defaults.llm_endpoint)
    parser.add_argument("--eval-sample", type=int, default=defaults.eval_sample)
    parser.add_argument("--history-days", type=int, default=92)
    args = parser.parse_args(argv)
    settings = Settings(
        catalog=args.catalog,
        schema=args.schema,
        volume=args.volume,
        data_dir=args.data_dir,
        llm_endpoint=args.llm_endpoint,
        eval_sample=args.eval_sample,
        databricks=on_databricks(),
    )
    return args.steps, settings, args.history_days


def run(step: str, lake: Lake, history_days: int) -> None:
    settings = lake.settings
    if step == "fetch-rss":
        print(f"rss rows written: {rss.fetch(settings.raw_dir)}")
    elif step == "fetch-history":
        gdelt.fetch(settings.raw_dir, history_days)
    elif step == "bronze":
        print(f"bronze new rows: {bronze.load(lake)}")
    elif step == "silver":
        print(silver.build(lake))


def main(argv: list[str] | None = None) -> None:
    steps, settings, history_days = parse_args(argv)
    # Spark is only needed once a step touches tables.
    lake = Lake(start(settings), settings)
    lake.ensure()
    for step in steps:
        run(step, lake, history_days)


if __name__ == "__main__":
    main()
