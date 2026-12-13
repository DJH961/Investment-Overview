"""Phase classification and "last seen" merging for the extended-hours probe."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from hypothesis import given, settings
from hypothesis import strategies as st

from investment_dashboard.domain import extended_hours_probe as eh

NY = ZoneInfo("America/New_York")
D = Decimal


def et(y: int, m: int, d: int, hh: int, mm: int = 0) -> datetime:
    return datetime(y, m, d, hh, mm, tzinfo=NY).astimezone(UTC)


def test_golden_phases_across_a_wednesday_and_the_weekend() -> None:
    times = [
        et(2026, 12, 9, 3, 55),  # before 04:00 -> the night session of Tue evening
        et(2026, 12, 9, 4, 0),
        et(2026, 12, 9, 9, 25),
        et(2026, 12, 9, 9, 30),
        et(2026, 12, 9, 15, 55),
        et(2026, 12, 9, 16, 0),
        et(2026, 12, 9, 19, 55),
        et(2026, 12, 9, 20, 0),
        et(2026, 12, 9, 20, 55),
        et(2026, 12, 9, 21, 0),
        et(2026, 12, 12, 12, 0),  # Saturday
        et(2026, 12, 11, 20, 30),  # Friday night
        et(2026, 12, 3, 22, 0),  # Thursday before the night sessions existed
    ]
    assert eh.classify_times(times) == [
        "overnight",
        "pre",
        "pre",
        "regular",
        "regular",
        "post",
        "post",
        "break",
        "break",
        "overnight",
        "weekend",
        "weekend",
        "weekend",
    ]


def test_empty_input() -> None:
    assert eh.classify_times([]) == []
    assert all(v.count == 0 for v in eh.bars_by_phase([]).values())


def test_bars_by_phase_counts_and_newest() -> None:
    bars = [
        eh.Bar(et(2026, 12, 9, 22, 0), D("100.1")),
        eh.Bar(et(2026, 12, 9, 22, 5), D("100.2")),
        eh.Bar(et(2026, 12, 10, 5, 0), D("101")),
    ]
    out = eh.bars_by_phase(bars)
    assert out["overnight"].count == 2
    assert out["overnight"].last_close == D("100.2")
    assert out["pre"].count == 1
    assert out["post"].last_time is None


@settings(max_examples=60, deadline=None)
@given(
    st.lists(
        st.datetimes(min_value=datetime(2026, 11, 1), max_value=datetime(2027, 3, 1)),
        min_size=1,
        max_size=25,
    )
)
def test_every_bar_lands_in_exactly_one_phase(times: list[datetime]) -> None:
    stamps = [t.replace(tzinfo=UTC) for t in times]
    phases = eh.classify_times(stamps)
    assert len(phases) == len(stamps)
    assert all(p in eh.PHASES for p in phases)
    bars = [eh.Bar(t, D(1)) for t in stamps]
    assert sum(v.count for v in eh.bars_by_phase(bars).values()) == len(bars)


def test_merge_keeps_newer_and_forgets_old() -> None:
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    old = {
        "pre": {"time": (now - timedelta(days=9)).isoformat(), "price": "1", "source": "bar"},
        "post": {"time": (now - timedelta(days=2)).isoformat(), "price": "2", "source": "bar"},
    }
    newer = now - timedelta(hours=1)
    out = eh.merge_seen(
        old,
        {"post": (newer, D("3.5"), "quote"), "overnight": (now - timedelta(days=20), D(1), "bar")},
        now=now,
        keep_days=8,
    )
    assert set(out) == {"post"}
    assert out["post"] == {"time": newer.isoformat(), "price": "3.5", "source": "quote"}


def test_merge_ignores_an_older_sighting_and_bad_records() -> None:
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    kept = now - timedelta(hours=1)
    old = {
        "pre": {"time": kept.isoformat(), "price": "5", "source": "bar"},
        "post": {"time": "garbage", "price": "1", "source": "bar"},
        "bogus": {"time": kept.isoformat(), "price": "1", "source": "bar"},
    }
    out = eh.merge_seen(
        old, {"pre": (kept - timedelta(hours=3), D(9), "bar")}, now=now, keep_days=8
    )
    assert out == {"pre": old["pre"]}


# -- 7.5.1: providers kept apart, the self-recorded overnight line -------------------


def test_a_750_record_is_split_into_providers() -> None:
    old = {
        "pre": {"time": et(2026, 12, 9, 5).isoformat(), "price": "1", "source": "bar"},
        "post": {"time": et(2026, 12, 8, 17).isoformat(), "price": "2", "source": "quote"},
        "junk": {"time": "x"},
    }
    split = eh.split_by_provider(old)
    assert set(split) == {"yahoo_bars", "yahoo_quote"}
    assert split["yahoo_bars"]["pre"]["source"] == "yahoo bars"
    assert split["yahoo_quote"]["post"]["price"] == "2"
    # A 7.5.1 record passes through unchanged.
    assert eh.split_by_provider(split) == split


def test_unchanged_quote_times_are_not_new_points() -> None:
    points: list[eh.Point] = []
    t1, t2 = et(2026, 12, 9, 1, 0), et(2026, 12, 9, 1, 5)
    assert eh.add_point(points, t1, D("100"))
    assert not eh.add_point(points, t1, D("100"))  # same quote time: only counted
    assert eh.add_point(points, t2, D("100.5"))
    assert [p[2] for p in points] == [2, 1]
    stats = eh.line_stats(points)
    assert stats.samples == 3
    assert stats.distinct == 2


def test_line_stats_find_the_largest_gap_and_the_range() -> None:
    points: list[eh.Point] = []
    for minute, price in ((0, "100"), (5, "100.2"), (40, "99.9"), (45, "100")):
        eh.add_point(points, et(2026, 12, 9, 1, 0) + timedelta(minutes=minute), D(price))
    stats = eh.line_stats(points)
    assert stats.max_gap_minutes == 35
    assert stats.first == et(2026, 12, 9, 1, 0)
    assert stats.last == et(2026, 12, 9, 1, 45)
    assert (stats.low, stats.high) == (D("99.9"), D("100.2"))
    assert stats.moved
    assert not eh.line_stats(points[:1]).moved
    assert eh.line_stats([]).max_gap_minutes is None


def test_night_of_and_pruning_keep_two_nights() -> None:
    assert eh.night_of(et(2026, 12, 8, 22)) == et(2026, 12, 9, 2).astimezone(NY).date()
    assert eh.night_of(et(2026, 12, 9, 2)) == et(2026, 12, 9, 2).astimezone(NY).date()
    points: list[eh.Point] = []
    for night_start in (et(2026, 12, 6, 22), et(2026, 12, 7, 22), et(2026, 12, 8, 22)):
        eh.add_point(points, night_start, D("1"))
    kept = eh.prune_points(points, now=et(2026, 12, 9, 2))  # during the Tue->Wed night
    assert [datetime.fromisoformat(p[0]) for p in kept] == [
        et(2026, 12, 7, 22),
        et(2026, 12, 8, 22),
    ]


def test_match_bars_compares_by_five_minute_slot_within_tolerance() -> None:
    points: list[eh.Point] = []
    eh.add_point(points, et(2026, 12, 9, 1, 2), D("100.05"))  # slot 01:00, 0.05 % off
    eh.add_point(points, et(2026, 12, 9, 1, 7), D("101"))  # slot 01:05, 1 % off
    eh.add_point(points, et(2026, 12, 9, 2, 0), D("100"))  # no bar
    bars = {et(2026, 12, 9, 1, 0): D("100"), et(2026, 12, 9, 1, 5): D("100")}
    assert eh.match_bars(points, bars, tolerance=D("0.001")) == (1, 2)


def test_count_bars_lists_every_phase() -> None:
    counts = eh.count_bars([et(2026, 12, 9, 1), et(2026, 12, 9, 1, 5), et(2026, 12, 8, 20, 30)])
    assert counts["overnight"] == 2
    assert counts["break"] == 1
    assert set(counts) == set(eh.PHASES)
