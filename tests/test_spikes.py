from datetime import date, timedelta

from news_intel import spikes

DAYS = [date(2026, 11, 1) + timedelta(days=i) for i in range(30)]


def test_spike_needs_history_and_a_big_rise() -> None:
    counts = {d: 20 for d in DAYS}
    counts[DAYS[-1]] = 60
    counts[DAYS[5]] = 60
    result = {r.day: r for r in spikes.detect(counts, set(DAYS), set(DAYS))}
    assert result[DAYS[-1]].is_spike
    assert result[DAYS[5]].score is None and not result[DAYS[5]].is_spike
    assert [d for d, r in result.items() if r.is_spike] == [DAYS[-1]]


def test_flat_baseline_does_not_flag_small_moves() -> None:
    counts = {d: 20 for d in DAYS}
    counts[DAYS[-1]] = 25
    assert not spikes.detect(counts, set(DAYS), set(DAYS))[-1].is_spike


def test_days_without_any_data_are_gaps_not_zeros() -> None:
    observed = set(DAYS[:16]) | {DAYS[-1]}
    counts = {d: 20 for d in observed}
    last = spikes.detect(counts, observed, set(DAYS))[-1]
    assert last.baseline_mean == 20


def test_leftover_days_before_collection_are_not_a_baseline() -> None:
    # The first read of a feed returns one old item for each of the 14 days before it.
    counts = {d: 1 for d in DAYS[:14]} | {DAYS[14]: 50}
    result = spikes.detect(counts, set(DAYS[:15]), {DAYS[14]})
    assert all(r.score is None and not r.is_spike for r in result)


def test_a_day_joins_the_baseline_once_the_next_day_was_read_too() -> None:
    counts = {d: 20 for d in DAYS[:15]} | {DAYS[15]: 60}
    observed = set(DAYS[:16])
    assert spikes.detect(counts, observed, observed)[-1].is_spike
    # No read on the last baseline day's following day: one complete day short.
    assert spikes.detect(counts, observed, set(DAYS[:14]) | {DAYS[15]})[-1].score is None
