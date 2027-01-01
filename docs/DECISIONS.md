# Decisions

## Data
- Dawn's robots.txt blocks `/archive` and says no AI training. So this project does not scrape
  dawn.com pages, stores no article bodies and trains no model on Dawn text.
- Live data comes from Dawn's RSS feeds. Only title, link, published time and section are kept.
- History comes from the GDELT DOC 2.0 API (about three months).
- The topic model is trained on the News Category Dataset (CC BY 4.0).

## Tooling
- uv, Python 3.12 (the version on Databricks serverless environment 5).
- Spark, Delta and a Java runtime (jdk4py) are development dependencies only, because
  Databricks provides them.
