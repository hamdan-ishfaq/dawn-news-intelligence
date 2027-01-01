from datetime import date, timedelta

from news_intel import spikes

DAYS = [date(2026, 11, 1) + timedelta(days=i) for i in range(30)]


def test_spike_needs_history_and_a_big_rise() -> None:
    counts = {d: 20 for d in DAYS}
    counts[DAYS[-1]] = 60
    counts[DAYS[5]] = 60
    result = {r.day: r for r in spikes.detect(counts, set(DAYS))}
    assert result[DAYS[-1]].is_spike
    assert result[DAYS[5]].score is None and not result[DAYS[5]].is_spike
    assert [d for d, r in result.items() if r.is_spike] == [DAYS[-1]]


def test_flat_baseline_does_not_flag_small_moves() -> None:
    counts = {d: 20 for d in DAYS}
    counts[DAYS[-1]] = 25
    assert not spikes.detect(counts, set(DAYS))[-1].is_spike


def test_days_without_any_data_are_gaps_not_zeros() -> None:
    observed = set(DAYS[:16]) | {DAYS[-1]}
    counts = {d: 20 for d in observed}
    last = spikes.detect(counts, observed)[-1]
    assert last.baseline_mean == 20
