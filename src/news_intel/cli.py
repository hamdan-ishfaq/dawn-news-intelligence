"""Command line entry point, also used by the Databricks jobs."""

import argparse
from collections.abc import Callable
from pathlib import Path

from news_intel import bronze, freshness, gdelt, gold, llm, rss, score, silver, train
from news_intel.config import Settings, on_databricks
from news_intel.lake import Lake
from news_intel.spark import start


def _fetch_rss(lake: Lake) -> None:
    print(f"rss rows written: {rss.fetch(lake.settings.raw_dir)}")


def _fetch_history(lake: Lake) -> None:
    gdelt.fetch(lake.settings.raw_dir)


STEPS: dict[str, Callable[[Lake], object]] = {
    "fetch-rss": _fetch_rss,
    "fetch-history": _fetch_history,
    "bronze": lambda lake: print(f"bronze new rows: {bronze.load(lake)}"),
    "freshness": freshness.check,
    "silver": lambda lake: print(silver.build(lake)),
    "train": lambda lake: print(train.run(lake)),
    "score": lambda lake: print(f"scored: {score.run(lake)}"),
    "gold": gold.build,
    "llm-label": llm.label,
    "evaluate": llm.evaluate,
    "brief": llm.brief,
}


def parse_args(argv: list[str] | None = None) -> tuple[list[str], Settings]:
    defaults = Settings()
    parser = argparse.ArgumentParser(prog="news-intel")
    parser.add_argument("steps", nargs="+", choices=list(STEPS))
    parser.add_argument("--catalog", default=defaults.catalog)
    parser.add_argument("--schema", default=defaults.schema)
    parser.add_argument("--volume", default=defaults.volume)
    parser.add_argument("--data-dir", type=Path, default=defaults.data_dir)
    parser.add_argument("--llm-endpoint", default=defaults.llm_endpoint)
    parser.add_argument("--eval-sample", type=int, default=defaults.eval_sample)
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
    return args.steps, settings


def main(argv: list[str] | None = None) -> None:
    steps, settings = parse_args(argv)
    lake = Lake(start(settings), settings)
    lake.ensure()
    for step in steps:
        print(f"== {step}", flush=True)
        STEPS[step](lake)


if __name__ == "__main__":
    main()
