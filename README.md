# Dawn News Intelligence

A news lakehouse for Databricks over Dawn headlines: RSS ingestion, bronze, silver and gold
Delta tables, a topic model with a champion gate, an LLM check and weekly brief, an AI/BI
dashboard and an asset bundle.

This was first built as a three-person course project on Databricks. This repository is a
rebuild by Hamdan with a different data source, and its numbers are its own.

**Status:** the full `rebuild` job ran on Databricks (serverless, Unity Catalog) on 2 January 2027;
all nine steps succeeded. It also runs locally. Schedules are deployed paused.

## Flow

```
Dawn RSS ──┐                          silver_articles ── article_scores ── gold_* ── dashboard, Genie
           ├─ raw files ─ bronze ─ ─ ┤                        │                 └─ weekly brief (LLM)
GDELT ─────┘   (volume)    (MERGE)    silver_quarantine       @champion model (MLflow)
```

## Measured (1 and 2 January 2027)

| | |
|---|---|
| Articles from RSS | 120, dated 20 December 2026 to 1 January 2027 |
| Dawn articles from GDELT | 0 |
| Second run over the same raw files | 0 new bronze rows, same table counts |
| Topic model, open holdout (24,166 headlines) | accuracy 0.771, macro F1 0.709 |
| Majority-class baseline on that holdout | 0.292 |
| Agreement with Dawn's Business, Sport and World sections (79 headlines) | topic model 0.544, LLM 0.582 |
| Topic model agrees with the LLM's topic (120 headlines) | 0.342 |
| Word-list sentiment agrees with the LLM's sentiment (120 headlines) | 0.475 |
| LLM replies that matched the JSON schema | 120 of 120 |
| Spikes | none scored yet: 14 days of collection are needed |

Commands and details are in [docs/RESULTS.md](docs/RESULTS.md).

## When something goes wrong
| Problem | What happens |
|---|---|
| A row cannot be cleaned | it goes to `silver_quarantine` with a reason |
| More than 20% of the newest 100 Dawn rows are rejected | silver is not replaced and the run fails |
| No new RSS row for 24 hours | the `freshness` task of the `ingest` job fails; the tables are still updated |
| A scheduled job fails | Databricks is set to email the person who deployed it |

One broken feed out of five is only printed in the log. The checks run only when a job runs,
so nothing warns while a schedule is paused.

## Limits
- Spikes compare a day only with days that were collected in full, meaning the feeds were read
  that day and the next. None can be scored until 14 such days exist.
- There is no long history. GDELT returned no Dawn articles, so trends build up only from the
  day the ingest job starts. The older items in a feed are not a full record of those days.
- The topic model learned from US headlines. On Dawn it is much weaker than on its holdout.
  The 0.544 figure compares it with section names, which is a rough check and not accuracy.
  It puts many Pakistani politics and cricket headlines under `world`.
- On its own holdout the topic model is weakest on environment and science_tech (F1 0.57) and
  business (0.62).
- Sentiment is a word list. It agrees with the LLM on fewer than half of the headlines.

## Run locally
Needs [uv](https://docs.astral.sh/uv/). Java comes from the `jdk4py` package.

```sh
uv sync
uv run news-intel fetch-rss bronze silver train score gold evaluate
uv run news-intel fetch-history        # GDELT, slow and rate limited, resumes where it stopped
uv run python scripts/measure.py
uv run ruff check . && uv run mypy && uv run pytest
```

The first `train` downloads the dataset (87 MB) to `data/`.

## Deploy to Databricks
Needs the Databricks CLI, `uv` and a SQL warehouse id (SQL Warehouses, your
warehouse, Connection details).

```sh
export DATABRICKS_HOST=https://<your-workspace>
databricks auth login --host "$DATABRICKS_HOST"
databricks bundle validate --var warehouse_id=<id>
databricks bundle deploy --var warehouse_id=<id>
databricks bundle run rebuild --var warehouse_id=<id>
```

`rebuild` must run once before the dashboard shows data or the other jobs can work. Schedules
are paused; unpause `ingest` and `retrain` in the Jobs page when you want them.

Databricks Free Edition limits outbound internet access. If the fetch or the dataset download
fails there, fetch on your machine and copy the files into the volume, then run `rebuild` again:

```sh
databricks fs mkdir dbfs:/Volumes/workspace/news_intel/raw_files/raw/rss
databricks fs cp -r data/volume/raw/rss dbfs:/Volumes/workspace/news_intel/raw_files/raw/rss --overwrite
databricks fs cp data/volume/reference/news_category.json \
  dbfs:/Volumes/workspace/news_intel/raw_files/reference/news_category.json
```

The default LLM endpoint is `databricks-gpt-oss-120b`. Endpoints differ by region; use another
with `--var llm_endpoint=<name>`. The `rebuild` job does not call GDELT, because GDELT has no Dawn
articles; `fetch-history` can still be run by hand.

## Layout
| Path | Content |
|---|---|
| `src/news_intel/` | all logic; `cli.py` is the entry point for both local runs and jobs |
| `resources/`, `databricks.yml` | asset bundle: three serverless jobs and the dashboard |
| `dashboards/` | dashboard file, written by `scripts/build_dashboard.py` |
| `docs/` | [decisions](docs/DECISIONS.md), [results](docs/RESULTS.md), [Genie space](docs/GENIE.md) |

## Data and credit
- Headlines and links belong to Dawn. Only title, link, time and section are stored, and no
  Dawn text is used for training. `tests/fixtures/headlines.json` is a small sample for tests.
- Topic model: Rishabh Misra, "News Category Dataset", arXiv:2209.11429,
  [CC BY 4.0](https://www.kaggle.com/datasets/rmisra/news-category-dataset).
- History source: [The GDELT Project](https://www.gdeltproject.org/).

Code under the MIT licence.
