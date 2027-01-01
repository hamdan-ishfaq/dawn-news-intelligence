# Results

All numbers were measured on 1 January 2027 on a laptop (local Spark, `local[4]`, 3 GB driver).
Nothing here was run on Databricks.

## Ingestion
`uv run news-intel fetch-rss bronze silver`, then `uv run python scripts/measure.py`.

| Measure | Value |
|---|---|
| Feeds that exist and were read | home, business, pakistan, sport, world |
| Items returned by one fetch of the five feeds | 146 |
| Bronze rows | 128 (120 RSS, 8 GDELT) |
| Silver articles | 120 |
| Quarantined | 8, all GDELT rows from other sites (`not_dawn`) |
| Date range of articles | 20 December 2026 to 1 January 2027, 12 days with data |
| Articles on 1 January | 54 |
| Sections | Pakistan 39, World 31, Sport 27, Business 21, Newspaper 1, Unknown 1 |
| Quality checks | 6 of 6 passed |

## GDELT history
The DOC 2.0 API returned HTTP 200 with an empty result `{}` for all of these:

- `domainis:dawn.com`, artlist and `timelinevolraw`, `timespan=3months`
- `domainis:www.dawn.com`, artlist, `timespan=3months`
- `domain:dawn.com` and `pakistan domain:dawn.com`, artlist, `timespan=3months`
- `domainis:dawn.com`, 10 October to 10 November 2026
- `domain:dawn.com`, 1 November 2026

As a control, `domainis:tribune.com.pk` with `timespan=1week` returned articles.

`uv run news-intel fetch-history` was also run in the background. The API answered most requests
with HTTP 429, so it was stopped after 5 days of windows (28 December to 1 January): 18 rows
fetched over the runs, all from afterdawn.com, none from dawn.com. The other 87 days of the
backfill have not been fetched. It resumes where it stopped.

## Reruns
`uv run news-intel bronze silver train score gold llm-label evaluate brief`, run twice over the
same raw files, with `scripts/measure.py` after each. The second run added 0 bronze rows. The
only difference between the two outputs was a second row in `model_metrics`: version 2 tied
version 1 and was not promoted.

Table rows after both runs: bronze 128, silver 120, quarantine 8, scores 120, daily volume 25,
daily topics 40, spikes 84, weekly inputs 15, evaluation sample 120.

## Model
`uv run news-intel train` (about 97,000 training and 24,000 holdout headlines).

| Measure on the open holdout | Value |
|---|---|
| Training rows | 96,575 |
| Holdout rows | 24,166 |
| Accuracy | 0.7712 |
| Macro F1 | 0.7089 |
| Always guessing the largest class | 0.2918 |

## On Dawn headlines
`uv run news-intel score evaluate`.

| Measure | Value |
|---|---|
| Same topic as Dawn's section (Business, Sport, World), 79 headlines | 0.544 |
| Agreement with LLM labels | not yet run on Databricks |
| Predicted topics (120 articles) | world 53, business 23, politics 13, sport 10, crime 8, environment 5, science_tech 3, health 3, entertainment 2 |
| Tone (VADER) | negative 43, neutral 43, positive 34 |

The section comparison is a proxy, not accuracy: a World story can fairly be about sport or
business. It is still far below the holdout score, which is what a change from US to Pakistani
headlines would cause.

## Spikes
No day has a spike score yet, because 14 earlier days with data are needed and there are 12
days in total. The detection is covered by tests on made-up series.

## Checks
`uv run ruff check . && uv run mypy && uv run pytest`: clean, 37 tests passed. The bundle and
job files were validated against the Databricks CLI's JSON schema with no errors. The CLI itself
was not run.

## Not yet run on Databricks
Bundle deploy, the three jobs, the volume and Unity Catalog tables, model registration in Unity
Catalog, `ai_query` labels and the weekly brief, the dashboard, Genie, and outbound access to
Dawn, GDELT and Hugging Face from serverless.
