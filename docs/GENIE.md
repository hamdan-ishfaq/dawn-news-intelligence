# Genie space

Not yet run on Databricks. Create the space in the UI (Genie, New) with the tables and text
below; the bundle does not create it.

## Tables
`silver_articles`, `article_scores`, `gold_daily_volume`, `gold_daily_topics`,
`gold_daily_sentiment`, `gold_spikes`, `gold_weekly_inputs`, `gold_source_freshness`, all in
`workspace.news_intel`.

## Description (paste into the space)
Headlines published by Dawn, collected from its RSS feeds. One row of `silver_articles` is one
article: title, link, publish time in UTC and Dawn section. There is no article text.
`article_scores` holds a predicted topic and a headline tone. Topics come from a model trained
on US news headlines (HuffPost), so they are often wrong for Pakistani news. Tone is the VADER
word list: it reads the wording, not whether the news is good. Dates are UTC. Data starts on the
first day the pipeline ran, so check the date range before talking about trends.

## Instructions
- "Section" means Dawn's section. "Topic" means the predicted topic. Do not mix them.
- Join `article_scores` to `silver_articles` on `article_id`.
- A spike is a row of `gold_spikes` with `is_spike = true`.
- Say how many articles and which dates an answer covers.

## Example questions
1. How many articles were published per section in the last 7 days?
2. Which topics grew this week compared with last week?
3. Show the most negative business headlines from yesterday with their links.
4. Which days were spikes, and what were the headlines on those days?
5. What share of headlines in the World section were given the topic world?
6. When did each source last deliver data?
