# 23/5 trading and the app

> Written 2026-12-01 against 7.4.0 (research plus a read-only code map). Condensed
> 2026-12-02. Status of the work: see the top of [`v7_plan.md`](v7_plan.md).

## 1. Short answer

- The app does **not** adjust automatically, and it does **not** break on day one.
  Everything that counts money is anchored on the regular session (09:30-16:00 ET,
  13:00 on half days) and the official 16:00 close; both stay under 23/5. Our price
  calls ask Yahoo for regular-session data only, so from 7 Dec the app looks as before.
- What changes: some wording is no longer quite true ("Market closed", "overnight =
  only the currency moves"), and there is one data risk to watch (section 4).
- Model to adopt: an **official layer** (regular session and close; day move, Brief,
  settle, EOD, snapshots, returns, Currency Impact) and an optional, off-by-default
  **indication layer** (pre-market, after-hours, overnight) that is shown separately,
  never stored as a close, never fed into returns and never labeled "Live". The server
  computes it; the browser only shows it.

## 2. Facts (as of 2026-12-01)

| Topic | Fact | Confidence |
|---|---|---|
| Hours | Nasdaq day session 04:00-20:00 ET, break 20:00-21:00, night session 21:00-04:00 ET. NYSE Arca runs overnight 21:00-04:00, early 04:00-09:30, core 09:30-16:00, late 16:00-20:00. | High |
| Start | First night session Sunday 2026-12-06 at 21:00 ET (trade date Mon 7 Dec); still subject to the consolidated tape's final readiness test. | High |
| Official close | Opening and closing auctions at 09:30 and 16:00 are unchanged; the official closing price is still set at 16:00. | High |
| Consolidated tape | Rolls the trade date at 21:00 ET. Overnight trades count in volume but do not update last sale or daily high/low. No consolidated data in the 20:00-21:00 break. | High |
| Holidays | Same US market holidays. Reportedly the overnight session starts at 21:00 on the holiday itself; half-day late-session hours not found. | Medium (secondary source) |
| Funds | Mutual funds and money market funds: one NAV per day after 16:00, unaffected. ETFs trade overnight but their NAV is struck off the 16:00 close. | High |
| FX | Spot FX already trades 24/5 and is modeled that way. | Own model |
| Yahoo / yfinance | Yahoo has shown 24/5 US quotes since mid-2025. Whether yfinance returns overnight bars or fields is unconfirmed. | Unknown: needs a live probe |

One line: the trading day becomes 21:00 (previous evening) to 20:00 ET, but the official
day still ends at 16:00.

## 3. How the app models the market today

- `domain/market_hours.py` is the session calendar (open/close, early-close table,
  computed holidays, the forex 24/5 window) and about 55 backend modules use it. It only
  knows "regular session or not".
- Hours still duplicated outside it, to fold back in: the intraday snapshots service,
  the Tiingo fallback wiring, the `MarketClock` span constants, the freshness stamps
  default and the fixture day. (`web/`, the demo, stays untouched.)
- `adapters/yfinance_client.py` asks for regular-session data only (no `prepost`), so
  the app never sees extended-hours prices. Mutual funds and money market funds are
  priced from their once-a-day NAV.
- The scheduler ticks stocks every minute only while the regular session is open, runs
  EOD/close re-pull/settle off the settled session date, and runs FX inside the forex
  window. The API's `market_state` is `open | closed | holiday`; the browser derives
  `live | open | closing | closed | opening | holiday` from it.

## 4. Day one of 23/5

- **Unchanged and correct:** day move, "Today"/"Last session", open/close animations,
  countdown to the close, settle-up, EOD, Brief, twin/estimated close, Currency Impact
  skipping closed hours, holidays, fund values, FX.
- **Wording only:** "Market closed" now means the regular session is closed (the stock
  trades overnight); the overnight currency chip implies only the currency moves; price
  stamps ("as of 16:00") will differ from a broker app at night.
- **The one data risk:** the tape rolls the trade date at 21:00 ET. If Yahoo starts the
  next day's daily bar, or moves its last price, when the night session opens, a daily
  row dated "tomorrow" could be stored as a close. Unlikely (extended-hours trades stay
  out of daily bars today) but unverified, so guard it and probe it live.

## 5. The model

One calendar: `domain/market_hours.py` gets a data table of segments per weekday plus
`session_at(now)` returning the phase, the next boundary and the trade date (with the
21:00 roll). No other file holds an hour. The API sends the phase and the next boundary;
the browser stops assuming 6.5 h / 17.5 h.

| Phase (ET) | Official layer | Indication layer |
|---|---|---|
| `overnight` 21:00-04:00 | closed, last close | overnight quotes, if the source has them |
| `pre` 04:00-09:30 | closed, last close | pre-market quotes |
| `regular` 09:30-16:00 | live | not needed |
| `post` 16:00-20:00 | closing, then settled | after-hours quotes |
| `break` 20:00-21:00 | settled | frozen |
| `weekend` Fri 20:00 to Sun 21:00 | settled | none |
| `holiday` | "Holiday", last session kept | none until that evening's night session |

A holiday is a long overnight; the closing countdown disappears once the session is
closed and settled; under 23/5 it means "to the official close".

## 6. Work, in order

1. **Live probe** with public symbols only, on Sun 6 Dec after 21:00 ET and Mon 7 Dec
   04:00-09:30 ET: does yfinance return overnight bars or fields, and do the daily bar,
   `regularMarketTime` or the last price move overnight? Shipped as a probe whose result
   is shown in Health (7.5.0).
2. **Guard the official close** in the price write path: ignore a daily row dated after
   the latest settled session unless it is the live regular-session row; golden test with
   a fake downloader returning an overnight-dated row.
3. **Wording:** "Market closed" becomes "Regular session closed" where it matters; the
   overnight currency chip caption says stock prices update at the 09:30 open.
4. **One session calendar** (phase model above), property tests (every instant has exactly
   one phase, segments tile the week, holidays, half days, DST), venue hours behind a
   setting, duplicates removed, `phase` and `next_boundary_at` added to the API,
   `MarketClock` spans from the payload, `?at=` moments for the new phases. Shipped in
   7.5.0 (session model); the setting and any remaining wording are tracked in
   `docs/v7_4_progress.md`.
5. **Indication layer** (optional, only if the probe shows reliable data): a separate
   low-cadence scheduler job outside the regular session, its own activity-log subject,
   cache-tier storage of indicated quotes only, a server-computed "indicated move since
   the official close" per holding and for the book (native USD; EUR at the same instant's
   rate), shown dashed and labeled "indication", off by default, mutual funds and money
   market funds excluded.

### Decision: the overnight value layer is planned for 7.7

Showing overnight prices in the app's values (the indication layer, step 5) is planned
for **7.7**, after the probe tells us what Yahoo actually provides. Until then the app
shows official-layer values only, and the Health probe collects the evidence.

## 7. Findings after the first week (2026-12-13)

Sources: the 7.5.0 probe's Health matrix for 7-12 Dec (owner screenshot), the server
logs, and two research passes (Yahoo; other providers). Raw notes were kept outside the
repo.

**What the 7.5.0 probe saw.** For every held ETF and SPY/QQQ: prices in `pre`, `regular`
and `post` (Yahoo after-hours quotes up to 19:59 ET), nothing in `break` (expected),
nothing in `overnight`, nothing at `weekend`. So the app can follow ETF prices about
04:00-20:00 ET (10:00-02:00 CET) with Yahoo today. The gap is the night session,
21:00-04:00 ET, which is the owner's morning in Europe (03:00-10:00 CET).

**The overnight "No" was partly a blind spot of the probe.**
- Yahoo has shown 24/5 quotes for all US-listed stocks and ETFs since 2025-06-26
  (Blue Ocean ATS, 20:00-04:00 ET Sun-Thu; labeled "BOATS Real Time Price").
- The quote API (`query1.finance.yahoo.com/v7/finance/quote`, also `quoteSummary`) adds
  `overnightMarketPrice`, `overnightMarketTime`, `overnightMarketChange(Percent)` only when
  the request carries `overnightPrice=true`, as finance.yahoo.com does. yfinance 1.4.0
  never sends it (open issue ranaroussi/yfinance#2630), so `Ticker.info` cannot show it,
  and the probe could not see it. Reports say the page shows the overnight quote only
  from roughly midnight ET.
- Chart bars (`v8/finance/chart`, `includePrePost`) really have no overnight bars: zero
  bars between 20:00 and 04:00 over the whole first week, for every parameter variant.
  `currentTradingPeriod` lists only pre, regular and post. So Yahoo can give a latest
  overnight price, not an overnight chart.
- New chart metadata: `fulldayPrice`, `fulldayChange(Percent)`.

**Other providers** (read 2026-12-13; pricing and terms change):

| Source | Overnight | Cost for the owner | Notes |
|---|---|---|---|
| Yahoo quote API + `overnightPrice=true` | latest price, no bars | free | Blue Ocean only; unofficial API |
| Tiingo consolidated real-time (`/tiingo/equity/intraday`) | documented Sun 20:00 to Fri 20:00 ET, multi-venue | included on every plan (free: 50/h, 1,000/day, 500 symbols/month) | existing token; personal use; not yet proven to move in the 21:00-04:00 exchange session; bars endpoint may allow backfill |
| Alpaca free, `feed=overnight` | real-time indicative quotes, Blue Ocean | free; owner creates a paper-only account | trades 15 min late; independent second source |
| Massive (ex-Polygon) Starter | exchange session 21:00-04:00, explicit overnight status | about $29/month, 15 min delayed | paid fallback |
| Tiingo BOATS add-on, Twelve Data, FMP, Databento | yes | paid / venue license / commercial | not needed now |
| Finnhub, EODHD, Alpha Vantage, IBKR, Schwab | no or not usable here | | dropped |

Overnight trades carry the Form T condition and do not update the consolidated last
sale, so use a quote, reference price or overnight change field, not a plain last trade.
Calendar quirk to check: Alpaca says the overnight session is closed on the evening
before a full US holiday (differs from the holiday rule above).

**Probe changes in 7.5.1.** The probe writes its verdict to the `market_data` activity
log every run (AGENTS.md rule: probes report where they can be read). It now asks Yahoo
with `overnightPrice=true` and records `marketState`; checks Tiingo's consolidated feed
with the existing token (one batched call per run outside regular hours, own daily cap);
checks once per night whether Tiingo's intraday bars cover the night session; and records
its own overnight line from the sampled quotes (points, largest gap, whether the price
moved), compared with Tiingo's bars where available.

**Direction for 7.7 (to confirm with a few nights of probe evidence).**
- The owner wants a 24-hour view of the portfolio value, not just an optional
  indication. Proposal: a full-day indicated value from pre-market to the end of the
  night session; ETFs from their own extended-hours price; mutual funds through their
  ETF twin (already used before the NAV posts), changing the step-5 exclusion of mutual
  funds; money market at par; EUR at the same instant's rate. Still never stored as a
  close and never used in returns.
- Overnight chart: Yahoo has no bars, so record our own line by sampling the overnight
  quote (every 5 minutes overnight) into cache-tier storage, the same way the intraday
  line is recorded today; fill gaps from Tiingo bars if the probe shows they cover the
  night.
- Source: Yahoo (free) first; Tiingo consolidated as second source on the existing token;
  Alpaca only if both fail; a paid feed last.

## 8. Open questions

- ~~Does yfinance return overnight bars or an overnight price field?~~ Answered above:
  no bars; an overnight quote exists but only with `overnightPrice=true`, which yfinance
  does not send.
- Does Tiingo's consolidated feed move during the new 21:00-04:00 exchange session, and do
  its bars cover it? (probe, 7.5.1)
- Does Yahoo's overnight quote cover the whole night or only after about midnight ET?
  (probe, 7.5.1)
- Does Yahoo's daily bar or `regularMarketTime` move outside 09:30-16:00 after 6 Dec?
  (the probe records `daily rows dated after today`; 0 so far)
- Half-day (24 Dec 2026) late and overnight hours: assume regular close at 13:00, no late
  session, overnight resumes 21:00 the evening before the next business day.
- The holiday-evening rule comes from a secondary summary of the exchange FAQ; confirm
  before encoding it.
- A launch slip (the tape's final test) changes nothing in steps 1-4.
