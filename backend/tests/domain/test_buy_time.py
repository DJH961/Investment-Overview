# ruff: noqa: PT018
"""Buy-time maths: parsing, best-matching minute, and the learned median."""

from __future__ import annotations

from datetime import time
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from investment_dashboard.domain import buy_time

D = Decimal


def test_parse_and_format_round_trip() -> None:
    assert buy_time.parse_hhmm("10:30") == time(10, 30)
    assert buy_time.format_hhmm(time(9, 5)) == "09:05"
    for bad in ("1030", "10:3", "24:00", "10:60", "ab:cd", "", "10:30:00"):
        with pytest.raises(ValueError, match="HH:MM"):
            buy_time.parse_hhmm(bad)


def test_session_bounds() -> None:
    assert buy_time.in_session(time(9, 30))
    assert buy_time.in_session(time(15, 59))
    assert not buy_time.in_session(time(9, 29))
    assert not buy_time.in_session(time(16, 0))


def test_best_minute_is_the_closest_price_and_ties_go_to_the_earliest() -> None:
    bars = [
        (time(10, 0), D("100.10")),
        (time(10, 1), D("100.40")),
        (time(10, 2), D("100.40")),
        (time(10, 3), D("100.90")),
        (time(8, 0), D("100.41")),  # pre-market: never counted
    ]
    assert buy_time.best_minute(bars, D("100.42")) == time(10, 1)
    assert buy_time.best_minute(bars, D("200")) == time(10, 3)
    assert buy_time.best_minute([(time(8, 0), D("1"))], D("1")) is None
    assert buy_time.best_minute([], D("1")) is None


def test_learn_needs_three_fills_and_takes_the_rounded_median() -> None:
    assert buy_time.learn_time([time(10, 30), time(10, 31)]) is None
    # Median of 10:28, 10:31, 11:40 is 10:31, which rounds to 10:30.
    assert buy_time.learn_time([time(10, 28), time(11, 40), time(10, 31)]) == time(10, 30)
    # Even count: 10:00 and 10:10 average to 10:05.
    assert buy_time.learn_time([time(9, 40), time(10, 0), time(10, 10), time(15, 0)]) == time(10, 5)


_in_session = st.integers(buy_time.SESSION_OPEN, buy_time.SESSION_CLOSE - 1).map(
    lambda m: time(m // 60, m % 60)
)


@given(st.lists(_in_session, min_size=buy_time.MIN_FILLS, max_size=15))
def test_learned_time_is_in_session_and_within_the_fills(times: list[time]) -> None:
    learned = buy_time.learn_time(times)
    assert learned is not None and buy_time.in_session(learned)
    minutes = [t.hour * 60 + t.minute for t in times]
    got = learned.hour * 60 + learned.minute
    assert buy_time._round_minutes(min(minutes)) <= got <= buy_time._round_minutes(max(minutes))
    assert got % buy_time.ROUND_MINUTES == 0


@given(st.lists(_in_session, max_size=buy_time.MIN_FILLS - 1))
def test_too_few_fills_learn_nothing(times: list[time]) -> None:
    assert buy_time.learn_time(times) is None


@given(
    st.lists(
        st.tuples(_in_session, st.decimals(min_value=1, max_value=500, places=2)),
        min_size=1,
        max_size=30,
    ),
    st.decimals(min_value=1, max_value=500, places=2),
)
def test_best_minute_never_beaten_by_another_bar(
    bars: list[tuple[time, Decimal]], fill: Decimal
) -> None:
    best = buy_time.best_minute(bars, fill)
    assert best is not None
    gap = min(abs(p - fill) for at, p in bars if at == best)
    assert all(abs(p - fill) >= gap for _, p in bars)
