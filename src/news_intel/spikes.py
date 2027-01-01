"""Spike detection on daily article counts.

For each day, the baseline is the previous 28 calendar days that were collected in full:

    score = (count - mean) / max(stdev, sqrt(mean), 1)

The floor stops a very flat baseline from turning a small rise into a spike (sqrt(mean)
is the spread that random arrivals would give). A day is a spike when score >= 3 and it
has at least 10 articles. No score is given until 14 baseline days exist. Days without
any data in the whole table are treated as gaps, not as zeros.

A feed lists only recent items, so the days before collection started hold a few leftovers.
Comparing a normal day with those would flag it as a spike. A day is therefore scored only if
the feeds were read on it, and is part of a baseline only if they were also read the next day.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import fmean, pstdev

WINDOW_DAYS = 28
MIN_HISTORY = 14
THRESHOLD = 3.0
MIN_COUNT = 10


@dataclass(frozen=True)
class Day:
    day: date
    articles: int
    baseline_mean: float | None
    baseline_std: float | None
    score: float | None
    is_spike: bool


def detect(counts: Mapping[date, int], observed: set[date], collected: set[date]) -> list[Day]:
    """One row per observed day of one series. `counts` may omit days with no articles.

    `collected` holds the days on which the feeds were read.
    """
    complete = {d for d in observed & collected if d + timedelta(days=1) in collected}
    result = []
    for day in sorted(observed):
        window = (day - timedelta(days=i) for i in range(1, WINDOW_DAYS + 1))
        history = [counts.get(d, 0) for d in window if d in complete]
        count = counts.get(day, 0)
        if day not in collected or len(history) < MIN_HISTORY:
            result.append(Day(day, count, None, None, None, False))
            continue
        mean, std = fmean(history), pstdev(history)
        score = (count - mean) / max(std, math.sqrt(mean), 1.0)
        spike = score >= THRESHOLD and count >= MIN_COUNT
        result.append(Day(day, count, mean, std, score, spike))
    return result
