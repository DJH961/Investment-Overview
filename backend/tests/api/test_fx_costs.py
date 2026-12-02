# ruff: noqa: PT018
"""``GET /api/fx-conversions/costs``: what converting costs you (golden ledger C1-C3).

The arithmetic is worked by hand in ``tests/domain/test_fx_spread.py``.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient

from investment_dashboard.db import ledger_session_scope
from investment_dashboard.models import FxHistory

FIXINGS = {date(2026, 1, 5): "1.10", date(2026, 2, 2): "1.25", date(2026, 3, 9): "1.00"}
GOLDEN = [
    ("2026-01-05", "1000", "1100", "2", "wise"),
    ("2026-02-02", "900", "1000", "0", "revolut"),
    ("2026-03-09", "1850", "2000", "3", "wise"),
]


def _seed(client: TestClient) -> None:
    with ledger_session_scope() as s:
        for d, r in FIXINGS.items():
            s.add(FxHistory(date=d, base="EUR", quote="USD", rate=Decimal(r)))
    for d, eur, usd, fees, prov in GOLDEN:
        body = {"date": d, "eur_sent": eur, "usd_received": usd, "fees_eur": fees, "provider": prov}
        assert client.post("/api/fx-conversions", json=body).status_code == 201


def test_requires_auth(anon_client: TestClient) -> None:
    assert anon_client.get("/api/fx-conversions/costs").status_code == 401


def test_empty(api_client: TestClient) -> None:
    got = api_client.get("/api/fx-conversions/costs?range=all").json()
    for side in (got["EUR"], got["USD"]):
        assert side["summary"]["count"] == 0
        assert side["rows"] == [] and side["cumulative"] == []
        assert side["best"] is None and side["cheaper_provider"] is None


def test_golden_both_currencies(api_client: TestClient) -> None:
    _seed(api_client)
    got = api_client.get("/api/fx-conversions/costs?range=all").json()
    eur, usd = got["EUR"], got["USD"]
    s = eur["summary"]
    assert s["count"] == 3
    assert (Decimal(s["converted"]), Decimal(s["fees"])) == (3750, 5)
    assert (Decimal(s["spread"]), Decimal(s["cost"])) == (-50, -45)
    assert abs(Decimal(s["avg_off_pct"]) - Decimal("0.011938")) < Decimal("1e-6")
    assert eur["best"]["id"] != eur["worst"]["id"]
    assert [Decimal(p["cost"]) for p in eur["cumulative"]] == [2, 102, -45]
    assert [y["year"] for y in eur["by_year"]] == [2026]
    assert [p["provider"] for p in eur["by_provider"]] == ["wise", "revolut"]
    # revolut costs 100 on 900 (11.1 %), wise -145 on 2850: wise is the cheaper
    assert eur["cheaper_provider"] == "wise" and eur["cheaper_than"] == "revolut"
    # fold headers: one summary per month (newest first), all-in rate = usd / (eur + fees)
    assert [m["month"] for m in eur["by_month"]] == ["2026-03", "2026-02", "2026-01"]
    jan = eur["by_month"][2]
    assert abs(Decimal(jan["all_in_rate"]) - Decimal(1100) / Decimal(1002)) < Decimal("1e-9")
    assert Decimal(jan["cost"]) == 2 and Decimal(jan["converted"]) == 1000
    u = usd["summary"]
    assert (Decimal(u["converted"]), Decimal(u["fees"])) == (4100, Decimal("5.2"))
    assert (Decimal(u["spread"]), Decimal(u["cost"])) == (-25, Decimal("-19.8"))
    assert [Decimal(p["cost"]) for p in usd["cumulative"]] == [
        Decimal("2.2"),
        Decimal("127.2"),
        Decimal("-19.8"),
    ]
    # the per-conversion row of the list carries fees and cost in both currencies
    rows = {r["date"]: r for r in api_client.get("/api/fx-conversions").json()}
    c2 = rows["2026-02-02"]
    assert (Decimal(c2["cost_eur"]), Decimal(c2["cost_usd"]), Decimal(c2["spread_eur"])) == (
        100,
        125,
        100,
    )


def test_range_limits_the_window(api_client: TestClient) -> None:
    _seed(api_client)
    got = api_client.get("/api/fx-conversions/costs?range=1m").json()
    assert got["EUR"]["summary"]["count"] == 0
    assert api_client.get("/api/fx-conversions/costs?range=bogus").status_code == 422
    for r in ("1d", "1w", "3m", "ytd", "1y", "5y", "10y", "max"):
        assert api_client.get(f"/api/fx-conversions/costs?range={r}").status_code == 200


def test_timing_against_the_month_average(api_client: TestClient) -> None:
    _seed(api_client)
    got = api_client.get("/api/fx-conversions/costs?range=all").json()["EUR"]
    # one fixing per month: the month average is that fixing; C1 0, C2 -1/9, C3 +0.0811
    by_date = {r["date"]: Decimal(r["timing_pct"]) for r in got["rows"]}
    assert abs(by_date["2026-01-05"]) < Decimal("1e-9")
    assert abs(by_date["2026-02-02"] + Decimal(1) / 9) < Decimal("1e-9")
    assert abs(by_date["2026-03-09"] - Decimal("0.081081")) < Decimal("1e-6")
    assert got["timing"]["count"] == 3 and got["timing"]["better"] == 1


def test_weekend_conversion_uses_the_last_fixing_before_it(api_client: TestClient) -> None:
    with ledger_session_scope() as s:
        s.add(FxHistory(date=date(2026, 3, 6), base="EUR", quote="USD", rate=Decimal("1.10")))
    body = {"date": "2026-03-08", "eur_sent": "1000", "usd_received": "1100", "provider": "wise"}
    assert api_client.post("/api/fx-conversions", json=body).status_code == 201
    row = api_client.get("/api/fx-conversions/costs?range=all").json()["EUR"]["rows"][0]
    assert row["ecb_rate_date"] == "2026-03-06"
    assert Decimal(row["cost"]) == 0


def _seed_with_back(client: TestClient) -> None:
    _seed(client)
    with ledger_session_scope() as s:
        s.add(FxHistory(date=date(2026, 3, 20), base="EUR", quote="USD", rate=Decimal("1.10")))
    # 1,100 USD sent, 1,000 EUR received (a conversion back, EUR amount in eur_sent).
    back = {
        "date": "2026-03-20",
        "from_ccy": "USD",
        "to_ccy": "EUR",
        "eur_sent": "1000",
        "usd_received": "1100",
        "provider": "wise",
    }
    assert client.post("/api/fx-conversions", json=back).status_code == 201


def test_direction_filter_is_computed_per_direction(api_client: TestClient) -> None:
    _seed_with_back(api_client)
    both = api_client.get("/api/fx-conversions/costs?range=all").json()["EUR"]
    assert both["summary"]["count"] == 3 and both["back_to_eur"]["summary"]["count"] == 1
    to_usd = api_client.get("/api/fx-conversions/costs?range=all&direction=to_usd").json()["EUR"]
    assert to_usd["summary"] == both["summary"] and to_usd["back_to_eur"] is None
    to_eur = api_client.get("/api/fx-conversions/costs?range=all&direction=to_eur").json()["EUR"]
    assert to_eur["back_to_eur"] is None
    assert to_eur["summary"] == both["back_to_eur"]["summary"]
    assert [r["direction"] for r in to_eur["rows"]] == ["to_eur"]
    assert to_eur["rows"] == both["back_to_eur"]["rows"]
    bad = api_client.get("/api/fx-conversions/costs?direction=sideways")
    assert bad.status_code == 422


def test_direction_filter_without_a_conversion_back(api_client: TestClient) -> None:
    _seed(api_client)
    to_eur = api_client.get("/api/fx-conversions/costs?range=all&direction=to_eur").json()["EUR"]
    assert to_eur["summary"]["count"] == 0 and to_eur["rows"] == []


def test_conversions_list_filters_by_direction(api_client: TestClient) -> None:
    _seed_with_back(api_client)
    listed = {
        d: api_client.get("/api/fx-conversions", params={"direction": d} if d else None).json()
        for d in (None, "to_usd", "to_eur")
    }
    assert [len(listed[d]) for d in (None, "to_usd", "to_eur")] == [4, 3, 1]
    assert {r["direction"] for r in listed["to_eur"]} == {"to_eur"}
    assert {r["direction"] for r in listed["to_usd"]} == {"to_usd"}


def test_investing_view_has_nothing_in_the_to_eur_direction(api_client: TestClient) -> None:
    from investment_dashboard.readmodels import currency_deposits

    with ledger_session_scope() as s:
        got = currency_deposits.build_investing(
            s, date(2026, 1, 1), date(2026, 3, 31), first=date(2026, 1, 1), direction="to_eur"
        )
    assert got is None
