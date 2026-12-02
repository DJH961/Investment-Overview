"""The "buys exceed deposits" journey check (7.4 setup step 3 note; 7.5 test).

Synthetic ledgers only, worked by hand. Rates are USD per 1 EUR.

Ledger: one conversion on 1 Jan, EUR 1,000 -> $1,000 (rate 1.00), deposited on 5 Jan as
$1,000. The ECB fixing is 1.25 on every day, so any dollars the pool cannot cover are
valued at ``usd / 1.25``, never at the conversion's own rate.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from investment_dashboard.domain.cash_out import cash_outs
from investment_dashboard.domain.cash_pool import Event, TxnEvent, run
from investment_dashboard.domain.fx_pool import Batch, UsdDeposit, match_deposits
from investment_dashboard.readmodels import currency_journey as cj
from investment_dashboard.readmodels.currency_journey import JourneyInputs, TxnInfo
from investment_dashboard.services import diagnostics_service as diag

from . import journey_g1 as g1

D = Decimal
ACC, X = 1, 11
ECB = D("1.25")


def _t(
    id_: int, d: date, kind: str, amount: str, inst: int | None = None, qty: str = "0"
) -> TxnEvent:
    return TxnEvent(id_, d, kind, ACC, "USD", D(amount), inst, D(qty))


def _inputs(events: list[Event], *, matched: bool = True) -> JourneyInputs:
    def ecb(_ccy: str, _d: date) -> Decimal | None:
        return ECB

    bs = [Batch(1, date(2026, 1, 1), D("1000"), D("1000"))]
    deposits = [UsdDeposit(101, date(2026, 1, 5), D("1000"))] if matched else []
    matches = match_deposits(bs, deposits, lambda d: ecb("USD", d))
    state = run(events, matches, ecb, (), conversions=bs)
    snap = g1.FakeSnapshot(state, matches, cash_outs([], state, ecb))
    txns = {
        e.id: TxnInfo(
            e.id,
            e.date,
            e.kind,
            e.account_id,
            e.ccy,
            e.amount,
            e.instrument_id,
            "XXX" if e.instrument_id else None,
            e.quantity,
        )
        for e in events
        if isinstance(e, TxnEvent)
    }
    return JourneyInputs(
        snapshot=snap,
        conversions=tuple(bs),
        values={(ACC, X): D("1000")},
        rate_now=D("1.10"),
        ecb_rate=ecb,
        today=date(2026, 3, 1),
        txns=txns,
    )


def test_buys_that_exceed_the_deposits_fire_the_check_at_the_ecb_rate() -> None:
    # $1,000 in, then two buys: $600 (covered), then $900 (only $400 left: $500 short).
    inp = _inputs(
        [
            _t(101, date(2026, 1, 5), "deposit", "1000"),
            _t(201, date(2026, 1, 10), "buy", "600", X, "6"),
            _t(202, date(2026, 1, 20), "buy", "900", X, "9"),
        ]
    )
    state = inp.snapshot.state
    assert state.uncovered == (202,)
    # Buy 201: $600 from the conversion at 1.00 = EUR 600.
    assert state.buy_cost_eur[201] == D("600")
    # Buy 202: $400 at the conversion's 1.00 = EUR 400, plus the $500 shortfall at the
    # ECB 1.25 = EUR 400 (never at the conversion's own rate, which would be EUR 500).
    assert state.buy_cost_eur[202] == D("800")
    assert cj.build_journey(inp).uncovered_buys == 1
    item = diag.journey_uncovered_buys(inp)
    assert (item.key, item.severity, item.count) == ("uncovered_buys", "warning", 1)
    assert "2026-01-20" in " ".join(item.examples)


def test_two_short_buys_are_counted_separately() -> None:
    inp = _inputs(
        [
            _t(101, date(2026, 1, 5), "deposit", "1000"),
            _t(201, date(2026, 1, 10), "buy", "1000", X, "10"),
            _t(202, date(2026, 1, 20), "buy", "250", X, "2"),
            _t(203, date(2026, 1, 25), "buy", "250", X, "2"),
        ]
    )
    assert inp.snapshot.state.uncovered == (202, 203)
    assert cj.build_journey(inp).uncovered_buys == 2
    # Each shortfall is $250 at the ECB 1.25 = EUR 200.
    assert inp.snapshot.state.buy_cost_eur[202] == D("200")
    assert inp.snapshot.state.buy_cost_eur[203] == D("200")
    assert diag.journey_uncovered_buys(inp).count == 2


def test_buys_within_the_deposits_do_not_fire() -> None:
    inp = _inputs(
        [
            _t(101, date(2026, 1, 5), "deposit", "1000"),
            _t(201, date(2026, 1, 10), "buy", "600", X, "6"),
            _t(202, date(2026, 1, 20), "buy", "400", X, "4"),  # spends the last dollar
        ]
    )
    state = inp.snapshot.state
    assert state.uncovered == ()
    assert state.buy_cost_eur[201] + state.buy_cost_eur[202] == D("1000")  # at 1.00
    assert cj.build_journey(inp).uncovered_buys == 0
    item = diag.journey_uncovered_buys(inp)
    assert (item.severity, item.count) == ("ok", 0)


def test_an_unmatched_deposit_is_not_counted_as_an_uncovered_buy() -> None:
    # No conversion matched the deposit: it enters at the ECB rate and is flagged, but the
    # buy it pays for is covered, so this check (buys only) stays quiet.
    inp = _inputs(
        [
            _t(101, date(2026, 1, 5), "deposit", "1000"),
            _t(201, date(2026, 1, 10), "buy", "500", X, "5"),
        ],
        matched=False,
    )
    assert inp.snapshot.state.uncovered == (101,)
    assert inp.snapshot.state.buy_cost_eur[201] == D("400")  # $500 / 1.25
    assert cj.build_journey(inp).uncovered_buys == 0
    assert diag.journey_uncovered_buys(inp).severity == "ok"
