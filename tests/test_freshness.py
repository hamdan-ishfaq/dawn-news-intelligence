from datetime import UTC, datetime, timedelta

import pytest

from news_intel import freshness

NOW = datetime(2027, 1, 3, 12, tzinfo=UTC)


def test_a_quiet_day_fails_the_run() -> None:
    freshness.require_fresh((NOW - timedelta(hours=23)).isoformat(), NOW)
    with pytest.raises(freshness.StaleSourceError, match="25 hours"):
        freshness.require_fresh((NOW - timedelta(hours=25)).isoformat(), NOW)
    with pytest.raises(freshness.StaleSourceError, match="ever"):
        freshness.require_fresh(None, NOW)
