import json
from pathlib import Path

import pandas as pd

from news_intel import registry, topics
from news_intel.config import Settings


def test_gate_promotes_only_a_strictly_better_model() -> None:
    assert registry.should_promote(0.5, None)
    assert registry.should_promote(0.61, 0.6)
    assert not registry.should_promote(0.6, 0.6)
    assert not registry.should_promote(0.59, 0.6)


def test_load_maps_labels_and_keeps_a_fixed_holdout(tmp_path: Path) -> None:
    rows = [{"category": "SPORTS", "headline": f"match {i}"} for i in range(50)]
    rows += [{"category": "PARENTING", "headline": "kids"}]
    path = tmp_path / "d.json"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    train, holdout = topics.load(path)
    assert len(train) + len(holdout) == 50
    assert set(train["topic"]) == {"sport"}
    assert not set(train["headline"]) & set(holdout["headline"])
    assert list(topics.load(path)[1]["headline"]) == list(holdout["headline"])


def test_registry_keeps_champion_when_challenger_is_not_better(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    good = pd.DataFrame(
        {
            "headline": ["goal match win", "bank rupee rate"] * 20,
            "topic": ["sport", "business"] * 20,
        }
    )
    bad = good.assign(topic=good["topic"].iloc[::-1].to_numpy())
    first = registry.register(settings, topics.train(good, min_df=1), good, {})
    assert first.promoted
    second = registry.register(settings, topics.train(bad, min_df=1), good, {})
    assert not second.promoted
    assert registry.load_champion(settings)[1] == first.version
