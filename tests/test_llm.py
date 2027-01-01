import json
from typing import Any

import pytest

from news_intel import llm

GOOD_BRIEF: dict[str, Any] = {"summary": "s", "themes": [{"title": "t", "detail": "d"}]}


def test_valid_label_with_and_without_a_code_fence() -> None:
    text = '{"topic": "sport", "sentiment": "neutral"}'
    assert llm.validate_label(text) == ("sport", "neutral")
    assert llm.validate_label(f"```json\n{text}\n```") == ("sport", "neutral")


@pytest.mark.parametrize(
    "text",
    [
        None,
        "sport, neutral",
        '["sport"]',
        '{"topic": "sport"}',
        '{"topic": "gossip", "sentiment": "neutral"}',
        '{"topic": "sport", "sentiment": "neutral", "extra": 1}',
    ],
)
def test_invalid_labels_are_rejected(text: str | None) -> None:
    assert llm.validate_label(text) is None


def test_brief_validation() -> None:
    assert llm.validate_brief(json.dumps(GOOD_BRIEF)) == GOOD_BRIEF
    for bad in (
        {**GOOD_BRIEF, "summary": " "},
        {**GOOD_BRIEF, "themes": []},
        {**GOOD_BRIEF, "themes": [{"title": "t"}]},
        {**GOOD_BRIEF, "themes": GOOD_BRIEF["themes"] * 6},
    ):
        assert llm.validate_brief(json.dumps(bad)) is None


def test_query_expression_rejects_a_strange_endpoint() -> None:
    with pytest.raises(ValueError):
        llm.query_expression("x') --", "label", llm.LABEL_SCHEMA)
    assert "failOnError => false" in llm.query_expression("m-1", "label", llm.LABEL_SCHEMA)
    assert llm.reply_text({"result": "x", "errorMessage": "boom"}) is None
    assert llm.reply_text({"result": "x", "errorMessage": None}) == "x"
