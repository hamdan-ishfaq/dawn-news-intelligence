# Decisions

## Data
- Dawn's robots.txt blocks `/archive`, asks for no AI training and disallows some AI crawlers.
  So this project does not scrape dawn.com pages, stores no article text and trains no model on
  Dawn headlines. It reads the RSS feeds Dawn publishes.
- From each feed item only title, link, published time and section are kept. The description and
  body are dropped before anything is written.
- History was meant to come from the GDELT DOC 2.0 API. On 1 January 2027 it returned no
  dawn.com articles (see RESULTS.md), so the history is whatever the RSS job has collected. The
  GDELT step is kept and tested in case coverage returns.
- GDELT's `domain:dawn.com` also matches other sites ending in "dawn.com". Silver quarantines
  them as `not_dawn`. GDELT's time is when it saw a page, so an RSS time wins when both exist.
- The topic model is trained on the News Category Dataset (CC BY 4.0, checked through Kaggle's
  API on 1 January 2027). The file is downloaded, never committed.

## Tables
- Bronze is insert-only, keyed on source, URL and title, so an edited headline is kept.
- An article's id is a hash of `https://www.dawn.com/news/<number>`. The slug is dropped.
- Silver is rebuilt from bronze each run and only replaced if the quality checks pass.
- Days are UTC days.
- The rejected share is taken over the newest 100 Dawn rows (a whole read is never split).
  Over all of bronze, old good rows would hide a feed that has just broken, and because bronze
  is never edited, a share above 20% would block silver for ever.
- The freshness check is a separate task, so a stale source fails the run without holding back
  the tables. 24 hours is a judgement: Dawn publishes all day.
- A spike baseline uses only days on which the feeds were read, and read again the next day.
  Older items left in a feed would otherwise count as very quiet days. "Read" means the read
  brought at least one new row. If GDELT coverage returns, backfilled days must count too.

## Model
- TF-IDF (words and word pairs) with logistic regression, balanced class weights.
- Nine topics: business, crime, entertainment, environment, health, politics, science_tech,
  sport, world. The mapping is in `topics.py`.
- The holdout is a fixed fifth of the dataset, chosen by a hash of the headline.
- A new model becomes `@champion` only if its macro F1 on that holdout is strictly higher.
  The training data does not change, so the weekly retrain normally keeps the champion.
- Sentiment is the VADER word list (MIT licence), not a trained model.
- Scoring runs on the driver with pandas. The headline volume is small.

## LLM
- `ai_query` labels a fixed sample of headlines for evaluation and writes the weekly brief. Its
  labels are never used for training. Replies must match a JSON schema and are checked again.
- Agreement with the LLM is not accuracy: the LLM can be wrong too.

## Databricks
- The bundle does not contain the workspace host. Bundles cannot use a variable for it, so it
  comes from `DATABRICKS_HOST` or a CLI profile.
- The jobs create the schema and volume themselves. All schedules are deployed paused.
- Spark, Delta and a Java runtime (jdk4py) are development dependencies only.
