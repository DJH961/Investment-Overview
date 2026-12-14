# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Versioning policy
- **0.x** — pre-UI scaffolding milestones. The app does **not** yet present a
  usable web UI.
- **1.0.0** — first release with a runnable UI: end-to-end flow from CSV
  import / manual entry through `/overview` with real XIRR/TWR numbers.
- Subsequent **minor** bumps add features; **patch** bumps are bugfixes only.
- **Release fast:** every feature or bug fix ships as its own dated release in the
  same PR. `## [Unreleased]` is only short-lived storage for changes that don't
  affect the running app (docs, CI, tests) and is folded into the next release
  (see `AGENTS.md` → Workflow).

## [Unreleased]

## [7.5.2] — 2026-12-14

### Fixed
- Phone top bar: the title stays level with the icons and the status line sits right
  under it, whether the title and the portfolio figures take one line or two. 7.5.1 left
  an empty band above a one-line title (the row took the icons' 44 px height).

## [7.5.1] — 2026-12-13

### Added
- Settings → Market status wording has a Simple choice: the chip just says Open or Closed.
- Settings → Market sessions: "Open and closed" drops the pre-market, after-hours and overnight
  names and clock bands (everything outside regular hours reads Closed) while the countdown
  wording stays as chosen; "Detailed" (default) keeps them.
- Health & Repair → Logs has a "Warnings and errors (all modules)" source.
- RUNBOOK "Recovery kit": which developer secrets to keep off the server and laptop,
  in three tiers, and how to keep the two irreplaceable passphrases in two places.
- `deploy/recovery_sheet.ps1`: writes a one-off printable sheet of those secrets
  (hidden input, refuses OneDrive/Dropbox/repo paths) and destroys it afterwards.
  The B2 key is left off on purpose: next to the passphrases it would open the
  backups, and a new one takes two minutes in Backblaze.
- docs: the 7.6 tax plan (`docs/v7_6_plan.md`). It covers the Taxes page, the broker cost-basis methods (including Vanguard MinTax), the explainers, golden ledgers and the open tax questions, settled against IRS sources. `v7_plan.md` points to it and lists a 7.7 candidate: importing the broker's lot detail.

### Changed
- The market countdown starts with the state: "Closed for 42 min" and "Open for 42 min"
  replace "Opens in" and "Closes in", so the first word says where the market stands.
- After a long absence (a minute or more away, offline, or a cold start from an old cache)
  the app reloads in stages: the top bar, the headline numbers and the market status first,
  then charts and lists, then background prefetching. Stale values stay on screen meanwhile.
- `httpx`, `httpcore`, `urllib3` and `hpack` are held at WARNING, so debug logging no
  longer floods `dashboard.log`.
- docs: the 23/5 first-week findings (Yahoo has an overnight quote but no overnight bars;
  Tiingo's consolidated feed as a free second source) and the 7.7 direction, in
  `docs/v7_235_plan.md` §7. AGENTS.md: probes and diagnostics must write their findings to
  the logs.
- Dependencies: the monthly minor and patch updates (SQLAlchemy 2.1 and others).

### Fixed
- Phone top bar: the title, the portfolio value and the status line sit as one evenly
  spaced block (the status line used to sit far below the value).
- Data Health no longer flags par-valued money-market funds (SPAXX, VMFXX) as missing or
  stale prices, and Re-download refuses them with a clear message: they are valued at
  $1 and never fetched.
- Mutual funds without a NAV yet at the 4 PM pull log at INFO, not as a warning.
- Every Data Health problem is written to the server logs when it appears, changes and
  clears, and a daily end-of-day sweep makes sure that happens without a browser open.
  Provider problems (Yahoo, Tiingo, Frankfurter) are logged once when they start, naming
  missing symbols, and once on recovery. Import rejections and row problems are logged
  with the reason, never the file name or row text; an FX-history gap on import is a
  warning. A slow live-stream client falling behind is logged once.
- A price a pull asks for but gets nothing back for (a bad mapping, a delisted ticker, a
  provider that dropped it) now leaves one warning the first time, naming the symbol, the
  session, what yfinance and Tiingo returned and the last close, plus one line when the
  close arrives. Mutual-fund NAVs warn only once their posting window has passed.
- Server logs keep a longer memory: a new `warnings.log` keeps every warning and error for
  90 days (at most 2 MB a day), and `dashboard.log` rolls at 10 MB with 10 gzipped
  backups; together about 60 MB of disk.
- The extended-hours probe now sees overnight prices: it asks Yahoo for its overnight quote
  (`overnightPrice=true`, which yfinance never sends) and, with a Tiingo key, Tiingo's
  around-the-clock feed (its own cap of 6 an hour and 100 a day, and every request counts
  against the shared Tiingo budget shown on the Tiingo usage card). Overnight it
  samples Yahoo every 5 minutes and records a test overnight line, checked against Tiingo's
  bars once a night. The Health card shows which source delivered, and every run writes each
  provider's prices per symbol to the market_data log, plus a summary after each night.
- The test-data generator never writes a negative zero amount (the fixtures check failed
  on Linux).
- tests: the fixtures generator is hermetic again and its test is lean. yfinance's curl_cffi requests skipped the socket guard, so every build asked Yahoo for ^IRX and the twins' bars. When Yahoo had a bad moment, Sharpe, Sortino and alpha came out null. The risk-free rate is now pinned in the seed, and Yahoo requests are refused in-process. `test_make_fixtures` builds `full` and `empty` once each, in one process, and compares them with the committed files. It used to run six generator subprocesses plus two extra builds. Local `pytest` now uses 4 workers instead of `-n auto` (16 on a 16-core laptop); CI keeps its own flag. A local run of the test took about 98 s and peaked at 0.7 GB, against more than 1.9 GB after 7.5 minutes with only half the first pass done.

## [7.5.0] — 2026-12-02

### Added
- The market clock knows the 23/5 session: pre-market, regular hours, after hours, the
  short break, overnight and the weekend each get a band, and the chip and countdown say
  which one is running.
- Conversions and the Currency cost section filter by direction: To USD or To EUR.
- A page for each recurring plan (`/recurring/<id>`) with every run, what has happened so
  far and the next run with its estimate. Buy plans take a buy time, and an estimate banner
  shows when you edit an estimated entry.
- Entries a plan added are marked "To review" and have one Review button where Edit sits.
  For buys and conversions it opens the +/- sheet, with a link to the import page; for a
  deposit, the form, whose footer offers Skip (the run never happened, with Undo), Cancel
  and Confirm. The review banner on the form links to the import page too.
- A slim "N entries to review" line on the Overview, above the Daily Brief, with Import and
  Review buttons.
- Activity shows the ECB rate of the deposit's day next to its average rate, for reference.
- Conversions show the fees, the rate before fees, the all-in rate, the gap to the ECB rate
  in % and what it cost in euros as columns. On wide screens a row never opens a details
  panel: Review or Trail sit in the row.
- Dollars kept in the USD account: conversion plans take a "Kept in your USD account"
  amount, the +/- sheet has a stepper for it, and conversions show it as a small "$200 kept"
  chip in the "Used for" column (phones: on the "from" line) and as a line in the details.
- Reviewing a plan's entry defaults to auto-filling the money-market fund.
- Health shows an Extended-hours data card: which symbols Yahoo returned pre-market, after
  hours and overnight prices for, with settings for the probe.
- A Settings choice for when the market chip counts down.

### Fixed
- Phone lists on Activity, Conversions and Transactions now run up to 767 px wide.
- The account field in the Edit transaction dialog no longer spills over the labels when an
  account name is long.
- The page title in the top bar is no longer pushed under the portfolio pill on narrow
  tablets.
- The plan page shows no empty "So far" card before the first run.
- Phone conversion rows keep their chips on the provider line; phone plan runs put Review
  under the amount instead of on a line of its own.
- The details chevron on wide conversion rows was squeezed to a sliver.
- Confirming an estimated conversion with typed figures no longer wipes its kept dollars,
  its dollar fee or its currency pair.
- Phone plan rows on Recurring no longer run 44 px past the card, and the conversion table
  fits at 1280 px with the sidebar open (the ECB day drops the year the fold already shows).
- Dev tooling only: fixture server `?show=` / `?hide=` / `?clean=1` switches for the brief,
  recap, tour, setup card and "to review" card; the shots tool is clean by default and gains
  `--show`, `--hide` and `--scroll-to`.

## [7.4.1] — 2026-12-02

### Added
- Opened rows read like a receipt. On a phone, one compact column. On desktop, one strip of
  cells across the row (Paid from, who added it, description, rates, cost, fees, then the
  buttons), each conversion in "Paid from" a link to it.
- An Auto badge on deposits, conversions and transactions that a recurring plan added, and a
  "To confirm" chip on estimated rows; the estimate chip opens the confirm flow in one click.
- The market chip counts down the last 60 minutes before the open or close (a Settings
  choice), names holidays and half days, and shows short words when space is tight.
- Settings shows which choice is the default.

### Fixed
- Recurring buy plans keep their holdings when edited; the plan's legs keep stable ids.
- Editing a transaction keeps its settlement legs in step and trims trailing decimals.
- The lifetime currency effect includes today's live move.
- Money-market funds are never fetched as quotes; waiting for a fund's NAV is no longer an
  error; a late quote can no longer overwrite the day's official close.
- Phone fixes on Activity and the month recap (foldable card, icon-only toggle).
- A link to a transaction (`?edit=`) opens its edit form.

## [7.4.0] — 2026-11-26

### Added
- The currency journey: every dollar is traced from the euros you converted through the
  deposit to the buy (a shared cash pool, fees reduce what arrives). It shows on a
  holding's page and peek, as an Overview card and a Holdings tile, with a tour and
  glossary entries; conversions feed the recap, the rate markers and the cost figures.
- Month and year recaps with the real euro return (after euro-area inflation, HICP;
  "Source: ECB, Eurostat", the real return is our calculation), on Periods and the Overview.
- Transactions carry the euro basis and money-trail kind of each row.
- Currency › Add conversion: a direction choice, EUR → USD or USD → EUR, so dollars
  converted back to euros can be entered by hand; EUR → USD amounts can be typed
  excluding or including fees.
- Recurring: a conversion plan can be fixed in USD arriving instead of EUR converted.
- Currency › Add conversion, USD → EUR: the fee is entered in dollars (native `fees_usd`,
  migration 0032) and comes out of the dollars sent; its euro value uses that
  conversion's own ECB fixing, and the all-in rate is dollars sent per euro received.

### Changed
- Periods: one compact table for all years on desktop (a year is a header row with its
  months indented under it, from 1280 px); narrower screens get a native list with aligned month rows that open
  on tap. Column sorting on Periods is gone.
- Transaction cashflow legs are derived from the native amounts; the frozen EUR legs are
  no longer read for matched deposits (P19).

### Fixed
- Currency › Impact: the 1W chart skips closed-market hours like the Overview chart.
- The browser tab title is always "Investment Overview"; it never shows the portfolio
  value or day change (those stayed in browser history).
- Market chip: "Closed until Fri 3:30 PM", shortening to "Closed until Fri" and then
  "Closed" when space is short.
- Transactions: a month is never split across two pages.
- Recurring › Set up your routine: each step keeps the cadence and amount you chose. Changing
  one step's rhythm (say monthly conversion, biweekly deposit, weekly buys) no longer
  restarts or overwrites the others; figures derived from the step before are hints, and
  conflicting totals (buys above deposits) show a short neutral note instead of a constraint.
- Currency › Exposure, "The same rate, from each side": two by two whenever the card
  itself is narrow (tablets included), not only on phones, so "-7.3% Headwind" never
  spills out of its cell at 768–1440 px.
- Market clock: the bell's ripple ring grows by transform only, so it no longer widens
  the label row by 3 px.

### CI
- A failed `fixtures` job (drift guard and overflow detector) now stops the deploy: the
  merge-commit gate lists it among the checks a PR must have passed.

## [7.3.1] — 2026-11-25

### Added
- **Market open and close, end to end.** The whole screen tells one story at each moment:
  before the open, the open with no prices yet ("First prices in a moment" on a 1D chart
  anchored at the previous close, "Last session · Mon" until the first tick), the first tick,
  just before the close, closing ("Settling…"), closed ("Opens in 17 h") and the FX weekend.
  The top bar, hero, clock, graphs, Holdings and the holding page all follow one market
  phase; "live" markers show only while trading; the overnight chip only on weeknights.
  The home-screen currency cards show the FX weekend (a moon, then "FX is back"). A short
  sweep along the session bar at the close and figures easing in at the first tick (off
  with reduced motion). The phone chip after the close reads "Closed · opens 14:30".
- **Currency, EUR and USD side by side:** Impact's "What the rate did, in each currency"
  (your euro book next to the euros you sent in) and Exposure's "The same rate, from each
  side" (one compact row; on phones only the arrow, the word on hover).
- **Currency › Exposure in the EUR view:** "Your dollars in euros" ($116.41 is worth €100,
  a year ago, change, weekly bars), mirroring "Your next euro" in the USD view.
- **"Mixed"** (an icon and one plain sentence) where the two sides genuinely point opposite
  ways: the Impact headline when the euro amount and the return gap disagree, and the
  side-by-side card.
- Every "€1,000 buys" figure uses your regular conversion amount from Settings (€100 when
  unset), with cents for small amounts.
- Rate chart: prints its window; on Max the part before you started is muted and dashed.
- Conversions page: six KPI figures (6 in a row, 3×2 on tablets, 2×3 on phones) and an
  Import statement button.

### Dev tools
- `npm run shots` (`frontend/e2e/shoot.mjs`): review screenshots in EUR and USD, light and
  dark, at chosen widths, or crops of one element (`--el`), in one command. `--serve` runs
  its own fixture server and always stops it; `--pair` puts EUR and USD in one image;
  `--tiles` cuts long phone pages into screens; `--at closing` (any market moment);
  `--nice` uses the realistic data set. Documented in AGENTS.md › "Taking shots".
- Fixture dev server URL switches: `?ccy=EUR|USD`, `?theme=light|dark|auto`, `?rail=1|0`
  (sidebar folded), `?at=<moment>` (preopen, opening, firsttick, preclose, closing, closed,
  fxfri, fxsun or an ISO instant, with every figure consistent) and `?fixtures=nice`.
- A realistic fixture set (`nice.json`, about €50k, monthly conversions and weekly buys)
  for showing work; the big stress-test set stays the default for every test.
- `make_fixtures`: `--only /api/<path>[,…]` re-records just those requests, a plain run
  skips when nothing changed (local fingerprint), `--force` for CI.
- `investment_dashboard.tools.release x.y.z [--dry-run]`: the release bump in one command
  (versions, lockfiles, OpenAPI contract, CHANGELOG folding).
- `scripts/test_changed.py [--base main] [--run]`: the targeted tests for your diff. Agents
  run only these; the full suites run once per release.
- `market_clock` test fixture: pins "now" to a named market moment (backend `clock.now()`
  seam), so time-of-day tests check the same thing at any hour.
- `PRODUCT.md`, `DESIGN.md` and `.impeccable/design.json`: the product record and the
  visual system ("The Neo-Private Bank") that design work reads first.

### Fixed
- A zero currency effect reads "Neutral", never "Tailwind" or "Headwind".
- The pre-close countdown and the "Open" chip are ink, not the accent color.
- Currency › Impact: a deposit of dollars bought earlier no longer shows its rate
  move and conversion spread as "market". It counts as currency, in two new lines:
  "While your dollars waited" and "Conversion cost". The euro total and the return
  gap now point the same way (the EUR return itself is unchanged).
- Currency page: one meaning per range in every section. 1D is today, live; 1W is the
  last seven days up to now; ranges ending today include today's live move; **All**
  is only your investing window (nothing before your first transaction is quoted);
  **Max** reaches back to 1999, and the part before you started is context only.
  Every section reports the same window. Changes over a range are measured from the
  close the range starts from.
- Currency › Impact 1D: headline, bridge, months and records describe the same day
  (today). "Effect today" has one source (the Overview's day split), so the strip,
  Impact and the hero agree.
- Currency, USD view: the dollar headline (what the rate did to the euros you send)
  and the euro-vs-dollar gap are two labelled lenses ("Seen from euros"), with one
  sentence on how they relate; an all-dollar book says why it shows no currency
  effect in the dollar view.
- Currency › Exposure: 1D and 1W no longer show a month of rolling changes (the card
  says the range is too short); All's rolling chart starts at your first transaction.
- Currency › Scenarios: 1D and 1W are measured from the close before the range,
  instead of collapsing to one point.
- Conversions costs ran on the UTC date: between midnight UTC and midnight New York
  its range was one day ahead of the rest of the page.
- Graphs: the EUR "Now" dot after the close includes the ETF-twin estimate of a fund
  whose NAV is pending (labelled "≈ Now"), so it sits where the hero and the 1D line
  end, and a live tick now moves it (it only moved on a reload before).
- Market close: the end-of-day job waits a short grace after the bell (60 s,
  `INV_DASHBOARD_EOD_GRACE_SECONDS`) and pulls the closes once more 5 minutes later
  (`INV_DASHBOARD_CLOSE_REPULL_MINUTES`). A refresh while the closes are being settled
  gets a calm "Closing prices are being settled" instead of racing the job. Cached
  pages are dropped at each bell, so nothing says "Live" after the close.

### Changed
- The per-minute price refresh is much faster (about 0.5 s instead of about 6 s on
  the benchmark): each price's market time comes with the price itself, the EUR/USD
  spot and the ETF twins download alongside the holdings, the graph top-up runs only
  when a graph has a gap, and the separate FX fetch is skipped right after a good tick.
- After a tick the server rebuilds only the pages a client actually has open.
- Automatic updates are quiet: the refresh icon stays still with a soft pulse ring
  while one runs, then turns once and the "Updated" time flips when it lands. Only a
  manual refresh spins the whole time. One round of page refetches per tick (was two).
- Mutual funds waiting for their NAV no longer trigger a wasted 10-day re-download.
- New `market_session` live event (opening / open / closing / closed) for the bell
  moments.

### Tests and docs
- `uv run pytest` runs in parallel by default; API tests copy a schema template and
  reuse the built app; test databases skip fsync except durability tests; a local
  Hypothesis `dev` profile caps examples (CI runs full counts and lists the 25 slowest
  tests); cloud/path tests no longer read the real AppData (fixes the laptop-only
  failures); frontend and web vitest use the `vmThreads` pool (frontend about 4×
  faster). AGENTS.md has a "Testing for agents" guide.
- New consistency matrix for the Currency page (`tests/api/test_currency_page_consistency.py`).

## [7.3.0] — 2026-11-23

### Changed
- American English throughout: en-US is the default format, the UK format is gone
  (a stored "en-GB" reads as en-US), dollars show as $, and user-visible spelling is
  American (unrealized, color, canceled). Dates are their own setting and default to
  the month name ("14 Nov 2026"); the other choices are "Nov 14, 2026", "14.11.2026"
  and "2026-11-14", each shown with today's date. Old stored date formats read as the
  new default.

### Added
- **Smart import matching:** an import row that is almost identical to an existing
  transaction (same account, instrument and type; date within one NYSE trading day; amount
  and shares within 0.5 % or 0.05 / 0.0001 shares) is shown as an **update** ("Update $20.00
  → $19.99", with the old and new date, shares, price and amount) instead of a new row.
  Confirming overwrites the existing transaction with the import's figures and keeps its id,
  so links such as conversion pins survive. Each row can still be skipped or imported as new.
  Exact duplicates are skipped as before. Estimated rows (recurring plans) use a looser
  profile (3 trading days, 2 % or 0.50). Every tolerance is under Settings > Import rules.
  The confirm result and the activity log count the updated rows. Undoing the import puts
  every updated transaction back exactly as it was (figures, source and est. flag, also a
  buy's core-fund leg) and then removes the rows it inserted; the undo preview, result and
  activity line count the restored rows.
- **What converting costs you (7.3, second half):** a new **Conversions** section on the
  Currency page. It shows fees, spread, total cost, the average distance from the ECB daily
  reference (weighted by the euros converted), the best and worst conversion, the cumulative
  cost over time, a per-year table and a per-provider comparison that says which was cheaper.
  Each conversion is measured against its own day's ECB fixing (a weekend conversion against
  the last fixing before it); the USD view is the dollars you did not get, worked out per
  conversion at its own fixing. New `GET /api/fx-conversions/costs?range=`, pure maths in
  `domain/fx_spread.py`, no new columns. The Conversions page stays light: total cost and
  average vs ECB in its stat strip, each conversion's cost in its detail line, and a link to
  the section for the deep dive.
- **Timing:** your rate against the mean ECB fixing of the month you converted in, per
  conversion and weighted overall ("You converted 0.6 % better than the month average");
  a running month is averaged so far.
- **Your conversions on the EUR/USD chart:** one mark per conversion at its date and its own
  rate, sized by the euros converted; ▲ blue is better than the ECB daily reference, ▼ orange
  is worse. A "Conversions" chip on the chart turns them on and off (remembered per device).
- **Recurring plans (7.3, P14):** set up your conversion (Revolut by default), monthly deposit
  and regular buys once (Manage > Recurring, with a guided "Set up your routine" that suggests
  amounts and cadence from your last months). The end-of-day job adds each due date as an
  **est.** row once its price has settled, catching up every missed date: a buy at that day's
  close (a due date that is not a session rolls to the next one) with its core-fund draw, a
  deposit in the broker import's shape (needs no input, never prompts), a conversion at that
  day's ECB fixing pushed by the provider's average spread plus the plan's expected fee.
  Values, graphs and FIFO matching include them at once. One quiet reminder per plan
  (Transactions, Recurring, Data Health) says what to do; settle by typing in the quick-settle
  sheet (steppers on the last stored decimal, linked fields, one Save, next draft) or, later,
  by importing the file. One buy plan can buy several holdings at once (a leg each, with its own
  core-fund draw per buy); the quick-settle sheet puts Total and Shares first and derives the
  price. Migration 0027 (also adds `import_batches.update_images` and
  `updated_count` for the import-update undo).
- **Wise statement import (conversions):** a "Wise statement" card on the Import page reads
  a Wise CSV/TSV and previews EUR to USD conversions, not transactions. Both statement shapes
  work: a conversion whose fee is hidden (the fee is worked out from the total, the dollars and
  the quoted rate) and a send-with-conversion with the fee stated. Deposits, card payments and
  plain transfers are skipped with a reason; the same conversion in the EUR and the USD
  statement is read once. Every row can be unticked, columns can be mapped by hand, and an
  exact re-import is all duplicates (the Wise ID is stored). New setting "Import: ignore
  conversions not into USD" (on by default).
- **Dollars kept outside investing:** a conversion can say how many dollars stayed in your USD
  account. Matching, pins and "In the pool" use only the rest; the Conversions page shows
  "Kept in your USD account" as its own segment.
- **Received in USD:** mark a deposit as received in dollars (no conversion). It keeps the ECB
  valuation, shows as "Received in USD", and the Data Health note "deposits valued at the ECB
  rate with no conversion" (info only) leaves it out. Migration 0028.

### Fixed
- **Test builds start without the welcome tour:** the fixture build used for screenshots and
  layout checks no longer opens the tour by itself (`?tour=1` forces it). A long note on a
  conversion row no longer spills past its column on wide screens.
- **Conversions page folds:** every year, the running one included, folds and unfolds;
  the month level is gone (year, then conversions, newest first); rows get more
  vertical room so entries no longer touch.

## [7.2.1] — 2026-11-22

### Added
- **Conversions, the finished part of 7.3:** pin a deposit to the conversion that paid for it
  (pins first, then oldest first, then the ECB rate for the rest), a status per deposit
  (matched, partly matched, ECB only, pinned), the provider (Wise, Revolut, other),
  Duplicate, a "vs ECB" column and a compact "Paid for" cell on the Conversions page, and a
  "Your rate / ECB" chip with a per-conversion sheet on Transactions. A weekend conversion is
  compared with the last ECB fixing before it, labelled with that day.
- **Currency page, one range for every section, always in reach:** the range picker sits in
  the sticky section bar (a menu on phones), and a new **All** range covers your investing
  time since the first transaction; it is the default. Impact, Exposure and Scenarios all
  follow it (5Y and 10Y are real windows now).
- **Currency in the dollar view is the investing side.** The euro view shows what the rate did
  to the euro value of your dollars (cashing out); the dollar view now shows, with the same
  cards, what the rate did to the euros you send in: the effect on each deposit against the
  range's start rate, a chart of dollars received against the same euros at the start rate,
  a euros-to-dollars bridge, months and years, records, a rolling line and a per-deposit list.
  Exposure becomes "Your euro position" with your buying power and a **Euro trend** (direction,
  200-day average, normal month and year, recent run, where the rate stands, rolling changes,
  all computed on EUR/USD itself); Scenarios shows what €1,000 and your regular amount buy at
  other rates. Both views keep the euro-versus-dollar return gap as a second line.
- **Conversions page redesigned for hundreds of rows:** each conversion is one calm row with
  the dollar amount first; months fold like on Transactions (the two newest open, older years
  folded into one line each), filters for period, provider and "still in the pool" (a single
  Filters sheet on phones), and the deposit list folds the same way with a "Needs attention"
  filter and a bar for each conversion's share of a deposit.
- **1D and 1W rate chart round the clock:** 15-minute EUR/USD bars from Yahoo cover the
  nights, the weekend is squeezed out with a single divider where the market shut, and the US
  stock market's open hours are shaded. How long the server reuses fetched bars is a setting
  (Settings > Data refresh, "Currency chart 1D/1W: reuse rate bars for", default 10 minutes).

### Fixed
- **Impact's all-time returns were wrong (as low as −200 %).** Idle broker cash between a
  deposit and the buy was not part of the valued book, so each deposit read as a loss. Impact
  now counts each broker account's idle cash, uses one time-weighted daily chain for every
  range (All equals the calendar years chained), and flags days where the broker cash would go
  below zero (a deposit may be missing) instead of turning them into returns. The
  tailwind/headwind tag always follows the figure beside it.
- **A sold holding could not be looked up:** search said "you own this" and opened a holding
  page that no longer exists. Sold instruments now open the lookup page with "You held this
  until …" and a link to their transactions.
- **Scenarios ignored the range:** the slider's low, high and start marks, the worth-at-low
  and -high figures and the "does the dollar cushion your swings?" window now follow it.
- Conversions review pass: no overflow at 1280, trimmed decimals in the edit form, clearer
  KPI names, phone rows, the matching list and the pin dialog.
- **Sidebar cut off "Currency conversions"** on 768, 864 and 900 px tall windows: its spacing
  now follows one continuous scale for the twelve rows, checked from 680 to 1440 px.
- The 1W rate line runs on across the weekend divider instead of leaving a white gap.

## [7.2.0] — 2026-11-22

### Added
- **Currency page, all of it, on one page.** A sticky bar jumps between three sections, and
  each loads as you scroll to it. The EUR/USD chart leads (1D to Max, back to 1999), quoted
  the way the top EUR/USD switch is set, with your average rate, the 200-day average and
  your conversions as quiet ticks on the date axis.
  - **Impact:** what the exchange rate did to your money over the chosen range. Your return
    in euros and in dollars as two bars with the currency gap hatched between them, the
    value with the rate frozen at the start, a start-to-end bridge, best and worst day,
    month and year, effect by month with a year grid, a rolling 12-month line and the split
    per holding (price, dividends, currency). On 1D and 1W: inside and outside US market
    hours, from session open and close rates the server now keeps.
  - **Exposure:** your dollars as a position. Where today's rate sits since you started,
    what you bought at against now, what your next €1,000 buys (with a one-year line), and
    the dollar's trend: direction, whether this month and year are normal, where the rate
    stands against its history, and the last six months.
  - **Scenarios:** drag a slider to value today's holdings at another rate, with your
    average, break-even and past low and high on the track; a stress table at ±5, 10 and
    15 %; and whether the dollar has cushioned your portfolio's swings.
- **Overview:** a dollar-trend chip on the Currency card and a one-year EUR/USD line on the
  lifetime card; currency as a third view in the Allocation card.
- **Projection:** a card that values your dollar holdings at an EUR/USD rate you pick for
  the horizon, with the pessimistic-to-optimistic band at that rate.
- **Holding page:** the price per share sits next to the value in the header. Tranches show
  each lot's shares, buy price, value now and gain at today's price, with a gain bar.

### Changed
- The Projection graph's axis shows calendar years (or months) instead of "Year 1" or
  "Month 39".

## [7.1.2] — 2026-11-21

### Fixed
- Background refreshes now use the spinning refresh icon without visible status text, so the first-login update cannot overlap the instrument search.
- The browser tab title hides portfolio figures whenever the app loses focus or becomes hidden, and restores them only while the app is visible and focused.

## [7.1.1] — 2026-11-21

### Added
- **Chart scaling setting.** Settings → Display has a new "Holding chart cost / invested
  scale" choice (Auto, Always, Data only). Auto keeps a holding's chart zoomed to the curve
  when your average cost or invested amount sits far away and would flatten it.
- **Faster 1W previews on Holdings.** The 1W preview rows load in one batch while the page is
  idle, and start loading when you hover or focus a row, so they open without a wait.
- **Repair: back-fill 1W holding bars.** Diagnostics → Health now warns when a held stock or
  ETF is missing 1W intraday bars, and Repair has a one-click action to fill them in without
  touching the portfolio curve.

### Fixed
- **"Since you last looked" starts where you left.** When you watched part of a session live,
  the Daily Brief now measures from that moment (stocks, estimated NAV funds and same-day
  cash) instead of snapping back to the previous close, and movers use the same start.
- **Risk attribution totals** now sit in the table's footer on desktop, aligned with their
  columns, and in a summary card on phones.
- **Back from a holding** returns to the page you came from (Overview or Lookup) instead of
  always going to Holdings, and keeps that when you switch tabs.
- **Diagnostics on phones.** The Health and Repair tabs no longer cram six tabs into one row
  (the tab strip fades at the right edge to show it scrolls), the "All checks" status and count
  chips line up on the right on every row, and the cards wrap and space cleanly at 360 and 390 wide.
- **Phone top bar and page headers.** Long page titles ("Health & Repair") stay on one line in the
  phone top bar instead of wrapping, and Risk, Periods, Projection and Activity keep a full page
  gap under their header.
- **No `-€0.00` or `-0.00%`.** Tiny negative amounts and percentages that round to zero now format
  without a minus sign, and zoomed holding Value charts use step-aware axis labels around €1m.

## [7.1.0] — 2026-11-21

### Added
- **Holding deep dive.** Every holding page has four tabs: **Performance** (now the default),
  **Tranches**, **Transactions** and **Dividends**, plus **Twin** for a NAV fund with an ETF
  twin. The header is one line with chips; the old Details tab is folded into Performance as
  "Key facts" (old `/details` links redirect).
- **Performance:** value or price chart with 1D, 1W, 1M, 3M, 6M, YTD, 1Y and All. Value mode
  shows what you invested and marks your trades; the range figure (gain, return, bought,
  dividends) is computed on the server. A NAV fund has no 1D / 1W.
- **Per-holding 1D / 1W and stored daily values (P16).** Each holding's price is now kept
  beside every portfolio sample, and each holding's value per day is stored, so a late
  transaction rebuilds only that holding from its trade date.
- **Tranches (P3):** each purchase as its own row, used up first in, first out, in USD, with
  age and a long-term countdown ("Long-term in 37 d"). Reinvested dividends are grouped. It is
  a FIFO view for information: the holding's totals still use average cost.
- **Twin view for NAV funds:** the ETF's intraday line with the fund's estimate on a second
  scale, the official NAV per session as a dot, NAV against twin from 1M on, the tracking
  record, and changing the twin right there.
- **Transactions and Dividends tabs** rebuilt: two-line rows grouped by year with yearly
  totals, filters by kind, and dividend tiles (lifetime, last 12 months, yield) with a bar per
  year.
- **Look up any ticker (P20):** search by symbol or name and open a price page for
  instruments you do not hold. Nothing is added to your portfolio.
- **Holdings list peek:** opening a row shows the past week, tranche status, the last trade
  and the last dividend, with links into the deep dive, on phone and desktop.

### Changed
- **Risk › Contribution (P17):** "% of return" is replaced by **Share of P&L** and **Own
  return** (the holding's money-weighted return in the window), so "All" no longer looks huge.
- One set of status pills (live, NAV, ≈ est., stale, cash) across Overview and Holdings.

### Fixed
- The phone holdings row no longer nests the session-split info button inside the row button
  (tapping it opened the row).

## [7.0.1] — 2026-11-21

### Fixed
- **The currency figures agree everywhere.** The hero, the Currency card, investing power,
  the Currency page and the Daily Brief now measure the same move from the same rates: every
  "since the open" figure uses the session's open rate with its ECB fallback (a missing or
  late sample no longer drops the market-hours part), investing power is anchored at the
  previous close like the EUR effect, and the Currency page's "buys" row copies the card. A
  live tick updates the rate in every view and in both currencies, and never blanks a value.
- **The Daily Brief shows the currency move after a night away.** The rate when you left falls
  back to the session's closing sample, else the settled rate, instead of needing a sample
  within half an hour; all of the Brief's currency figures end at the hero's live rate.
- **Quiet background updates.** Updates you did not ask for only spin the refresh icon and show
  "Updating…" beside it; the progress bar stays for your own refresh. New chart samples no
  longer reset the hover.
- **Top bar:** refresh is the first button; Sign out is the right-most button on desktop.
- **Faster restarts and logins:** the saved page copy now includes the charts, is tied to the
  app version, expires after 24 hours and is refreshed quietly at once on restore. An expired
  session no longer wipes it (only Sign out does), and a login shows the saved page straight
  away instead of several seconds of placeholders.
- **The Daily Brief always shows the currency.** Every Brief carries the currency briefing
  (effect since you last looked, with both rates); the "What moved it" block is gone.
- **Phone:** the Currency card is back to the v6 shape; the market chip says "Open for 2h 10m" /
  "Closed for 14h 5m" when it fits; the KPI strip puts its second figure underneath; a holding's
  price time gets its own line; less space under the top bar on every page.
- **Sidebar:** the menu fills the window's height. Rows, icons and labels grow on tall windows
  (up to 52 px rows) and never shrink below a comfortable 32 px click target; spare height goes
  between the sections. On laptop-height windows the group titles become thin dividers, and under
  760 px Health, Settings and Help become one row of icons, so nothing scrolls from 700 px up. The
  version sits quietly beside the app name instead of at the bottom; the fold button sits at the
  bottom right; the summary card no longer says "incl. overnight".
- **KPI tiles line up:** every figure and every line under it sits at the same height across a
  row ("Vs market" no longer uses a smaller, lower slot). The strip drops "received" and "paid"
  and spreads its three figures across the full width.
- **Less space under every page title** (the title's own margin doubled the page gap).
- **Total growth** shows its investment and currency parts on separate lines in both views.
- **Asset classes** each have their own colour (cash and mutual funds no longer look alike); the
  treemap's Fund view marks each tile with its class colour.
- **Daily Brief: last visit** is easier to find in Health & Repair (open, near the top).

### Changed
- **Overview: today first.** Top movers and today's currency effect sit side by side above
  Holdings (on a phone: currency, then movers, as in v6); Holdings takes the full width; the
  allocation and the lifetime currency card follow below. Both today cards are compact and fill
  the row together: winners over losers with tight rows (tighter on phones too); the currency card
  leads with its effect (title left, figure right), shows market hours and overnight as one line
  each, and spreads its three figures across the width. One column at every width.

## [7.0.0] — 2026-11-18

v7's first release: the v5 desktop app is gone, the Overview gets a Daily Brief and a
market countdown, every holding gets its own page, and the whole app has a new look.
The Daily Brief tells you what happened while you were away, however long that was.

### Added
- **A new look across the app.** A calmer, bolder design: the Overview's value, graph and
  key figures share one stage, the headline figure in a display serif, hairline panels
  instead of boxes, a light sidebar in the light theme, tidy phone layouts (one figure per
  line, no jump when you switch EUR/USD), and gains in blue and losses in orange
  throughout, checked for colour-blind readability.
- **Daily Brief: the currency since your last visit.** `GET /api/brief` now carries,
  for the whole time you were away, the euro view's currency effect on
  the portfolio (`currency_effect_since`: the current book at today's rate minus the
  same book at the rate when you last looked) and the dollar view's investing power
  (`investing_power_since`: what your regular euro amount buys in dollars now versus
  then). The rate at the start of your absence is the intraday rate stored then.
- **Daily Brief covers your absence, not your last dismissal.** The window is when you
  were away (`visit_from` to the moment you came back): the page counts as open only
  while its tab is visible (reads carry `X-Visible: 1`), and a break of at least the new
  Display setting "New visit after being away" (default 5 min, 1 to 120) starts a new
  visit. Sessions that pass while you watch never brief you; dismissing only hides the
  card for the visit. The Brief refetches when the tab comes back (also on iOS page
  restore). `PUT`/`DELETE /api/brief/visit` set or clear the window by hand (debugging).
- **Setting "Daily Brief closes after (minutes, 0 = never)"** under Display (default 3,
  0 to 60).
- **Daily Brief on the Overview.** When a NYSE open or close has passed since you last
  dismissed it, a card above the portfolio value says what happened: for one session the
  day's move (market and currency apart in the euro view), the biggest mover each way and
  the ledger rows added meanwhile; for longer gaps an honest "N sessions passed" with the
  dates; over a weekend a single line on the euro. Every figure is the server's. Dismiss
  removes it at once and it stays gone (it comes back only if the dismissal fails).
  Compact layout: one header line (the window, "closes in m:ss", ×) and one row of
  figures with hairlines (two columns on phones): the session move, the currency since
  your last visit (EUR: currency effect with the rate then → now; USD: investing power
  of the regular euro amount) and the top three movers each way as chips. It closes
  itself after `brief_autoclose_minutes` (default 3, 0 = never), paused while you
  point at or focus it. Ledger rows are no longer listed (you added them yourself).
- **Market countdown.** The hero counts down to the next bell in hours, minutes and
  seconds, with the session as a progress bar notched on the full hours and the bell
  time in your time zone (half-days and holidays from the NYSE calendar). On phones a
  small "Open · 1 h 46 m" chip fills as the session runs; tap it for the full clock, and
  a compact countdown appears by itself in the last 15 minutes before a bell.
- **USD view: a currency figure that means something.** The lifetime currency card shows,
  in dollars, the dollar's move against the euro since you bought and how far the euro
  return sits from the dollar one (in percentage points), instead of a currency effect
  that is always 0. Same tiles in both views, so a switch does not move the page.
- **Fixture mode:** `?brief=session|sessions|fx|off` shows each kind of Daily Brief.

- **Broker share counts in Health.** A new card on the Health tab lets you type the shares your
  broker shows per holding; the server compares them with the ledger and lists differences as
  hints (an empty list switches the check off). Also adds `npm run test:coverage` (reported,
  not gated).

- Daily Brief (server): `GET /api/brief` tells whether a market open or close
  passed since you last dismissed it, with that session's move, its price and
  currency parts and the top movers, or a "N sessions passed" note for longer
  absences, the weekend currency line, and ledger rows added since.
  `POST /api/brief/ack` dismisses it.
- Market clock: the Overview's freshness block carries the next open and close
  (half-days and holidays included).
- Currency page data: `GET /api/currency/both` with today's rate, its range
  through the session, what €1,000 buys now and yesterday, the lifetime
  effect, your average rate against now and what one cent of EUR/USD is worth.
- USD view: the gap between your euro and dollar returns, and the dollar's move
  against the euro since your average buy, as their own fields.
- **Data Health: split and share-count checks (P7).** Data Health now flags splits the data
  provider reports on shares you held that have no matching split row in the ledger, and
  ledger split rows the provider does not know (a softer hint). An optional share-count
  check compares the ledger with the share counts you type from your broker
  (`GET`/`PUT /api/diagnostics/share-counts`); with nothing typed it reports "not set up".
  Hints only: nothing is changed automatically.

### Removed
- The v5 desktop app (NiceGUI), the Windows installer and portable bundle, the
  Cloudflare Worker, the encrypted live-data publishing and the v5 export and
  parity tools. The demo website stays. The v5 code is kept at the tag
  `v5-archive`; see "Comparing with v5" in `docs/legacy_v5.md`.
- Single-currency API reads that the app never used (only the `/both` reads
  remain), `/api/instruments/twin-suggestions`, the old v5 settings and the
  deposits field `summary.total_contrib_native`, which added different
  currencies together.

### Fixed
- Overview polish: the hero day line puts the other currency first with the ☾/☀ split beside it (same rows in EUR and USD, no lone right-floated item); the graph legend carries a short "NAVs estimated" note on the chip line; the cost and dividend side stats are one compact row of three on phones, with the money notes in their tooltips.
- **Daily Brief shows the whole absence, also over several sessions.** `GET /api/brief`
  carries `window_move` (per currency, for one session and for several): the book's value
  at the start of your absence (an intraday sample when one exists, else the last official
  close), the value now (the hero's headline), money put in meanwhile, the move net of it,
  its percentage (the period-growth definition), the market and currency parts (euro view)
  and the top three up and down holdings by the shares held at the start.
- **Daily Brief numbers add up.** The session's move is the hero's headline (the estimate
  while it says est.), Market + Currency sum to it in the euro view and Market is the
  whole move in the dollar view (the Brief used to mix the official and the estimated
  figures). The fixtures' Brief now shows a real absence.
- **Live ticks keep a pending fund's day move FX-inclusive.** The tick recomputed an
  estimated fund's day move from the price alone, dropping the currency part the server
  includes; it now keeps the server's figure until the refetch.
- **Import: one tab stop for the file picker.** The hidden file input no longer takes a keyboard
  stop of its own next to "Choose file".
- Prices recovered from Tiingo are stored with source `tiingo` instead of
  `yfinance`.
- Risk & analytics: TWR, CAGR, volatility, beta and the funded benchmark are right for
  every period again. Cash waiting in a brokerage account now counts as part of the
  portfolio, so a deposit is no longer read as a gain when it is invested, and a first
  deposit is no longer dropped. Risk figures use trading days, and beta pairs the
  portfolio and the benchmark on the same day.
- Risk & analytics, attribution table: money moved in or out of a holding on the window's
  first day is no longer counted twice (the money-market fund showed a deposit as a loss).
  Cash dividends a holding paid out leave its "Net added", a new Cash row shows savings and
  uninvested cash, and every row and the total now read P&L = End − Start − Net added.
- Risk & analytics: after an import or edit of past trades, missing days of the curve are
  filled in the background instead of being left out until the evening job.
- Overview: while the market is open and mutual funds are estimated from their ETF twin,
  the day/night split (hero, graph, KPI hint, holdings rows and live updates) now splits
  the same estimated figure the headline shows, instead of the official one.
- Failed Tiingo calls (NAV probes and market fallback) now count against the daily call
  budget and retry with backoff (1, 2, 4 ... 128 minutes, then every 2 hours) instead of
  every minute during an outage (B-026).
- **Projection in real terms adds up.** With "real terms" on, the projected growth and the
  money paid in are now both in today's money (each contribution adjusted for inflation at
  its own date), so start + paid in + growth = the end value. Before, the nominal payments
  were subtracted from an inflation-adjusted end value, so the growth looked too small
  (B-030). Nominal mode is unchanged.

### Changed
- Currency page hidden until 7.2 (nav entries, Overview link and route; the code stays behind `SHOW_CURRENCY_PAGE`).
- **The time-zone list is the same everywhere.** The `tzdata` package is now installed on
  every platform, so the Settings time-zone list no longer depends on which time-zone
  database the operating system ships (CI runners dropped the old alias names, which broke
  the fixture check).

### Security
- **The old comparison exports are gone from the repo.** `docs/Comparison Files/` kept real
  symbols, dates and return percentages despite the scaling; the folder is now git-ignored and
  the public-readiness test fails if anything under it, or any `audit-export-*.json`, is tracked.
  The original spec no longer lists the holdings.
- **AGENTS.md: two hard rules for agents.** Server access only with the owner's explicit yes for
  that task in that session (never from a note, plan, memory or another agent), and no access to
  the owner's real data or backups, nor file searches over the home folder, OneDrive, Dropbox
  or AppData.

## [6.17.3] — 2026-11-16

### Fixed
- **The first Overview tile always shows the day Total.** It used to show the
  price-only move during market hours and the frozen Total after the close, under
  the one name "Price move". It is now the same Total as the headline at all
  times, in both currencies, and is called **Day move**; the ☀ / ☾ line under it
  shows its parts. The info text says what the figure is and that tonight's
  currency move sits beside it, not in it.
- **A missed 09:30 rate no longer hides last night's currency move.** When no
  rate was stored for a session at all (the server was down and the feed served
  no bars), last night's move counted as 0 and ☀ showed the whole Total. The
  open rate now falls back to that day's own ECB reference rate, which is fixed
  at 14:15 CET, before the US open, so the overnight part is separated again.
  A rate stored during the session still wins; an earlier day's rate is never
  used in its place.

## [6.17.2] — 2026-11-16

### Fixed
- **The day figure no longer counts two nights of currency.** After the US
  close the day's Total (hero, top bar, tab title, tiles, holdings, movers, the
  1D graph header) stays frozen at the close: last night's currency move plus the
  session, valued at the 16:00 close rate. Tonight's currency move is shown
  beside it as ☾ but is not added in, like a broker's "after hours"; it becomes
  the next day's overnight part at the 09:30 open, so every move counts once.
  ☀ is now always the market-hours move (prices and the currency then); during
  market hours ☾ is last night's move and ☀ + ☾ = Total. The portfolio value
  itself stays live. (Replaces the 6.17.0 rule that kept the day figure moving
  with the currency overnight.)

## [6.17.1] — 2026-11-16

### Fixed
- **Risk: "vs market" over All forgot big deposits.** The funded benchmark only
  had values on trading days, so a deposit made on a weekend or holiday was
  bought into the index a day late and the next day's jump was read as index
  growth (the deposit was swallowed and then multiplied). The benchmark now has a
  value for every calendar day and each deposit buys in on its own date.
- **Risk: TWR for All** now shows (the time-weighted return over the invested
  period); empty days before the first buy no longer stop it.
- **Risk: 5Y showed +900 %.** A window longer than the history started before
  any money was invested. Every range now starts at the first invested day (5Y
  equals All on a shorter history), and the card says so ("· from your first
  investment").
- **Investing power showed 0 % in hide mode.** It is now a share of what your
  regular amount bought at the previous rate, not of the whole portfolio.
- **The day's split is shown everywhere in the EUR view**, not only on the 1D
  graph: ☀ the session (the market's move) and ☾ the overnight currency move,
  under the hero's day figure, in the Price move tile and on every holding (Day
  cell: money and % on one line, then "☀ +0.55 %  ☾ −0.45 %"). The overnight
  part is always the most recent one: last night's move (previous close to this
  morning's open) during market hours, the live move since the close at night.
  Top movers and the top bar say "incl. overnight" after the close. The USD
  view never shows a split. Hover a symbol (or the ⓘ) for what it means.

## [6.17.0] — 2026-11-15

### Added
- **Graph reload interval (Settings › Data refresh).** Reloading a graph no
  longer drops it to 5-minute points: each day is re-pulled at the finest bar
  Yahoo serves for its age (1 min for the last week, 2 min up to 60 days, then
  5 min). "Auto" follows the live refresh interval. A reload only fills gaps; it
  never replaces finer live points with coarser bars.
- **"Now" marker on the 1D and 1W graphs after the close.** The session line
  ends at the close and keeps the session's width (the axis is not stretched
  over the night); one dot just after it shows the current value ("Now
  €1,264,087", or the range % in hide mode). The header shows exactly the
  hero's day figure; on 1D the split "Session +0.81 % · Overnight −0.45 % · next
  day" sits beside the range buttons. Nothing is shown when the currency did
  not move since the close (always so in USD).
- **Import recognises the broker from the file** and picks its account (or
  your only account). When it can't tell, the Account field asks for it
  instead of showing "Could not read that file".
- **Sign out from the More menu on phones.**
- **USD figures are rate-independent, and a test guards it.** An all-dollar
  ledger must give identical USD numbers under any EUR/USD history.

### Fixed
- **No USD figure is converted back from euros any more.** Holding values were
  turned into euros (dollars ÷ rate) and many USD figures were then made by
  multiplying back by a rate, often a different one (the ECB fix versus the live
  or close rate). Hero total, day move, MTD/YTD, holdings, graphs, live ticks,
  Periods, allocations, the rebalance plan, the calculator, projection and the
  web export now build USD from native dollars; FX is used only for
  genuinely EUR-native holdings and cash. Older stored daily points get their
  native USD value filled in.
- **One rule for "today", everywhere.** A day runs from the previous close
  (close prices × the 16:00 New York close rate) to now. After the close the EUR
  figure keeps moving with the live rate (the overnight part is shown on its
  own and counts toward the next day). Hero, holdings, the 1D graph and the
  overnight figure all roll over together at the 09:30 New York open; holdings
  used to roll at midnight and freeze at the close rate, so they no longer
  added up to the hero. The open-market total used the ECB rate as its
  baseline instead of the close rate.
- **1D graph and headline disagreed (also in USD).** The graph's USD reference
  was rebuilt through the ECB rate, it counted today's deposits as growth, and
  it estimated funds from their ETF twins even with estimates switched off.
- **Yesterday is settled at its ECB rate at 06:00 your time** (midnight New
  York), not a day later.
- **"database is locked": "snapshot rebuild after a late close failed" and
  "Tiingo quota-state save failed".** When Tiingo covered a late fund NAV, its
  closes were written without a commit, so the quota save and the daily-point
  rebuild that followed waited on the database's single writer lock and failed.
  The closes are now committed first, and a Tiingo-recovered NAV now also
  rebuilds the daily points.
- **Recent problems shows only problems.** "Refresh/repair already running"
  (409), an import file the app couldn't read (422) and similar refusals the
  page already explains are logged as information. A late fund NAV covered by
  Tiingo and "benchmark is also held" are routine notices now.
- **Portfolio figures leaked into the browser tab title after signing out.**
- **Risk: the benchmark line starts at the portfolio's value for every range**
  (it carried the index's gains from before the window).
- **Top movers dropped cents.** Amounts under 1,000 show two decimals; short
  forms (12.3k) keep one.
- **Hide mode shows percentages for the currency effect** (overnight FX, the
  currency box, lifetime FX) instead of masked money.
- **Allocations:** follows the top-bar EUR/USD switch (no separate currency
  toggle); the comparison benchmark no longer appears as a fund unless you hold
  it; the save-target summary lists categories in category mode.
- **1W reload re-pulls partly captured days**, including the first session of
  the week.
- **An import no longer wipes the whole week's graph points**, only from the
  trade date on, so no week of price history is re-downloaded.
- **Top bar tidied.** The status no longer breaks over three lines: on tablet
  and desktop it stacks the state over its price time ("Closed" / "Prices
  22:00 (close)"), on one line when the screen is wide; phones keep the short
  form. The portfolio pill is as wide as its figures (no dead space).
- **"A refresh is already running" is said on screen** when you press
  refresh during one, instead of nothing.
- **Graph axis labels never repeat** ("€1.27m, €1.27m" on a tight day): labels
  show just enough decimals for neighbouring ticks to differ. On phones the
  "Now" and "Prev close" labels move off the in-plot axis labels.
- **The 1D trend triangle gives way to the "Now" dot after the close** (the
  line ends at the close; the day can have turned since).
- **Top movers: the "BIGGEST MOVE" tag drops below the symbol as a whole**
  instead of breaking mid-word.
- A flaky growth-index property test (absolute tolerance on large values), and
  tests that assumed "today" has a session before the 09:30 open.

## [6.16.0] — 2026-11-10

### Added
- **Risk: an "All" range.** The lookback picker gains **All**, which measures
  every risk and return figure from the first transaction (the whole investment
  timeframe). The API takes `lookback_days=0` for it.

### Fixed
- **Risk figures no longer count deposits as growth.** CAGR was end value over
  start value, and volatility, Sharpe, Sortino, drawdown, Ulcer, VaR, skew and
  beta ran on raw daily values, so every deposit read as a gain (and a
  withdrawal as a loss). Over a long window, where most of the value is new
  money, that made the figures meaningless. They now run on a flow-adjusted
  growth index (`domain.returns.growth_index`, the series TWR chains), and CAGR
  is the annualised TWR over the days actually invested. Under a year invested,
  CAGR is the plain growth, not annualised (GIPS). With no flows in the window
  nothing changes. Expect your 1Y figures to move slightly.
- **Range and toggle buttons are roomy again on phones.** 6.14.0 gave every
  segmented control 4 px side padding on phones so the 6-button range pickers
  would fit; short toggles (Category/Fund, EUR/USD and the like) were squeezed
  too. Now only a crowded picker (five or more buttons) splits a full row evenly,
  and on the Risk page it gets its own row instead of squeezing beside the dates.
- **Fixture CI checked only the login page.** Fixture mode was switched on by a
  local `frontend/.env.fixtures`, which is never committed (`.env.*`), so CI built
  the real app without a backend: every route showed the login screen and the log
  filled with ~1000 proxy errors from the live stream retrying. `--mode fixtures`
  now switches it on in `vite.config.ts`, the overflow test fails if a page is not
  on fixtures, its cases run in parallel and the Chromium download is cached.
- **Overview Today box at 1024 px:** a seven-figure "Prev close" no longer spills
  out of its cell (the figure may shrink one step further).
- **Settings → Accounts on phones:** the account name and its details no longer
  overlap; the name sits over the details and both wrap.
- **Risk attribution shows tickers**, not long fund names.
- **Periods (phone):** the other-currency year total is a quiet line under the
  total, not an unlabelled chip among the flows.
- **Treemap tooltip** keeps its natural width near the right edge instead of
  collapsing into a tall, thin column on small tiles.
- **Asset classes:** each class has a fixed look; mutual funds (teal, hatched) and
  cash (gold, solid) are now the pair furthest apart for protan vision, and cash
  is never hatched, so a thin sliver still shows its colour.

## [6.15.1] — 2026-11-10

### Fixed
- **Muted the ECB fallback diagnostic for deposits.** Uncovered USD deposits
  now report as an informational notice (`info`) rather than an urgent warning,
  keeping the action link to record conversions without escalating the dashboard
  health status.

## [6.15.0] — 2026-11-10

> "Ready": the last fix round before the v5 cutover (push 3 of
> `docs/v7_plan.md`), including a second audit pass (B-023 to B-032 in
> `docs/v7_audit_backend.md`).

### Fixed
- **Imports no longer drop a transaction when a file contains two identical
  rows** (for example two equal buys on one day; B-023). Re-import the file to
  add the rows that were dropped; balances and returns move accordingly.
- **Holding-level EUR cost, return and dividend income use each transaction's
  own-date rate** and no longer read the frozen import-time legs or fall back
  to today's spot (B-008). Figures move slightly (cents on dividends). This
  is the prerequisite for the cutover.
- Choosing a benchmark you also hold no longer overwrites that holding's
  price history (B-024). History already overwritten needs one price-history
  reload for that symbol.
- The Analytics "All" range shows the same funded benchmark comparison as the
  shorter ranges (B-025).
- A restart no longer re-runs the whole end-of-day job or forgets a pending
  backup (B-004, B-020); a failed end-of-day step shows as failed (B-005);
  the scheduler's database work no longer blocks the event loop (B-019).
- A Tiingo outage is no longer retried every cycle (B-026); half-day closes
  use one calendar everywhere (B-027); the late-NAV refresh arrives after the
  data is saved; migration 0003's downgrade works with xlsx rows (B-028).

### Changed
- The two-currency Overview and graph reads build their shared part once
  (B-013).
- Transaction and conversion create, update and delete leave a line in
  `changes.log`: id, date, kind, account; never amounts (B-021).

### Added
- Data Health hints (never auto-fixes): **possibly missing dividends**
  (provider ex-dates on which you held shares, with no dividend in the ledger
  within 60 days) and **days since the last import** per account. The
  ex-dates are fetched with the split refresh; until the first refresh the
  check reads "no history cached".

## [6.14.0] — 2026-11-10

> "Fit": the frontend fixes from the pre-v7 audit (push 2 of `docs/v7_plan.md`),
> plus the fixture mode and overflow test that prove them.

### Fixed
- **Text no longer gets cut off or leaves its box** at 360, 390, 768, 1024,
  1280 and 1440 px in both themes: the top bar (title, freshness chip, phone
  value and day %), the "Transactions" tab label, the Overview hero value,
  holdings pills, KPI labels, the graph range picker, the Holdings summary
  (now wrapping tiles, not a sideways scroller), the allocation drift table
  and switches, the Periods summary, Risk labels. Fixed wording wraps or
  scales; only long instrument names end in an ellipsis.
- **Day % and day move on live ticks come from the server**, FX-aware per
  currency; the browser no longer computes them (F-081). The Overview
  category tiles use the server's day % too (F-029).
- **A returning tab catches up** after a server restart or a change made on
  another device (B-012), and automatic background refetches no longer keep
  an idle session alive (B-015).
- **Decimal commas work** in the transaction form, allocation targets,
  conversion amounts, the manual price, instrument expense ratio, Projection
  inputs and decimal settings. Unreadable input shows an error and is never
  treated as 0 (F-043, F-053).
- **No more lost work:** the hide-numbers toggle no longer resets the page;
  unsaved Settings and a pending import preview ask before you leave, and
  leaving a pending import cancels it on the server (F-003, F-071, F-063).
- Account renames and account-creating imports refresh Holdings, Transactions
  and Activity (F-082); live ticks start right after sign-in (F-004).
- The app no longer rewrites its whole saved cache on every tick (F-083).
- Grey small text is easier to read in both themes (F-087); a value that
  rounds to zero is no longer coloured as a gain or loss; the freshness chip
  does not flash "Reconnecting…" on a one-second blip; the ECB fixing time is
  right in summer; the twin accuracy note only shows if you saw the estimate.
- The open holding sheet follows live data; its price chart is not masked by
  Hide numbers; the plan error's Retry recomputes; a failed refresh or graph
  reload shows a toast; the new-transaction date uses your time zone;
  "30d / 12m / This year" filters no longer go stale.
- Help matches the real settings precedence and the real tour; statuses read
  OK / Warning / Problem; the phone tour points at the More tab.

### Changed
- All settings are visible, advanced ones carry a badge (F-070).
- Toasts have an icon and a close button, errors stay 15 s; sheets have a
  Close button; phone touch targets are 44 px; the allocation bar has labels
  and hatching; Health & Repair uses the shared section selector; the
  ECB-fallback badge opens the add-conversion dialog pre-filled.
- Holdings column "Fee" is now "Expense"; nav label "Projection"; the 404
  page says "Nothing here" with a button to the Overview.

### Added
- A dismissible setup-guide card on the Overview ("Restart setup guide" in
  Settings and the account menu); empty Overview, Holdings, Allocations and
  Activity offer an Import button; data warnings link to Health & Repair.
- **Fixture mode** (`npm run dev:fixtures`): the real frontend on a synthetic
  ledger, no backend and no login, generated from the real read models
  (`tools/make_fixtures.py`).
- **Overflow test** (`npm run test:overflow`): Playwright walks every route at
  six widths in both themes and fails on clipped or overflowing text. Runs in
  CI with screenshots as artifacts.

## [6.13.1] — 2026-11-10

> "Trust": the backend fixes from the pre-v7 audit (push 1 of `docs/v7_plan.md`).
> Some displayed figures move on purpose; each is listed under Fixed.

### Fixed
- **MTD and YTD no longer count a deposit made on the 1st twice** (B-006). A
  period now opens at the previous day's close and counts flows dated on or
  after its first day; the Overview and the Periods page share one function.
  First-year YTD no longer reads far too low. Holding-level MTD/YTD use the
  same rule, and their % is now over the opening value plus purchases.
- **"Today's move" no longer counts deposits or withdrawals as gains** (B-007).
  The session's external flows are subtracted (each at its own date's rate),
  and the % is over yesterday's value plus those flows. Known limit: cash in a
  brokerage account that is not in a money-market fund is not valued, so a
  deposit there shows as a loss until it is invested; the new Data Health
  check below reports whether any account is affected.
- **Half-day sessions close at 13:00 New York time** (B-018): 27 Nov and
  24 Dec 2026, from an explicit table for 2026–2029. No false "feed stalled"
  warning and the end-of-day run starts on time.
- Holding cost in EUR/USD stays in step with the native cost after a
  reinvestment that has no price (B-010).
- **A save is committed before the app answers** (B-001). A failed save now
  returns an error; cache refreshes and live events fire only after the
  commit succeeded.
- A long-open tab no longer keeps yesterday's "live" wording: cached answers
  expire with the server's own cache time (B-002).
- Calculator, allocation-plan and reconcile requests no longer clear every
  device's cache, and reconcile no longer writes a "changes" log line (B-003).
- The remembered chart range reaches your other devices (B-016).

### Added
- Data Health: a warning when a brokerage account holds cash that is not in a
  money-market fund (B-017, check only; valuations are unchanged).
- The live tick carries the server's day move and day % per holding and per
  category in both currencies, so the browser can stop computing them
  (F-081, F-029; the browser half follows in the next release).
- `/api/live` returns a boot id and cache generations so a returning tab can
  catch up (B-012), and background refetches can opt out of keeping the
  session alive with `X-Background-Refetch: 1` (B-015). Browser halves follow.

### Docs
- Pre-v7 code audit (read-only, nothing fixed): `docs/v7_audit_backend.md`
  (22 findings) and `docs/v7_audit_frontend.md` (89 findings).
- v7 plan reworked: fix rounds first (§7a), the Currency tab redesigned
  around five questions with stats per sub-tab (§5), the work grouped into
  ten pushes ending at 7.6 with the model features after a clear cut (§8),
  accepted additions and the tax-page currency rule (§9a), scope limited to
  investing accounts. New `docs/v7_implementation_notes.md` with build notes
  per push.
- v7 plan: new §5.1 "Conversions, finished" (releases 7.5a–c): clearer
  conversion↔deposit matching, conversion details on the Transactions tab,
  fees / spread / cost against the ECB reference, the conversion rate used
  everywhere, duplicate and backdate, plus four new owner decisions in §9.
- v7 plan: holding EUR cost from the conversion pool rate is decided
  (`domain/usd_cash_pool.py`, rollback setting); where the central conversion
  numbers show up on Overview / Holdings without crowding them; §5 recast as
  the Currency tab (live, today, lifetime, your conversions) with a direct
  link to Conversions.
- v7 plan: every open decision settled (§9 is now a table). Conversion pinning
  and USD→EUR (7.5d); tranche view in holding details; dismissible, restartable
  onboarding; per-holding 1D/1W from stored per-symbol bars, with an ETF-twin
  view for NAV funds; v5 cutover approved (demo kept, `v5-archive` tag).
  The v6 plan records the cutover approval.

## [6.13.0] — 2026-11-09

### Changed
- **The day move follows the live rate, split into price and currency.** While the
  market is shut, the headline day move is now the whole change in value since the
  previous close, overnight currency included, so the value and its move agree at
  every instant (before, the move stopped at the last session while the value kept
  moving with the rate). The "Price move" tile shows what the prices did, and the line
  under it what the exchange rate did over the same time: "Overnight FX" while the
  market is shut, "FX since close" while it trades (new: the split now exists during
  the session too). The two always add up to the headline. Computed on the server
  (`day_split` in `/api/overview`), each book valued at one rate, never a converted
  return.
- **The ECB rate is each date's official rate, nothing more.** Over the weekend Friday's
  live forex close marks "now" but no longer overwrites Friday's own ECB fixing in the
  rate history, so cashflows dated Friday keep the same official rate all weekend.
- **Live FX health, simplified.** The weekend/restart backfill now tries the last
  15-minute bar from Yahoo, then Tiingo, then the rate stored with the intraday
  samples (the daily-close step and the loosely typed fetchers are gone). The
  duplicate "Backfill intraday FX rates" repair job is removed (it only ran the live
  refresh and the graph reload); "Refresh live FX rate now" fetches a fresh quote
  first. The graph repair is now named for what it does, **"Reload 1D / 1W graphs
  (prices + EUR/USD)"**: it re-downloads the minute prices and the EUR/USD minute
  rates the EUR line uses, and it is offered next to the live-rate warning too. (The
  auto-update already tops up missing 1D / 1W FX on every tick.) The Data Health check "Live EUR/USD rate" no
  longer warns just because the ECB rate is in use: it warns when currencies trade
  and the live rate is missing, not refreshed, or unchanged for longer than the new
  setting **Settings › Data refresh › "Live EUR/USD rate: warn when stale after"**
  (default 15 min), or when the weekend's closing rate is missing.

## [6.12.8] — 2026-11-09

### Fixed
- A fresh live EUR/USD rate now moves the "Updated …" time in the hero and top bar,
  not only new prices: whenever the FX check or the price tick fetches a new rate
  (including after the US market's close, while currencies still trade). Whether prices read as "Live" is still judged on
  prices alone, so a currency update never makes stale prices look live.
- Holdings: Total return (incl. dividends) is the headline figure, unrealised gain
  (P/L) the quieter one. On phones the row's "P/L" chip became "Total return", the
  gain moved into the row's expansion, and the group row shows it only in its (i).
  Desktop keeps the (unemphasised) "Unrealised gain" column; the drawer lists total
  return first.
- Allocation treemap: small tiles (common on phones) now show their name in a
  compact size instead of staying blank. The tooltip names both percentages: the
  share of the total and today's move printed on the tile ("Today +1.2%"), and
  shows the value as money rather than a raw number.
- The changelog's versioning-policy paragraph had been split by the 6.12.6 entry;
  restored.

## [6.12.7] — 2026-11-08

### Fixed
- **Backfill and warm live/closing FX spot over the weekend and after server restarts.**
  Added `fx_service.backfill_live_spot` and `fx_service.seed_live_spot_from_cache` (wired
  into server boot, `auto_refresh.tick_refresh`, and `scheduler.default_fx_job`) so that
  when the server starts or refreshes while the currency market is closed for the weekend
  (or when the live top-of-book quote misses), Friday's 17:00 ET (23:00 CET) closing
  EUR/USD rate is recovered from 15-minute `EURUSD=X` intraday bars, daily spot close,
  Tiingo settled FX bars, or the cached `intraday_value` sample in SQLite instead of
  falling back to Friday's 16:00 CET ECB reference rate (`EOD FX`).
- **Mutually exclusive `EOD FX` vs `Fri 23:00` provenance stamps.** Fixed
  `fx_service.eur_quote_as_of` so the `source="eod"` fallback path reads `fx_repo` directly
  and always stamps the 16:00 `Europe/Berlin` ECB fixing time on `fixing_date` (never
  `last_forex_close`), and updated `AsOfStamp` in `CurrencyBox.tsx` so EOD fallback rates
  always display their EOD date and time (`as of DD/MM, 16:00`) while frozen live rates
  display `as of Fri 23:00` without `EOD FX`.
- **Mobile `Currency · EUR ↔ USD` header formatting when multiple badges appear.**
  Compacted `.currency-box__title`, `.card__toggle`, and `.currency-box__header-badges`
  on mobile viewports so the title and header badges stay on a single line even if both
  `Market closed` and `EOD FX` appear together on a phone screen.
- **Health & Repair options for current and live FX prices.** Added `fx.refresh_live`
  (*"Refresh live FX rate now"*) and `fx.backfill_intraday` (*"Backfill intraday FX
  rates (1D / 1W)"*) to the **FX** repair group in `maintenance_service.py`, added the
  `fx_live` (*"Current & live FX rate"*) check in Data Health with one-click fix actions
  whenever the app is on `EOD FX` fallback, and updated `price_probe_service.py` and
  `MarketDataTab.tsx` (`ProbeCard`) so `EUR/USD` can be tested directly against both
  Yahoo Finance and Tiingo.

## [6.12.6] — 2026-11-08

### Fixed
- **Live EUR/USD spot rate and forex-close freeze across the Overview and Holdings
  read-models.** `fx_service.active_live_spot` and `get_rates` now overlay the live
  EUR/USD spot throughout the 24/5 forex session (including Sunday evening UTC after
  the 17:00 ET reopen) and freeze cleanly at Friday's 17:00 ET forex close over the
  weekend instead of falling back to Thursday's or Friday's 16:00 CET ECB reference
  rate. `metrics_service` now sets `daily_growth_fx_eur_usd` from the live EUR/USD
  rate rather than the previous close's EOD rate.
- **Currency timestamp and redesigned `Currency · EUR ↔ USD` box.** The currency
  box now displays the exact observation timestamp (`Live · HH:MM` in the header and
  `as of HH:MM` / `as of Fri HH:MM` under the spot rate), and any EOD fallback rate
  carries its 16:00 CET/CEST ECB fixing timestamp alongside an `EOD FX` header
  badge. The `DivergingBar` rows (`Market hours` / `Overnight`) now share a 4-column
  CSS subgrid so bar tracks, signed money figures, and status tags (`LIVE` / `LAST`
  / `PAUSED`) align across rows on both desktop and 375px mobile screens. The
  `Regular €X · $Y today` investing-power reference line now renders only in USD
  view.
- **"Twin was X.XX pp off" visibility window and dismiss button.** On Overview, the
  post-NAV twin-accuracy sub-row now appears only if the user viewed the holding
  while the twin estimate was actively pending for that session, expires 12 hours
  after the actual NAV price drops (`updated_at ?? price_market_at`), and includes
  an `×` button to dismiss it per session.
- **Money-market ($1.00 par) average price, unrealised P&L, and reinvested dividend
  display.** Reinvested dividends are now included in `lot.cost_eur` and
  `lot.cost_usd` in `ledger_walk.py` so subsequent sell sweeps scale down cost basis
  proportionally instead of leaving a phantom unrealised USD loss; `avg_price` stays
  at `$1.00`, `unrealised_gain` in USD stays `$0.00`, and `total_return` equals the
  earned dividends. In Transactions, par-`$1` reinvested dividends (`net_native == 0`)
  now populate `cash_eur`, `cash_usd`, and `net_native` with their positive dividend
  payout (`qty × price`).
- **Transactions mobile pills and false `some rows without a rate` warning on stock
  splits.** `split` and other non-cash rows are excluded from `fx_incomplete` in
  both `ledger_query.py` and `ledgerAll.ts`, mobile filter chips hug their text
  instead of stretching full width, and `.transactions-page__fx-warn` wraps cleanly
  within narrow phone viewports.

## [6.12.5] — 2026-11-07

### Fixed
- **The ETF twin's estimate was measured to a minute before the close, not to the
  close.** A twin's price was only ever captured while its market was open — which
  ends strictly before 16:00 ET — so the last sample of a session was up to one
  poll interval early, and nothing ever fetched the real closing print. A directly
  held holding, by contrast, has its settled close re-fetched right after the bell.
  The same ETF therefore reported two slightly different day moves on one screen:
  the holding measured to the closing auction, its twin to a minute before it. A
  twin now fetches its session's true close once the market shuts and stores it at
  the close instant. The estimate exists to predict a NAV, and a NAV strikes at the
  close, so this was a real miss rather than a display quirk. Note the error was
  not one-directional, so recorded twin-divergence statistics absorbed it as extra
  noise rather than as bias; past sessions' figures are not recomputed.
## [6.12.4] — 2026-11-07

### Fixed
- **A holding's "today %" and the portfolio hero's day move anchored their
  previous-close EUR/USD rate to the bare ECB/Frankfurter fix** — struck
  ~10:00 ET, six hours before the US market's true 16:00 ET close — while a
  separate path (the ETF-twin estimate) already anchored to the session's own
  captured close. Both legs now resolve through one completeness-gated
  session-close read (ported from the web companion's `graphAnchorFx`): the
  intraday sample that actually reached the close, else that date's settled
  ECB rate, with a live rate only as the very last resort. The "now" leg of a
  daily-growth figure also now **freezes** to that same settled close once its
  session has shut, instead of continuing to drift all evening with the
  still-ticking after-hours EUR/USD tick — it only tracks the live rate while
  that session is still trading. Valuations (a holding's current value, the
  headline total) are unaffected and still re-mark at the live rate; only the
  growth/move figures stop drifting after the bell. This does not by itself
  close the separately-reported gap between a holding's own day move and its
  ETF-twin estimate — that gap persists in USD too, where neither figure
  involves FX, and is being investigated separately.
- **`tools/parity_check.py` broke against a v5-era ledger copy.** That copy's
  `intraday_value` table predates the `fx_eur_usd` column (added well after
  migration 0014, the v5 head), so the new session-close read above raised
  `OperationalError: no such column: intraday_value.fx_eur_usd` instead of
  falling through to the settled rate. A missing column on a legacy schema is
  now treated the same as "no sample reached the close" and degrades to the
  settled fallback; any other operational error still propagates.

### Added
- `fx_service.get_settled_rate`: the settled ECB/Frankfurter EUR/USD rate for a
  date, forward-filled, **without** the live intraday overlay
  `get_rates`/`get_rate_eur_to_quote` apply for today — the stable, non-drifting
  anchor the completeness gate above falls back to.

## [6.12.3] — 2026-11-07

### Fixed
- **The ETF-twin line hid the day's money on a narrow screen.** The holding row
  directly above it shows its own day money at every width, so the estimate line
  reported half of what its parent did — a gap rather than a tidier line. It now
  shows at every width. (Its neighbouring "since buying" figure stays hidden on a
  phone for a different reason: that grid has only three columns, so a fourth cell
  would overflow rather than merely crowd.)

### Added
- **The Holdings page shows the twin's estimate under the published figures** while
  a fund's NAV is still pending: the estimated NAV per share beneath the last one
  the fund actually published, and the holding valued at that estimate beneath its
  official value. Both are marked "≈" and sit in the quieter second line, so the
  official figure is never the one that appears to have moved.

## [6.12.2] — 2026-11-07

### Fixed
- **A scheduled refresh could still lose prices to a local database lock even
  after the 6.11.2 busy-timeout fix.** The scheduler's cache-tier writes stayed
  uncommitted across the whole Tiingo fallback call (its HTTP round-trip can
  take tens of seconds), so a lock held that long could still outlast the
  5-second busy timeout. The primary yfinance closes are now committed right
  after they land, before the Tiingo fallback ever runs, and the Tiingo quota-
  counter save now uses its own short-lived connection instead of riding the
  long-lived pull session, so neither can block or be blocked by the other.
  The Tiingo-recovered-closes write still has no commit of its own, so a lock
  there is now caught and the cache session is explicitly rolled back to a
  clean, reusable state — rather than left "pending rollback" to poison the
  rest of the tick — without silently pretending the write had succeeded.
- **One stuck symbol could exhaust the whole hourly Tiingo budget in about ten
  minutes on an always-on server.** The automatic market-data fallback had no
  cooldown between calls for the same symbol, only a 3-minute grace tuned for
  a desktop app that's open briefly — on a scheduler that ticks every minute,
  a symbol stuck past that grace got asked again on every single tick. A new
  15-minute cooldown (matching the NAV path's in-window cooldown) now caps a
  single stuck symbol at about 4 calls/hour, leaving budget for other symbols.
- **Tiingo fallback activity never reached `market_data.log`** as
  `deploy/RUNBOOK.md` promises. The DB-plumbing/wiring module's log lines (the
  quota-state save and fallback warnings) and the pull narrator's hand-named
  `investment_dashboard.pull` logger were both missing from the `market_data`
  activity-log subject, so they only ever landed in the catch-all
  `dashboard.log`.

## [6.12.1] — 2026-11-07

### Fixed
- **The Overview's Holdings header no longer wraps its price time under the title.**
  The corner now carries that one fact and nothing else: an older session is named
  by its weekday rather than "Yesterday" (also more honest after a long weekend,
  when the last session is three days back), and the "Updated" stamp moves into the
  tooltip rather than competing for the same line. Folded or open, it holds the
  top-right corner on the title's line.
- **The ETF-twin line never showed its ✓, in any circumstance.** The mark promises
  the twin's own close is in hand and the estimate will not move again until the
  next open, but it asked for a price sample struck at or after the closing bell —
  which the capture path cannot produce: it runs only while the market is open
  (strictly before 16:00 ET) and stamps `min(now, close_at)`, so the last sample of
  a session is always a poll interval early. The mark now follows the market being
  shut, which is what it was always meant to mean. The test that should have caught
  this had seeded a sample at the bell itself, a timestamp production never writes.
- The weekday form is now honoured on every path that builds a stamp. One of the
  two (`relativeDay`) ignored the option, so a fund priced at its NAV, or a holding
  with no closing bell, could print "yesterday" beside a neighbour's "Fri" in the
  same list.

## [6.12.0] — 2026-11-07

### Changed
- **The Overview hero leads with one headline again.** It had grown four rows of
  supporting figures, and which of them existed swung with the market's state, so
  the card quietly rearranged itself through the day. It is back to the shape the
  v5 app used: the value, the other currency, the official total beneath it, one
  change badge, and the price time — the same five things in every state. The
  headline figure is larger on desktop, where there is room for it to read as the
  page's subject rather than as one stat among many.
- **The day's figures moved into the KPI grid.** "Price move" now leads the tiles
  and carries the overnight FX leg beneath it, so the two halves of the day's
  change sit together and visibly add up to the headline. "Dividend income" left
  the grid — the stat strip directly below already reports dividend return and
  yield — and "Vs market" took its place beside "Total growth", the two tiles that
  each carry two lines. "YTD" and "MTD" close the grid.
- **The price time shares the change row when it fits** and drops to its own line
  when it does not, decided by the content rather than by a guessed breakpoint.
- The XIRR tile no longer carries a year-to-date XIRR. Two tiles along sits one
  labelled "YTD" reporting growth since 1 January: two unlike numbers under the
  same word read as a contradiction rather than as two measures.

### Fixed
- **The lifetime return split did not add up in a USD view.** It paired a
  EUR-specific currency effect with a USD growth figure, so "investment + currency"
  never reached the growth figure printed above it. The server now takes the effect
  against the reporting currency, and the currency clause is shown only when the
  rate actually moved something — so no view is left missing a figure another view
  shows.
- **The overnight FX figure printed a constant zero** whenever the reporting
  currency was also the holdings' currency, which cannot drift overnight. It is now
  left out where it does not exist, rather than reported as nothing happening.

## [6.11.2] — 2026-11-06

### Fixed
- **A scheduled price refresh could land zero prices for the whole tick**, even
  though Tiingo had just supplied good recovered prices and they'd already been
  written to the cache. The scheduler holds a ledger session and a cache session
  open side by side on the same SQLite file; without a busy timeout, a momentary
  write collision between them failed instantly instead of waiting the few
  milliseconds the other side needed, and a failed Tiingo quota-counter save on
  top of that left the ledger session unable to commit anything else, aborting
  the whole refresh. Every connection now waits up to 5 seconds for a lock to
  clear, and a failed quota-counter save is rolled back and logged instead of
  poisoning the session — the counters self-heal on the next load.
- **The resulting error wrongly blamed Tiingo** ("Tiingo fallback unreachable —
  showing last-known prices") for what was actually a local database lock. It
  now says so plainly and notes the refresh will retry next tick.

## [6.11.1] — 2026-11-06

### Fixed
- **The ETF-twin line in Holdings reported only half its figures**: it gave today's
  move but left the gain since buying blank, while every other row on the page shows
  both. It now reports that gain in money and percent. The estimate moves only the
  value, so it moves the gain by the same delta — the official total return
  (dividends included) plus that delta.
- **The twin line now carries the ✓ once the twin's own close is in hand** — its
  market shut and the price struck at or after that session's bell — the same promise
  the mark already makes on a directly priced holding: this will not move again until
  the next open.
- **The "top winner" / "top loser" pills pushed the symbol onto a second line** too
  often. They are now off by default and controlled by `display.mover_badges`
  (Settings → Display); the Top movers card above already names them with room to
  spare. Turn the setting on to get them back.
- **The Holdings card's price time did not fit the header's top-right corner** and
  wrapped. It is now compact: "today" is dropped from both stamps (a bare
  `22:00 (close)` reads as today), and a day is kept only when it is not today
  (`Yesterday 22:00 (close)`, `Fri 22:00 (close)`). The full wording stays in the
  tooltip.

## [6.11.0] — 2026-11-06

### Added
- **A fund whose NAV is still pending can now reach Top movers**, ranked on its ETF
  twin's estimate instead of being dropped as stale. A late fund is often the day's
  biggest mover, so leaving it out made the board quietly wrong. Such an entry is
  marked: an `≈ VOO` chip beside the symbol names the twin standing in, and both its
  figures carry `≈`, so an estimate is never read as a published move. A fund with no
  usable estimate still stays out, and its own stale last-session move is never used.
- **The top bar carries the estimated portfolio value** while a twin is standing in,
  matching the Overview headline instead of quietly differing from it. It is marked
  `≈` on every width, and the official book stays on the Overview's "Official" line.

### Changed
- **The Overview's "Official" line gives the day's change in money as well as percent**
  (`Official €200,000.00 (+€1,380.00 · +0.69%)`). How far off the estimate is, is a
  money question; both figures stay uncoloured so the line reads as context rather
  than as a competing headline.
- **"Today" in Top movers and the price time in Holdings moved to the top-right of
  their card headers**, which makes each header one line instead of two. The Holdings
  card's "Full table" link moved with it, down to the bottom-right corner, next to the
  list it leaves. On a phone a long price time drops to its own line under the title.
- The Holdings group subtotal's `P/L` cell is now labelled **Unrealised gain**, which
  is what it has always contained — dividends stripped out. Sitting unlabelled beside
  "Total return", it read as a cash group's whole profit when it is 0 by construction.

### Fixed
- **A cash fund that earns only dividends is no longer reported as flat or at a loss.**
  "In profit / loss" and the Holdings row tint were judged on the *capital* gain, which
  for a money-market fund is 0 by construction — its NAV is pinned at par and its entire
  return arrives as income. A plainly profitable cash position therefore fell into
  neither bucket and went untinted (or, on a rounding cent the wrong way, was tinted as
  a loss) while its own "Total return" column read clearly positive. Both now judge on
  total return. The underlying money maths was already correct; only the two
  winner-or-loser classifications derived from it were reading the wrong half.
- A card header no longer lets a long right-hand note overlap its title on a phone.

## [6.10.0] — 2026-11-06

### Added
- **Mutual funds are valued from their ETF twin while their NAV is late.** US funds
  publish one NAV a day, hours after the market shuts, so until it lands the fund's
  value is yesterday's. Each such fund is now valued from a correlated ETF's live
  price, and the Overview headline becomes that estimate, marked "≈ est." with the
  official total beside it. Holdings gains a quiet line under each estimated fund
  showing which twin stands in and how far it was off last time.
- **Settings → Data refresh → "Estimate late fund NAVs from ETF twins".** The master
  switch for the above. Turned off, every page shows the official NAV even while it is
  stale, and the twin lines disappear; the twins' accuracy keeps being measured so you
  can judge a twin before switching estimates back on.
- **Health & Repair → ETF twins.** Which fund leans on which twin, whether it is
  estimating right now, how much twin history is stored and over what range, whether
  the year backfill has run, and how far the twin has strayed (last gap, typical gap
  and bias over the recent sessions).
- **Three twin repair jobs:** refresh twin prices now, re-download twin history (the
  manual fix when downtime left a hole), and clear stored twin prices to reset a bad
  mapping.
- **Settings → Data refresh → "ETF twin accuracy: look back over".** How many recent
  sessions the twin-accuracy figures cover.

### Changed
- **The Overview headline is calmer while a NAV is pending.** It showed four signed
  money figures at once — the day's move, the official move, last session's and the
  overnight currency drift — with nothing saying that two of them add up to a third.
  The official line now carries the total and its percentage only, and the day's move
  is followed by one "Of which" line holding its two parts. On wide screens the
  numbers and the day's curve share the space evenly instead of the curve taking three
  fifths and wrapping every line beside it.
- Holdings subtotals carry an estimated percentage next to the estimated move, so a
  group holding a pending fund no longer shows only a percentage built from that
  fund's last published move.

### Fixed
- **Twin accuracy counted the ETF's own dividend days as tracking error.** The twin is
  never held, so its distributions could not be excluded from the ledger, and a single
  ex-dividend day moved the reported bias by as much as the tracking error it measures.
  Sessions far outside the normal spread are now left out of the statistics.
- **The previous close was valued at two different exchange rates**, so the Holdings
  rows and the Overview headline disagreed about the same day's move whenever
  intraday rates had been captured — that is, always.
- Twin accuracy in money valued a past session's gap at today's exchange rate, and a
  fund held in several accounts booked all of it in one arbitrary currency.
- A holding booked in neither euros nor dollars lost the overnight currency move from
  its estimate.
- Shortened trading days (the Friday after Thanksgiving, and July 3rd / December 24th
  when they fall on a weekday) vanished from the twin-accuracy history, and stored
  closes could be cleaned up while still in use.
- Twin history is re-fetched when downtime has left a gap, a twin that never returns
  data is no longer retried forever, and the clean-up now runs once a day instead of
  on every refresh — including when the last twin has been removed.

## [6.9.1] — 2026-11-06

### Fixed
- Signing in could occasionally drop you straight back on the sign-in page: a
  "am I signed in?" check sent *before* the sign-in could answer "no" after it.
  Signing in now cancels such a check and asks again with the new session before
  opening the page (seen as a flaky phone-login test in CI).

## [6.9.0] — 2026-11-06

### Added
- **Tiingo backup panel.** Health & Repair → Repair opens with a "Tiingo backup"
  card: whether the key is set, requests used and left this hour and today (with
  the reset times: top of the hour, midnight New York), the last Tiingo call, a
  warning when Tiingo itself refused a request, and a list of when the key is
  used (live price backup, fund NAV checks, EUR/USD intraday bars, graph gap
  fill, manual re-pull).
- **Repair → Providers → "Fill graph gaps from Tiingo".** Fills holes in the
  1 Day / 1 Week graphs where yfinance has no bars, from Tiingo's 5-minute
  prices. It costs one request per held stock/ETF plus one for EUR/USD, all
  checked against the allowance first (it refuses rather than half-running), and
  it never replaces the app's own live points. It also runs by itself when a
  frozen-feed stall ends.
- **Repair → Providers → "Re-pull prices from Tiingo".** Asks Tiingo for every
  holding whose price is behind.
- **"Use my cash" in the allocation calculator.** A chip under the amount fills
  in the cash you hold (money-market funds plus cash/savings, from the server);
  the plan then moves that cash into your targets instead of counting it as new
  money, and the summary says how much of it is invested and how much stays.

### Changed
- **Money-market funds are Cash in the allocation calculator,** not mutual
  funds: their own Cash group in the drift view and the builder, never a preset
  or buy candidate, and never suggested for rebalancing unless you set a cash
  target.
- **Periods on a phone, redesigned.** Each year is a compact block: its total in
  the top-right corner, growth (TWR) and XIRR large on one line, contributions,
  dividends and (only when it differs) net flow as small chips. Unfolded, the
  months sit indented under their year with a guide line, each with its total
  shown prominently, tight chips, and the growth figure as before. Zero figures
  are left out. Desktop is unchanged.
- **Overview shows Total return where Capital gain was** (second tile, next to
  Invested); Capital gain stays on Holdings. The last tile, which showed Total
  return, now shows lifetime Dividend income so Total return isn't shown twice.
- **Roomier desktop sidebar:** wider (264 / 288 / 312 px by screen size), 40 px
  rows, more space between items and groups, more padding.
- Tiingo request caps are ordinary settings now (no longer hidden as advanced)
  and explain what counts against them.

### Fixed
- "Reset Tiingo budget state" cleared the wrong database, so the counters never
  reset; it now resets them.
- The Tiingo probe on the Market data tab now counts against the Tiingo budget.
- Phone top bar: the page title always shows in full again (6.8.0 let it shrink
  to its first letter); the portfolio figures beside it truncate instead.

## [6.8.0] — 2026-11-06

### Added
- **Frozen price feed detection.** On 5 Nov the price provider (yfinance) kept
  answering for 100 minutes (17:11–18:53 UTC) but served exactly the same stock,
  ETF and EUR/USD prices every time. The app called that "Live", drew a flat 1 Day
  line and then a jump, and Data Health saw nothing. Now a stall is detected after
  about 4 minutes of unchanged quotes (or when the provider's own price time is
  that old): the top bar says "Delayed · provider prices stuck since …", no graph
  points are stored for that stretch, the Tiingo backup is asked for those
  symbols (when a token is set), and the start and end are written to the
  market-data activity log.
- **Data Health: "Live price feed".** Lists every frozen-feed stretch of the last
  7 days, and shows an error while one is in progress.
- **The 1 Day / 1 Week graphs name their gaps.** "No market data from the price
  provider 18:11–19:53; the line is drawn straight across", for stretches where
  the provider has no bars at all (Yahoo still has none for 5 Nov 17:00–18:35 UTC,
  so no reload could ever fill that hole).

### Changed
- **"Live" means live.** Prices count as live only when a pull landed in the last
  2.5 minutes (was 15) *and* the newest price itself was struck in the last
  2.5 minutes. The Live chip shows when the price is from, not when it was pulled.
  Stocks and ETFs are pulled every 50 s (was 120 s) so the price never ages past
  that while the market is open. All three are in **Settings > Data refresh**:
  "ETF price age" / "Stock price age" (how often prices are fetched), the new
  "Live: newest price at most this old" (2.5 min) and the new "Frozen price
  feed: alarm after" (4 min).
- **Reload graph keeps your data.** Reloading the 1D / 1W graph (the graph's
  reload button or Health & Repair) no longer deletes the once-a-minute live
  points and rebuilds the day from 5-minute bars. It now removes only frozen-feed
  runs and points more than 0.5 % away from the provider's bar for the same
  moment, then fills the gaps from the bars. (An import or transaction edit still
  rebuilds the graphs, since share counts change.)
- **Capital gain and total return are one definition everywhere.** Overview and
  Holdings show the same whole-portfolio "Capital gain" and "Total return", and
  capital gain + dividend income = total return. Overview's capital gain no longer
  includes reinvested dividends and money-market interest (they are dividend
  income). The Holdings table's held-only columns are renamed "Unrealised gain",
  each holding's dividends include reinvested distributions, and info buttons
  explain every figure.
- **One top bar on every screen.** The freshness chip comes from the same server
  data on every view instead of each page writing its own ("Prices as of …",
  "As of 5 Nov", "Import" …).
- v7.0 planning docs: `docs/v7_plan.md` is the readable plan, the earlier draft
  moves to `docs/v7_research.md` as the corrected evidence file (docs only).

### Fixed
- "Update prices" in Health & Repair now also refreshes when each price is from,
  so the "prices as of" time moves after a manual update.
- Phone top bar: the title, figures and price time truncate instead of running
  past the screen edge (worst when the data-issue badge showed).
- Hidden-numbers mode draws the value chart with exactly the same shape as normal
  mode; only the labels become percentages.
- Pages refresh by themselves after a repair job finishes, after saving or
  deleting a price, FX or split fix, and after a setting that affects the reports
  changes (on any open device).
- Waiting for a mutual fund's NAV in the evening is no longer shown as a warning
  or error; it is normal until the price is published.
- "Connection to the server lost" no longer flashes during login; it shows only
  after a working live connection has been down for about 10 seconds.
- Silenced a harmless "Some characters could not be decoded" warning from the
  price-data library.
- Phone layouts: the Holdings update time sits right above the holdings list, the
  Overview's top-winner / top-mover labels are no longer cut off, and Periods shows
  each year's total in the top-right corner with growth figures first and larger
  monthly totals.

## [6.7.2] — 2026-11-06

### Fixed
- **The "funds estimated" note under the 1D and 1W graph is one short line.**
  It reads "NAVs estimated from ETF twins" however many funds are estimated
  (it used to list every ticker, which wrapped to several lines on a phone). The
  fund → ETF twin mapping is in the (i) tooltip next to it (tap on mobile), which
  also says on the 1W that only the latest session is estimated.

## [6.7.1] — 2026-11-06

### Added
- **Pick an ETF twin on the Instruments page.** Mutual funds get an "ETF twin
  (1D estimate)" field, a "1D twin" column, and the built-in suggestion with one
  tap to use it ("VTI follows a different index … typically 0.02 % apart per
  day"). Until now a twin could only be set through the API, so no fund used one.
  Saving a twin redraws the 1D graph.
- **The ETF twin now shapes the whole 1W graph.** Every session of the week draws
  its funds from the previous NAV to its own official NAV along the twin's
  intraday moves, instead of one NAV step per day, so the week matches the 1D
  line. An earlier day is redrawn only when every held fund has that day's
  official NAV and at least one fund has twin bars for it; otherwise (and for
  anyone without a twin) it stays as before. The earlier sessions' twin bars are
  fetched once per twin in one multi-day download, retried at most every 30
  minutes if the provider returns nothing. The "Funds estimated…" note also shows
  on the 1W ("Latest session: funds estimated…").

### Fixed
- **Late-data behaviour is now tested end to end.** New graph-level tests pin the
  plan: a fund follows its twin while the session runs and is flagged, the line
  starts at the previous close and ends exactly at the official NAV, no point is
  drawn after the 16:00 close (also before the next open), and a late NAV
  rebuilds the stored daily point only while the market is shut. No behaviour
  change.

## [6.7.0] — 2026-11-06

### Added
- **ETF twin per mutual fund.** Each instrument can carry an `intraday_twin`
  (an ETF symbol) in `/api/instruments`; its live price estimates the fund on
  the 1D graph until the NAV posts. A built-in list suggests twins that track the
  exact same index (FXAIX→VOO, VTSAX→VTI, …) and three measured "close twins"
  on a different index (FSKAX/FZROX→VTI, FNILX→VOO); nothing is applied
  automatically (`GET /api/instruments/twin-suggestions`). The twin's prices are
  pulled during the session as an extra symbol only: it never counts in totals,
  holdings or allocations. New nullable `instrument_overrides.intraday_twin` and
  cache table `intraday_twin_prices` (migration `0023`; both dropped by
  `inv-dashboard-export-v5`).

### Changed
- **Mutual funds on the 1D graph follow their NAV without a jump.** While the
  session runs a fund is drawn from its ETF twin (or flat at yesterday's NAV
  without one); when the official NAV lands the difference is spread evenly
  across the session, so the line starts at the previous close and ends exactly
  at the official close instead of the whole curve jumping in the evening. The
  graph says which funds are estimated (`funds_estimated`). Totals and history
  still use official prices only.

### Fixed
- **Daily graphs pick up a late NAV even with no device open.** When a close or
  NAV for a past or the current session lands while the market is shut, that
  day's stored point is rebuilt straight away.
- **Overview hero outside the session.** The headline move is the last
  session's official closes and NAVs ("Last session · Tue"), each book valued at
  its own session's 16:00 EUR/USD rate; the exchange-rate change since that
  close shows on its own "Overnight currency" line (`last_session` in
  `/api/overview`), and the two add up to the change since the previous close.
  The 1D chart says "Funds estimated from their ETF twin…" while a NAV is
  pending.

## [6.6.0] — 2026-11-05

### Added
- **Saved targets remember the calculator selection.** Saving a target now also
  stores the mode, every category's weight and split, which funds get new money
  (deselected ones included) and "Invest only in ETFs"; "Load saved target"
  restores all of it plus the rebalance switch, in either mode (new nullable
  `target_allocations.builder_state`, migration `0022`; dropped by
  `inv-dashboard-export-v5`).
- **"Invest only in ETFs" in the by-category calculator.** One tap leaves mutual
  funds and stocks out of the new money: they stay held and count toward their
  category, but only the category's ETFs are bought (categories without an ETF
  keep their own ticks). Remembered on the device. The calculator inputs now
  carry each fund's asset class.
- **Per-holding freshness marks (Overview holdings and Holdings, v5 web parity).**
  A NAV pill for NAV-priced funds (CASH for money-market funds), a greyed day move
  with "Not updated <day> — an earlier session's move" for a holding still on an
  earlier session, and a small ✓ after the price while the US market is closed for
  holdings that already have the latest close or NAV.
- **Portfolio value and day move in the top bar on every view** (phone: compact
  beside the title), always in the same place.

### Changed
- **Price times say exactly when and what.** "Yesterday's close" is gone: stamps
  read "yesterday 22:00 (close)" (the US close in your timezone, DST-aware, or the
  provider's market time for that session), "today 15:42 (live)", and a mutual
  fund's NAV is never called a close: "yesterday 23:41 (NAV)" with the publish
  time, or "Wed (NAV)". Holdings rows now carry `price_market_at`, and
  `price_type` is "nav" for mutual funds too.
- **The price time is said once** per list (Holdings header, Overview holdings card
  header); a row only shows its own when it differs (a fund's NAV, a stale price).
- **Holdings on a phone:** nothing is cut off at 360 / 390 px (label-over-value
  figures, names wrap to two lines, the summary stats in a two-column grid instead
  of a sideways strip).
- **Periods:** the interest column and figure are gone; each year's figures sit in
  one row beside its year-end value on wide screens.
- **Risk page, desktop:** four headline tiles of one size, the equity curve beside
  an "All metrics" table (grouped, aligned, tabular numbers), then attribution.
- **By-category calculator:** funds are tick chips (with ETF / Fund / Stock
  badges) under each category, always visible; the plan lists Buy / Sell per fund
  in aligned columns with now → after per category and fund.
- **Save target dialog:** a real form (Enter saves; name required and unique;
  "Replace target" says what it replaces; the funds and weights to save are
  listed; the active switch is a switch). Saving no longer wipes the mix you are
  editing, and a category mix can only be saved from a plan computed for it.
- **Sidebar on large screens:** wider (264 px from 1440, 296 px from 1920) with
  roomier rows and type, the app version at the foot; short laptop windows stay
  dense and scroll-free.

### Fixed
- **Rebalancing (allow selling) gave odd plans.** Held funds that were not ticked
  vanished from a rebalance, so every target was measured against part of the
  portfolio (over-buying the ticked funds and over-selling the rest); they now stay
  held, count toward their category, and are neither bought nor sold. With whole
  shares a rebalance could also spend more than the cash plus the sale proceeds
  (sales round down too, so "Buying" exceeded "Selling + cash" and "Left over" read
  0); the largest buys now give back shares until it fits. Sells read as "Sell",
  largest first, with whole share counts.

## [6.5.3] — 2026-11-05

### Changed
- **Cleaner polling: a closed market fetches only what is missing.** While a
  market trades nothing changes: stocks every 60 s during the US session,
  EUR/USD every minute while the currency market trades (Sunday 17:00 – Friday
  17:00 New York, on its own clock). Once a market is closed, the server stops
  asking unless data is actually missing: a settled close that did not arrive, a
  mutual-fund NAV not published yet (re-asked every 10 min until it is in, was
  30 min), or no EUR/USD reading since Friday's close (retried every minute). So
  on a Saturday afternoon nothing is fetched, but an outage or a restart still
  fills its gap at once. The two "while closed" interval settings from 6.5.1 are
  gone (they mostly polled data that was already complete).

## [6.5.2] — 2026-11-05

### Fixed
- **Mutual-fund prices arrive the same evening.** A NAV is now re-checked every
  30 min (was 6 h) while it is missing, so a fund that publishes after the close
  shows its price soon after instead of in the middle of the night. Once the
  NAV is in, the fund is not asked again until the next one is due.
- **All refresh timings are together in Settings › Data refresh, and visible.**
  The per-kind price ages (incl. the mutual-fund NAV re-check) were hidden
  under "Advanced", and the open-market price interval sat under Display.

## [6.5.1] — 2026-11-04

### Added
- **Separate polling for stocks and currencies, each with an open and a closed
  pace (Settings › Data refresh).** Stocks: every live refresh interval (60 s)
  while the US market is open, every 10 min while it is closed (new
  "Price refresh while the stock market is closed"; before, prices were not
  checked at all outside the session). Currencies follow their own market
  (Sunday 17:00 – Friday 17:00 New York): every minute while it trades, day or
  night, whatever the stock market does, and every 10 min over the weekend (new
  "Currency refresh while the currency market is closed"; the open pace was
  every 2 min after the close and rode along with the stock tick before).

### Fixed
- **Pages stay fast between price changes.** The server kept throwing its
  ready-made answers away: on every FX check even when the rate had not moved,
  on every settings save (including the EUR/USD switch), on sign-in and passkey
  requests, and on every background-job progress message. Now only a real change
  recomputes: a check that finds the same prices and rate keeps the cache, and
  currency/theme switches, sign-ins and job progress never clear it.
- After each price or currency change the server also pre-computes the graph the
  Overview opens on (not only the 1D one), and the app's background preloading
  waits until the page you are on has loaded, so it never queues in front of it
  on the one-CPU server.

## [6.5.0] — 2026-11-04

### Changed
- **Overview hero uses its width on desktop:** the portfolio value stays on the
  left; the right half shows the day's curve from the cached, live-updated 1D
  graph ("Today" or "Last session · Fri", session open–close times), the
  previous close as a dashed guide, and the day's low / high / previous close.
  Its height is reserved, so nothing moves when it loads; phones and tablets
  are unchanged.
- **Overview holdings show every position:** the largest 8 stay open, the rest
  unfold inline in the same columns ("Show all 11 holdings" / "Show fewer",
  remembered on this device).
- **When a price is from vs when it was fetched**, said the same way everywhere
  (one shared helper in `components/Freshness`): "Price as of today 15:42" /
  "yesterday's close" with a tag icon, "Updated today 15:47" with a refresh icon.
  Dates read like the v5 web app: "today 15:42", "yesterday", "Mon 15:42",
  "Mon 2 Nov". Shown on the Overview hero, the top bar, the Overview holdings
  and every row of the Holdings page.
- **Top bar (desktop):** the chip says the market state and when prices are
  from, the "Updated …" time sits beside it, and wide screens pin the portfolio
  value and day move. The page title no longer gets squeezed.
- **Sidebar fits without a scroll bar:** the collapse button moved into the
  brand row, and laptop-height windows get denser rows (group titles turn into
  dividers on very short windows).
- **Top movers rebuilt:** winners beside losers (stacked on a phone), one row per
  mover with symbol, ranking tag and name, and the two figures in aligned columns.
- **Overview holdings is a real table:** one grid with column headings (holding,
  weight, value, day, since buying, price as of), right-aligned tabular numbers.
- **Holdings page:** the 14 summary tiles became one strip of at most two lines;
  the table groups its columns (Position, Value, Return, Period) under quiet
  headings with dividers, shows the name under the symbol, keeps the holding
  column in place while scrolling, uses zebra rows and an accent edge for
  profit / loss instead of a full-row wash, and puts the figures that matter in
  bold. Phone rows show their figures in a fixed two-line grid.
- **Settings on a phone:** every section on one page as foldable sections (they
  remember which are open) instead of a section picker. The Save / Discard bar
  now sits **above** the settings, sticky under the top bar.

### Fixed
- Times in the top bar, hero and holdings now follow the timezone set in
  Settings: offset-less server times were read as the browser's local time, and
  the hero used clock text formatted on the server (its own zone, UTC in Docker).
- Before the US open, the Overview day move showed 0 % (yesterday's close carried
  into a day that had not traded). It now shows the last session's result,
  labelled "Last session · Tue", as the v5 web app did.
- Switching EUR ⇄ USD on a phone no longer moves the page: the currency box shows
  the same lines in both currencies, the Holdings FX stat is always there, pills
  no longer wrap with longer US$ amounts, and phone table chips sit two per line.
- "Beating" / "Trailing" on the Vs market tile is the same size as the other
  figures (it was tiny on desktop).
- Holdings page header said "Updated 01:00" (a date read as a time).

## [6.4.3] — 2026-11-04

### Fixed
- **Passkey sign-in goes straight to your passkey again.** The browser showed its
  passkey picker on every sign-in. The app now remembers which passkey this device
  used and asks for exactly that one (like the old web app), so the phone goes
  straight to the fingerprint/face prompt. If that passkey was removed or isn't on
  the device, the next sign-in shows the picker as before.
  `POST /api/auth/passkey/login/options` takes an optional `credential_id`.

## [6.4.2] — 2026-11-04

### Fixed
- **Open tabs update themselves after a deploy.** A tab or phone app left open kept
  running the old version (and its slower requests) until a full reload. When the
  live stream reconnects, the app now compares its own version with the server's
  and, if it is older, reloads quietly the next time the tab is hidden or shown
  again — never while you are typing or have a dialog open, and at most once per
  version.

## [6.4.1] — 2026-11-04

Phase 3 of the speed plan (`docs/v6_speed_plan.md`).

### Fixed
- **Every graph range moves live.** Besides 1D/1W, the 1M–All graphs now update
  today's point on each tick without reloading.
- **Edits show instantly.** Editing or deleting a transaction, and saving an account,
  instrument or setting, shows at once and rolls back if the server refuses it.
- **Transactions filter, sort and page instantly.** The page loads the whole ledger
  once (`GET /api/transactions/all`, with ETag) and does the rest on the device.
- **The allocation plan stays visible while it recomputes.**
- **Faster first load.** Pages other than Overview and Login load on demand and are
  preloaded while the app is idle.
- AGENTS.md: "Strong server, weak client" is now "Server computes, client patches"
  (the client may do linear presentation maths, never returns).

## [6.4.0] — 2026-11-04

Phase 2 of the speed plan (`docs/v6_speed_plan.md`).

### Added
- **Instant EUR ⇄ USD switch.** Overview, holdings, graphs, periods, allocations,
  risk, calculator inputs, deposits and dividends load both currencies in one
  response (`GET …/both`, each side built independently, so returns stay FX-aware).
  A currency switch picks the other side with no request at all.
- **Cheap reloads.** The `/both` routes send an ETag and answer a repeat request
  with `304 Not Modified` when nothing changed, without recomputing.
- **Richer live ticks.** Each tick now carries the latest price per instrument and
  the new intraday graph point (both currencies). The 1D/1W graphs move by
  themselves, and holding prices and values update in place without a refetch.
- **Catch-up after a break.** A tab that comes back asks `GET /api/live?since=…`
  once for the latest tick and the graph points it missed, instead of reloading
  every page.

### Fixed
- **Faster under load.** Identical reads that arrive at the same time are computed
  once and shared. Right after each tick (while a device is connected) the server
  pre-computes Overview, Holdings and the 1D graph, so the devices' refresh hits a
  ready answer.
- RUNBOOK: re-running `bootstrap.sh` needs `CLOSE_PUBLIC_SSH=1`, or it reopens
  public SSH. This is now stated with the exact command.
## [6.3.0] — 2026-11-03

### Added
- **Fix import rows that don't add up, right in the preview.** The top of the preview
  now only says *that* rows don't add up; each flagged row shows its warning in the
  table with **Keep as is**, **Fix price** (work the price out from amount and
  quantity) or **Skip row**, plus "Fix all prices", "Keep all" and a "show only these
  rows" filter. Choices are applied on confirm (new
  `POST /api/imports/{import_id}/resolve`, logged in `imports.log`).
- **Overview allocation by category.** The Allocation treemap on the Overview has a
  Category / Fund switch; Category is the default.
- **Allocations: targets & drift by category.** The drift overview has a Category /
  Fund switch (Category by default; categories open to show their funds) and lists
  the largest drifts first with "Show all". The API adds `drift_by_category`.

### Changed
- **Allocation calculator redesign (phone and laptop).** Funds are grouped by
  category with a now-vs-target bar per row and per-category totals, in two columns
  on wide screens; the total and Compute / Save buttons stick to the bottom of the
  screen; the plan summary is a 2 × 2 grid on phones and the buy plan uses columns
  on wide screens. The drift list replaces the 14-colour bar and wide table.
- **Better use of desktop width.** Overview: value chart, top movers and holdings each
  run full width, one under the other; on wider screens each holding also shows its
  share of the portfolio (with a bar) and its total return since buying. Top movers is
  one strip of tiles across the width (an up/down arrow on each; "No winners today"
  as a quiet tile). The lifetime currency effect is a compact card under asset
  classes, and the treemap beside it grows to end level with it.
  Risk: metric groups share rows instead of leaving half of each row empty.

### Fixed
- The Allocations page failed to load in the Windows dev server (`builder.ts` and
  `Builder.tsx` differed only in case; renamed to `builderState.ts`).
- The Risk attribution table's phone margin rule never applied (mis-nested selector).

## [6.2.1] — 2026-11-03

Phase 1 of the speed plan (`docs/v6_speed_plan.md`).

### Fixed
- **Pages load much faster.** One Overview build read the whole transaction list 14
  times and worked out positions 7 times. Repeated reads within one request are now
  served from memory (transactions, positions, latest closes, FX rates), with the
  same results (golden test: memo on vs. off).
- **Price ticks no longer make every device reload everything at once.** A tick
  updates the totals on screen directly, then refreshes only what's visible, once,
  spread over a few seconds. The server cache now drops only what depends on the
  data that changed.
- **Nothing blanks while you click around.** A currency switch, holdings grouping,
  risk lookback, holding-history range, log filter or projection change keeps the old
  numbers on screen until the new ones arrive. The projection chart never disappears.
  Allocations and Settings show each section as soon as its data is there.
- **Every page is warm before you open it:** all pages are preloaded in idle time,
  in both currencies.
- **Typing doesn't flood the server.** Transaction search/symbol and the log filter
  wait until you pause.
- **Saving something refreshes only what it touched**, not the whole app.
- **Deploys say what's happening.** Right before an update restarts the server,
  every open device shows "Updating to <version>, back in about 20 s" and keeps
  showing its cached numbers. Requests during the gap retry quietly, and it says
  "Updated" when the server is back. A lost connection without a deploy shows
  "Connection to the server lost, retrying". The restart gap is shorter (3 s
  graceful shutdown, 5 s stop grace).
- **Less memory pressure on the 1 GB server:** `MALLOC_ARENA_MAX=2`, compressed
  zram swap in `bootstrap.sh`, and app memory/swap shown in Diagnostics, with a
  warning in the system log above 400 MB.

### Added
- **Optional scheduled deploys.** Repo variable `DEPLOY_MODE=scheduled` deploys the
  latest green `main` after the US close (weekdays) or every 4 h (weekends) instead
  of on every merge. `Deploy: now` in a commit message deploys immediately. The default
  stays `immediate`. See the RUNBOOK.

### Changed
- **Faster CI.** The Python tests run on all runner cores (`pytest-xdist`, whole
  files per worker), and the e2e job keeps Playwright's Chromium in the Actions cache
  instead of downloading it on every run.

## [6.2.0] — 2026-11-03

### Added
- **Import any transaction file.** A new flexible importer reads CSV, TSV, text
  and Excel files from any broker (pick "Other / any file"): it finds the header
  row even below a preamble (or works without one), matches columns by name in
  English, German, French, Spanish and Dutch or by their contents, works out the
  number format (1,234.56 or 1.234,56) and date order, recognises buy / sell /
  dividend / deposit / fee ... wording in those languages, and sets signs from the
  kind when the file has none.
- Fidelity and Vanguard files that the usual parser can't read (renamed or moved
  columns, another number format, a re-saved workbook) fall back to the flexible
  importer automatically, with a warning.
- The Import page shows how each column was read and lets you change it, the
  number format, date order, header row and sheet; "Remember this layout" reuses
  your choices for files with the same columns.
- Missing data is asked, not guessed: a file with trades but no price (or no
  quantity, or no amount) asks you to pick the column, work it out from the other
  two (when possible) or cancel; ambiguous dates (01/05/2024) ask for the order.
  Confirming waits until every question is answered.

### Changed
- Re-importing the same transactions from a differently formatted file no longer
  creates duplicates: rows matching a booked transaction's date, kind, symbol,
  quantity and amount are skipped.
- Accounts at brokers without their own parser use the flexible importer instead
  of refusing the upload.
- Schema: transactions may have `source = 'import_generic'` (migration 0021; the
  v5 export relabels them `manual`).

### Fixed
- Tests: the 1D-vs-1W graph consistency test no longer fails during US market
  hours (the live "now" point is stamped per request, milliseconds apart).

## [6.1.1] — 2026-11-03

### Fixed
- Colour-blind safety (the owner is protan): the main graph's second-currency
  line was nearly the same colour as the up-day gain line on the 1D range, and
  warn vs loss, chart-3 vs chart-4 and chart-1 vs chart-6 collapsed for red-green
  colour-blind vision. Gain/loss/warn and the `--chart-*` series colours are
  re-tuned (CIEDE2000 ≥ 20 under protan for every pair shown together, both
  themes); secondary chart series are dashed, with dashed legend and tooltip
  swatches. A new frontend test (`tokens.cvd.test.ts`) fails CI if a colour
  collision comes back; the rule is in AGENTS.md and the docs.

## [6.1.0] — 2026-11-03

### Added
- Settings: separate questions for **Date format** (31/12/2026, 12/31/2026,
  2026-12-31, 31.12.2026), **Time format** (24h `14:05` / 12h `2:05 PM`) and
  **Number and currency format** (1,234.56 / 1.234,56 / 1 234,56 / 1'234.56),
  each settable independently. Charts, axes and tooltips follow them.

### Changed
- The old "Number and date format" setting (`display.locale`) is now the
  **Regional preset**: the fallback for any of the three settings left on
  `auto` (the default), so existing choices look the same. Dates are now shown
  numerically in the chosen layout (no month names in tables and axes), and the
  clock uses the existing `clock_format` setting, relabelled "Time format".

## [6.0.1] — 2026-11-03

### Fixed
- Vanguard import: the CSV and Excel exports now name the transaction-type
  column `Type` instead of `Transaction Type`; both headers are accepted.
- `backend/openapi.json` carries the 6.0.1 version, so the release passes CI and
  deploys.

## [6.0.0] — 2026-11-03

**v6 is the app.** The hosted FastAPI backend and React frontend on the owner's
server replace the NiceGUI desktop app and the encrypted-blob web companion. The
v5 code stays in the repo for about a week of visual comparison and is removed
in the next release; `legacy/v5` / tag `v5.3.1` keep it for good, and
`inv-dashboard-export-v5` still turns a v6 database back into a v5 ledger.

### Security
- **Deploy pipeline:** a deploy runs only for a successful CI run from a `push` to this repo's `main`; all third-party actions are pinned to commit SHAs; deploys use a `production` environment, a pinned `DEPLOY_KNOWN_HOSTS` and a forced-command `deploy/deploy.sh`; Dependabot added.
- **Requests:** authentication is checked before any request body is read; per-route body caps (413); Caddy caps bodies at 12 MB, hides `/docs`, `/redoc`, `/openapi.json` and stops logging auth headers; the app trusts `X-Forwarded-For` only from Caddy's fixed address.
- **Login:** at most 2 password checks run at once, attempts are counted before verifying, passkey login has its own limit (an attacker can no longer lock the owner out), wrong API tokens have their own limiter.
- **Sensitive actions** (passkey add/remove, backup download) need a cookie session signed in within the last 10 minutes; the login page explains a re-sign-in.
- **Startup checks:** server mode refuses to boot with an http origin, mismatched RP ID, insecure cookies or short/placeholder passphrases; `inv-dashboard-check-config` runs the same checks read-only before a deploy.
- **Browser data:** sign-out and any 401 wipe cached portfolio data from the browser.
- **Backups:** sealed snapshot format v2 binds the metadata to the ciphertext (tampering is detected); v1 snapshots still restore; restoring signs everyone out.
- **Logs:** tracebacks, auth headers, key/value secrets and configured secrets are redacted.
- **Containers:** Caddy and the backup sidecar are hardened (read-only, dropped capabilities, pids limits); the sidecar only sees the backups folder; base images pinned by digest.
- `SECURITY.md` rewritten for the hosted v6 threat model; RUNBOOK gains an owner security checklist.

### Added
- **v6 parity with v5, in-app settings and repair (v6 app, not deployed yet).**
  - Settings: every tunable setting is editable in the app (schema-driven page, search, per-setting reset, change history with revert, export/import with a diff preview). Precedence is app > env > default; session, sign-in limit and re-sign-in settings can only be made stricter than the server's env.
  - Health & Repair page: status headline and badge in the top bar, fix actions on failing checks, dismissable background problems, repair jobs with typed confirmation, scheduler pause / run-now, protected manual closes, FX rates and splits, stored backups list and download, redacted log viewer.
  - Instruments editor: name, asset class, expense ratio, provider symbol and pricing mode (auto / manual / delisted), with an offer to re-download prices after a symbol change.
  - Import history: every confirmed import is a batch that can be undone (hand-edited rows are kept); unknown broker actions can be mapped; supported formats listed.
  - Overview: hero and KPI grid in both currencies, live 1D chart with clock axis and previous close, 1W chart without nights and weekends, other-currency line on a right axis, per-graph reload, daily currency box with market-hours / overnight split and investing power, lifetime currency card, movers tags, compact holdings.
  - Holdings group subtotals and KPI rows; Activity filters, year folds and dividends view; Periods by-year folds with total growth and XIRR; Projection monthly labels, remembered inputs and detail table; Risk lookbacks, KPI groups and benchmark; Transactions server sort, quick ranges and month groups; Allocations calculator builder with modes, presets and a plan.
  - Hide numbers: a per-device privacy mode that masks every amount (charts switch to percent).
- **Faster sign-in with passkeys (v6 app).** On a device that has signed in with (or registered) a passkey before, the login page opens the passkey dialog by itself. Dismissing it twice in a row turns this off until the next passkey sign-in; it is skipped right after a deliberate sign-out, while offline, and once no passkeys are registered. Autofill passkeys and the password form stay as the fallback.
- **Works through short connection drops (v6 app).**
  - An offline banner says when the browser is offline or the server can't be reached, shows when the visible data was saved, and offers Retry; everything refetches by itself when the connection is back.
  - Pages keep showing their cached data when a refetch fails instead of replacing it with an error panel (the error shows only when nothing is cached).
  - Reloading or opening a link on a bad connection: the service worker answers from the cached app shell after 3 s (or at once for a proxy 5xx while the app restarts) and refreshes the cache in the background; old build files are pruned. A first visit offline gets a plain "You're offline" page.
  - A reload while offline opens the cached app straight away on a browser that was signed in (no stuck loading skeleton); the session check still sends you to sign-in if it really ended.
  - Reads time out after 20 s and writes fail at once with "Can't reach the server" rather than waiting silently and landing later; the top-bar refresh says "You're offline" instead of spinning; the live stream reconnects as soon as the network returns.
  - Phone layout: top-bar actions, grouped More, pull-to-refresh, phone table rows, collapsible cards; rising-bars logo, favicon set and brand mark.
- Activity logs per subject in `/data/logs/activity/` (auth incl. failed logins, market data polling and scheduler jobs, imports, manual changes, backups, system), rotated daily and kept 90 days. See RUNBOOK "Activity logs".
- RUNBOOK: a quick restore drill that leaves the live database untouched, and a drill log (first drill 2026-11-01 passed).
- AGENTS.md: a "keep in step with every feature" checklist (activity logs, API types, migrations and the v5 export, parity, env docs, CI image job, CSP).

- **Phone access to Claude on the server (no app change).** `deploy/bootstrap.sh` installs an always-on `claude-remote` user service for `dev` (`claude remote-control` in its own tmux, restarted after crashes and reboots) and no longer overwrites `dev`'s SSH keys on re-run, so a phone key survives. The runbook covers switching the service on and setting up SSH from the phone.

- **v6 "One App" (Phases 1 and 3, most of Phase 2; not deployed yet).** Execution log in `docs/v6_progress.md`.
  - Repo restructure: the Python project now lives in `backend/`; the new React app in `frontend/` (the v5 web companion stays in `web/` until cutover).
  - FastAPI server (`inv-dashboard-server`, `api/app.py`): one router per resource under `/api` (overview, holdings, allocations + rebalance, graphs, periods, analytics, deposits, diagnostics, calculator, transactions CRUD, imports with preview/confirm, settings, refresh, backup, accounts, FX conversions, SSE `/api/stream`), Pydantic response models, committed `backend/openapi.json` and generated frontend types, security headers, SPA serving.
  - Auth: argon2 password (`inv-dashboard-set-password`), passkeys (user verification required), server-side sessions in a `__Host-` cookie with idle/absolute expiry, Origin checks, login rate limits; bearer token kept for scripts (min. 32 chars).
  - Currency conversions: `fx_conversions` table (migration 0015) and a pure FIFO USD pool (`domain/fx_pool.py`, property-tested); EUR returns use the euros actually sent when batches exist, with ECB fallback flagged.
  - Server runtime: in-process scheduler (market-hours ticks, EOD jobs, off-hours FX), live event bus and SSE.
  - Deploy: multi-stage `Dockerfile`, `deploy/docker-compose.yml` (app + Caddy + rclone backup sidecar), `Caddyfile`, inert-by-default `deploy.yml` workflow, `inv-dashboard-upload-db`, sealed snapshots after every change + nightly, one-command `deploy/restore.sh` / `inv-dashboard-restore`, runbook sections.
  - React frontend: design system (tokens, BEM SCSS, Radix), responsive shell (desktop sidebar, phone tab bar), charts, all 15 pages, login + passkeys, PWA, live updates, offline cache.

- **v6 server readiness** (plan `docs/v6_server_ready.md`).
  - Currency storage: EUR/USD cashflow legs are derived from the native amount and that date's FX rate (frozen legs are kept as a cross-check, with a Diagnostics warning above 0.5 % difference); snapshots and live samples store native USD plus the per-instant rate (migration 0017).
  - Parity tool `investment_dashboard.tools.parity_check` (copy a ledger, dump key numbers under v5 or v6 code, compare). On the real ledger v6 matches v5.3.1 except the known v5 Analytics-USD bug.
  - Rollback: `inv-dashboard-export-v5` turns the server database back into v5 `ledger.sqlite` + `config.sqlite`; CI tests a v5 database going up to the latest migration and back without losing rows.
  - Deploy kit: one server folder (`/opt/investments`), the deploy workflow copies compose and scripts to the server, `deploy/first_install.sh`, `deploy/check.sh`, `deploy/try_local.ps1`, runbook sections "First install", "Try it before the server", "Rollback to v5" and "Side-by-side week".
  - Activity shows which conversion batch paid for each deposit; Diagnostics lists deposits that fell back to the ECB rate; `GET /api/onboarding`; Holdings group-by, detail drawer and per-instrument price chart (`GET /api/holdings/{id}/history`).
  - Backend cleanup: one ledger walk for positions and instrument metrics (instruments held in several accounts now sum correctly), USD attribution, repositories own every ORM query, cache and config data go through their services, shared `errors.py` with one API error handler, import-linter layering contracts in CI.

- **Agent context and full rebuild guide.**
  - `AGENTS.md` gains a stack-at-a-glance table (v5 now vs v6 target), rules for infrastructure and server access (Tailscale only, Windows OpenSSH for the agent, nothing private in this public repo), notes on working with the owner, and the known laptop-only test failures.
  - `deploy/RUNBOOK.md` now covers a normal restart and a complete step-by-step rebuild: host-key reset, console password, Tailscale re-join, new B2 key, the HTTPS placeholder, and final checks.

- **v6 server, provisioned and hardened (no app change).** `deploy/bootstrap.sh` turns a fresh Ubuntu LTS server into a hardened Docker host in three safe steps (base setup and admin user; root and password login off; SSH only over Tailscale). Also: automatic security updates with a 04:30 UTC reboot, `ufw`, swap, Docker and Tailscale. `deploy/RUNBOOK.md` documents the server, everyday access, rebuild and updates. `.gitattributes` keeps shell scripts LF. Phase 0 checks: HTTPS placeholder at `investments.daniel-henke.de` with a Let's Encrypt certificate, a one-shot yfinance request from the server works, and a bucket-scoped Backblaze B2 key can write, read and delete backups. The all-day yfinance polling test from the server (2026-11-02) passed, with no failures or throttling, so Tiingo stays the fallback only. The v6 plan now records the Porkbun subdomain and the actual server size.

- **Claude Code on the server (no app change).** `deploy/bootstrap.sh` creates a locked-down `dev` workspace user (same SSH key, no sudo, no Docker, admin home set to `750`) and installs Claude Code there; `deploy/RUNBOOK.md` explains the one-time login and three ways in: desktop app over SSH, phone/browser via `claude remote-control` in tmux, or plain SSH.

### Fixed
- **Projection suggested too high a monthly/yearly saving.** The average included the first contributing period, i.e. the initial lump sum; it now averages only the contributions after it (v6 and v5 share this). Clearing an auto-filled field to type a new value no longer refills it while you type; it shows the suggestion again only when you leave the field empty.
- **Overview top (v6 app):** hidden amounts keep the shape of a real number ("€••,•••.••") so hidden and normal mode lay out the same; the second currency sits on its own line; "0.00 % in USD" reads "USD unchanged" while US markets are closed; the day move, the investment/currency split and the bottom figures have tap-to-open explanations (info buttons now also open on phones); "TTM yield" is "Dividend yield, 12 mo"; Vs market shows You and the benchmark on separate lines.
- **Projection and Allocations on phones:** Projection opens with one summary (expected value, range, what you add, growth) and a compact two-column form; the Goal card only shows with a target. Allocations uses switches instead of checkboxes, tidy target rows with a % input and a No buy pill, a labelled total, a compact plan summary, and a buy plan that lists only real purchases (the rest as "Already on target").
- **Phone charts:** axis labels sit inside the plot so the lines use the full width; touching the chart shows date and values in place of the legend (nothing covers the lines) and clears when the finger lifts or the range changes; the 1D day label shares the growth line so switching ranges no longer shifts the layout; 1W weekday labels fit; tooltips show full amounts again. The phone top bar uses a short status ("Closed · Mon 22:00", "Prices 3 Nov") so the time is never cut off.
- **Currency showed the end-of-day ECB rate ("EOD FX") instead of live EUR/USD.** After every server restart the end-of-day job refreshed only the ECB history but marked the live rate as fresh, so the live spot was skipped for the next 30 minutes; it now fetches the live spot first. Outside US market hours the live rate now refreshes every 2 minutes instead of every 30 (setting `scheduler.fx_interval_minutes`, minimum 1); during market hours it keeps updating with every price tick.
- **"Error closing cursor" in Recent problems; requests could fail under load.** The encrypted database used SQLAlchemy's SQLCipher default, `SingletonThreadPool`, which closes connections that are still in use once more than five threads have touched it, so a busy server could see "Cannot operate on a closed database". File databases now use a normal connection pool.
- **Internet scanners no longer show up as Recent problems.** Requests turned away for lack of a session (401/403 outside sign-in, e.g. probes of `/api/v1/execute` or `/api/settings/export`) are still written to the activity log, at INFO instead of WARNING. Failed sign-ins remain warnings.
- **Phone layout polish (v6 app):** tables on phones are compact cards (title, key figure, chips) instead of long label/value lists, and columns meant to be hidden on phones are hidden again; charts fit their axis labels (round ticks, "€98k", short dates) so the plot gets the width; card titles no longer wrap after one word; Overview top movers, currency box and holdings, Periods year summaries, Holdings position cards and filters, Activity, Transactions and Risk use the space better; readable month labels, dates and asset classes; Diagnostics tabs, Help steps and the top-bar status fit a phone. Desktop keeps its tables. Matched to the v5 web and desktop apps: small uppercase labels, holding cards with a gain/loss accent edge, a growth-per-month bar chart on Periods (zero line, losses downward), and a bolder currency market-hours/overnight split.
- **"keyring lookup failed" in Recent problems on the server.** With no Tiingo token set, the price/FX fallback also asked the OS keychain, which the server container does not have; that logged a warning every time. A machine without a keychain now counts as "nothing stored" (debug log only); real keychain errors still warn.
- Overview/KPI tiles and movers rows no longer overflow on 390 px phones; the Overview chart opens on the configured default range.
- Two diagnostics tests failed every evening (US time) on CI: they took "today" from the UTC clock while the service uses the New York trading date. They now use `exchange_today()` too.
- Diagnostics no longer flags manual or delisted instruments as stale; the Tiingo fallback asks for the mapped provider symbol.

- Caddy could not start ("Address already in use"): another container could take its fixed address `172.29.84.2`. The compose network now hands out dynamic addresses from `.128` up only.
- A deploy that changed the compose file stopped the app and exited without rolling back. `deploy.sh` now starts all services (so compose changes apply) and rolls back when that fails.
- Deploys no longer fill the server's disk: `deploy/deploy.sh` now deletes old app images after a healthy deploy and keeps only the running and the previous one (`docker image prune` alone never removed tagged images). RUNBOOK notes that the Windows `ssh-keyscan` cannot read the server's host key and gives the working alternative.
- The server could not start with an encrypted (SQLCipher) database: the startup migration opened the file without its key. Migrations now run through the app's keyed connection; CI restarts the image on an existing encrypted database.
- `inv-dashboard-set-password` failed on an encrypted database with "file is not a database": it ran without the app's boot, which loads the SQLCipher key. It now loads the key itself; the CI image test sets a password on the encrypted database.
- Re-running `bootstrap.sh` overwrote the admin user's `authorized_keys` with root's, deleting the GitHub deploy key so every Deploy failed with "Permission denied (publickey)". It now adds root's keys and keeps the others.
- The server image never started the scheduler, so there were no daily price/FX refreshes and no sealed backups. The image now sets `INV_DASHBOARD_SCHEDULER_ENABLED=true`, and CI checks it.
- Off-site backups failed with "permission denied": the backup container (uid 10001) could not read `rclone.conf` owned by the login user. `first_install.sh` now checks the owner, and the RUNBOOK says to `chown 10001:10001` it.
- The theme pre-paint script was blocked by the server's Content-Security-Policy (inline script); it is now a file (`theme-init.js`).
- The laptop trial (`deploy/try_local.ps1`) works without a SQLCipher driver: `inv-dashboard-upload-db --local-only --plain` writes an unencrypted local copy (the server copy is always encrypted).
- An open browser tab no longer keeps a login alive past the idle timeout (the live-update re-check doesn't extend the session).
- Saving an allocation target keeps its id instead of creating a new one.
- Frontend dev dependency `minimatch` pinned to a patched version (Dependabot alert).
- The hosted support-bundle download no longer includes the raw server log (it can hold stack traces); read it on the server with `docker compose logs app`.
- API test data has prices for the whole last week, so the graph tests pass on weekends.
- Analytics USD figures were built from EUR cashflows and reported the EUR XIRR as the USD XIRR; they now use USD cashflows.
- A same-day dividend reinvestment in a different account no longer cancels a cash dividend.
- Missing FX rates no longer turn into 0, a rate of 1 or a EUR value labelled USD; the figure is left blank.
- Server-side "today" uses the New York exchange day everywhere (was the host clock in ~70 places).
- Holdings "capital gain" no longer includes dividends; the old figure is now "total return".
- Installer source-tarball fallback points pip at `backend/` for releases after 5.3.1.

### Changed
- **The GitHub Pages web companion is now demo-only.** It opens straight into the sample portfolios (no sign-in, no encrypted ledger, no price polling), and a Content-Security-Policy blocks every request to another origin. The demo now looks like a live trading day: today's date during US market hours, live-moving prices, the 1D/1W graphs, and figures that agree across every tab (generated from one simulated ledger, benchmark VT).
- **Faster everywhere (v6 app).** The server keeps the last Overview, graph, holdings, periods, analytics, allocations and contributions answers for up to a minute and drops them on any price/FX/refresh event or data change, so repeat requests answer in a few milliseconds instead of 0.1–2 s; sign-in is still checked on every request. After sign-in the app quietly loads Overview, Holdings, Periods and every graph range in the background (one request at a time), so switching pages and ranges shows data immediately. Daily graph ranges stay fresh for 5 minutes (live events still update them), and a background refresh no longer dims the chart. Chart labels are shorter: "$120k", "€98k" instead of "US$120.3k".
- **CI no longer runs twice per merge.** A merged PR whose required checks passed on the identical tree skips the full CI rerun on `main` (a small gate job verifies the PR, the tree and the five checks), so the deploy starts right after merging. Direct pushes or anything that does not match still run the full CI before a deploy.
- Dependabot runs monthly and groups its PRs (per area: one minor/patch PR, one major PR, grouped security fixes) instead of one PR per package; `web/` gets no major bumps.
- "Data health" is now "Health & Repair" everywhere; the investing-power dollar amount is computed on the server.

- `legacy/v5` gained `docs/legacy_v5_known_bugs.md`: the v5 bugs fixed only in v6, for anyone rolling back.
- Backend unification: one canonical cashflow module (`services/cashflows.py`), one set of transaction kinds and instrument classes (`domain/kinds.py`, `domain/instruments.py`); every ratio in the API is a fraction.

### Removed

- **Stale documentation** cleared out ahead of v6 (all of it remains on branch `legacy/v5` / tag `v5.3.1` and in git history): the implemented plans, audits and proposals under `docs/` (`tiingo_*`, `time_alignment_plan`, `graph-unification-plan`, `centralized_data_*`, `single_brain_pull_plan`, `session_close_completeness_plan`, `market_open_token_burn_fix_plan`, `fx_kpi_cold_start_regeneration_plan`, `python_desktop_parity_plan`, `provider_rate_limit_audit`, `maintenance_audit`, `spreadsheet_parity_comparison`, `mobile_android_app_proposal`, `mobile_export_schema`, `v3.0_live_web_companion_proposal`) and the whole `docs/history/` archive.
- `.vscode/settings.json` is no longer tracked (personal editor settings; the local file is untouched).

### Changed

- `README.md` rewritten for new readers (what it is, status, quick start, layout, links); `docs/README.md` is now a short index of the remaining documents.
- `requirements_and_project_overview.md` moved to `docs/original_spec.md` (marked as historical reference); `docs/windows_install_troubleshooting.md` folded into a short troubleshooting section of `docs/legacy_v5.md`; `docs/architecture.md` trimmed to the current system and no longer duplicates the rules in `AGENTS.md`.
- Code comments that cited the removed documents now point to `legacy/v5:docs/...` (comment-only; no behaviour change). Stale links removed from `SECURITY.md`, `web/README.md`, `web/proxy/README.md` and `docs/user_guide.md`.
- `.gitignore` now ignores `.env.*` (except `.env.example`), `.vscode/*` (except `extensions.json`) and `logs/`.
- **Release policy: release fast.** Every feature or bug fix now ships as its own release in the same PR; `[Unreleased]` is only short-lived storage for changes that don't affect the running app (`AGENTS.md`, `CONTRIBUTING.md`, v6 plan updated).

## [5.3.1] — 2026-10-31

> Final v5 release. Frozen as legacy (branch `legacy/v5`, tag `v5.3.1`), no further support. See [`docs/legacy_v5.md`](docs/legacy_v5.md).

### Security

- **All open Dependabot alerts fixed** by upgrading locked dependencies (`uv.lock`, `web/package-lock.json`):
  - Python: aiohttp 3.14.5, anyio 4.14.2 / 4.15.1, certifi 2026.10.23, cryptography 50.0.2, filelock 3 → 4.2.6, mako 1.4.3, multidict 6 → 7.2.1, soupsieve 2 → 3.0.4, urllib3 2.8.0, virtualenv 21.3.3 → 21.15.2, yarl 1.24.2 → 1.25.1, plus distlib, packaging and python-discovery.
  - Web: vite 8.0.16 → 8.3.5, vitest 4.1.9 → 4.1.12, postcss 8.5.32, @vitest/mocker 4.1.12, source-map-js 1.2.2 (`npm audit`: 0 vulnerabilities).

### Changed

- **Project rules consolidated and corrected ahead of v6.** `AGENTS.md` is now the single source of truth; `.github/copilot-instructions.md` and the new `CLAUDE.md` point to it, and `CONTRIBUTING.md` keeps only setup and how-to.
  - The currency rule now matches the code: amounts are stored in native currency, cashflows convert at their own date's rate and valuations at the valuation moment's rate, and EUR returns stay FX-aware. The old "everything is USD, EUR is `usd / fx`" wording was wrong for returns.
  - One quality gate everywhere (ruff format + check, mypy on `domain/`, pytest, web typecheck + tests).
  - Flexible git flow: PRs for features and risky work, direct pushes to `main` for small or urgent fixes.
  - Releases are now batched under `[Unreleased]` instead of bumping the version on every change.
  - v6 structure and styling conventions added (backend/frontend split, BEM + design tokens).

### Added

- **Legacy v5 rollback guide** (`docs/legacy_v5.md`): how to restore the frozen v5.3.1 app and its data, and the v6 downgrade commitments. The v6 plan, `AGENTS.md` and READMEs link to it.
- **v6.0 "One App" plan** (`docs/v6_one_app_plan.md`): one hosted backend on a Hetzner VPS, React frontend, server-side yfinance polling, the "store native, report in any currency" model with actual-EUR-sent conversion tracking, and a later OpenRouter assistant.

## [5.3.0] — 2026-10-05

### Added

- **Manual and automatic graph reload options on desktop.** Added explicit controls to reload 1D and 1W curves on desktop, matching mobile companion capabilities:
  - In Settings under "Data refresh", added "Reload 1D graph", "Reload 1W graph", and "Reload all graphs" action buttons to clear cached intraday and multi-session week bars and reconstruct them from scratch.
  - On the Overview value-over-time card, added a dedicated reload button (↻) directly beside the range selector to reload and redraw the active curve in-place with instant feedback.
  - In the desktop transaction import modal (`/transactions`), inserting new CSV or XLSX transactions now automatically clears cached intraday and week sample curves and triggers a graph reload before publishing, ensuring that 1D, 1W, and snapshot curves immediately reflect newly imported positions.

### Fixed

- **Consolidated 1W and long-range history data fetching to prevent quota exhaustion on login.** Fixed an issue on the mobile web companion where logging in after an extended period exhausted almost all hourly Tiingo credits (~36/40) and Twelve Data limits (8/min) due to sequential duplicate pulls for 1D, 1W, and long-range history across 12 stocks and 5 NAV funds. The login warm-up prefetch now defers multi-session daily bar pulls to post-unlock, pulling only live essentials pre-decrypt (EUR/USD spot, dense 1D session bars, and NAV fund bars: 18 requests total, split across Twelve Data and Tiingo). Post-unlock, `regenerateLongRangeHistory` queries a unified date window spanning from $\min(\text{long-range start}, \text{week start})$ through today. Because providers charge 1 credit per symbol regardless of date range, this unified pull fetches all needed daily closes in a single request per ticker, seeds the 1W daily cache (`WEEK_STORE_KEY`), primes quote rows and EUR/USD FX. Subsequent 1W curve generation reuses these cached bars at 0 additional network cost. When logging in on consecutive days, `loadOrBuildLongRangeHistory` checks stored 1W daily bars and reuses them directly without hitting the network when they already cover the gap.
- **1D curve starvation after a regenerate.** Fixed an issue in `prefetchGraphBars` where filtering out `sessionSymbols` present in `weekSymbols` during a regenerate caused 1D session bars to be skipped and left `lastSessionDate(now)` empty after a reset. The dense 5-min 1W intraday backfill now automatically slices and persists incoming bars and EUR/USD FX into each individual trading day's session store via `persistWindowBarsPerDay`, ensuring 1D and 1W share the same dense intraday bars.
- **Removed invalid per-day session persistence of daily bars in long-range history.** Removed a dead call to `persistWindowBarsPerDay` in `regenerateLongRangeHistory` where daily bars (stamped at midnight 00:00 ET) were filtered against regular session market hours (09:30–16:00 ET), resulting in 100% of bars being dropped. Daily closes are now cleanly stored exclusively in `WEEK_STORE_KEY` and value history.
- **Overview chart reload UI update robustness.** Fixed an issue where clicking the desktop Overview reload button (↻) left a stale chart in place if the plot figure rebuild returned `None`; the reload handler now cleanly falls back to navigating to the active range.

## [5.2.8] — 2026-07-06

### Fixed

- **Optimized auto-lock warning and general popups for a mobile-first experience.** Restructured the auto-lock inactivity warning and the Twelve Data window countdown from bottom-pinned notifications to screen-filling, modal overlay cards (`.dialog-overlay` and `.dialog-card`). The new layout introduces a backdrop blur for focus, large clear icons, and stacked action buttons on mobile for finger-friendly tapping, which reflow to horizontal on wider screens. Enhanced the standard status toast (`.app-toast`) with a modern floating pill design, glassmorphism blur, and a pop animation. Added a smooth slide-down animation for the welcome back banner (`.app-toast.is-welcome`) and modernized the guided spotlight tour card (`.tour-card`) with custom radii, glassmorphism, and bold titles.
- **Segmented 1W graph series by date boundary.** Updated the x-axis layout options on the collapsed "1W" graph to disconnect the value line and area path across date boundaries rather than bridging the overnight/weekend market-close gaps. The line path (`linePath`) treats day changes as pen-up breaks, and the area path (`areaPathD`) renders distinct closed polygons for each trading day segment, filling each down to the baseline.

## [5.2.7] — 2026-07-06

### Fixed

- **Live graph reload and confirming data updates propagation.** Fixed a bug where clicking reload (↻) on the 1D/1W graph did not update the "last pulled" timestamp in the overview page footer and did not trigger a dashboard repaint or holdings success flash. Also fixed a bug where a pull that returned unchanged prices/timestamps (e.g. confirming existing price data) was skipped during graph priming and did not update the observation time (`at`) in the quote cache. The graph-bar priming pipeline now updates the observation time (`at`) even for confirming bar updates, and the graph reload trigger invokes a network-free dashboard repaint via a new `onPullComplete` callback to propagate the updated pull statistics, budget credits, and holding success flashes to the overview and table. Manual reloads (↻) of the 1D/1W graphs are now logged under the `note` category with the `Regenerate 1D graph (manual)` / `Regenerate 1W graph (manual)` prefix, ensuring they correctly open and print as their own distinct data polling rounds.
- **Data polling log alignment and prefetch chronology.** Fixed a bug where the login warm-up (prefetch) did not print a start opener log when a plan was already cached, causing prefetch entries to be merged into the previous session's round. Added a dedicated `Login warm-up started` opener at the start of background prefetching. Also updated the kickoff refresh skip log to write as `Login warm-up skipped` (under the `login` category) rather than `Auto tick skipped` when the post-decrypt/unlock kickoff round is skipped due to a fully up-to-date book, preventing misclassification. Aligned the prefetch route description logic with the actually executed `warmupPlan` active legs, preventing misleading `×0` entries in the graph backfill and FX bar logs, and simplified quote and NAV logs to align with the unified parallel fan-out route logic.

## [5.2.6] — 2026-07-06

### Fixed

- **Intraday-to-quote priming cache pipeline metadata integrity.** Fixed a bug in the quote-cache priming write-back where non-NAV (market) symbols retained stale `valueDate` and `marketOpen` properties (or defaulted to `null`) when seeded from freshly fetched intraday bars. This caused the adaptive caching logic to evaluate the primed quotes as stale immediately post-close, triggering redundant network fetches to Twelve Data and wasting API credits. The write-back now correctly stamps the bar's calendar day as `valueDate` (via `exchangeDayOf`) and evaluates `marketOpen` from the bar's observation timestamp (via `isUsMarketOpen`).

## [5.2.5] — 2026-07-05

### Fixed

- **Settings "Regenerate 1W graph" now fetches the same dense 5-min intraday bars as every normal and ↻-reload render.** Previously `prefetchGraphBars` used `param=daily / interval=1day` for the 1W leg regardless of whether it was a login warm-up or an explicit user-initiated regenerate. After the wipe-and-repull the dashboard reconstructed from coarse one-bar-per-day data, producing a stepped shape instead of the smooth intraday curve the user expects. The regenerate path now uses `param=intraday / interval=5min` (the same `WEEK_INTRADAY_INTERVAL` and `weekIntradayOutputsize` values `buildLiveWeekCurve` uses), so the post-regenerate repaint draws the same quality curve as a ↻ reload or a normal render. The login warm-up continues to use coarse daily bars to minimise startup credit spend (`web/src/app.ts`).

- **NAV-collapse nosedive on the per-graph ↻ reload is now repaired.** `repairWeekNavCollapse` — the settled-day NAV-hole healer already applied on the springboard path — was never applied to the live-build path (`buildLiveWeekCurve` → `harvestWeekCloses`). Because the ↻ reload explicitly skips the springboard (`forceFetch=true`), a collapsed settled week was rendered as-is after every reload. The live-build result is now passed through `repairWeekNavCollapse` (with the live tip as the `healthyHint`) before display, bringing the live-build path to parity with the springboard path for the most common class of 1W defect (`web/src/app.ts`).

- **Per-graph ↻ reload no longer blanks the 1W graph when the live build returns empty.** When a `forceFetch` reload failed (NAV backfill exhausted the budget, network error, etc.) and `buildLiveWeekCurve` returned fewer than two points, the week hook returned `null` and the chart displayed "Live data isn't available yet" instead of the known-good springboard curve. The existing springboard fallback (`if (preferStored && sprung)`) now also fires for `forceFetch`, so a failed reload falls back gracefully to the exported week sleeve (`web/src/app.ts`).

## [5.2.4] — 2026-07-03

### Fixed

- **Deferred symbols are no longer silently skipped by the orchestrator's rolling-TTL leg gate on burst rounds.** When a refresh round could not fit every symbol into the Twelve Data per-minute budget, the overflow was enqueued in the deferred work-queue and a burst round was scheduled for ~1 minute later. On that burst round the orchestrator's Overlay 2 rolling-TTL check (`quoteRefreshDue`) saw that the *rest* of the portfolio was still within the configured refresh interval and disabled `legs.quotes`. The `symbolsToFetch` filter in `refreshPrices` then honoured the disabled leg blindly — filtering out **all** market symbols, including the deferred ones passed as `forceSymbols`. The burst round spent zero credits, the deferred queue was never cleared, and the scheduler fell back to the slow cadence, leaving the deferred items stale indefinitely. The fix adds a single guard in the filter: any symbol present in `forceSymbols` (deferred-queue drains) is always included in `symbolsToFetch`, bypassing the orchestrator leg gate for that symbol only (`web/src/app.ts`).

## [5.2.3] — 2026-07-03

### Fixed

- **Eliminated duplicate NAV quote and daily bar calls after hours.** Under the post-close window, mutual fund NAVs are expected to return yesterday's NAV before the new one publishes. A fallback query to Tiingo is now skipped during the first 5 hours post-close if Twelve Data successfully returned yesterday's NAV. Tiingo is only queried as a fallback if Twelve Data has exhausted its credits.
- **Suppressed subsequent Tiingo fallback queries for both quotes and daily bars.** Added cooldown checks based on the configured auto-update interval for both quotes and daily bars inside the capacity split bar fetcher. Once a Tiingo fallback is attempted, both legs are suppressed from hitting Tiingo again until the cooldown expires.
- **Warmed-up NAV prefetch deduplicated.** The prefetch warm-up now primes the quote cache using stored week bars in IndexedDB first, and marks all NAVs successfully fetched via Twelve Data bars as fetched (even if unchanged), avoiding redundant quote queries in the same login turn.

## [5.2.2] — 2026-07-03

### Fixed

- **Refresh round duration and session invalidation on log off / restart.** Ensures that
  an individual refresh round cannot run longer than one auto-update period (the user-configured
  interval). When the session is locked or logged off, any in-flight refresh round is immediately
  aborted and the deferred queue is cleared to prevent leftover startup bursts from triggering on the
  next login. Additionally, uses absolute time to track round starts via localStorage; if the app is
  ended midway (with no timers running) and re-opened, any stale round is detected, logged as aborted,
  and its deferred queue cleared to prevent unwanted startup bursts (`web/src/cache.ts`,
  `web/src/deferred-queue.ts`, `web/src/refresh-policy.ts`, `web/src/app.ts`, `web/test/refresh-policy.test.ts`).

## [5.2.1] — 2026-06-30

### Fixed

- **A post-close login no longer double-pulls every NAV fund (bars *and* a
  quote) for the same unchanged value in the same second.** After the 16:00 ET
  close the latest *settled* session rolls to today, but a fund's NAV does not
  strike until hours later, so each fund still held yesterday's (the freshest
  NAV that actually exists). The warm-up graded every such fund "behind the
  settled session," ran the bars-first NAV pull **and** the NAV quote leg for
  it, and both hit the same providers (Twelve Data then the Tiingo rapid-fire
  fallback) — ~10 credits to re-learn one fact. The freshness floor is now the
  latest **publishable** NAV (`latestPublishedNavDate`): during the post-close,
  pre-publish window (until ~18:30 ET) it holds at the prior settled session, so
  a fund already holding that value **rests** instead of being chased
  (`navCacheTtlMs`, `prefetchTargets`, `staleFetchSymbols`, `buildQuoteOptions`,
  `navTipCoveredSymbols`). The bars-first pass additionally drops **every fund
  it just fetched** from the quote leg in the same login (not only the ones it
  could prime), so the two legs can never both fire for one fund, and records a
  lightweight "just checked" stamp (`markNavChecked`) so a confirming bar leaves
  an honest freshness trace. The next scheduled round re-checks anything left
  behind on the normal cadence; reconciliation stays in **USD**.
- **NAV daily bars now prefer Twelve Data as the primary provider.** The
  bars-first NAV warm-up previously bailed out entirely when no Tiingo `/price`
  proxy was configured, even though Twelve Data serves the same daily NAV bars;
  it now runs whenever **either** pipe is available (Twelve Data first, Tiingo
  as the overflow fallback), matching the provider order used everywhere else.
- **A graph reload now actually reloads — it re-pulls today's bars and spends the
  credits it reports.** The per-graph reload tap set `forceFetch`, but that only made
  the build *skip the export springboard* — it never reached the bar-fetch decision,
  so after the close (or any time the stored bars looked complete) the reload reused
  the cache and logged "reload found no new session bars … 0 credits", attributing no
  pull to Twelve Data or Tiingo. `forceFetch` now flows through to
  `loadOrBuildSessionCurve` / `loadOrBuildWeekCurve` and forces a genuine re-pull of
  the whole sleeve (and the FX track) regardless of what is cached — so a manual reload
  fetches fresh provider data and its credits are visible. A network-free UI interaction
  (`regenerateOnly`) still wins when both are set
  (`web/src/intraday.ts`, `web/src/week.ts`, `web/src/app.ts`).
- **1D graph reload drifting from the headline total and growth after the close.**
  Reloading the 1D window skips the export springboard and rebuilds the curve live
  from the device's stored session bars. After the market has closed that rebuild
  misrepresented the day in two ways, now both fixed so the graph reflects reality
  rather than only landing on the right number:
  - **The whole shape, not just the tip.** When the rebuild was *incomplete* — some
    symbols still budget-deferred / short and carried flat at ratio 1 — its entire
    body drew a real-looking-but-wrong trajectory (the "same number of bars, totally
    different shape" signature). A closed-market reload that can't cover the sleeve now
    falls back to the exported settled session, the genuine whole-book curve, instead of
    drawing a partial body (`web/src/app.ts`).
  - **Closing on the headline.** A *complete* closed-market reconstruction previously
    ended on `base + Σ valueᵢ·ratio(lastBar)`, which drifts from the settled headline
    when the last bar fell short of the 16:00 ET close — so the "% today" the line
    measured disagreed with the headline growth (e.g. the graph reading `+0.24%` while
    the headline read `+0.42%`). The reconstruction now pins the settled whole-book
    headline at the session close, exactly as the open-market path pins the live
    headline and as the export springboard closes by construction (`web/src/intraday.ts`).

## [5.2.0] — 2026-06-30

### Added

- **Settings parity between the web companion and the desktop app.** A field-by-field
  review of both Settings screens closed the relevant gaps in each direction while
  keeping each platform's collapsible, minimizable Settings groups intact:
  - **Desktop — clock format toggle.** Display preferences gains a 12-hour / 24-hour /
    auto control for the header clock, persisted via the `clock_format` app-config key
    (`src/investment_dashboard/services/clock_format_service.py`,
    `src/investment_dashboard/ui/layout.py`,
    `src/investment_dashboard/ui/pages/settings.py`).
  - **Desktop — "probe a price service" diagnostic.** Connectivity can now run a
    one-shot single-symbol quote against yfinance (primary) and Tiingo (fallback) and
    report a plain verdict (ok / no-quote / not-configured / rate-limited / unreachable),
    mirroring the web companion's probe
    (`src/investment_dashboard/services/price_probe_service.py`,
    `src/investment_dashboard/ui/pages/settings.py`).
  - **Web — timezone override.** Appearance gains an optional timezone preset (auto +
    curated zones); it feeds the existing clock format so a travelling phone can show a
    fixed zone (`web/src/timezone.ts`, `web/src/time-format.ts`, `web/src/ui.ts`,
    `web/src/app.ts`).
  - **Web — regular investment amount seeded from the exported blob.** The web field now
    falls back to the desktop-exported `meta.investment_amount_eur` (the single source of
    truth) and only overrides it when the user sets a device-local value, so the two can
    no longer silently disagree (`src/investment_dashboard/readmodels/mobile_export.py`,
    `web/src/config.ts`, `web/src/types.ts`, `web/src/app.ts`).
  - **Web — provider usage panel.** The Data providers group now shows a read-only
    used/cap readout for Twelve Data (per minute, per day) and the Tiingo fallback
    (per day), mirroring the desktop's live Tiingo usage panel
    (`web/src/provider-usage.ts`, `web/src/ui.ts`, `web/src/app.ts`,
    `web/src/styles.css`).

### Fixed

- **The web Settings "Activity" section is now a collapsible, minimizable group** like
  every other Settings group, instead of the lone flat heading it used to be
  (`web/src/app.ts`).
- Documented the **intentional auto-update bounds divergence** (desktop counts in
  seconds, the web companion in minutes for free-tier credit economy) so future changes
  don't "fix" one to match the other (`src/investment_dashboard/services/auto_refresh.py`,
  `web/src/config.ts`).

## [5.1.3] — 2026-06-30

### Fixed

- **The per-graph reload (↻) now actually reloads _and sticks_, and it moved to
  the top-left of the graph.** Tapping reload re-pulled the in-view live window's
  bars and redrew, but the very next network-free re-select (switch to another
  window and back) sprang straight off the cached export blob again, so the
  reloaded curve vanished the instant you looked away. The live builder now
  remembers, per chart and per range, that you reloaded a window and — on every
  later re-select — skips the export springboard to rebuild from the freshly
  pulled stored bars instead, so the reload persists going forward (with a safe
  fallback to the springboard when the stored bars are too thin to draw, e.g. a
  cold new session, so the graph never blanks). Crucially, a reload only "sticks"
  when it came back **complete** — every intraday-priced holding had its bars; an
  incomplete, free-tier-deferred reload (some holdings carried flat) is left
  un-persisted so a shape-missing curve never snaps back over the fuller export.
  The reload button is also repositioned to the **top-left** of the graph, set
  apart from the range pills on the top-right.
  (`web/src/ui.ts`, `web/src/app.ts`, `web/src/styles.css`).

## [5.1.2] — 2026-06-30

### Fixed

- **Money-market dividends (VMFXX et al.) now show their real payout in the
  Activity tab instead of €0.00 / $0.00.** A settlement fund's distribution is
  booked as a cash-neutral `dividend_reinvest` — the dividend is immediately
  swept back into more shares at the constant $1.00 NAV, so the row's
  `net_native` is exactly zero. The ledger valued both currency legs off that
  zero, so a genuine dividend rendered as nothing. The ledger query
  (`_ledger_query.py` `_reinvested_dividend_value`) now values this par-$1
  reinvestment case off its reinvested amount (`quantity × price`, native USD),
  converted to EUR at the **trade-date** rate, so the payout is visible while
  the true cash flow stays zero. Normal (non money-market) reinvestments, whose
  `net_native` is the genuine cash used, are untouched.

## [5.1.1] — 2026-06-30

### Fixed

- **The Settings → Live web companion "Publish now" button no longer freezes the
  UI while the blob uploads.** The click handler built, encrypted, and uploaded
  the snapshot synchronously on the UI processing loop, so the whole app stalled
  for the duration of the network upload. It now offloads that work to a worker
  thread via `run.io_bound` and shows an in-place spinner on the button while it
  runs (`src/investment_dashboard/ui/pages/settings.py`), matching the
  auto-publish-on-import path which already ran off the loop.

## [5.1.0] — 2026-06-30

### Added

- **Blob prices now participate in the live freshness model — graded, and
  repolled, exactly like a Twelve Data quote.** Previously a price that arrived via
  the blob fed only the *display* fallback, never the live quote cache the freshness
  orchestrator reads, so the post-decrypt login round and the auto-refresh could not
  see how old each blob price actually was. Logging in just after a
  *mixed-freshness* blob arrived (some symbols newer than the device, some staler)
  therefore repolled nothing, even for the symbols that were genuinely behind. On
  every blob apply (cached unlock, fresh download, background re-download) the web
  now seeds each fetchable, non-money-market holding into the same quote cache
  (`web/src/app.ts` `seedQuotesFromBlob` → `web/src/cache.ts`
  `primeQuotesFromExport`), stamped at the price's real strike instant
  (`last_price_time`, else the value-date's 16:00 ET close) with its value-date and
  inferred market-state. The seed is **forward-only** — it never clobbers a fresher
  live quote already in cache — so the freshness ledger (`staleFetchSymbols` /
  `holdsSettledClose`) now grades each blob symbol **per symbol** against the latest
  settled close, repolling the stale ones while a fresh one rests on its rolling
  window, instead of the whole book all-or-nothing.

### Fixed

- **The blob now ships *when* each holding's price was struck, and the web reads
  it.** The export already carried the holding's last price and its value-*date*,
  but not the precise strike *time*. `mobile_export.py` now exports
  `last_price_time` per holding — the price provider's `regularMarketTime`
  (a market quote's intraday instant, or a fund's NAV publish time), sourced via
  `prices_service.market_time_for(...)` and `null` for money-market par rows
  (mirroring the desktop's `holding_freshness` rule). The web companion reads it
  into a blob-priced row's `priceAsOf` (`web/src/compute.ts` `priceForHolding`),
  so a fallback row stamps a precise `as of <time>` instead of only a date.
  A timezone-less stamp is read as UTC so a naive desktop datetime can never
  drift by the viewer's local offset, and a fallback price is still never graded
  "live" (only a genuinely live quote can be), so the new strike time never
  mislabels an exported value as a live mark.
- **A manual refresh under market conditions no longer falls back on the cache
  wrongfully.** When the daily free-tier reserve was nearly spent, a manual tap
  always served the cache — even with the market open or a settled close / NAV
  still missing. It now still polls for new data whenever the book is
  demonstrably behind (`web/src/app.ts` `manualRefresh` via the new pure
  `lowCreditManualPlan`), and only repaints the cache when the whole book is
  genuinely up to date. The per-minute / per-day budget in `loadQuotes` caps the
  actual spend and defers the overflow, so a forced pull can never burn the
  reserve in one tap.

## [5.0.9] — 2026-06-30

### Fixed

- **An after-close NAV fund now refreshes on the ordinary auto-update cadence —
  like every other symbol — instead of being chased on its own loud, non-stop
  schedule.** The earlier "NAV-as-soon-as-closed" overlay re-armed the NAV leg on
  *every* round the moment the regular session closed and bolted on a dedicated
  per-symbol NAV "chase backoff". In practice that meant a fund whose NAV had not
  published yet was re-attempted on every burst, kept the burst cadence (and the
  loud "auto-updating… still filling in" pill) lit without a break, and gave the
  NAV its own bespoke poll/cooldown — none of which was the goal. The only real
  problem was the opposite one: a fresh quote book could starve the NAV pull so it
  was not attempted until well after the close. The overlay and the per-symbol
  chase backoff are both removed; instead the graded freshness truth-table simply
  folds the awaited NAV into the normal cadence — when the market is closed and
  today's NAV is still missing, the `nav` leg comes due once the data ages past one
  auto-update interval and keeps coming due (including past the one-hour mark, which
  previously dropped it) until the NAV lands. The per-symbol NAV TTL still clamps
  the genuine spend to one fetch per interval, so the fund is now an ordinary
  cadence symbol: it starts being attempted right after the close, refreshes
  quietly on the standard schedule, and no longer drives a perpetual burst or its
  own pill (`web/src/freshness.ts`, `web/src/data-orchestrator.ts`,
  `web/src/quotes.ts`, `web/src/app.ts`).

## [5.0.8] — 2026-06-30

### Fixed

- **Data Health now flags a genuinely gappy or coarse intraday graph instead of
  reporting "full" — and the much stricter coverage rules densify any leftover
  15-minute data to the live 5-minute cadence on startup.** The live "1 Day" /
  "1 Week" coverage checks carried thresholds from an older, coarser sourcing
  grid, so a sparse curve sailed past them and Data Health showed no failures.
  Three changes tighten them
  (`src/investment_dashboard/services/intraday_snapshots_service.py`):
  - the per-session "points floor" (`WEEK_POINTS_PER_COMPLETE_SESSION`) is raised
    from a stale **5** to **30**, far below a genuine ~78-bar 5-minute session but
    high enough to reject a thin, coarse-cadence day on the count alone;
  - the "no hour without a strike price" max-gap tolerance is lowered from **1
    hour** to **15 minutes** for both graphs (`WEEK_MAX_GAP_SECONDS`,
    `RECONSTRUCT_MAX_GAP_SECONDS`), matching the new 5-minute cadence; and
  - the "1 Day" gap check is now *strict* (a gap of 15 min or more is too wide),
    so a session still stored at the legacy 15-minute cadence reads as
    under-covered and is re-pulled — densifying it to the 5-minute grid on the
    next backfill and, crucially, on startup (`boot._refresh_intraday_day` /
    `boot._refresh_intraday_week`), where the coverage gate now reopens those
    days for a fill. Both paths stay cache-first and self-limiting: a genuinely
    covered 5-minute day re-pulls nothing.

## [5.0.7] — 2026-06-30

### Fixed

- **Today's move, today's growth % and the 1 Day graph now share one global baseline —
  the last market close — so the headline number and the graph endpoints always
  agree.** Previously the headline daily move was keyed off the *freshest price
  date among the holdings* (which drifted as deferred free-tier quotes trickled in
  and could resurrect a lagging fund's months-old print as if it were "today"),
  while the 1 Day chart's dashed reference line summed each holding's *own* settled
  prior close — a different basis that could disagree with the headline. Both are
  now measured against a single market-clock session: the last completed trading
  session and the session before it (option B — the day's move persists through the
  after-hours/overnight window until the next open). A holding whose freshest price
  predates the baseline session forward-fills the same price into both the prior
  and current mark, so a massively outdated fund — or one that only has the last
  close and nothing newer — contributes exactly **0 %** instead of leaking an old
  session's move. Everything is computed natively in USD with EUR derived via FX,
  so the numbers reconcile in USD and up to FX in EUR (`web/src/compute.ts`).
- **The Python desktop side now matches that behavior across both the daily-growth
  number and the graphs.** `metrics_service._compute_daily_growth` and the
  per-holding daily growth in `_overview_query` were keyed off the freshest price
  prints in the book (so a single stale fund could date "yesterday" months in the
  past); they now use the same holiday-aware market-session calendar the 1 Day
  chart marks (`intraday_snapshots_service.previous_trading_session` /
  `last_session_date`), so the headline baseline and the chart's prior-close anchor
  can never disagree and a wholly outdated book reads 0 % today
  (`src/investment_dashboard/services/metrics_service.py`,
  `src/investment_dashboard/ui/pages/_overview_query.py`).

## [5.0.6] — 2026-06-30

### Fixed

- **The Python Overview "Top gainer" / movers badge no longer overlaps the
  holding name.** The pinned chip sat hard against the figures row's top edge
  with an upward lift that pushed it onto the muted name line above it. It is now
  nudged a hair lower (a small negative `margin-bottom`) so it clears that text,
  while staying absolutely positioned (out of flow) so a long "Top % loser"
  label still never wraps a card line (`src/investment_dashboard/ui/style.py`).
- **The Python "Value over time" graph now fills to its full 5-minute density —
  and refills internal holes — on a manual reload and on startup, not only from a
  background tick.** The "1 Week" curve gated its network re-pulls behind a
  once-per-anchor "fetched-day" marker that lives in `app_config` and *survives a
  restart*, so a same-day reopen (or any page reload) skipped an earlier session
  that came up short, freezing the gap as a flat straight line until the next
  trading day or a background auto-refresh tick — which can't be relied on if the
  app was closed or the live timer is degraded. The Week render now self-heals
  before drawing, mirroring the Day range: `reconstruct_last_session` densifies
  *today*'s slice (written to the shared 1-Day cache the week reads) and a forced
  week pass re-pulls any earlier session still holding an internal hole, bypassing
  the render guard. Startup warming (`boot._refresh_intraday_week`) now likewise
  forces the week fill so a same-day restart fills holes instead of inheriting the
  stale marker. Both paths stay cache-first and self-limiting — a fully-covered
  week re-pulls nothing and touches no network — and `force` re-fetches only
  *uncovered* days, never re-downloading already-complete ones
  (`src/investment_dashboard/ui/pages/overview.py`, `src/investment_dashboard/boot.py`).

## [5.0.5] — 2026-06-30

### Fixed

- **An outdated NAV's daily move no longer collapses to 0 %.** When a fund still
  sits on an older print than its freshest peers (its NAV hasn't refreshed yet),
  the Overview holding card kept the row but forward-filled the price onto the
  freshest book date, erasing the move down to FX alone and reading a misleading
  `0.00 % / +$0.00`. It now keeps showing that holding's own latest *published*
  move (its two most recent prints), greyed out by the staleness flag — exactly
  like the web companion — so the figure reads as last session's move rather
  than zero, even though it stays out of today's total growth
  (`src/investment_dashboard/ui/pages/_overview_query.py`).

## [5.0.4] — 2026-06-30

### Fixed

- **The web companion's Activity tab gained a sort-order toggle, so the oldest
  transaction is one tap away.** Beside the search, type and time-range filters,
  a "Newest first / Oldest first" dropdown flips the whole ledger — months and
  the rows within them — letting you jump straight to your very first
  transaction instead of scrolling the entire history. The time-range filter is
  unchanged; the two combine freely (`web/src/ui.ts`, `web/src/styles.css`).
- **The web companion's Activity tab gained a time-range filter.** Alongside the
  existing search and type filters, a "Last 30 days / 90 days / 12 months / This
  year / All time" dropdown narrows the ledger to a window, anchored to the
  newest row's date so a stale export still filters relative to its own latest
  activity. The header's entry count now reflects the active filters live
  (`web/src/ui.ts`, `web/src/styles.css`).
- **Each Activity row now shows its secondary currency instead of the redundant
  "net" label.** The small line beneath the headline amount used to just read
  "net"; it now shows the same movement in the other currency (USD when EUR is
  selected, and vice-versa), so both legs of every cash flow are visible at a
  glance without toggling currency (`web/src/ui.ts`, `web/src/styles.css`).
- **The "imported from where" provenance chip (e.g. "Vanguard Xlsx", "Import")
  was removed from Activity rows** — it was noise the user did not need on every
  line (`web/src/ui.ts`).
- **Money-market "reinvestment" rows (Vanguard `VMFXX`, Fidelity `SPAXX`, …) now
  log as a plain Dividend with no share count and no price.** These settlement
  funds hold a constant $1.00 NAV, so a reinvested distribution's "shares" are
  merely the dollar amount and its "price" is always 1 — both meaningless. The
  Activity tab now normalises such `dividend_reinvest` rows to a `dividend`,
  dropping the par-value share/price detail (`web/src/transactions.ts`).

## [5.0.3] — 2026-06-30

### Fixed

- **The 1W (and 1D) live value graph no longer nosedives to ~60 % at the right
  edge on reload.** A both-currency NAV-collapse confined to **today** (the
  trailing session, valued without its NAV-fund sleeve until the dense bars load,
  with only the live tip snapping back) was healed only on the springboard fast
  path. When the curve instead came from the live build or spliced breadcrumbs —
  e.g. tapping the per-graph reload ↻ — the collapse reached the screen until a
  graph switch rebuilt today from real bars. A new `repairTodayNavCollapse` final
  safety net in the shared render funnel (`liveCurveToChart`) now lifts today's
  collapsed body onto its own healthy live tip on **every** build path, in
  whichever currency is shown; it is a conservative no-op on a healthy curve and
  on a genuine today drop. The leading-run NAV repairs missed this (the settled
  days in front of today are healthy) and the ratio-based currency-divergence
  repair missed it too (both legs collapse together, preserving the ratio)
  (`web/src/week-repair.ts`, `web/src/ui.ts`).
- **The exported session's breadcrumb trail is now healed before it is persisted**
  so a collapsed crumb can no longer re-introduce the nosedive into the live 1W
  today slice on every paint (`web/src/app.ts`).
- **Graph reloading is now logged honestly.** A user-initiated per-graph reload
  (the ↻ button) logs an explicit "reloading — re-pulling…" line so it is never
  mistaken for a background poll, and when that forced re-pull finds nothing new
  it says "reload found no new bars (already up to date)" rather than the
  background "reused stored bars" wording. The today NAV-collapse heal is folded
  into the data-loading log when it fires (`web/src/app.ts`, `web/src/ui.ts`).

## [5.0.2] — 2026-06-30

### Fixed

- **The per-holding "Updating" countdown no longer overestimates the wait for
  budget-deferred prices.** The free-tier queue ETA wrongly counted the symbols
  *already pulled* in the just-completed round into each deferred symbol's
  pipeline position, pushing every estimate out by a whole ~1-minute round (e.g.
  the first deferred holding showed "about 2 min" when its turn was actually the
  very next round, ~1 min). The ETA now derives a deferred symbol's round purely
  from its index among the deferred (`floor(index / capacity) + 1`), since the
  fetched symbols are done and cannot delay the queue. This corrects both the
  per-row caption and the coverage line's "updating in XXs" estimate
  (`web/src/holding-status.ts`).

## [5.0.1] — 2026-06-30

### Fixed

- **The live 1D/1W value graph now keeps the last complete curve on screen while
  it reloads or waits for deferred bars — instead of blanking to a "Loading…"
  box or briefly redrawing a partly-flat line.** On a same-window refresh (the
  per-graph ↻ button, an auto-refresh repaint) the existing graph is held in
  place rather than replaced by the loading placeholder, and a freshly-built
  curve whose sleeve coverage is still incomplete (some holdings' bars are
  budget-deferred on the free tier) no longer downgrades a complete graph — the
  whole-day line persists until every holding's bars are in, then the complete
  curve swaps in. A failed/empty rebuild likewise keeps the old graph rather than
  showing an error box (`web/src/ui.ts`).
- **While the graph is held in place during such a reload it now shows a clear
  "refreshing" cue** — a subtle busy shimmer over the chart plus an
  `aria-busy` flag — so it is obvious an update is in flight even though the old
  curve is still visible, matching the refresh affordance the rest of the app
  uses (`web/src/ui.ts`, `web/src/styles.css`).
- **The per-graph "refresh bars" button now disappears on the long-range value
  graphs (1M/1Y/All) as intended.** The button is only meaningful for the live
  1D/1W windows — the static history slices have no bars to re-pull — and the
  JS already set its `hidden` attribute when a history range was selected. But
  the `.chart-range-refresh` style declared `display: inline-flex`, which (equal
  specificity, author sheet last) overrode the user-agent `[hidden]
  { display: none }` rule, so the button stayed visible on every range. A
  higher-specificity `.chart-range-refresh[hidden]` rule now re-asserts the hide
  so the attribute is honoured. The 1D/1W graphs' NAV handling (NAV funds ride
  flat in the 1D base; the 1W curve re-marks them from accumulated daily-NAV
  bars) and growth-rate headlines (1D from the previous-close reference, 1W from
  the first plotted point) were reviewed alongside this and confirmed correct.

## [5.0.0] — 2026-06-30

### Added

- **The live-web companion gains an "Activity" (transactions) tab — the raw
  ledger, now browsable on your phone.** A new fifth section sits between Risk
  and Calculator in the tab bar and renders the export's transaction ledger as a
  searchable, type-filterable, month-grouped list of buys, sells, dividends, and
  cash movements. Each row shows the signed net cash flow in your currently
  selected currency (EUR/USD) at *that trade's own* exchange rate, so the figures
  reconcile with the desktop ledger rather than being re-valued at today's spot.
  Auto-generated settlement sweeps are hidden, mirroring the desktop view
  (`web/src/transactions.ts`, `web/src/ui.ts`, `web/src/types.ts`,
  `web/src/compute.ts`).
- **The Activity tab is opt-out.** An export may legitimately omit the ledger,
  so the tab can be hidden from **Settings → Activity → Transactions tab**, and
  it shows a clear "not included in this export" note when the ledger is absent
  (`web/src/app.ts`, `web/src/ui.ts`). It is mobile-first like the rest of the
  companion: a fixed bottom-nav entry within thumb reach on phones, reflowing to
  the top tab strip on desktop, with the month header parked below the sticky
  topbar (`web/src/styles.css`).

### Changed

- **Bumped to v5.0.0** to mark the Activity tab as the headline of a new major
  line of the live-web companion. The desktop app, the `web/` companion
  (`web/package.json`), and `uv.lock` move in lock-step as always, and the
  READMEs' status headers now read v5.0.
## [4.22.0] — 2026-06-30

### Changed

- **Graph unification — the live 1D and 1W portfolio graphs now share one
  intraday-window builder, killing the long-standing 1D-vs-1W divergence**
  (`docs/graph-unification-plan.md`). For a long time the same recent period
  looked smooth on 1D but spiky/sawtooth on 1W, settled days subtly reshaped
  overnight, and the trailing tip ticked *up* on 1D while ticking *down* on 1W —
  all because 1D and 1W were two different code paths (dense intraday bars vs. one
  coarse daily close per day, then a second lower-resolution "blob" source merged
  back in). This release begins the Main track (Group 1 — Foundation):
  - The live **1W** curve is now drawn from the **same dense 5-minute intraday
    bars** as 1D over the trailing-session window, instead of one daily close per
    session — so the today-slice of 1W is *identical* to the 1D graph, not merely
    similar. Cost is unchanged: Twelve Data bills one credit per symbol per request
    regardless of bar count, so a dense 5-day week costs the same as a single day.
  - The **web⇄blob market-sleeve merge** is **removed from the live path** (it was
    the source of the sawtooth and the trailing-tip mismatch — it unioned web
    5-minute points with blob 30-minute points whenever they agreed within
    tolerance). The blob is kept only as a springboard / offline fallback, never a
    live merge source. The 1W tail now uses the same close-cap as 1D.
  - The 1W **FX leg rides the same intraday pipe** (5-minute EUR/USD), and the live
    EUR/USD mark is now timed to the **quote's own reported price time** rather than
    the moment we happened to poll — so the EUR and USD lines diverge at the right
    instants instead of being mis-stamped to the pull clock.
  - **Main track (Group 2 — Unify fetch & store):** the windowed 5-minute market
    bars the 1W pull fetches are now persisted into the **shared per-day session
    store** — the same `YYYY-MM-DD` caches the 1D graph writes — split by trading
    day and clamped to each regular session, instead of living only in a parallel
    weekly cache. The 1W body therefore reconstructs from the *identical* per-day
    intraday bars as 1D (the today-slice of 1W equals the 1D graph by construction,
    not merely similar), and a day either timeframe freshens enriches the other for
    free. The store stays canonical **USD**; the EUR line remains a per-instant FX
    re-mark on top, never a flat rescale.
  - **Main track (Group 3 — Orchestrator):** the single data-pull brain
    (`web/src/freshness.ts` + `web/src/data-orchestrator.ts`) is unified to match the
    one-pipeline graph model. The separate 1D-session and 1W-week bar legs collapse
    into **one window-sized `bars` leg** measured in trading sessions (the `dayBars` /
    `weekBars` booleans survive only as derived projections of that window, so a 1W
    pull is simply a wider 1D pull). The two stale tiers (`heavily-outdated` +
    `minorly-outdated`) collapse into a single **`outdated`** verdict that pulls one
    bars leg over the window of size needed (`relatively-fresh` / `fresh` stay the
    quote-cadence tiers). The market-hours bar gate switches from the rigid `:00`
    **clock-hour** cadence to a rolling **30-minute bar-staleness** promotion — the
    first bar fires once the session has been open past its 30-minute warm-up (no
    settled bar exists before that), then again whenever the last bar is over half an
    hour old — and, on a scheduled (auto /
    startup) round only, because each bar's newest point doubles as the quote, that
    bar round now **subsumes the quote leg** instead of paying for both (a steady
    ~5 quote rounds : 1 bar round cadence); manual taps never promote or suppress.
    The old targeted week-bar backfill is absorbed by the windowed pull and kept only
    as a small bounded safety net for freshly added holdings. No
    user-visible behaviour changes; the brain just makes fewer, better-deduplicated
    decisions and never decides 1D and 1W bars on two different clocks.
  - **Web-UI track (O4 — split the manual controls):** the manual refresh is now
    two distinct controls instead of one overloaded button. The **global Refresh
    button is a pure *quote* round** — "the freshest live price on demand" — and no
    longer re-pulls 1D/1W bars or triggers the 30-minute bar promotion (that stays
    an auto/startup concern). Alongside it, a **per-graph "refresh bars" button sits
    beside each live window**: a **1D** tap re-pulls just **today's session**, a
    **1W** tap re-pulls the **full ~5-session week**, each scoped to exactly the
    in-view timeframe so the cost is explicit (the tooltip says so) and a 1D redraw
    stays cheap. The per-graph re-pull is **bars-only** — it feeds the headline via
    the existing `primeQuotesFromGraphBars` pipeline, so it refreshes price as a
    side effect without paying for a second quote round. The button only appears on
    the re-pullable live 1D/1W windows; the static history slices (1M/1Y/All) have
    nothing to re-fetch and show no button.
  - **Python track (Group C8 — desktop parity at 5-minute density):** the desktop
    app's two divergent graph builders ("1 Day" at 15-minute, "1 Week" at
    30-minute) collapse into **one range-parameterized intraday builder at 5-minute
    density** sharing a single per-session reconstruction core
    (`services/intraday_snapshots_service.py` `_reconstruct_session_samples`;
    `RECONSTRUCT_INTERVAL == WEEK_INTERVAL == "5m"`). `_overview_query.py` gains
    `build_window_value_series` (`sessions <= 1` = Day window, `sessions > 1` = Week
    window), and `build_intraday_value_series` / `build_week_value_series` become
    thin wrappers over it — so, exactly as on the web side, the desktop today-slice
    of 1W now equals the standalone 1D curve and Python graph density matches the
    web companion. The blob export backbone (`live_graphs.py`, `GRID_DEFAULT="30m"`,
    bounded by `MAX_BACKBONE_CELLS`) is deliberately left unchanged. The store stays
    canonical **USD**; the EUR line remains a per-instant FX re-mark, never a flat
    rescale.

## [4.21.16] — 2026-06-30

### Added

- **Expanded the golden desktop↔web math contract (v5.0 plan B6): the shared
  parity-vector fixture now covers the projection annuity and far more return-
  function edge cases (16 → 39 vectors).** `tools/gen_parity_vectors.py` is the
  single source of truth that dumps canonical input→output vectors from the
  authoritative Python domain functions; `tests/parity/vectors.json` is the
  committed artefact (kept fresh by `tests/parity/test_vectors_fresh.py`) and
  `web/test/returns.parity.test.ts` proves the TypeScript port reproduces it
  within tolerance, so the phone can never silently drift from the desktop — the
  divergence B6 warns about is now caught at PR time. New coverage:
  - **Projection annuity.** The web `projectForward` (`web/src/phase4.ts`) now has
    a row-by-row golden lock against the desktop `project`
    (`ui/pages/_projection_query.py`) — starting value, cumulative contribution
    and every scenario column per year — across ordinary, empty-start,
    no-contribution (USD scale), single-year and zero-year horizons. This is the
    calculator B6 explicitly names ("so the web calculator agrees with the
    desktop one") and it was previously unguarded.
  - **Return-function edge cases.** Concentrated on the highest-risk paths: the
    `float ** float` annualisation legs (`cagr`, `annualize_return`,
    `total_growth_pct_compounded`) where `Decimal.js` and Python could diverge on
    `libm pow`; the real-valued-domain guards that must return `null`/`None`
    identically (negative end value, base ≤ 0, non-positive horizon); genuine
    loss / underwater / total-wipeout sign cases; an XIRR ledger with a mid-life
    withdrawal; and USD-scale magnitudes (USD is the canonical backend currency)
    to confirm no precision drift at realistic portfolio size.

  No production code changed — this only widens the safety net under the shared
  maths, the foundation the rest of the v5.0 B-workstream (and the O1 end-to-end
  trust test) builds on.

## [4.21.15] — 2026-06-30

### Fixed

- **The Overview currency box's "Currency effect" / "Investing power" panel now
  agrees with the headline "Today" stat on a regular weekday after the close.**
  While the US market is shut the card's "Today" rate stat is anchored to the
  session **open** ("since last open"), but the money panel below it stayed
  anchored to the settled **previous close** — so the two measured different
  windows and could disagree in scale, and even in sign (the panel could read a
  large positive currency effect while the headline showed a small move the other
  way). Because the settled previous close sits ~at the session close, the frozen
  "Market hours" split leg also collapsed to a near-zero prior-close→close residual
  instead of the real last-session open→close move. The existing v4.16.2 fix
  already re-anchored to the session open, but only for the frozen-weekend and
  weekend-spill-over regimes; the everyday weekday post-close / pre-open case was
  left out. The re-anchoring now covers **every market-closed session view**, so
  the panel total matches the headline and the market-hours leg shows the genuine
  session move. Mirrored in the desktop app (`overview.py`) and the web companion
  (`ui.ts`).



### Fixed

- **`positions_service` no longer treats today's ET trading day as a historical
  date when the server clock is UTC.** `is_historical` was compared against
  `date.today()` (the UTC calendar date) while `as_of` was derived from
  `market_hours.exchange_today()` (the New-York ET date). Around midnight UTC the
  two disagree — the ET session date is still yesterday — so `is_historical` was
  `True` for the *current* day, triggering the forward-filled `closes_as_of` path
  instead of `latest_closes`. Any price seeded for the UTC calendar date was not
  found, collapsing `current_value_native` to zero and producing a `-100 %` total
  growth and a wildly negative `capital_gain_native` in the overview read-model.
  The comparison now uses `market_hours.exchange_today()` on both sides so the
  clocks are consistent.

- **A manual refresh is now gated only by relevance, never by freshness.** A tap
  of the Refresh button flows through the single data orchestrator (and its
  provider fan-out / deferral) the same as before, but a symbol being "fresh"
  could previously land the round on the `fresh` tier and strip the quote/NAV
  legs before the per-symbol skip ever ran — so a deliberate tap pulled nothing.
  The orchestrator now forces the legs that can actually have moved on for a
  manual tap, regardless of the graded tier: **market symbols while the market is
  open**, **NAVs only post-close until the day's NAV arrives**, and **every symbol
  once the close is in hand**. The executor's existing per-symbol skip still has
  the final say (so a tap with everything already settled spends nothing), and the
  only thing that can stop a tap is the short double-click cooldown. A manual tap
  therefore reliably "pulls up" and expands an automatic update instead of being
  swallowed by a fresh cache.
- **Auto-updates pull the day's NAVs the instant the market closes.** Previously a
  fresh quote book kept a closed-market auto tick on the `fresh` tier, so the NAV
  leg did not fire until the data aged past one auto-interval. The orchestrator now
  raises the NAV leg the moment the market is shut with today's NAV still awaited,
  self-clearing once the NAV lands.

### Fixed

- **The "1 Week" graph now re-pulls a day that is too *spaced out*, not just one
  with too few points.** The week coverage check already re-fetched a finished
  session that fell below the point-count floor or whose first→last reach spanned
  too little of the day, but it could not see an *internal hole*: a missing
  morning (a late first sample with a still-wide overall span) or a midday stall
  where live captures stopped and later resumed left a flat straight line across
  the gap yet still passed both tests. Such a day is now judged uncovered when any
  hole — between the session open and the first sample, or between two consecutive
  samples — reaches an hour or more (at the 30-minute sourcing grid that means at
  least one bar is missing), so it is re-pulled to supplement the gap. This
  mirrors the "1 Day" curve's existing internal-gap guard, which already re-pulls
  on holes wider than 45 minutes.

## [4.21.12] — 2026-06-29

### Fixed

- **Back-to-back auto-update bursts after the device wakes are coalesced and the
  stalled-round duplication is gone.** Investigating the 5 pm window in polling
  log 44 showed an auto-update round that started before the device slept, froze
  for ~59 minutes, then completed as if fresh the instant the app woke — while a
  resumed warm-up, the unlock session-start warm-up, and a forced kickoff all
  re-fetched the same book within seconds, exhausting the per-minute free-tier
  budget and forcing the "real" pull to defer every symbol. As a result:
  - A round that has been in flight longer than the configured auto-update
    interval (threshold `max(90s, interval × 3)`) is now abandoned on the next
    tick instead of resurfacing stale, with a generation guard so the resurrected
    hung round can no longer clobber the fresh one's state, verdict, or schedule.
  - Locking the device / backgrounding the tab now **always aborts** the in-flight
    update round (auto *and* manual), via both `visibilitychange` and `pagehide`,
    so a round can never freeze across a lock and "complete" hour-old work as
    fresh on the next wake.
  - Wake triggers (visibility / pageshow / online) are funnelled through a single
    coalescing entry point, so one physical wake no longer fans out three times;
    duplicate fan-outs that re-fetch already-pulled symbols are now flagged in the
    poll trail.
  - A multi-round catch-up burst shows **one** continuous update pill (with an
    "N holdings still filling in" detail) instead of re-triggering the update
    animation every ~2 seconds.
  - Per-holding "updating" countdowns are anchored on the burst's real
    credit-paced delay rather than a flat 60 s assumption, so the timers stop
    being wildly wrong, and the round-complete verdict now names a catch-up burst
    explicitly instead of implying the steady cadence.

## [4.21.11] — 2026-06-29

### Fixed

- **The live coverage caption now reads a plain "updating" with no "(60s)"
  countdown.** The market-open coverage line (e.g. "12/12 live, 4 updating … ")
  appended a parenthetical "(XXs)" queue ETA to the "updating" bucket, but that
  caption never ticks down on its own, so the stale number was misleading. The
  bucket now always renders as a plain "updating" — no seconds and no ellipsis.
  The per-holding "Updating in XXs" countdown and the underlying
  `updatingEtaSeconds` fact are unaffected.

## [4.21.10] — 2026-06-29

### Fixed

- **A NAV fund no longer loses its day-over-day growth the moment the market opens
  on a new session.** Mutual-fund / money-market NAVs publish only once a day, so
  on a Monday open a fund still carries Friday's close while equities have already
  printed Monday's price. The book flags that fund's move "stale" (it is last
  session's move, not today's) — but it was *also* zeroing the fund's own per-row
  figure, so its genuine Thursday→Friday growth suddenly vanished into ~0 every
  session open. The stale **flag** and the per-row move **figure** are now
  decoupled: a lagging holding keeps and shows its real last-session move (greyed,
  "an earlier session's move"), while the headline / overall totals still exclude
  its stale price tick — the whole-book "today" number counts only holdings that
  repriced on the freshest session, exactly as before.

## [4.21.9] — 2026-06-29

### Fixed

- **Logging in never parks a holding in the queue while the backup provider still
  has credits — login always serves the data immediately.** The orchestrator had
  regressed so that when Twelve Data was over its per-minute budget (or frozen in a
  cooldown), the post-decrypt login round left the overflow holdings deferred to
  the work-queue — showing "Updating…" — even though Tiingo had credits free to
  fill them instantly. The login fast-track now spills *any* Twelve-Data-deferred
  symbol to Tiingo regardless of sleeve size and even into the fan-out reserve
  (login may use it), so the only thing that ever defers a login pull is Tiingo
  itself running out of fallback credits. This applies to the post-decrypt
  reconcile loop too, so a blob surprise (a newly-bought holding the prefetch never
  knew about) is priced on Tiingo at once instead of waiting on the next Twelve
  Data minute. Steady-state auto rounds are unchanged: they keep the >16-symbol
  efficiency-spill threshold and the reserve.

## [4.21.8] — 2026-06-29

### Fixed

- **The deferred-holding countdown now reads "Updating in XXs" and the coverage
  line says "N updating (XXs)" — no more bare numbers or open-ended "…".** A
  queued holding's caption spells the wait out as `Updating in 120s` rather than a
  lone `120`, and the dashboard coverage summary swaps the vague `5 updating…` for
  a concrete `5 updating (90s)` (the soonest deferred holding's queue ETA, sharing
  the same cadence as the per-row countdown). When no ETA is known it reads a plain
  `updating` — never a trailing "…".
- **An auto-update round now paints an honest "updating vs. still-queued" split, so
  the symbols deferred from last time are shown being pulled first instead of
  appearing to be bumped to another round.** The round used to flash *every* stale
  symbol as "Updating" the instant it began — including the budget overflow — which
  then snapped back to "queued", making it look as if the round did its own symbols
  and re-deferred the carried-over ones even when there was budget for them. The
  fetch layer already prioritised the deferred-from-last (forced) symbols
  correctly; now the animation tells the truth too: `loadQuotes` reports its
  budget-resolved plan (`onPlan`) the moment it is fixed — forced/deferred-from-last
  first — and only those symbols read as "updating", with the genuine overflow
  staying "queued".
- **A transient live FX miss no longer leaves a phantom Twelve Data credit booked,
  so an auto-update round stops starving its own quote budget and needlessly
  deferring symbols there was room for.** When the EUR/USD live leg reserved a
  credit and then failed (a 429/5xx/transport throw) before degrading to today's
  cached spot, the reservation was kept — burning a per-minute credit on a fetch
  that never billed. That phantom credit shrank the same minute's quote budget and
  pushed otherwise-fittable symbols into the deferred queue. `loadEurUsd` now hands
  the reserved credit back on a transient failure (mirroring `loadQuotes`), so the
  freed slot is available to the deferred drain in the same round.
- **The Tiingo EUR/USD backup leg now also refunds its reserved credit on a
  transient failure, so a failed FX backup never burns a slot of the scarce 40/hr
  web Tiingo budget.** The same phantom-credit bug as the primary FX leg lived one
  branch below it: when the Tiingo `/price` fallback reserved its single credit and
  then threw (a 429/5xx/transport reject the provider never billed), the reservation
  was kept before degrading to the cached spot — quietly eating into the much
  tighter Tiingo hourly cap. `loadEurUsd` now hands that credit back on a transient
  Tiingo failure too (mirroring `loadQuotes`, the primary FX leg, and the
  `tiingo-fallback` quote path), keeping the Tiingo ledger truthful.

## [4.21.7] — 2026-06-29

### Fixed

- **The 1W live tooltip now sits at its true time-of-day within today's session,
  on both the web companion and the Python desktop.** The "1 Week" graph packs each
  trading day into an equal-width band, but a still-forming *today* was scaled to its
  own open→`now` span, so the live tip was pinned to the far right of today's band
  from the very first print — out of step with the settled days beside it. Both
  renderers now anchor every band to the window's shared session **open→close** span:
  the live tip starts hard left at the open and slides right as the session wears on,
  matching the scaling of the days displayed before. On the web (`sessionFractions`)
  each point is placed by its fraction of that shared span; on Python
  (`_value_curve_figure`) the x-axis end is reserved at the close time-of-day on the
  latest session's date so today gets a full-width day-plane instead of a narrow
  right-hand sliver.

## [4.21.6] — 2026-06-29

### Fixed

- **The live graph's loading box now matches the graph it stands in for, so it no
  longer nudges the page into a tiny horizontal overflow on desktop.** The
  "Loading live data…" placeholder carried the shared `.note` class's small
  horizontal margin, so the full-width box spilled a few pixels past its wrapper
  and gave the page a faint sideways scroll. The margin is zeroed, and the
  placeholder now *remembers* the chart's last rendered height (persisted per
  chart across reloads) and copies it verbatim — a pixel match for the graph on
  every viewport instead of an aspect-ratio guess that could mis-size.
- **A deferred holding now shows a live seconds countdown to its turn instead of an
  open-ended "…".** When the free-tier per-minute budget parks a holding, its
  status caption counts down — `120`, `119`, `118`, … — to when it is expected to
  update. The estimate is queue-aware: a holding tenth in line waits for the eight
  ahead of it to clear the current round *and* rides the next one (~2 min, not a
  flat one), and a deeper queue fans out across as many rounds as the per-minute
  capacity demands.

## [4.21.5] — 2026-06-29

### Fixed

- **Locked the market-closed FX-freeze contract for the live 1D/1W value graphs
  with a regression test.** Confirmed and pinned the intended behaviour: once the
  US equity session has shut but FX still trades, the **1D** and **1W** curves stay
  put on the **session-close** EUR/USD rate (`graphFx`), while the headline total,
  the per-holding growth rates and the **1M and longer** history graphs keep
  re-marking at the **live** spot. Because the USD leg is FX-free, the 1D graph's
  USD growth equals the overview's "today" USD move by construction; in EUR the two
  diverge once the overnight rate drifts from the close, and reconcile only while
  the rate is unchanged. No behavioural change — the freeze (`graphAnchorFx` /
  `buildModelAnchor`) and live history paths were already correct; this adds a
  `value-graph` test that asserts the USD legs match and the EUR legs part exactly
  as specified, so the invariant cannot silently regress.

## [4.21.4] — 2026-06-29

### Fixed

- **The Python desktop exporter now keeps the same one clock as the web companion —
  New-York exchange time (ET) — completing the both-sides time alignment.** The
  exported `analytics.curve` stamped each daily close on the publisher's *local*
  calendar (`date.today()`), so a desktop run east/west of New York around the date
  roll filed a close under the wrong trading day and the web's ET buckets could not
  line up — souring the value graph and the 1W reconciliation regardless of the web
  fix. The read-model `as_of` (and therefore the equity curve's last day) now
  defaults to the New-York exchange date via a new `market_hours.exchange_today()`
  helper, so every daily close is filed under its NYSE session. The 1W sleeve session
  dates were already ET and are confirmed unchanged.
- **Blob meta schema bumped `1 → 2` (ET curve contract).** The `portfolio.meta.json`
  sidecar's `schema` is the marker the web companion gates on to read legacy
  (publisher-local, `≤ 1`) vs ET (`≥ 2`) curve dates — never a calendar date. The web
  ships before the desktop and its single ingest adapter (`blobCurveDayMs`) is
  forward-tolerant, filing both legacy-local and ET bare dates on the same ET bucket
  grid as web-recorded closes, so no client mis-buckets during the staggered ~3-week
  desktop rollout. A small 1W USD/FX reconciliation offset is expected only while a
  desktop remains on schema ≤ 1; it collapses to ~0 once that desktop ships the ET
  exporter, not before.

## [4.21.3] — 2026-06-29

### Fixed

- **The web companion now keeps one clock — New-York exchange time (ET) — so its
  graphs line up with the desktop instead of sliding ~4–5 hours past them.** Daily
  closes and every day-boundary bucket (1W, 5Y/MAX, value-history, springboard,
  week-repair, freshness) were computed at UTC- or viewer-local midnight, while the
  Python desktop stamps each trading day at 00:00 ET. That mismatch calibrated the
  weekly overlay on points that did not truly coincide and read as a fake ~1% gap,
  and left some backup-provider funds looking "incomplete" forever so they were
  re-pulled on every login. A bare-date daily bar is now stamped at the ET
  trading-day start (matching the desktop's `_session_start_utc` to the
  millisecond), and all internal day bucketing runs on the New-York calendar;
  intraday instants and the display layer are unchanged.
- **Legacy-blob coexistence.** The desktop still publishes `analytics.curve` dates
  the old (publisher-local) way until it ships ET stamping, so the cutover is gated
  on the meta sidecar's `schema` (legacy `≤ 1`, ET `≥ 2`) — never a calendar date —
  and a single adapter at the blob-ingest edge files those dates on the same ET
  bucket as web-recorded closes, so a viewer west of UTC never sees a day split into
  two points. While the desktop remains on the legacy schema a small 1W USD/FX
  reconciliation offset is expected; it is not a regression and is intentionally
  left in place until the desktop ships ET.

## [4.21.2] — 2026-06-29

### Changed

- **The polling log now explains *why* the orchestrator re-pulls graph bars, not
  just that it did.** Login warm-up bars/FX re-fetches now carry a short reason
  codeword: 1W bars show a `short-coverage` tag with the latest stored bar vs the
  settled cutoff, the FX-bar anchor names which anchor is due (`open`/`close`/
  `prevFx`), and the cold-start FX backfill reports how many minutes short of the
  prior close the newest bar lands. This surfaces the case where stored bars are
  re-pulled because they don't *reach* the required close timestamp — bars that
  re-fetching can't advance — which was previously silent.

## [4.21.1] — 2026-06-29

### Fixed

- **The web companion's "jumpstart" auto-refresh now reports when it fires.**
  After a refresh round that pulls nothing because every held quote/FX value is
  still fresh, the scheduler brings the next automatic update forward to land
  exactly when the *oldest* value ages out (rather than waiting a full interval).
  This shortening previously ran silently, so a regression that once collapsed it
  toward ~0 — the old non-stop-update bug — and a jumpstart never firing both
  looked identical in the trail. It now logs the brought-forward delay to the
  schedule log, confirming the burst floor that keeps it from spinning hot, so the
  cadence is visible and verifiable.

## [4.21.0] — 2026-06-29

### Changed

- **The web companion's Settings screen is now organised and far less
  cluttered.** Returning users see most controls folded into collapsible
  groups — *Data source*, *Appearance*, *Security*, *Backup* and *Graphs* — so
  the screen opens compact and you expand only what you need; first-run setup
  stays flat so the data-source fields are immediately visible. The app version
  is pulled out of the body and pinned to the bottom of the screen as a quiet
  footer (with the desktop footer ordering fixed) instead of competing for space
  with the settings themselves, keeping the mobile-first layout clean.

## [4.20.10] — 2026-06-29

### Fixed

- **Web data-fixing / reconciliation messages now go to the data-loading log.**
  Curve reconciliation and other data-repair notes (e.g. the 1W blob↔web merge
  and NAV-collapse repairs) are reconciliations against already-loaded data, not
  live pulls, so they are routed through `recordReconciliation` into the
  data-loading log instead of leaking into other polling streams — keeping the
  log coherent and making the 1W merge outcome discoverable. Strengthened the 1W
  NAV-collapse repair-log test assertion accordingly.

## [4.20.9] — 2026-06-29

### Added

- **The 1D, 1W and long-range value graphs now follow the exported per-day money-market balance instead of carrying today's balance flat across the whole window.** Money-market / settlement funds (VMFXX, SPAXX …) pin a constant $1.00 NAV, so their value moves only with the share count — which deposits and dividends change, sometimes while the market is shut. The whole-book base now **steps on the day a flow landed** using the export's `mm_value_native` series (aggregated across funds, USD booked / EUR derived at each point's own FX), so historical days are no longer lifted to today's higher balance. Covered by new tests in `web/test/timeseries.test.ts` and `web/test/market-sleeve.test.ts`.

### Fixed

- **Money-market growth/XIRR no longer reads negative on the web companion for a dividends-only fund.** Settlement / money-market funds (VMFXX, SPAXX …) are USD-native and pin a constant $1.00 NAV, so a fund that only ever received dividends — with no drawdowns — must show a small *positive* return. Older export blobs omitted the per-flow USD cashflow legs and the USD cost basis, so the USD figure silently fell back to the FX-negative EUR one and showed a misleading negative growth/XIRR despite no losses. The web now backfills the USD cost basis and per-flow USD legs natively from the booked USD (par, FX-free) for money-market holdings, so USD growth/XIRR computes correctly positive while EUR stays FX-derived. Confirmed both wallets handle reinvested money-market dividends as gain (cost excludes the reinvest), and the Python retained-cash guard still excludes dividends swept into a money-market account from portfolio XIRR. Covered by new web `compute.test.ts` cases (dividends-only and a par-MM no-sell `value ≥ cost ⇒ growth ≥ 0` invariant) and a Python `test_overview_query.py` test.

## [4.20.8] — 2026-06-29

### Fixed

- **Editing the ledger now actually rebuilds the affected history.** Cached
  daily portfolio closes power `/monthly`, `/yearly` and the equity curve, but
  nothing dropped them when a *past-dated* transaction was imported, added,
  edited, or deleted — so a late import or correction left those periods showing
  stale, pre-edit numbers until the whole cache happened to be cleared. Every
  ledger mutation now calls `snapshots_service.invalidate_for_trade_dates`, which
  drops every cached daily close on/after the earliest affected past trade date
  so that window recomputes lazily on next read; same-day-only entries are
  skipped because today is always recomputed live. Wired into the importer batch
  insert and the manual add/edit/delete paths (edits cover both the old and new
  trade date in case the date moved), with covering tests in
  `tests/services/test_snapshots_service.py` and `test_importer_service.py`.
- **The web companion now flags "history revised" instead of silently
  overwriting late-import corrections.** The exporter emits a cheap per-day
  `history_fingerprint` (count, last date, short digest), and on each sync the
  companion compares the incoming blob's daily curve against its own persisted
  closes — when a previously-stored day's whole-book value is rewritten (a late
  desktop import / correction), a polling-log `blob` note records exactly which
  days changed and by how much, so revised history is discoverable when
  debugging rather than vanishing. Adds `diffBlobHistory` + covering tests.

## [4.20.7] — 2026-06-29

### Changed

- **Settings "Regenerate 1D / 1W graph" now wipes the curve completely before
  re-pulling, so any latent corrupt data is dropped rather than spliced back in.**
  Previously the 1W regenerate only deleted the daily-close sleeve
  (`1W-daily`), leaving each rolling-week day's dense `YYYY-MM-DD` bars in the
  store — so a single bad day survived because "1D fills 1W" re-enriched the
  curve from it. Both regenerators now clear *every* store key feeding their
  range (1D: today's session; 1W: the sleeve **and** every day in the window) so
  the curve rebuilds from the truly-empty slate a brand-new login starts from,
  blob-springboard first. Adds `regenerateStoreKeys` + covering tests.

## [4.20.6] — 2026-06-29

### Fixed

- **The 1W value graph no longer dips at its final dot (PR #249/#252 follow-up).**
  Pinning only the very last point still left a stale, coarse blob market-sleeve
  sample as the *penultimate* point — a near-vertical nosedive notch right before
  the live tip that 1D (dense web bars, no blob) never shows, for both EUR and
  USD. `pinMergedTipToWebTip` now hands the entire trailing edge to the dense
  web/1D tail (its last bar through the tip), dropping any blob sample inside the
  final segment. Adds covering tests in `web/test/market-sleeve.test.ts`.

## [4.20.5] — 2026-06-28

### Fixed

- **Daily per-holding moves now use the same whole-book two-date convention as the headline in both desktop and web.** Lagging NAV/mutual-fund holdings are forward-filled when a fresher peer has printed, so their stale price tick is dropped and only the appropriate FX revaluation remains; money-market rows still show dashes.
- **The web companion now keeps EUR/USD frozen while forex is closed, even for forced refreshes.** This matches the desktop rule: live spot while the forex market is open, then the last settled close once it shuts.

## [4.20.4] — 2026-06-28

### Fixed

- **The 1W value graph no longer dips at its trailing edge.** The merged
  intraday/historical 1W curve used to end on the historical close, which lagged
  behind the live market and produced a spurious end-of-curve dip. The 1W
  curve's trailing edge is now pinned to the trusted web/1D live tip so the most
  recent point matches the current intraday value. Adds covering tests in
  `web/test/market-sleeve.test.ts`. Merges `main` (4.20.3) conflict-free.

## [4.20.3] — 2026-06-28

### Fixed

- **The 1D graph's "Prev close" reference line is now a stable, session-constant
  anchor.** The dashed previous-close baseline used to wobble during the session
  because it was re-derived from the live overlay's shifting FX, so the EUR line
  could appear to cross its own opening anchor even when nothing changed. It is
  now pinned to the session-close FX (`graphAnchorFx`) for the duration of the
  trading day, so the reference line stays put and the 1D curve reads against a
  fixed prior-close datum. Adds `web/src/session-fx.ts` and covering tests.

## [4.20.2] — 2026-06-28

### Fixed

- **The 1D / 1W graphs can now source their per-minute EUR/USD overlay from a
  budget-gated Tiingo *secondary* when the keyless yfinance intraday feed serves
  nothing — including over the weekend.** The graphs reprice each USD-booked
  holding at the *actual* EUR/USD rate struck each minute (so the EUR line
  genuinely diverges from the FX-free USD line). That overlay was sourced solely
  from yfinance's intraday `EURUSD=X`; on a yfinance FX outage the curve silently
  collapsed to the day's single settled rate. yfinance is still always tried
  first, but when it returns nothing the reconstruction now falls back to Tiingo's
  per-pair FX *prices* endpoint (`fetch_fx_intraday`) for the last market day's
  settled intraday bars. Crucially this is a **historical** pull (an explicit
  past-session date window), never a live weekend "projection", so — unlike the
  live spot, which both providers still refuse to poll while the spot-FX market is
  shut — it is valid even on Saturday/Sunday, when the 1D graph still shows
  Friday's session. The fallback is token-gated (a vanilla install never touches
  Tiingo) and charged against the shared desktop Tiingo budget, so a sustained
  yfinance FX outage can't burn the cap.

## [4.20.1] — 2026-06-28

### Fixed

- **The currency panel now treats the spot-FX weekend close as a *pause*, so
  Friday's session stays the previous session when forex reopens Sunday evening.**
  Previously, the moment spot FX reopened (Sun 17:00 ET) the box collapsed the
  Sunday-evening-through-Monday-open "weekend spill-over" into a single overnight
  drift "since Friday" — the whole Friday market-hours leg (and the "Since close"
  third stat) simply *disappeared*. Since the weekend close is just a pause, that
  was wrong: Friday remains the previous session until the next US session opens.
  The spill-over is now a full **session view**, identical to the frozen Friday
  weekend but with the rate live again — the two-leg split keeps Friday's
  market-hours leg ("last") with the live overnight drift since its close on top,
  the "Since close" stat returns, and the currency-effect / investing-power panels
  re-anchor to Friday's session **open** (matching the box's "since last open") so
  the totals never disagree in sign with the headline. The single-overnight collapse
  is now reserved for a genuine US-only market holiday (e.g. 4th of July, FX still
  trading). Mirrored on web and Python (`web/src/ui.ts`,
  `src/investment_dashboard/ui/pages/overview.py`).

## [4.20.0] — 2026-06-28

### Added

- **The web companion's Settings now offers a "Test price service" probe that
  checks Twelve Data reachability without silently burning your free-tier
  budget.** The probe (`web/src/probe.ts`) is budget-gated against the rolling
  per-minute / per-day credit log, surfaces an explicit over-limit override for
  when you knowingly want to spend a credit anyway, and meters every credit it
  spends back into the shared credit ledger so the auto-refresh economy stays
  honest (`web/src/app.ts`, `web/src/cache.ts`, `web/src/styles.css`,
  `web/README.md`).

### Fixed

- **A price-service outage no longer pins the web companion in a non-stop
  update loop.** When Twelve Data becomes unreachable the app now backs off,
  persists a long-term deferred-symbol queue across reloads
  (`web/src/deferred-queue.ts`), and records *why* the service was deemed
  unreachable (`web/src/unreachable.ts`) so the UI can explain the degradation
  instead of hammering a dead endpoint.

## [4.19.2] — 2026-06-28

### Fixed

- **A freshly-fetched money-market NAV no longer strands every equity's daily
  move as "stale" and wipes the Top-movers band on the web companion.** A
  par-NAV money-market fund (e.g. VMFXX) re-marks to its own "today" whenever it
  is re-fetched — it does not care whether the *stock* market is open — so a quote
  pulled after-hours, over a weekend, or on a holiday carried a value-date newer
  than every equity's genuine last-session move. That row defined the freshness
  basis (`latestPriceDate` in `web/src/compute.ts`), which then flagged the real
  equity moves `todayMoveIsStale` and collapsed the prev-value/move math, leaving
  the Top-movers band empty. The freshness basis now ignores money-market
  holdings — which never carry a today's move and so have no business dating it —
  guarding the symptom at its source rather than only in `buildMovers`
  (`web/src/compute.ts`).

## [4.19.1] — 2026-06-28

### Fixed

- **The desktop no longer sources a "live" EUR/USD spot while the spot-FX
  (forex) market is closed — a weekend quote is an indicative *projection*, not a
  live traded price, so it never overlays as "today's" live rate.** Previously
  the live-spot refresh polled yfinance's `EURUSD=X` (and the Tiingo FX backup) on
  every tick regardless of the forex clock; over the weekend close (Friday 17:00 →
  Sunday 17:00 ET) any reading a feed still returned could slide the EUR view on a
  rate that never actually printed. `fx_service.refresh_live_spot` now short-
  circuits while `market_hours.is_forex_market_open` is `False`: no provider is
  polled and the last genuine in-session spot is left in place as the frozen
  Friday close (it stops overlaying as *today's* mark on its own once the calendar
  rolls past its observation day). As a result the **1M and longer** value graphs
  — which legitimately re-mark at the live after-hours spot — only ever see an
  open-market rate, and the **1D / 1W** live tip continues to stop at the session
  close and freeze to that session's settled FX (unchanged `freeze_after_hours`
  behaviour). Mirrors the web companion's forex-hours gating.

## [4.19.0] — 2026-06-28

### Changed

- **Desktop Tiingo is now a strict, budgeted, and visible last resort instead of
  a fallback in name only.** Its caps are no longer hardcoded with a misleading
  rolling-hour window, its usage is no longer invisible, FX is no longer routed
  to it while the market is closed, and a `429` now actually stops further calls:
  - **Configurable caps with correct reset windows.** The hourly and daily caps
    are persisted config (`tiingo_hourly_cap` / `tiingo_daily_cap` in
    `app_config`; defaults 10/hr · 200/day) and are bound onto the budget on load
    so every gate honours them. The hourly bucket now resets on the **wall-clock
    hour (`:00`)** rather than a rolling 60-minute window, matching how Tiingo
    itself resets; the daily bucket still resets at midnight ET.
  - **Settings visibility.** A new budget panel shows live `hour_used/cap` and
    `day_used/cap`, "limit reached" badges, reset-timing captions, an editable
    caps form, and a timestamped `429` notice.
  - **FX no longer falsely routed.** `fx_service.refresh_live_spot` only escalates
    to the Tiingo live-FX backup when the forex market is actually open; while it
    is closed there is no live quote to fetch, so the settled ECB rate stands and
    no call is spent. yfinance remains the primary source throughout.
  - **`429` backstop.** An HTTP `429` from Tiingo pins `hour_used` to the cap and
    stamps `rate_limited_at`, so the quota is treated as spent (regardless of the
    local counter) until the next `:00` — wired into both the price path and the
    FX paths.

## [4.18.1] — 2026-06-28

### Changed

- **The Overview "Top movers" band is tidier and uses the full width.** The
  basis date (e.g. "last close · 26 Jun") now rides on the headline row itself,
  right-aligned beside the title at the same height, instead of sitting on a
  separate line below it. The band's headline was renamed from "Today's movers"
  to **"Top movers"** (it reflects the freshest settled session, which is not
  always *today*), and the winners/losers blocks now line up side to side as a
  single full-width row on a wider range of desktop widths (the four-up layout
  kicks in from 768px rather than 1024px), using the whole band.

## [4.18.0] — 2026-06-28

### Added

- **The desktop now stamps the EUR/USD rate with an honest "as of …" /
  "EOD FX" provenance — and the live capture time when it is live — matching the
  web companion for transparency and correctness.** The Overview "Currency ·
  EUR ↔ USD" box and the Holdings "Current FX" tile previously showed a bare rate
  with no indication of *which day's* (or minute's) FX it was: a settled
  end-of-day ECB reference rate looked identical to a fresh live spot. A new
  `fx_service.eur_quote_as_of` resolves the displayed rate's provenance — a
  today-dated live intraday spot vs the forward-filled ECB end-of-day fixing — and
  the live spot now carries its capture instant (`LiveSpot.observed_at`). The FX
  box stamps **"as of HH:MM"** on the viewer's clock for a live reading (just like
  the web), **"as of <date>"** plus an explicit **"EOD FX"** tag for the settled
  end-of-day rate; the Holdings tile mirrors this in a compact line
  (`src/investment_dashboard/services/fx_service.py`,
  `src/investment_dashboard/ui/pages/overview.py`,
  `src/investment_dashboard/ui/pages/holdings.py`,
  `src/investment_dashboard/ui/style.py`).

## [4.17.0] — 2026-06-28

### Fixed

- **The live "1 Day" / "1 Week" graphs now keep trying to fill themselves to
  their coverage target on *every* auto-update — whether or not the US market is
  open — and a graph that still can't be completed is flagged in Data Health.**
  Previously the per-tick refresh only *appended* a live point while the market
  traded; the gap-filling backfill ran only at startup, so a graph that came up
  short (a blank start, a stalled feed, or a partial fetch) stayed gappy until the
  next restart. Each auto-update now runs a cache-first backfill
  (`intraday_snapshots_service.backfill_graphs`): the "1 Day" curve re-pulls its
  15-minute grid while under-covered, and the "1 Week" sleeve re-attempts its
  uncovered sessions (force-pulling past the once-per-anchor render guard) so an
  under-filled day is topped up rather than frozen. When a finished session still
  can't reach its target — usually because the price feed has no intraday history
  for that day — the new **"Intraday graph coverage"** Data Health probe surfaces
  it as a warning instead of silently drawing a short curve
  (`investment_dashboard/services/intraday_snapshots_service.py`,
  `investment_dashboard/services/auto_refresh.py`,
  `investment_dashboard/services/diagnostics_service.py`).

## [4.16.4] — 2026-06-28

### Fixed

- **The Overview's "Today" KPI card no longer sprawls or wraps awkwardly — the
  Vs Market verdict, the card layout, and the movers badges are all tightened
  into a compact, single-screen block.** The "Beating/Trailing the market"
  verdict headline could wrap onto two lines and the day's movers badges spilled
  into the card flow, pushing content around and wasting vertical space. The fix
  keeps the verdict on a single line via a compact word-headline variant
  (`.inv-kpi-verdict`: clamped font size, `white-space: nowrap`), tightens the
  "Today" KPI card layout, and lifts the mover badges out of the card flow while
  making the **Today's movers** list collapsible so it no longer crowds the
  Overview (`src/investment_dashboard/ui/pages/overview.py`,
  `src/investment_dashboard/ui/components/kpi_card.py`,
  `src/investment_dashboard/ui/style.py`,
  `src/investment_dashboard/services/daily_growth_view.py`). The all-time
  (Yearly) growth chart now also plots **both EUR and USD** lines so the two
  currencies genuinely diverge instead of showing a single rescaled curve
  (`src/investment_dashboard/ui/pages/yearly.py`).

## [4.16.3] — 2026-06-28

### Fixed

- **The currency panel no longer mislabels the frozen-weekend EUR/USD rate as a
  live, "LIVE" overnight reading — and its total no longer disagrees in sign with
  the headline.** Spot FX trades ~24/5, so over a US weekend the rate is paused at
  Friday's 16:00-ET close while the rest of the UI still treated it as live: the
  diverging market-hours/overnight split tagged the leading leg **"LIVE"** on a
  Saturday, the rate stamp showed no honest "as of" at all, and the panel total
  spanned Thursday→now so it could read *negative* while the headline's
  "since last open" read positive. The fix teaches the FX box the
  **weekend-overnight** and **weekend spill-over** regimes (`isWeekendOvernight`,
  `fxBoxRegime`): the leading leg now reads **"paused"** on a shut market, the
  frozen rate falls back to Friday's settled session-close instant for an honest
  "as of" date, and the effect is re-anchored — to the session **open** on a
  frozen weekend (matching "since last open") and to the last session's **close**
  during the Sunday-evening spill-over (the genuine **"since Friday"** baseline,
  also named consistently across the EUR and USD panels). The FX backfill window
  reaches back the extra session so that Friday-close baseline is co-fetched in a
  single request rather than missed (`web/src/ui.ts`, `web/src/market-hours.ts`,
  `web/src/session-fx.ts`, `web/src/format.ts`, `web/src/app.ts`).

## [4.16.2] — 2026-06-28

### Fixed

- **Twelve Data now requests the settled-session FX/price window, not "the most
  recent bars" — closing the weekend data-loss gap the v4.16.1 close-clamp could
  not.** The v4.16.1 fix correctly *clamps* a primed EUR/USD bar to the last
  session's 16:00-ET close, but Twelve Data's Pipe A (`fetchTimeSeries`) was still
  asking for the newest `outputsize` bars **ending now**, with no date bound. Over
  a weekend those bars are all thin post-close indicative prints, so the clamp
  discarded the whole batch and Friday's genuine session was never even
  requested — the Tiingo pipe already bounded its request to the session window,
  but Twelve Data did not, so the two providers behaved differently. The fix
  *shifts* the request window (start **and** end) back to the settled session for
  Twelve Data too: `fetchTimeSeries` now honours `start_date`/`end_date` (threaded
  through `makeTwelveDataBarFetcher`), exactly matching the window the Tiingo pipe
  already received. The provider returns the full open→close session, and the
  client-side close-clamp degrades to a pure safety net instead of the load-bearing
  guard that could starve the curve of in-session data. An intraday end bound is
  widened to end-of-day (Twelve Data reads a date-only bound at 00:00:00) so the
  whole session is captured; daily requests stay date-only
  (`web/src/prices.ts`, `web/src/live-graph.ts`; implements step 0 of
  `docs/tiingo_fx_settled_spot_plan.md` symmetrically across both providers, and
  records the deliberate decision to drop step 7's indicative-bar sanity band).

## [4.16.1] — 2026-06-28

### Fixed

- **The weekend EUR/USD rate no longer masquerades as a live "as of HH:MM" spot.**
  The spot-FX market trades ~24/5, so the provider keeps emitting thin *indicative*
  EUR/USD bars long after Friday's 16:00-ET equity close. `primeEurUsdFromFxBars`
  folded the **newest** such bar back into the live spot cache with no upper time
  bound, stamped at its (Saturday/Sunday) instant — so over a weekend a thin
  indicative print both corrupted the EUR leg of the book and rendered as a
  misleading live clock ("as of 11:30" on a Sunday). The prime now **clamps to the
  last settled session's close** (the FX analogue of the graph's `capAtClose`):
  post-close / weekend bars are ignored, and the surviving Friday-close bar is
  stamped **settled** (no live observation instant) so the UI shows an honest date,
  not a clock. A cached reading's TTL anchor (`at`) is decoupled from its displayed
  observation instant (`observedAt`) so a frozen rate stays fresh enough to value
  the book while still being labelled truthfully, and a previously mis-stamped
  settled rate now **self-heals** from the next correct pull instead of staying
  pinned for the rest of the weekend (`web/src/cache.ts`, `web/src/quotes.ts`,
  `web/src/app.ts`; implements `docs/tiingo_fx_settled_spot_plan.md`).
- **A manual refresh while the FX market is frozen now actually re-pulls EUR/USD.**
  The weekend freeze skipped the wire entirely to save a credit, so a manual
  ("cache-distrust") tap did nothing for FX. A forced tap now re-pulls even while
  the forex weekend close is on, re-confirming the settled close — and because the
  market still has no genuine live spot, the result is folded back as a **settled**
  reading (the provider's settled close, no live instant), never a live clock
  (`web/src/quotes.ts` `loadEurUsd` `force`; `web/src/app.ts` refresh wiring).

### Changed

- **The currency card's frozen-state titles now name the real settled day.** While
  the FX market is frozen at a settled session, the "Today" stat is no longer
  "today": it reads **"Yesterday"** when the settled session was the day before,
  else the **weekday name** ("Friday") once further removed (e.g. Sunday looking
  back at Friday). The currency-effect / investing-power panels likewise switch
  their "since yesterday" title to just **"yesterday"** or **"on Friday"** by time
  distance, so a Sunday view stops mislabelling Friday's frozen figures as today's
  (`web/src/format.ts` `frozenDayLabel`/`frozenSincePhrase`, `web/src/ui.ts`).

## [4.16.0] — 2026-06-28

### Added

- **The long-range (1M–1Y) value-history graph is now reloadable from scratch —
  on an empty device, after a cache wipe, or behind a weeks-stale blob.**
  Previously the long-range line could only fill the gap a stale export left by
  recording each day's whole-book close as the app was opened day after day, so a
  device that had not been opened on the in-between days drew a single straight
  diagonal across the missing span. A new reconstruction path
  (`web/src/long-range.ts`) instead fetches multi-month **daily-close** bars for
  every market holding (plus the matching daily EUR/USD FX) and rebuilds the
  whole-book daily closes with the existing pure reconstruction maths, so the
  chart draws genuine per-day points. It is wired into the Hard-reset path, a new
  **"Regenerate long-range history"** settings button (sibling to Regenerate
  1D/1W), and an opportunistic once-per-session rebuild after the blob applies.
  The blob remains the single source of truth: the reconstruction is built from
  the decrypted blob's holdings and only ever **fills the gap after the blob's
  last export** — it never deletes or overwrites blob-covered history (only the
  blob carries reinvestments and share/holding changes). Every metered request
  flows through the existing reservation budget and per-series back-off (no new
  bypass), and a daily bar bills the same one credit per symbol whatever the
  range, so a worst-case year-long catch-up costs the same as a week.
- **A core-vs-bonus data registry and a data-coverage self-check make the
  "every core value is reloadable" guarantee structural and observable.** A new
  registry (`web/src/data-registry.ts`) declares every device store as `core`
  (prices, FX, 1D, 1W, long-range history — must be reloadable) or `bonus`
  (breadcrumbs/tips — may be lost), and `TimeSeriesStore.clear()` consults it so
  the intent is explicit and any future store must declare its bucket. A pure
  self-check (`web/src/coverage-check.ts`) asserts, for the current
  `(market condition, device freshness, blob presence)`, that each core value
  still has at least one load path (an orchestrator leg, the blob, or a
  reconstruction) and surfaces the verdict in the polling log, so a missing path
  is discoverable rather than silent. It is backed by a test matrix over the
  cross-product of market conditions × freshness tiers (including empty-device and
  first-login-currency-unknown).

### Changed

- **A specific symbol's missing settled weekly (1W) bar can now be back-filled
  during the lighter market-open tiers at login, instead of waiting for a heavy
  reset.** A new targeted overlay (`targetedWeekBackfill` in
  `web/src/freshness.ts`) lets the login warm-up prime a small, capped slice of
  the precise settled-stale 1W set even when the blanket `weekBars` leg is off, so
  a freshly added holding or a one-session gap is filled promptly while the
  reservation budget still bounds the spend (`web/src/app.ts`).

## [4.15.3] — 2026-06-28

### Fixed

- **The hero currency KPI now regenerates its "since yesterday" baseline at the
  worst possible time — a wiped device on a forex-frozen weekend.** The four
  EUR→USD anchors the KPI runs on (live spot, prior-session close, session open,
  session close) all rebuild from on-device FX bars except the prior-session close
  (`prevFx`), which on a cleared device with the live `previousClose` coming back
  `null` had no source — so `todayFxMoveEur` collapsed to zero and the whole panel
  (headline + frozen two-leg split) was dropped. `prevFx` is now derived from the
  **1W FX track** (which already spans the prior session, at zero extra credits)
  and, as a guaranteed belt-and-suspenders path, recovered by a **one-request
  widened FX backfill** that reaches back to the prior trading session
  (Thursday→Friday over a weekend, +1 credit) whenever the baseline is genuinely
  absent — independent of which warm-up legs ran. Whatever is recovered is
  persisted so the next cold start reads it back instantly (the joint FX-KPI plan's
  step 5b; `web/src/app.ts` `prefetchSessionFx` / `barsPrevSessionCloseFx` / the
  `eurUsdPrev` resolution block, `web/src/live-graph.ts` `sessionFxWindow`).

### Changed

- **The currency KPI's scattered per-phase FX-anchor gates are unified behind one
  phase-aware completeness predicate.** `fxAnchorCompleteness` (the joint FX-KPI
  plan's step 6) is now the single choke point that decides, for the current market
  phase, which of the four EUR→USD anchors the device is missing — the session
  open/close *and* the prior-session close baseline — and how far back the one
  consolidated FX backfill must reach (1 session, or 2 to recover `prevFx`). It
  replaces the open/close-only `sessionFxAnchorMissing` (kept as a thin back-compat
  wrapper) plus the separately-handled baseline, so the leg gates can no longer
  drift apart on what "fresh" means in a given phase. The orchestrator's `fxBars`
  leg gate and the backfill window now read from this one decision
  (`web/src/session-fx.ts`, `web/src/app.ts`).

## [4.15.2] — 2026-06-27

### Fixed

- **A rejected (over-quota / failed) live pull no longer leaves phantom credits
  booked against the shared cap.** The local credit ledger is only an optimistic
  guess on a key shared with the desktop app, so `loadQuotes` *reserved* a grant
  up-front; when a call was rejected (a `429`, a `5xx`, or a transport throw) it
  delivered nothing yet the reserved credits stayed booked — so the app could
  "count 40" while the provider still had calls left. A failed call now **refunds
  its reserved-but-unbilled grant in full** (`reservation.release`), keeping the
  ledger truthful, and the Tiingo backup leg refunds the same way
  (`web/src/quotes.ts`, `web/src/tiingo-fallback.ts`).

### Changed

- **A `429` freezes only the provider that said no — per provider, never
  global.** A provider's own `429` is the one hard, authoritative "out of
  credits" signal we get for *that* provider, so the circuit breaker freezes
  *every* call to that provider (whichever caller issued it) until the freeze
  lifts, while leaving the other provider untouched. A call to an over-quota
  provider is therefore rerouted to the other pipe rather than silently lost, and
  only waits when both are frozen — Twelve Data's `429` never stands Tiingo down,
  and vice versa (`web/src/provider-breaker.ts`, `web/src/app.ts`).
- **The data-polling log now states exactly why a provider's budget jumped to
  "full", with the precise spend per call.** Each live pull now reports the exact
  number of HTTP requests that left the device and the credits they actually
  cost (`apiCalls` / `creditsSpent` on the load reports), and a recorded `429`
  returns its resulting freeze (lift time, whether it was already armed, and the
  Twelve Data second-strike escalation) so the log can reconcile *why* the
  credits reached their cap instead of leaving the jump unexplained
  (`web/src/quotes.ts`, `web/src/tiingo-fallback.ts`, `web/src/provider-breaker.ts`,
  `web/src/polling-log.ts`, `web/src/app.ts`).

## [4.15.1] — 2026-06-27

### Fixed

- **The Currency KPI no longer nags "settled EUR/USD close unavailable" all
  weekend.** On a frozen weekend the FX orchestration deliberately stops pulling
  (`forexOpen=false` skips every live/Tiingo leg), so the provider's settled
  previous close stays `null` and no refresh can repopulate it — yet the
  displayed rate genuinely *is* the settled session close, which the currency
  panels already anchor to via `fxEffectPriorFx`. `fxAnchorWarning` fired its
  "best baseline on hand" warning unconditionally on a null previous close,
  contradicting its own documented intent not to nag on a normal frozen weekend.
  It is now suppressed when forex is frozen and a valid session-close anchor is
  in hand, while still flagging genuinely missing data and the forex-open case
  (`web/src/ui.ts`).

### Changed

- **A manual refresh now distrusts the cached FX bars the same way it distrusts
  the spot and the holdings' quotes.** A manual tap re-pulls the session EUR→USD
  bar track the currency KPI / FX view draw on even when the anchor is already in
  hand, so the FX view is supplied with all the data its 1D/1W slices need rather
  than trusting a possibly-stale cached track. The dispatch site still de-dups
  this against an in-round session-bar prime that already grabs the FX track, so
  a tap never double-buys the FX bar (`web/src/data-orchestrator.ts`).

- **EUR/USD bars now double as the live spot, so a redundant FX quote is skipped
  when the bar already carries the rate.** When a 1D/1W EUR/USD bar is re-pulled,
  its newest point already carries the latest available rate. The securities path
  already folds bar tips back into the quote cache (`primeQuotesFromBars`) so
  holdings skip a separate quote; the FX side did not, so the currency KPI still
  requested a separate spot quote. A new `primeEurUsdFromFxBars` (the FX sibling)
  is called at the two sites that freshly fetch the EUR/USD bar track
  (`prefetchGraphBars` FX track, `prefetchSessionFx`): it folds the newest FX bar
  into the live spot cache, moving freshness forward only and preserving the
  cached prior close. When the market is shut `loadEurUsd` freezes on this cache,
  so the bar already bought *becomes* the settled spot; an open-market live spot
  still overrides it (`web/src/app.ts`, `web/src/cache.ts`).

## [4.15.0] — 2026-06-27

### Added

- **Settings refreshes now wait for the next fully-available Twelve Data minute
  window.** The four primary-spending Settings escape hatches — "Force-fetch
  every price now", "Regenerate 1D graph", "Regenerate 1W graph" and "Reset cache
  & re-pull everything" — used to fire instantly, so a tap right after an
  auto-refresh (which had just drained the plentiful 8/min Twelve Data pool)
  spilled the whole pull onto the scarce, hourly-capped Tiingo backup. Each now
  defers into the next moment the primary minute pool is fully replenished (≤60s)
  via the new `twelveDataMinuteReadyDelayMs`, and shows a dismissable countdown
  pop-up ("starting … in N seconds") so the wait is explicit. "Try the backup
  data provider now" is deliberately exempt — it skips the primary entirely, so it
  has no reason to wait the minute out.

### Fixed

- **The Settings "Regenerate 1D/1W graph" no longer double-pulls the curve.**
  `regenerateGraph` returned to the dashboard (`exitSettings` → `renderDashboard`)
  *before* `regenerateGraphNow` wiped and re-pulled the bars, so the on-demand
  render fetched the curve once and the regenerate then wiped and fetched it
  again — paying for the same overlapping symbols twice (the log's `8 Tiingo
  credits` render plus the `12 Tiingo credits` "warm-up"). The wipe + re-pull now
  complete first; the dashboard render afterwards reuses the freshly-stored bars
  (`0 credits`).
- **A regenerate is its own polling-log round with a budget footer.** The
  `Regenerate 1D/1W graph (Settings)…` note now opens a dedicated round in the
  data-polling log (instead of being absorbed into the previous refresh's block,
  where its spend hid behind a pre-regenerate footer), and the flow emits a
  `Round complete (regenerate 1D/1W): …` verdict with the live `N/min · M/day`
  primary budget and `backup …` Tiingo tail — so "did it actually spend credits?"
  is answered explicitly.

### Changed

- **Manual regenerate log lines no longer masquerade as a login warm-up.** A
  user-triggered regenerate now logs as `1D/1W regenerate` (range label) and
  `Regenerate: …` (backfill prefix) rather than the misleading `1D warm-up graph`
  / `Login warm-up: …`. When a backfill primes no quotes because the cached quotes
  are already fresher, the log now reads "quotes already fresher — nothing to
  prime" instead of the alarming bare "primed 0 quote(s)".

## [4.14.6] — 2026-06-27

### Fixed

- **The startup quick-refresh no longer routes the *whole* outdated book through
  the single Tiingo pipe.** On a badly-stale re-open with a valid Twelve Data key
  configured, `planStartupRefresh` used to return a Tiingo-only route whenever the
  spare Tiingo budget covered the entire outdated set (any set larger than the
  Twelve Data per-minute lead, e.g. 9–~35 symbols). That set `viaTiingo: true`,
  which blanked the Twelve Data key for the round and sent every symbol — quotes
  **and** the EUR/USD FX bar that now rides the same pipe (see 4.14.2) — down the
  scarce, hourly-capped Tiingo backup, while a perfectly good free Twelve Data
  minute sat idle. This is the *only* non-button place (other than a genuinely
  missing Twelve Data key or the explicit "Try the backup provider" button) that
  silently collapsed to the single provider. The startup refresh now **always
  leads with the Twelve Data primary and spills only the genuine overflow to
  Tiingo** (the existing `split` route), matching the dual-pipe orchestration the
  data pipeline is built around — instant paint is preserved (a stale book's
  deferred symbols are fallback-eligible in the same round) while the first ~8
  symbols' worth of Tiingo credits are saved every re-open. The dead Tiingo-only
  startup route and its `viaTiingo` dispatch branch were removed.

### Note

- The three Settings → Maintenance actions (**hard refresh**, **clear cache &
  refresh**, **regenerate 1D/1W**) were verified to already use the correct
  dual-pipe orchestration (Twelve Data first, Tiingo overflow) and were *not* the
  source of the single-pipe behaviour; the culprit was the concurrent startup
  quick-refresh fixed above.

## [4.14.5] — 2026-06-27

### Fixed

- **The data-loading (consumption) log no longer flags the weekend's frozen
  EUR/USD rate as missing-perfect data.** The spot-FX market is shut all weekend
  (Fri 17:00 ET → Sun 17:00 ET), so a *live* intraday EUR/USD cannot exist; the
  keyless end-of-day rate is then the best obtainable data, not a degradation.
  The summariser now takes the read instant, and when the FX market is closed it
  reframes the held end-of-day rate as expected — an `info` note that states
  plainly *why* a live spot is impossible and when the market reopens — instead
  of a `warn`/missing-perfect fault that asked for a rate that could never
  arrive. The weekend rate now counts as a perfect read for both the currency
  KPIs and the 1D/1W graph's EUR/USD split (`web/src/consumption-log.ts`).
- **Non-trading days no longer add flat carried-forward steps to the value
  graph.** On a weekend or NYSE holiday the live total is just the last session's
  settled close carried forward, so tacking it onto a non-trading "today" — or
  splicing a non-trading day into the long-range backfill — drew a flat step
  rather than real movement. The curves now end a day or two early at the last
  real session (whose settled close is the correct final price), the device's
  daily-close store skips non-trading dates, and the desktop `build_value_series`
  drops the carried-forward "today" tip to match. The chart simply ends at the
  last market day instead of repeating it (`web/src/ui.ts` `renderValueChart` /
  `spliceDailyBackfill`, `web/src/app.ts`,
  `src/investment_dashboard/ui/pages/_overview_query.py`).

## [4.14.4] — 2026-06-27

### Fixed

- **A big closed-market hard refresh no longer hangs on "Updating…" forever when
  the Tiingo backup is out of credits.** When a refresh was large enough to fan
  its Twelve Data overflow out to Tiingo for efficiency (the >16-symbol "instant"
  rule) but Tiingo had no credits left, the spill still earmarked that overflow
  for a Tiingo leg that could never run: the round ended with a "Tiingo budget
  exhausted" error that rerouted the retry to the next clock hour, and on the
  normal (non-"via backup") route the central safety net never re-pulled those
  symbols on Twelve Data — so a manual cache-distrust re-pull on a settled market
  could spin indefinitely. The efficiency spill is now gated on whether fanning
  out is actually possible: `efficiencySpillEligible` takes the live Tiingo
  credits and only spills when there is at least one credit free **beyond** the
  fan-out reserve (the last `TIINGO_RESERVE_CREDITS` kept for genuine fallbacks
  and login efficiency). When Tiingo is spent or its 429 breaker is frozen the
  overflow keeps its explicit-force status on Twelve Data's deferred queue and
  clears over the next per-minute windows instead of being routed to a backup
  with nothing left to give (`web/src/provider-fanout.ts`,
  `web/src/tiingo-fallback.ts`).

## [4.14.3] — 2026-06-27

### Fixed

- **Large manual / closed-market refreshes no longer trickle their Twelve Data
  overflow through the per-minute cap — the Tiingo efficiency spill now fires
  regardless of market hours or trigger.** The spill that drains a big sleeve's
  deferred overflow onto the backup in parallel was gated on the market being
  open, so a >16-symbol refresh outside US trading hours (a login, a scheduled
  round, or a user tapping Refresh on a settled/closed market) saw its overflow
  left to dribble through Twelve Data's per-minute budget over several minutes
  instead of being filled at once. `efficiencySpillEligible` now keys purely off
  sleeve size and the deferred set — mirroring `planFanout`, whose login/manual
  spill never depended on market hours — so a large book clears on the backup in
  one fan-out whenever Twelve Data alone would need multiple windows
  (`web/src/provider-fanout.ts`, `web/src/tiingo-fallback.ts`).
- **A standard manual Refresh on a closed market now genuinely re-verifies the
  book instead of being told "already checked".** A new `manualForce` flag on the
  Tiingo fallback lets a user-driven cache-distrust pull both fire the efficiency
  spill while the exchange is shut and bypass the per-symbol "nothing newer"
  cooldown, so repeated Refresh taps actually re-pull rather than being
  suppressed; size/deferred gates still apply, so small rounds are unaffected
  (`web/src/tiingo-fallback.ts`, `web/src/app.ts`).
- **Explicit force-deferred symbols no longer sit "Updating…" indefinitely behind
  the scheduler's freshness short-circuit.** `DeferredQueue.hasForced()` lets the
  automatic scheduler detect user-driven force deferrals that overflowed the
  budget and still run the round to surface and re-pull them, rather than skipping
  on a "book already up to date" judgement that does not know the user asked for
  them (`web/src/deferred-queue.ts`).

## [4.14.2] — 2026-06-27

### Changed

- **Live-graph EUR/USD FX history now rides the same price-bar pipe as every
  other symbol**, so it is fetched **Twelve Data first, then Tiingo** with the
  identical capacity split, reservation gating, dual-pipe fallback and per-symbol
  backoff — instead of through a parallel, Tiingo-first FX subsystem. The EUR/USD
  pair is now just another symbol on `makePriceBarFetcher`: the Twelve Data leg
  pulls it browser-direct via `time_series` and the Tiingo leg routes it to the
  Worker `fxHistory` route. Any future change to the price pipe automatically
  applies to FX, with no separate FX fetcher, backoff or metering leg to keep in
  step. As a side benefit the 1D FX track is now sampled at the price feed's
  intraday `interval` (finer than the previous fixed 1-hour cadence)
  (`web/src/live-graph.ts` `makeFxFetcher`, `web/src/intraday-tiingo.ts`
  FX-aware bar routing, `web/src/app.ts`).

## [4.14.1] — 2026-06-27

### Fixed

- **The "Currency effect since yesterday" and USD "bang for buck" / investing-power
  panels no longer vanish on a closed-market / frozen-FX round** even while the FX
  card still shows a real EUR/USD rate move. Both panels were anchored to the
  settled previous close (`fxRateEurUsdPrev`); on rounds where the compute layer
  leaves that null — market closed, FX frozen, or an end-of-day-rate pull —
  `todayFxMoveEur` collapses to zero and the panels dropped out entirely. They now
  fall back to the **session-close** anchor (`fxEffectPriorFx`, the same prior-close
  rate the FX card's "Since close" stat already reads), deriving the book's EUR FX
  swing directly so the panel survives the gap instead of disappearing
  (`web/src/ui.ts` `renderEurFxEffect`, `renderInvestingPowerEffect`).
- **The live 1D / 1W value graphs no longer slide up and down overnight with
  after-hours EUR/USD ticks.** The 1D/1W curves draw a market-day trajectory, but
  the USD-booked book's euro line re-marked at every after-hours FX tick because FX
  trades ~24h while the US session is only 09:30–16:00 ET. The curves are now
  anchored to the **session-close FX** while the market is shut (`graphAnchorFx`),
  frozen for the night, falling back to the settled `previousClose` (a real,
  non-drifting rate that on a weekend / cold start *is* the session close) and only
  then to the live rate — so a not-live-at-close or empty-storage start is protected,
  never fabricated (`web/src/session-fx.ts`, `web/src/app.ts`, `web/src/data-orchestrator.ts`).
- **The market-hours versus overnight FX P/L attribution stays honest.** A new
  `fxEffectSplit` isolates the in-session EUR/USD move (prior close → this session's
  close) from the overnight move (session close → live spot), resolving the session
  close from the session's own dated FX bars where possible and only otherwise from
  the live capture; with neither it returns nothing rather than blaming the whole
  swing on "overnight" (`web/src/session-fx.ts`, `web/src/freshness.ts`).
- **A degraded FX anchor is now surfaced unobtrusively.** When a currency panel is
  running on a fallback baseline (settled prior close missing, or a closed market
  whose session-close anchor never landed) it appends a muted ⚠️ glyph with the
  reason on hover / `aria-label` (`fxAnchorWarning`, `.fx-effect-warn`) — informing
  without ever blocking the best-estimate figure (`web/src/ui.ts`, `web/src/styles.css`).

## [4.14.0] — 2026-06-27

### Added

- **Data-loading (consumption) log for the web overview.** A new, downloadable
  plain-text log — the *read* counterpart to the existing data-polling log —
  records what the main overview's views actually **consumed** from the available
  data, and where they had to fall back to **alternative data because the perfect
  data was missing**. Rather than a line per consumer, each entry is one
  summarised snapshot across the three families the user cares about — `holdings`,
  `graph` and `currency` KPIs — with plain-language flags for the
  weird/uncommon moments (a holding dropped from totals, a USD KPI that fell back
  to its EUR figure, a chart tip that could not draw, a device backfill bridging a
  stale data file) and a per-snapshot "needed to be perfect" verdict. Consecutive
  identical states collapse to a single row with a repeat count, so a new row
  appears only when the consumed picture genuinely changes. Download/clear it from
  **Settings**. This is a `web/` companion change only.
- **Graph log now reports the 1W NAV sleeve and the 1D/1W FX anchor explicitly.**
  The `graph` family additionally surfaces the two inputs unique to the live
  1D/1W curves, where data gaps are otherwise easy to miss: the **NAV portion of
  the 1W graph** (which NAV funds re-marked from their daily-NAV bars versus which
  were pinned flat in the base for want of a usable price/share count, plus stale
  NAV values), and the **FX portion of the 1D/1W graphs** (which EUR/USD the EUR
  line is anchored to — live, cached, end-of-day, or the backup provider — and
  whether a settled session-close rate exists to freeze the EUR view to once the
  market shuts). This is a `web/` companion change only.

## [4.13.8] — 2026-06-27

### Fixed

- **A big market-open round (e.g. all 17 symbols) now reaches its live marks at
  once instead of trickling 8/min through Twelve Data.** When Twelve Data prices
  the first 8 and defers the remaining 9, those 9 used to sit out the per-minute
  cap because `marketSymbolEligible` only treats a symbol *behind the settled
  session* as chaseable — a budget-deferred symbol that already holds the prior
  settled close looked "up to date" and so never tripped the Tiingo backup. The
  fallback now applies a **market-hours efficiency spill**: when the round
  *originally* asked for more than two Twelve Data minutes of work (keyed off the
  whole requested sleeve, not the post-Twelve-Data remainder, so the trigger does
  not lapse as Twelve Data whittles the remainder down), its deferred overflow is
  spilled to Tiingo in parallel. The whole policy lives in one place — Pillar 5's
  provider-spilling authority (`efficiencySpillEligible` in
  `web/src/provider-fanout.ts`, alongside the login/manual `planFanout` spill and
  its shared `FANOUT_INSTANT_THRESHOLD`) — so it can be tuned centrally. NAV funds
  ride the same sleeve: a fund only lands in the deferred queue when it genuinely
  needs today's price, so it is spilled to the backup identically to a stock.
- **Deferred holdings no longer show "Updating…" for minutes on end after the
  backup already priced them.** The forward Tiingo fallback merged its fills into
  the quote map but never reconciled the round's `QuoteLoadReport`, so the burst
  scheduler, the deferred work-queue and the "all prices live" check all kept
  treating a backup-filled holding as still deferred — endlessly re-bursting for a
  price that had already arrived. A new `absorbTiingoFallback` folds every
  backup-filled symbol out of `deferred` / `failed` and into `fetched`, mirroring
  `absorbSafetyNet` for the reverse net (`web/src/app.ts`).

## [4.13.7] — 2026-06-27

### Changed

- **Idle auto-lock now ignores passive pointer/touch movement.** Activity
  detection no longer counts `pointermove` / `mousemove` / `touchmove`, so a
  resting or twitching hand on a mouse — or a phone simply being held while its
  owner dozes off — can no longer silently extend the session past the auto-lock
  window. To stay in past the window, use the one-tap **"Stay unlocked"**
  extension on the locking-soon warning. This is a `web/` companion change only.
- **Idle auto-lock now extends only on deliberate control interactions.**
  Tightening the previous change: scrolling, the mouse wheel, raw
  `pointerdown` / `touchstart` and stray taps on blank chrome no longer re-arm
  the window — so an absent-minded swipe over the screen can no longer keep the
  session unlocked. The countdown is now reset only by a genuine action: a
  click/tap that lands on an actual control (a tab/page, the currency toggle, a
  graph timeframe, expanding an overview, buttons/links/form controls), a
  form-control change, or keyboard input. The strictness is captured in a pure,
  unit-tested `isDeliberateActivity` helper. To stay in past the window, use the
  one-tap **"Stay unlocked"** extension on the locking-soon warning. This is a
  `web/` companion change only.

## [4.13.6] — 2026-06-27

### Fixed

- **"Regenerate 1D graph" / "Regenerate 1W graph" no longer makes the overview
  read "No live-priced holdings".** A regenerate primes every market quote from
  the freshly-pulled graph bars, so the very next auto-refresh round finds the
  whole book already fresh and the data orchestrator legitimately suppresses the
  quote / NAV / FX legs (`pull nothing`). The live-coverage summary was built
  only from the symbols that round actually *touched* (`QuoteLoadReport`), so a
  no-op round left every list empty and `summarizeCoverage` fell through to its
  `total === 0` case — wrongly announcing the book held nothing. Coverage now
  describes the whole *held book*: a new `bookCoverageReport` folds every
  fetchable holding the orchestrator gated off back into the report's
  `servedFresh` (their cached values are already preserved by
  `preserveCachedQuotesForGatedLegs`), so a fully-fresh round honestly reads
  "Market closed, up to date" / the live counts instead of "No live-priced
  holdings". This also fixes the latent undercount when only *one* leg was gated
  (e.g. a market-only round dropping the NAV "expected tonight" clause)
  (`web/src/app.ts` `bookCoverageReport`, `refreshPrices` coverage build).

## [4.13.5] — 2026-06-26

### Fixed

- **Credit-aware burst relief no longer schedules early wake-ups while the Twelve
  Data 429 circuit breaker is frozen.** The startup-burst optimisation brings the
  next auto-refresh forward to the instant the rolling per-minute window frees its
  next credit (`minuteBudgetReliefMs`), derived from the *local* credit ledger.
  But when a provider 429 trips the breaker, Twelve Data's per-minute budget is
  forced to 0 (`applyTwelveDataFreeze`) — so an early relief wake-up could not
  fetch anything; it would only wake, re-defer, and (until the local ledger ages
  out) potentially reschedule, burning wake-ups against a provider that has
  already said "no". The relief now consults the breaker via a new
  breaker-aware wrapper (`burstReliefMs`, which returns `null` while frozen), so
  the next pull lands no sooner than the normal — also breaker-gated — cadence
  allows. This makes the two free-tier safeguards explicitly cooperate; the
  per-minute cap, daily-budget pacing, and 429 breaker are all unaffected when no
  freeze is active (behaviour is identical to before).

## [4.13.4] — 2026-06-26

### Fixed

- **Post-login refresh rounds now grade freshness on on-device age alone, never
  the blob's publish metadata.** The graded-freshness truth-table keys two of its
  tier boundaries on `blobDaysOld` (the best-available blob's age, from
  `portfolio.meta.json` `published_at`). That metadata prediction is meaningful
  only **before** the blob is applied — the login warm-up / prefetch, where a fresh
  remote blob can still cover the device gap cheaply (zero per-symbol tokens). Once
  the blob is decrypted and applied on-device, the device is always fresher than,
  or on par with, the blob, so consulting its metadata age could mis-classify a
  round: e.g. a device with fresh data but an old blob publish date evaluated
  `everythingRecent = deviceDaysMissing ≤ 1 && blobDaysOld ≤ 1` as false and
  skipped the correct tier. `buildPullFreshness` (the **post-decrypt** ledger) now
  sets `blobDaysOld = deviceDaysMissing`, removing the metadata signal from every
  post-login tier decision; `buildPrefetchFreshness` (the **pre-decrypt** ledger)
  is unchanged and still consults real blob metadata. If an applied blob did not
  cover the gap, `deviceDaysMissing` already reflects the remaining gap and the
  heavy tier re-engages on its own — the former "blob-trust re-engage" overlay is
  no longer needed.
- **Auto-ticks no longer fire a full pull every cadence when a deferred NAV quote
  is missing from cache.** `buildPullFreshness` reported `quoteAgeMs = Infinity`
  whenever a budget-deferred NAV had no cached quote, classifying every tick as
  "minorly-outdated" and re-pulling the whole round. Market-quote age and NAV-quote
  age are now tracked separately; only a missing **market** quote inflates the age,
  so the rolling-TTL suppression (Overlay 2) works as intended.
- **A held price is no longer shown as "aged" after local midnight in non-US
  timezones.** `holdingFreshness` used the local calendar day to decide whether an
  observation was "today's", so after midnight local — while the US session's close
  is still the latest settled mark — a current price flipped to "aged". It now
  accepts `lastSettledCloseMs`: an observation at or after the latest session close
  reads as "recent" regardless of the local calendar day.
- **The 1D/1W graph no longer re-fetches its bars on every build after the close.**
  `primeStaleGraphPackages` stored bars but no `closeProbe` for incomplete symbols,
  so `loadOrBuildSessionCurve` saw `closeProbeReady(undefined) === true` and
  re-fetched each build. A provisional `closeProbe` is now seeded after the warm-up
  fetch, and concurrent session builds are serialized through a promise chain so two
  rapid re-renders can't both miss the probe and race the same fetch.

## [4.13.3] — 2026-06-26

### Fixed

- **An exhausted provider is never used as a fallback; the original source is
  retried at the next quota reset instead.** When Tiingo's 429 circuit breaker is
  tripped or its hourly/daily budget is spent, `runTiingoFallback` now selects no
  symbols and surfaces a retryable `PriceError` whose `retryAfterMs` points at the
  next clock-hour boundary (when the quota resets) — the new `msUntilNextHour`
  helper. The 429 breaker and the hourly/daily caps are folded structurally into
  `readBudget`, so `selectWithinBudget` returns 0 symbols when frozen or exhausted
  and the central Twelve Data safety net catches the unfilled holes. `loadEurUsd`'s
  FX fallback is likewise gated through the central reservation system, and a
  fallback blocked by a hard limit now schedules the next refresh at the hour
  boundary rather than spending against an over-limit provider.

## [4.13.2] — 2026-06-26

### Fixed

- **1W graph's USD line no longer nosedives ~40 % mid-week while the EUR line
  stays flat (issue #169, the recurring case attempts 1–3 could not catch).**
  The whole-book USD value is recovered from the EUR pivot by re-applying FX
  (`usd = eur × fx`); when a single point's NAV-sleeve EUR value and the FX rate
  it is paired with disagree, that point's USD leg collapses while EUR stays
  correct. Every prior self-heal (`repairWeekNavCollapse` /
  `repairSessionNavCollapse`) detected a collapse from `valueEur` **only** and
  **only** as a *leading* run — so a USD-only, and/or trailing/interior, collapse
  was invisible to them and never repaired, which is why the dip survived three
  PRs and the Settings "regenerate" button (a stale blob re-paints the same bad
  point). Two root-cause fixes:
  - **Render-time invariant (heals existing blobs immediately).** A new
    currency-symmetric sanitizer (`repairCurrencyDivergence`) runs at the single
    chart choke point (`liveCurveToChart`, covering 1D + 1W and the
    springboard/live/merge paths). Every whole-book point must share the same
    prevailing USD/EUR ratio (the exchange rate, which moves only smoothly within
    a narrow band); a point straying beyond 12 % has one corrupt leg, which is
    rebuilt from the healthy leg at the prevailing rate. The rate is anchored on
    the trustworthy live tip, so it stays robust even when a *majority* of points
    collapsed. Genuine FX divergence and healthy curves are returned untouched.
  - **Generator hardening (prevents fresh exports from carrying it).** The
    desktop/blob NAV sleeve now pairs its EUR value with the effective rate
    derived from the sleeve's *native* USD value (USD is the booked currency, so
    its value is FX-free), instead of an independently-looked-up rate that could
    disagree — guaranteeing `nav_eur × fx` recovers exactly the native USD.

## [4.13.1] — 2026-06-26

### Fixed

- **1W graph no longer nosedives on the current day after the US open (issue
  #169).** A snapshot blob captured right after market open can value the whole
  intraday session *without* its NAV-fund sleeve (~60 % of the book). The web
  springboarded the 1D session — and the 1W graph's spliced "today" slice — from
  those `day.points` verbatim, so the day plunged to ~60 % and only the live tip
  snapped back, collapsing all detail under the autoscale. The earlier repairs
  only healed the *settled* days of the week and structurally could not reach this
  case (the collapse and its recovery sit inside one calendar day). A new
  point-level `repairSessionNavCollapse` now lifts a NAV-collapsed session body
  back onto the live tip — fixing both the 1D graph and the 1W graph's today slice
  — and stays a no-op on a healthy session or a genuine drop (`web/src/week-repair.ts`
  `repairSessionNavCollapse`, `web/src/springboard.ts` `springboardSessionCurve`).

## [4.13.0] — 2026-06-26

### Added

- **"Regenerate 1D graph" and "Regenerate 1W graph" buttons in the web Settings →
  Maintenance section.** Each wipes just that one live curve's stored bars/tips and
  re-pulls them from scratch, then repaints — scoped to a single graph, so use them
  when only the 1D or 1W line looks wrong or stuck. Every other day and your price
  caches are left untouched, and the hard free-tier per-minute/day budget still
  binds (overflow simply defers) (`web/src/app.ts` `regenerateGraph`,
  `TimeSeriesStore.deleteSession`).

### Changed

- **"Force-fetch every price now" is a quotes-only escape hatch.** The top
  Maintenance button re-pulls *every* quote — ETFs/stocks **and** the mutual-fund
  NAVs — ignoring the NAV close-await and market-closed skips, but it deliberately
  leaves the 1D/1W graphs alone so a force-all never spends credits on graph bars.
  The dedicated "Regenerate 1D graph" / "Regenerate 1W graph" buttons own the
  curves; a from-scratch reset still re-primes every graph (`web/src/app.ts`
  `graphPrimeDecision`, `forceFetchAllNow`).

## [4.12.4] — 2026-06-26

### Fixed

- **The 1W graph no longer nosedives at market open (issue #169).** When the
  exported blob's settled week was generated while no NAV/FX was available (for
  example right after a "Reset cache & re-pull"), *every* settled day could land
  with its mutual-fund / money-market sleeve collapsed to ~0, dropping the line
  to roughly 60% of its true value while the live tip stayed full — and the
  autoscale then crushed all detail out of the curve. Previous fixes only
  repaired a *leading run* of collapsed days, which required a healthy settled
  day to act as the donor; a fully-collapsed week had none. `repairWeekNavCollapse`
  now accepts the live whole-book level (today's intraday opening point, else the
  live tip) as a healthy anchor and lifts the entire settled week back onto it,
  so EUR and USD lines recover their real scale.

## [4.12.3] — 2026-06-26

### Added

- **Each holding card now narrates its own update cycle.** A small, faint caption
  at the bottom-right of every holding box shows when that position's price was
  last pulled ("Updated 14:32") and animates through the refresh lifecycle: it
  flips to "Updating…" with lit, pulsing dots the instant a pull begins (or the
  calmer queued variant when a symbol is parked behind the free-tier budget), then
  flashes "Updated ✓" when a fresh price lands before settling back to the quiet
  "Updated <time>" stamp. So a glance across the list tells you which holdings are
  moving and which have already landed — and when each last did
  (`web/src/holding-status.ts`, `markHoldingsUpdating`).

## [4.12.2] — 2026-06-26

### Fixed

- **Per-holding price stamp is honest again.** Each holding row now always shows
  the plain "as of <time/date>" stamp of when its price was last observed,
  instead of the three-way `live` / `recent` / aged freshness chip introduced in
  4.12.0. The status-word chip dressed individual rows up as "live"/"recent"
  without naming the moment, which read as more confident than the underlying
  mark warranted; the restored stamp states exactly when each row's price is
  from. The `holdingFreshnessChip` helper and its supporting `.fresh-*` styles
  are dropped (`web/src/ui.ts`, `web/src/styles.css`).

## [4.12.1] — 2026-06-26

### Fixed

- **The "1 Week" graph nose-dive can now heal itself retroactively, even from
  already-stored data.** Version 4.11.1 fixed the *cause* of the nose-dive at
  market open, but that fix only touched newly-generated data. The mobile/web
  companion springboards the `live_graphs.week` curve straight out of the last
  **published blob** on every render, so a blob that was exported *before* the
  4.11.1 fix still carried the baked-in nose-dive — and kept re-painting it.
  This also explains why a **hard cache reset did nothing**: the reset wipes the
  local price caches and the IndexedDB time-series store, but it does *not*
  re-download the blob, and the unchanged remote blob answers `304 Not Modified`,
  so the stale (already-corrupt) week points are re-springboarded verbatim and
  then re-harvested into the long-range history. The data really was coming from
  the blob — just an old one that a reset can't refresh.
- A new render-time self-heal (`web/src/week-repair.ts`,
  `repairWeekNavCollapse`) now runs inside the week springboard. It detects the
  signature of the NAV-collapse nose-dive — a contiguous *leading* run of
  session days whose whole-book close sits well below the rest of a week that
  otherwise recovers and stays recovered — and lifts that run back onto the
  week's level by the boundary step (the web analogue of 4.11.1's "carry the
  nearest complete day's NAV flat"), preserving each day's intraday shape. It is
  conservative and a no-op on healthy weeks, genuine drawdowns, or deposits.
  Because the repair feeds both the painted curve **and** the close-harvester,
  previously-stored false closes are overwritten with healed values, so the
  long-range chart self-corrects too — no new export or data migration required.
- **The hard reset ("Update all data now") now forces a full, unconditional
  re-download of the encrypted blob, no matter how new it is.** Previously the
  reset cleared the local price caches and the IndexedDB graph store and dropped
  the in-memory version stamp, but the follow-up blob fetch was still
  *conditional* — it sent the cached `ETag`/`Last-Modified` validators, so an
  unchanged remote blob came back as a bodyless `304 Not Modified` and the
  (possibly stale or corrupt) cached copy was reused verbatim. That was the
  mechanism behind "a hard reset did nothing" for the 1W nosedive. The reset now
  **withholds the validators** so the server can never answer `304`, always
  pulls the freshest published blob, and re-decrypts and re-renders it even when
  it is byte-for-byte what we already held. Routine background blob checks are
  unchanged: they stay conditional (and free) so they still cost no transfer
  when nothing has changed.

## [4.12.0] — 2026-06-26

### Added

- **Per-row freshness chips and an honest "updating…" bucket** for the live web
  companion, completing the deferred-symbols freshness plan
  (`docs/history/deferred_symbols_freshness_plan.md`). Each holding row now carries a
  three-way freshness tier — a live dot + "live" while its own price was
  confirmed inside the refresh window during market hours, a quiet "recent", or
  the honest "as of <time>" once genuinely aged — driven by the new
  `holdingFreshness()` decision function (`web/src/freshness.ts`) and surfaced
  through `HoldingView.priceFreshness` (`web/src/compute.ts`,
  `web/src/ui.ts`). The coverage line no longer folds budget-deferred symbols
  silently into "cached": symbols parked for the next free-tier minute now read
  as their own "updating…" bucket (e.g. "8 live, 4 updating…"), backed by a new
  `CoverageFacts.marketUpdating` count, so the burst cadence is visible rather
  than looking like a stall. A small `?` freshness legend (`renderNotes`)
  glosses every status term in one place.

### Fixed

- **Parked-but-stale quotes are now actively drained.** `drainDeferredQueue`
  tests genuine freshness (cached observation within the live window) instead of
  mere cache presence, and threads the still-stale set into the round's fetch
  plan (`refreshPrices` → `quoteRequest` → `buildQuoteOptions` force set), so a
  deferred symbol whose cache has aged out is explicitly re-pulled rather than
  relying on the per-symbol TTL alone (`web/src/app.ts`).
## [4.11.4] — 2026-06-26

### Fixed

- **The hero's currency-effect split now shows immediately at the opening bell.**
  The "market-hours vs overnight" FX breakdown anchors its live in-session slice
  to the session's EUR/USD rate **at the 09:30 ET open**, read from the day's FX
  bars. But the first intraday FX bar can lag the open by minutes on the free
  tier, and a cold start mid-session has none yet, so the split sat blank in that
  gap and last night's overnight slice momentarily collapsed to zero. The app now
  captures the **first** live EUR/USD spot it sees once the US session is open as
  a stand-in open anchor (earliest-only, so it stays a fixed open rather than
  tracking the spot); the authoritative bar-read open takes over the moment the
  first FX bar lands, so the fallback is self-correcting. The closed-market 1D FX
  close-read is also guarded so an incomplete (mid-session-only) FX track degrades
  to the settled previous close / live spot instead of freezing the EUR view to a
  stale mid-session rate (`web/src/session-fx.ts`, `web/src/app.ts`).

## [4.11.3] — 2026-06-26

### Fixed

- **The USD-view "Investing power since yesterday" panel now shows its base
  figures.** Until now the panel led with only the day's *swing* — a delta with
  no visible anchor — so it wasn't obvious what amount that swing rode on. A new
  quiet caption underneath now spells out both halves: the **regular investment
  amount set in Settings** (e.g. "Regular €100") on the left, and the **dollars
  that amount actually buys at today's live EUR/USD rate** (e.g. "$130.00 today")
  on the right. Mirrored identically on the web companion (mobile-first) and the
  Python desktop, baseline-aligned and muted so it reads as the footing the swing
  rides rather than a competing headline.

## [4.11.2] — 2026-06-26

### Fixed

- **The live graphs stopped burning free-tier credits re-fetching illiquid
  symbols (e.g. DAX) after the closing bell.** The old "is this bar near the
  closing bell?" heuristic could never confirm a close for a symbol whose final
  print arrives late or thin, so every dashboard render re-requested the same
  session — silently draining the daily Twelve Data budget. The 1D and 1W paths
  now settle a session through a shared multi-provider *close-completeness*
  resolver (`web/src/close-completeness.ts`): once the closing bar is reached, a
  second provider agrees, or the market has long since settled, the series is
  marked done and never re-pulled. A short, backed-off probe window covers the
  genuine late-print case without looping.
- **The EUR/USD (FX) track now settles on the same footing as price bars.**
  Previously FX was only refilled when *wholly* missing, so an incomplete-but-
  present FX series could leave the EUR line stale after close while the USD line
  moved on. FX now flows through the same close-completeness resolver
  (`resolveFxCompleteness`, modelled as the single `EUR/USD` probe), so both
  currency tracks reach their settled close and then stop.

### Changed

- **A two-source close agreement now requires three hour-paced confirmations
  before it is accepted.** A single coincidental match between the two providers
  no longer settles a session: the first two agreements on the same pre-close bar
  are recorded as *provisional* (`sources: 2, settled: false`) and only the third
  accepts the day's close. Each re-confirmation is paced to the **start of the
  next full hour** (e.g. a first check at 15:48 re-confirms at 16:00+, then at the
  following hour), so the scarce Tiingo budget is spent at most once an hour while
  the close is verified. A genuine progression or outage between agreements resets
  the counter. Applies symmetrically to the 1D, 1W, and EUR/USD (FX) tracks.
- **The data-polling log now narrates graph close-settlement.** Building on the
  round-by-round debugging trail, the close-completeness resolver emits clear,
  severity-tagged lines into the `graph` category — e.g.
  `1D graph · DAX: reached the closing bar at 2026-06-26 20:00 — settled (1 source).`
  — so you can see exactly when a session was declared complete, when a second
  provider confirmed it, and when a pull was deliberately backed off (`↩`).

## [4.11.1] — 2026-06-26

### Fixed

- **The "1 Week" graph no longer nose-dives at market start.** Right after the
  US market opened, the curve's start could drop to roughly 60 % of its real
  value — almost exactly the value of the stocks *without* their NAV funds — and
  the resulting scale crushed all detail out of the line. The cause was the
  day-drifting NAV-fund sleeve collapsing to **zero** for the oldest session(s)
  in the rolling week window whenever that day's published NAV or its EUR/USD
  rate hadn't been cached yet (a transient right after the window rolls forward
  at the open). The week curve now **carries the NAV flat** from the nearest
  fully-valued day (or, as a last resort, today's live NAV) instead of zeroing
  it, so the line keeps its shape. The fix is **smart and self-correcting**: it
  never speculatively fetches and is re-derived from the cache on every render,
  so the moment a later good price-bar or FX pull patches the missing NAV/rate,
  the very next render shows the genuine per-day value and the graph corrects
  itself in retrospect. Both the desktop Overview and the exported data the web
  companion reads inherit the fix
  (`src/investment_dashboard/services/intraday_snapshots_service.py`,
  `src/investment_dashboard/ui/pages/_overview_query.py`).

## [4.11.0] — 2026-06-26

### Added

- **USD display now shows "Investing power since yesterday" instead of a $0
  currency effect.** Because the book is USD-booked, an EUR/USD move hands the
  owner no extra dollars on assets already held — the portfolio FX effect in USD
  is exactly $0. So in USD display the currency box reframes to what actually
  changes for the owner in dollar terms: how many more (+) or fewer (−) dollars
  their regular EUR investment (the euros they wire to the US to keep investing)
  buys now versus yesterday's close. The amount is configurable in Settings →
  Display (default €100) and the panel is rendered to **exactly match** the EUR
  currency-effect visualisation (the same diverging market-hours/overnight split,
  with no extra explanatory note) — only the basis differs. Because the swing
  rides a single regular contribution rather than the whole book it is small, so
  cents are kept whenever the effect amount is two digits or less (|net| < $100)
  and dropped above that to read in whole dollars like the EUR panel
  (`fxBuyingPowerSplit`/`fx_buying_power_split`,
  `investing_power_service`, `web/src/investment-amount.ts`,
  `web/src/ui.ts`, `src/investment_dashboard/ui/pages/overview.py`,
  `src/investment_dashboard/ui/pages/settings.py`).

### Fixed

- **The currency box's market-status labels can no longer wrap onto two lines.**
  In the web companion's diverging FX bar the "live"/"last" tag sat inline with
  the status word, crowding the narrow label column so "Market holiday", "Market
  hours" and "Overnight" could be pushed onto a second line. The tag now rides in
  a dedicated value cell on the right, so the status label always stays on one
  line (`web/src/ui.ts`, `web/src/styles.css`).

## [4.10.0] — 2026-06-26

### Changed

- **The downloadable data-polling log was redesigned into a genuine debugging
  trail.** It was a flat wall of identically-formatted lines: you couldn't tell
  who kicked off a pull, what actually settled, what failed, where we deliberately
  backed off, or how much free-tier budget was left when a round ended. The log is
  now sliced into clearly demarcated **pulling rounds**, each bounded by a `┏━━`
  start banner (naming the trigger — unlock, kickoff, manual tap, auto tick, or a
  skipped no-pull tick — plus the time span and duration) and a `┗━━` verdict
  footer. Every line carries a severity glyph in the gutter (`✓` settled · `↩`
  backed off / deferred to save budget · `⚠` degraded · `✗` failed), failures in a
  round are re-listed under it so they can't hide, and a macro overview at the top
  counts the rounds, flags how many hit a failure, and shows the latest budget
  left. The round-completion line now reports the full settle breakdown
  (`N live, M cached, K deferred, J failed`) **and the budget remaining** (primary
  per-minute/day plus the backup provider's hourly/daily usage). Log entries gained
  an optional severity level, set explicitly at the key fetch/fallback/failure
  sites and inferred from wording elsewhere (`web/src/polling-log.ts`,
  `web/src/app.ts`).
- **The desktop app's data-pulling log got the same one-readable-story-per-round
  treatment.** Every price pull — the live tick, a manual click, the startup
  backfill, the Settings buttons — now opens a single *pull round* that prints a
  clear `===== PULL <id> START =====` banner naming **who triggered it** and the
  **mode** (auto/TTL-due, manual full re-pull, startup backfill, manual
  Tiingo-only), narrates each step under a stable, greppable `pull <id> | …`
  prefix, and closes with a one-line `summary:` plus an `===== PULL <id> END =====`
  banner. A round spells out, in order: the symbols/window **requested**, what
  **settled** (fresh closes, naming the symbols), what **FAILED** (a hard provider
  error), what came back **SUSPECT** (a non-positive close the feed forward-fills
  into valuations), every **backoff** wait, any **Tiingo fallback** coverage with
  the **budget remaining** afterwards (`7/10 this hour, 188/200 today`), and the
  live EUR/USD spot. New module `services/pull_log.py`; wired through
  `prices_service`, `auto_refresh`, `tiingo_fallback_wiring`, `adapters/_retry`
  and `boot`. Two overlapping pulls keep independent round ids (a per-thread
  `ContextVar`), so the startup backfill and a live tick never interleave into
  noise.
- **The web log now also flags SUSPECT prices** (a non-positive quote the feed
  would forward-fill into valuations), mirroring the desktop log, so "what
  generated wrong data?" is answerable on both surfaces (`web/src/app.ts`,
  `web/src/compute.ts`).

## [4.9.3] — 2026-06-26

### Fixed

- **The "today" move no longer lies when the market is shut.** Both the hero's
  headline daily move and the value-over-time chart's 1D headline always read
  "… today", even on a weekend, a holiday, or before the opening bell — when the
  figure they show is actually the *last* session's close-to-now move, not today's.
  They now name the session the number really belongs to: "today" while the current
  day is trading, otherwise "yesterday" or the older session's date (e.g. "20 Jun"),
  so a Saturday glance reads "+1.2% Friday" instead of a false "+1.2% today". The
  "All" window's headline also now reuses the lifetime compounded-growth KPI verbatim
  rather than re-deriving it from the curve, where a near-zero inception value made
  the seed collapse into a wildly inflated number
  (`web/src/format.ts`, `web/src/market-hours.ts`, `web/src/ui.ts`).
- **The session-aware "today" wording is now consistent across the whole web
  app**, not just the hero. The "Today" return-horizon KPI now reads "Yesterday"
  or the older session's date (e.g. "20 Jun") in lock-step with the hero, and a
  stale per-holding row's tooltip names the same session instead of hard-coding
  "today". A single `sessionMoveWord` helper backs every surface so they can
  never disagree (`web/src/ui.ts`).
- **Calmer 1D/1W live chart toggling** (changelog entry for #166, which shipped
  without one). Toggling the live 1D/1W graphs flashed a collapsed "Loading…"
  placeholder on every click before the (usually cached) curve resolved. A 220 ms
  grace timer now holds the previous chart in place so a cache hit or re-toggle
  swaps the new curve straight in; the placeholder reserves the chart's aspect
  ratio so it no longer collapses the layout; and freshly built charts cross-fade
  in (disabled under `prefers-reduced-motion`) (`web/src/ui.ts`, `web/src/styles.css`).

## [4.9.2] — 2026-06-26

### Fixed

- **The persisted value-over-time history now buckets days on the same calendar
  as the desktop blob.** The whole-book daily-close cache that back-fills the
  long-range chart keyed each close at *UTC* midnight, but the Python export carries
  bare calendar dates and derives "today" from `date.today()` — the desktop's
  **local** calendar, with no time-of-day. For any viewer west of UTC an evening
  live close therefore rolled onto the next UTC day, so the same day recorded from
  `overview.asOf` (a local date) and harvested from the 1W curve could split across
  two buckets and the chart's date-string splice could misalign. Day bucketing is
  now local-midnight throughout, matching the blob (`web/src/value-history.ts`).
- **Harvesting a day's close is now order- and garbage-resistant.** The 1W-curve
  harvest resolves each day's close by the latest point *timestamp* rather than
  trusting curve insertion order, and skips points with a non-finite instant
  (`web/src/value-history.ts`).

### Documentation

- Expanded the in-code explanation of how the value-history **prune** keeps storage
  small (cutoff = earlier of the day after the blob's last export and the trailing
  1W-graph window, never starving the week) (`web/src/value-history.ts`).

## [4.9.1] — 2026-06-26

### Fixed

- **The value-over-time headline now reads the live curve's own growth.** The
  1D/1W (and every other window's) headline growth figure is now derived directly
  from the rendered chart's first/last plotted points instead of a separately
  computed number, so the headline is pixel-exact with the curve it sits above and
  stays currency-aware (EUR vs USD). This removes the discrepancy where the
  headline percentage could disagree with the line the user was actually looking at
  (`web/src/window-growth.ts`, `web/src/ui.ts`).

## [4.9.0] — 2026-06-26

### Changed

- **Login warm-up and the post-decrypt pull now share one brain.** Previously the
  pre-decrypt warm-up (`prefetchLiveData`) fetched live prices but failed to record
  them honestly in the freshness ledger, so the post-decrypt kickoff treated the
  whole portfolio as "heavily outdated" and re-pulled everything — burning the bulk
  of a free-tier minute on data it already had. The two paths are now reconciled so
  the second pull only fetches what the first genuinely missed
  (`docs/single_brain_pull_plan.md`, changes C1–C9):
  - **Honest priming (C2).** Warm-up priming carries each symbol's native currency
    into the quote cache instead of dropping every symbol on a `null`-currency guard,
    so primed quotes survive into the post-decrypt freshness check.
  - **Honest booking (C3).** Prices actually fetched during warm-up are booked into
    the freshness ledger, so they are not re-counted as missing.
  - **Currency-known gate (C1).** A missing market quote only inflates an entry to
    "heavily outdated" once the instrument's native currency is known, preventing a
    pre-decrypt blind spot from forcing a full re-pull. The pull context now carries
    decision-neutral `phase`/`currencyKnown` fields for downstream planners.
  - **Blob-meta probe before the kickoff (C4).** The kickoff refreshes the shared
    blob metadata (with a short timeout) before planning its round, so freshly
    written prices are seen and not re-fetched.
  - **Bars-first NAV (C5).** Week-stale moving NAV funds are primed from daily-NAV
    bars stamped with a real settled `valueDate`, so the headline uses the bar value
    instead of falling back to the export and the funds drop out of the NAV quote leg.
  - **Currency-mismatch handshake (C6).** The login handshake reconciles currency
    mismatches between cached and freshly observed quotes.
  - **Truthful log lines (C7).** Two misleading log lines now report what actually
    happened: the warm-up "primed those quotes" line reports the *real* primed count
    instead of always claiming success, and the week-sleeve curve-source line
    distinguishes blob-served vs stored-cache-reconstructed vs live-tip-only.
  - **NAV provider routing (C8).** NAV symbols now ride the *same* unified sleeve as
    stocks: Twelve Data first, spilling to Tiingo on a login/start pull or any
    >16-symbol "instant" sleeve (and deferring otherwise), exactly like a stock. The
    earlier NAV-only "Twelve Data only unless login" policy is gone; only NAV
    graph-bars stay out (NAVs have no intraday series).
  - **Accounted deferral queue (C9).** The deferred-symbol queue is extracted to a
    pure `DeferredQueue` module that caps retries and bounds size so no deferred
    entry ever vanishes unlogged.
- **Polling-log clarity pass.** The downloadable polling log is the primary
  debugging device, so its trail was tightened for the single-brain flow:
  - The post-decrypt reconcile verdict is now recorded under the `orchestrator`
    category (alongside the round decision it precedes) instead of `login`, so
    every single-brain decision groups together rather than scattering one under
    session lifecycle.
  - The report column is padded to the widest category label (`orchestrator`),
    so a long tag no longer knocks the message column out of alignment.
  - The warm-up routing line now reads "Login warm-up route — …" instead of
    "…started — …", since it is logged *after* the warm-up plan line; "plan" then
    "route" reads as one ordered progression rather than two start markers.
## [4.8.1] — 2026-06-26

### Fixed

- **The Currency box's "Today" stat no longer mirrors the "Since open/close" stat
  beside it.** "Today" now re-bases by market state: while the US session is live
  it is the EUR/USD move since the **prior close** (overnight + intraday so far);
  once a trading day has shut it re-bases to **this morning's open** (the full
  session move), so it stops collapsing onto "Since close" the moment the FX
  provider rolls its `previousClose` to today's settle. A sub-label
  ("since last close" / "since last open" / "overnight") makes the active window
  explicit.
- **Non-market days (weekends/holidays) are handled honestly.** With no session at
  all, "Today" is the pure overnight drift and the currency-effect split collapses
  to a single bar relabelled **"Market holiday"** (the meaningless ~zero
  market-hours leg is dropped). The redundant third "Since open/close" stat — whose
  only anchor would collapse onto the overnight "Today" figure beside it — is
  dropped too, leaving a clean two-stat row.
- **Renamed the currency-effect panel to "Currency effect since yesterday"** (it
  measures from the prior close, not strictly "today"). Mirrored across the desktop
  app and the live web companion.

## [4.8.0] — 2026-06-26

### Changed

- **Live-data "magic numbers" are now derived from the two real knobs — the
  provider per-minute limit and the auto-update interval — instead of standing
  on their own.** Following the Settings change that made provider rate limits
  editable, the remaining hard-coded constants in the web companion's live-data
  layer are wired to those same sources so one setting genuinely moves everything
  that depends on it:
  - **Default cache TTLs no longer hard-code 15 min / 24 h.** The market-quote and
    EUR/USD default TTLs (`DEFAULT_CACHE_TTL_MS`, `DEFAULT_EURUSD_TTL_MS`) now
    derive from the auto-update interval (`DEFAULT_UPDATE_MINUTES`). NAV holdings
    are anchored to **market time** (rest until the next session close) on every
    path — the old 24 h `DEFAULT_NAV_CACHE_TTL_MS` is demoted to an unreachable
    backstop only.
  - **Tiingo "leave the backup alone" threshold tracks the Twelve Data per-minute
    limit.** `planStartupRefresh`/`planPrefetch` now skip the scarce Tiingo budget
    for any outdated set the primary can clear within a minute — a number that
    grows automatically when the per-minute limit is raised on a paid plan.
  - **Fan-out batch + instant threshold track the per-minute limit.** The Twelve
    Data `time_series` leg is sized from the live `twelveDataPerMinute` limit, and
    the parallel-spill "instant" trigger derives as 2× that batch.
  - **The "up to date" window is tied to the auto-refresh interval** rather than a
    fixed 60 s.
- **Provider limits may now be raised *above* the free-tier ceilings.** The
  Settings inputs no longer clamp to the free-tier maximum; the documented values
  are presented as the *recommended* free-tier limits and can be exceeded on a
  paid plan (still guarded against absurd entries).
- **The NAV posting-time window (17:30–19:00 ET) is deprecated.** The canary
  probe now uses a single flat cooldown regardless of the time of day; the
  first-probe floor already gates the evening, so the in-/off-window split changed
  no decision. The window constants remain exported (deprecated) for compatibility.

### Added

- **Auto-update "jumpstart" on login.** When a refresh round pulls nothing because
  everything is still fresh, the next automatic refresh is now scheduled for when
  the **oldest still-fresh** value first reaches the auto-update window — not a
  full interval after login. Example: a 15-min interval with a 12-min-old book on
  login jumps in ~3 min, then every 15 min thereafter. The anchor also accounts
  for EUR/USD freshness, since FX shares the same auto-update window.


## [4.7.0] — 2026-06-26

### Added

- **Opt-in "stay unlocked across a page refresh" for the live web companion.** A
  full-page reload (F5) — as opposed to the in-app refresh button — used to drop
  the in-memory passphrase and force an immediate re-login. With the new
  **Settings → Security → "Stay unlocked across a page refresh"** toggle (off by
  default), a reload of the *current tab* now resumes the unlocked session and
  behaves exactly like the manual refresh button: it re-decrypts from cache,
  re-downloads the encrypted blob and refreshes prices. A short "Resumed after
  refresh" banner makes the restore explicit, and the **Lock** control stays
  available. Because the resume re-runs the normal unlock flow, a newer export
  published since the last load is picked up automatically.

  Safety is preserved by design (see `web/src/resume-session.ts`):
  - the passphrase is **never** stored in the clear — only its AES-GCM
    ciphertext, wrapped with the same non-extractable per-device key kept in
    IndexedDB that protects the API key;
  - the ciphertext lives in `sessionStorage`, so it is **wiped when the tab or
    window closes** and is never shared with other tabs — closing the tab still
    forces a fresh login;
  - the resume path activates **only on an actual reload / back-forward**
    navigation, never a cold open;
  - it honours the **idle auto-lock window** — a session idle past the auto-lock
    timeout (or a hard cap of a few hours when auto-lock is set to "never") still
    re-authenticates;
  - the token is **bound to the app version and the data-source URL**, so it
    can't apply after an upgrade or a data-source change; an explicit lock,
    sign-out or settings change drops it;
  - **biometric devices are unaffected** — when a fingerprint is enrolled the app
    keeps preferring the stronger one-tap unlock and never mints a token.

### Changed

- **Idle auto-lock now truly only bites when the session is unattended, and warns
  first.** The activity detection was broadened beyond presses/scroll/focus to
  also count pointer/mouse **movement**, wheel, touch-move, clicks and typing
  (high-frequency events throttled), so simply using the dashboard reliably keeps
  it unlocked. About 15 seconds before locking, a **dismissable "Locking in Ns due
  to inactivity" warning** appears with a one-tap **"Stay unlocked"** extension.

## [4.6.2] — 2026-06-26

### Fixed

- **The desktop overview now shows the same standalone "Currency · EUR ↔ USD"
  box as the web companion, with the corrected currency-effect graphic.** The
  EUR/USD spot and today's rate move were moved out of the cramped caption line
  under the headline total into their own full-width box beneath the KPI grid,
  and the old market-hours/overnight FX split — a single stacked bar that
  mangled the two slices into crammed, misleading segments whenever they pulled
  in opposite directions — was replaced by a *diverging* bar (each leg growing
  from a shared centre line, right for a gain and left for a loss, with the
  overnight leg striped so it is told apart by shape, not colour alone). The
  effect is now currency-aware to match the web app: in EUR display it shows the
  net euro figure and the diverging split once the US session has closed, while
  in USD display it states the dollar value is unchanged (a rate move hands you
  no extra dollars on a USD-booked book) and surfaces the EUR-repatriation figure
  instead. The net figure is also shown while the market is still open, not only
  after the close.

## [4.6.1] — 2026-06-26

### Fixed

- **The live 1D graph no longer ends early or silently flattens when you open
  the dashboard after the close with incomplete intraday bars.** Two after-hours
  gaps in the 1D curve are closed, reusing the same "did the session track reach
  the 16:00 ET close?" idea introduced for the after-hours FX backfill so price
  and FX completeness are now decided by one shared primitive
  (`sessionTrackReachedClose` in `web/src/session-fx.ts`, with
  `sessionFxBarsComplete` / `sessionBarsComplete` as its FX and price faces):
  - **Stale partial-day sessions now self-heal after the close.** If an earlier
    session had fetched only part of the day's bars (e.g. a tab left open until
    14:00 ET, then closed), those bars looked "present" and were never completed,
    so the curve ended mid-afternoon instead of at 16:00 ET. The builder
    (`loadOrBuildSessionCurve`) and the warm-up staleness pre-flight
    (`App.prefetchGraphStaleness`) now treat a symbol whose newest bar never
    reached the close — once the market is shut — exactly like a missing one and
    re-pull it, completing the tail to the close. The same backfill grabs the FX
    track alongside, so the existing FX-close repair stays a no-op when it runs.
  - **A partial-coverage 1D curve now says so.** When the curve is reconstructed
    from fewer than all of the intraday sleeve's holdings (the rest carried flat
    for want of bars, understating the day's true shape), the chart shows an
    honest caption — "Intraday shape from N of M holdings — the rest are held flat
    until their prices load." — instead of presenting a silently-flat line as a
    complete day. Full coverage (and the exported-springboard / 1W curves) stay
    quiet. `SessionCurve` now carries a `coverage` count, threaded through the
    live graph hooks to `liveCurveToChart`.

## [4.6.0] — 2026-06-26

### Added

- **After-hours FX handling across the value graphs and a "Currency effect
  today" breakdown — on both the desktop app and the live web companion, kept in
  lock-step.** The portfolio is booked in USD and the EUR view is derived through
  EUR/USD, so when the US market is closed the EUR line kept drifting on raw
  after-hours FX even though every underlying position had settled for the day.
  Two changes fix this on each surface:
  - **The 1D and 1W value graphs now freeze their EUR view to the session-close
    FX once the market is closed**, instead of letting the after-hours EUR/USD
    spot keep sliding a curve whose USD body is flat. The close rate is derived
    from the stored per-session/per-minute intraday FX bars — ground truth that
    keeps the frozen tip continuous with the curve body — on desktop via
    `intraday_snapshots_service.session_close_fx` (re-marking only the synthetic
    live tip, and only on the EUR line since USD is the FX-free booked currency)
    and on the web via `sessionCloseFxFromBars` (`buildLiveGraphHooks` →
    `resolveFrozenFx` / `barsSessionCloseFx` in `web/src/app.ts`, the latest bar
    at or before the session close). Longer-range graphs and the headline total
    keep the live FX.
  - **A "Currency effect today" split** — under the FX line on the desktop
    Overview hero (`domain.session_fx.fx_effect_split`, rendered by
    `_fx_split_html`) and as a web KPI (`renderFxEffectSplit` in
    `web/src/ui.ts`) — divides today's EUR/USD move into a market-hours slice and
    an overnight slice, shown only once the market is closed, so the owner sees
    what shifted during the trading day versus what changed "overnight".
- **The FX-growth "today" cutoff is the prior NYSE session close (16:00 ET)**
  (web) — matching the price-side definition of "today" and the
  market-hours/overnight split boundary — with the FX provider's settled
  `previousClose` (`fxRateEurUsdPrev`) as the dated baseline. Documented on
  `fxTodayDeviationPct` (`web/src/compute.ts`) and in `web/src/session-fx.ts`.
- **The after-hours backfill of an incomplete 1D EUR→USD close bar now runs on
  *every* web pulling mechanic, not just the login warm-up.** On the web's
  free-tier feed the stored EUR→USD track can stop short of the 16:00 ET close
  (the session's price bars were already in hand, so no 1D graph backfill fetched
  the FX track alongside them), which would make the freeze anchor and
  currency-effect split read a mid-session rate as "the close". The FX-only
  backfill (`prefetchSessionFx`, `sessionFxBarsComplete` in
  `web/src/session-fx.ts`) is now also wired into the shared
  `primeStaleGraphPackages` chokepoint in `web/src/app.ts`, so the routine auto,
  manual and reset refresh rounds all repair the close while the market is shut,
  under the same gate (closed market, FX track short of the close, no session bar
  pull this round) and reservation/429-breaker accounting as the start path. The
  desktop app needs no equivalent: its yfinance pulling is unmetered, so every
  refresh re-pulls the full session and the close bar is never left incomplete.

### Changed

- **The after-hours FX freeze is robust to an empty-state or "not live at the
  close" start, on both surfaces.** When no intraday sample captured the session
  close (the app was not running at 16:00 ET, a cold start, or over a weekend),
  the graph-freeze anchor falls back through a defined chain — bars-derived /
  captured session close → prior settled session close → live spot
  (`domain.session_fx.graph_anchor_fx` on desktop, `graphAnchorFx` in
  `web/src/session-fx.ts`) — so recreating everything from scratch still produces
  a sensible frozen EUR view rather than drifting or breaking. The currency-effect
  split deliberately stays hidden / `null` when no genuine captured close exists,
  so the attribution is never faked.

## [4.5.3] — 2026-06-26

### Changed

- **NAV freshness is now "poll after the close until tonight's NAV lands" —
  no more trying to predict *when* a fund publishes.** Mutual-fund and
  money-market NAVs publish only once a day, after the session closes. The web
  companion previously tried to *learn* each fund's publish hour and only then
  judge a NAV as due — which meant the post-close, pre-NAV window was reported as
  "up to date" (and a freshly-struck NAV at ~2am was not actively fetched). The
  whole prediction machinery (learned publish hours, catch-up windows, the
  one-trading-day publish-lag grace) is removed in favour of a simple rule
  anchored to the latest *settled* US session (`latestSettledSessionDate`):
  - **market open** → rest on the long ~12h window; today's NAV strikes only
    after the close and we already hold the prior settled session's NAV
    ("expected tonight"); a fund behind even that prior NAV reads "awaiting";
  - **market closed** → if we hold the latest settled session's NAV the book is
    "up to date"; otherwise the fund is "awaiting" and is polled like an ordinary
    symbol until the NAV lands, however late (even past midnight), with no upper
    cap.
  This means the after-close window now correctly reads "awaiting tonight's NAV",
  the NAV is actively fetched the moment it publishes, and once it is in hand the
  line relaxes back to "up to date". `navCacheTtlMs` (`web/src/quotes.ts`) and
  `buildCoverageFacts` (`web/src/app.ts`) carry the new logic;
  `cache.ts`/`tiingo-fallback.ts` no longer record learned publish times.

## [4.5.2] — 2026-06-26

### Fixed

- **Freshness indicators now track the auto-refresh rate set in Settings.** The
  headline "Live" badge (`pricesAreLive`) and the FX coverage "FX live" / "FX
  recent" label (`displayFxSource`) previously judged freshness against a
  hardcoded 15-minute window, so they stayed disconnected from the user's
  configured update interval — a faster cadence still waited 15 minutes before a
  price read as no-longer-live, and a slower cadence flipped to "recent" while a
  pull was not yet due. Both now key their staleness window on
  `config.updateMinutes` (the same interval the data orchestrator's quote/FX
  pull gates already use), so lowering the refresh rate tightens "Live" and
  raising it widens it. `LIVE_PRICE_MAX_STALENESS_MS` remains the fallback
  default when no interval is supplied.

## [4.5.1] — 2026-06-26

### Fixed

- **The 1W graph now reuses the dense 1D today slice on the springboard fast
  path, so "1D fills 1W" holds without a live pull.** When the week curve was
  drawn from the cached desktop export (the zero-credit springboard branch),
  today's portion of the week was stitched from the coarse `week.points` tail
  rather than the same dense intraday session the 1D graph shows — so the last
  day of the 1W line looked blockier than, and could visibly diverge from, the
  1D graph for the very same hours. The week builder (`graphProviders.week` in
  `web/src/app.ts`) now reconstructs today's dense 1D slice network-free
  (springboard off the blob, else a store-only `buildLiveSessionCurve`
  reconstruction) and hands it to `springboardWeekCurve` as `todayCurve`, so the
  fast path matches the live `buildLiveWeekCurve` path that already enriches
  today from the store.
- **A failed today-slice reconstruction on the 1W fast path is now logged
  instead of silently swallowed.** The store-only rebuild should never throw, but
  if it does the week still draws from its settled days plus the live tip; the
  poll log now records that today's detail was dropped so the missing intraday
  slice can be diagnosed rather than disappearing silently.

## [4.5.0] — 2026-06-26

### Changed

- **Smart routing now has a reverse safety net: Tiingo → Twelve Data.** The
  "hard refresh (route the whole book through the backup provider)" path makes
  Tiingo the *sole* primary and skips the Twelve Data quote pass. Previously, if
  Tiingo then failed somewhere — unreachable, over-quota, or returning nothing
  newer — those holdings were left stuck on a cached / last-known price with no
  provider behind them. A new pure planner `planTwelveDataSafetyNet`
  (`web/src/provider-fanout.ts`) names exactly the symbols Tiingo left unpriced,
  and `refreshPrices` (`web/src/app.ts`) re-pulls them on Twelve Data. The
  re-pull routes through the same `loadQuotes` reservation, so it self-clamps to
  the live Twelve Data per-minute / per-day budget and never overspends — a
  Tiingo outage now degrades gracefully to the primary instead of to stale data.
- **The auto-update interval is now the cadence for the new-data (blob) check
  too.** The background "is there a newer desktop export?" probe used a fixed
  5-minute gap; it now keys on the user's configured auto-update interval
  (Settings → update frequency), floored at one minute so a very low setting
  can't hammer the blob host every tick. A manual refresh still always checks the
  blob immediately, regardless of the interval (`App.blobCheckDue` /
  `runScheduledRefresh` in `web/src/app.ts`).

### Fixed

- **The price coverage line above holdings now tells the truth on three fronts.**
  (1) *FX freshness:* an EUR/USD spot replayed from cache but observed within the
  live-staleness window (15 min) now reads **"FX live"** instead of "FX recent" —
  to the user it is just as live as the market prices it values
  (`displayFxSource` in `web/src/app.ts`). (2) *Genuine fallback only:* the
  "N prices via fallback" note now counts **only** symbols the primary actually
  attempted and couldn't price (unavailable / outdated) before the backup filled
  them — symbols merely smart-routed to the backup for budget efficiency are no
  longer flagged as a fallback (`fallbackSymbols` on `runTiingoFallback`,
  `web/src/tiingo-fallback.ts`; `lastFallbackSymbols` in `web/src/app.ts`).
  (3) *NAV honesty:* when the most recent trading day's NAV is genuinely missing
  the line now reads "awaiting" rather than claiming everything is up to date.
- **NAV coverage no longer falsely claims today's NAV is missing.** The
  "expected tonight" count was anchored to the local calendar day, so in the
  early hours of a trading day — after we already held the latest settled
  session's NAV but before that session's open — it wrongly reported today's NAV
  as outstanding. The NAV counters in `buildCoverageFacts` are now anchored to
  the New-York trading calendar (`latestExpectedNavDate` vs `lastSessionDate`)
  and are mutually exclusive: a fund is *awaiting* only when we don't hold its
  due NAV, and *expected tonight* only when we hold the due NAV but a newer
  session is already under way.

## [4.4.2] — 2026-06-26

### Fixed

- **Manual Refresh taps are debounced and can take over an in-flight automatic
  pull.** An accidental double-tap of the Refresh control no longer fires a
  second redundant network round: `manualRefreshDecision` swallows a repeat tap
  inside a short cooldown window (`cooldown`), with a toast that distinguishes an
  *in-flight* pull from one that *just finished*. A deliberate tap while an
  automatic round is already running now **promotes** that round to a manual
  refresh (`promote`) so the user's tap takes priority and is surfaced with the
  manual coverage summary, and the next automatic refresh is pushed out by the
  full configured interval instead of resuming seconds later. The cooldown wins
  over promotion when a tap double-fires during an auto pull, so a single
  promotion can never be re-promoted by an immediate second tap.

## [4.4.1] — 2026-06-26

### Fixed

- **Live 1D session curve is clamped to a single trading day.** Twelve Data's
  primary intraday fetch (`outputsize=78`, no `start_date`) over-reaches into
  prior sessions when today is barely traded (pre-market, early session, or just
  after a weekend/holiday), and `TimeSeriesStore.mergeSession` unions bars by
  timestamp — so those cross-day bars would otherwise persist and stretch the
  "1 Day" line back into the previous trading day. `loadOrBuildSessionCurve`
  (`web/src/intraday.ts`) now filters freshly-fetched price **and** FX bars to
  `[sessionOpenMs(day), sessionCloseMs(day)]` before storing them, and applies a
  defensive left-edge `clampFromOpen` to the rendered curve (mirroring the
  existing right-edge `capAtClose`) so any cross-day bars left in the cache from
  a pre-fix build are trimmed back to the 09:30 ET open.

## [4.4.0] — 2026-06-25

### Added

- **Centralized data export + pull orchestration (the "one readable brain").**
  The desktop and the web companion now share a single, schema-aligned data
  backbone so the 1W graph is rich, base-stable, and cheap to render.
  - **Desktop — schema-v3 `live_graphs` export** (`readmodels/live_graphs.py`,
    inner `schema_version` → 3). The desktop ships its own intraday
    representation as an **aggregate market-sleeve series** rather than a coarse
    line: columnar `market_series` (`times[]` / FX-free `value_native[]` /
    per-instant `fx_eur_usd[]`, un-downsampled across the whole window),
    `daily_close_native` settled closes per session date, per-day `nav_prices`
    so the web reapplies the NAV/cash base per day, and a dense `display_only`
    `trail`. A `live_graphs_grid` app-config key (`"30m"` default / `"15m"`)
    plus a `MAX_BACKBONE_CELLS` hard cap coarsen **older days to their close
    first**. The grid is threaded through
    `services/intraday_snapshots_service.py` so token-free gap reconstruction
    honours it. Legacy `day` / `week` curves are retained, so older v1/v2
    readers ignore the new sections (absent-tolerance contract documented in
    `docs/mobile_export_schema.md`).
  - **Web — the single pull orchestrator and graded-freshness truth-table**
    (`web/src/data-orchestrator.ts`, `web/src/freshness.ts`). One pure decision
    brain owns *what / when / which-leg* every network pull does across four
    explicit mechanisms (`start` / `auto` / `manual` / `reset`), with an
    `isUserRefresh` gate so only user-initiated refreshes surface feedback. A
    side-effect-free, clock-injected freshness table grades device-data age
    against best-available blob **metadata** recency (never the on-device blob's
    age), gates the clock-hour 1D bar, and decides the rolling quote TTL — while
    a regenerate-only curve seam merges the desktop backbone with live data
    without base-change spikes.
  - **Web — login handshake, provider fan-out, 1W merge, and the orchestrator
    take-over (part 2 / WS5–8).** The pull *decisions* are now wired into the
    live app, each one logged so no call or branch is silent:
    - **Two-step login handshake** (`web/src/login-handshake.ts`). The prefetch
      books a *predicted* symbol set (Step 1); the post-decrypt kickoff
      reconciles the decrypted truth against it (Step 2) and pulls only the
      deduped diff — a newly-bought symbol the prediction never knew — so a
      seconds-later re-login is a logged no-op instead of a double pull.
    - **Provider fan-out for login/manual** (`web/src/provider-fanout.ts`). A
      pure planner spills a big sleeve across Twelve Data + Tiingo in parallel
      for an instant first paint, under five hard invariants (TD leg always one
      request ≤8; fan-out only above the 16-symbol instant threshold or on
      login; a 10-credit Tiingo floor kept for non-login pulls; every leg
      clamped to the live reservation + 429 breaker budgets).
    - **1W web⇄blob sleeve merge + reconciliation flags**
      (`web/src/market-sleeve.ts`). The web's reconstructed aggregate
      market-sleeve series is merged with the blob's dense full-week series per
      grid slot (τ ≤ 0.25%, true timestamps preserved): agreeing slots thicken
      the line, disagreements keep the authoritative blob value and raise a
      flag (never a spike), and the whole-book cash+NAV base is auto-calibrated
      from the nearest web↔blob overlap and reapplied per-instant (USD FX-free,
      EUR derived). Degrades gracefully on schema-v2 blobs; the merged curve is
      rendered only when strictly richer than the web curve, so 1W detail is
      never coarsened.
    - **`primeStaleGraphPackages` dissolved into the orchestrator.** The
      standing per-round graph prime is replaced by a logged freshness decision:
      during market hours a clock-hour bar gate is the **sole** 1D-bar authority
      (at most one prime per `:00`); reset/force-all still primes in full; a
      closed-market round self-gates on staleness. The `online` / visibility /
      `pageshow` listeners are rerouted through `auto` (not `manual`) so an
      un-triggered reconnect no longer forces a pull or surfaces manual-only
      toasts.
    - **Regression guards** (`web/test/regression-guards.test.ts`): 1W
      detail-accretion is never coarsened by the merge, no fan-out path bypasses
      the budget/breaker, and a re-login issues no redundant work.
    - **Pillar 1 full centralization — all five legs through one plan.** The
      central `planPull` in `data-orchestrator.ts` is now the true single
      authority for every leg: quotes, NAV, and FX are gated by the plan inside
      `refreshPrices` (not by executor-level timers). Concretely:
      - **Quote freshness = user-set auto-refresh interval.** The hardcoded
        15-minute `QUOTE_ROLLING_TTL_MS` default is deleted; `quoteRefreshDue`
        now requires an explicit `ttlMs` (the user's interval) so lowering the
        refresh setting visibly speeds up quotes without a hidden override.
      - **FX Overlay 3 in orchestrator.** The 45-second `REFRESH_EURUSD_REUSE_MS`
        constant and its reuse logic are deleted. A new Overlay 3 in `planPull`
        suppresses the FX leg when the live EUR/USD spot is younger than the
        user interval (`fxAgeMs < autoIntervalMs`), and always re-pulls on a
        manual tap. The login warm-up → kickoff dedup that the 45 s window
        provided is now covered by this overlay.
      - **`refreshPrices` accepts `plan?: PullPlan`** and gates FX, quotes, and
        NAV per `plan.legs.*`. A missing plan defaults all legs to on (cache-only
        calls); every network round passes the plan from `runRefresh`.
      - **`isFxStale` and `buildPullFreshness`** updated to use the user-set
        interval (not `DEFAULT_EURUSD_TTL_MS`); `fxAgeMs` exposed in the
        freshness ledger so Overlay 3 can read it.
      - **Plan doc and comments now match the code.** `docs/centralized_data_pull_plan.md`
        Pillar 4 updated; the two formerly-lying comments in `app.ts` are now
        true. 973 web tests pass; build clean.

## [4.3.2] — 2026-06-25

### Fixed

- **USD headline is now FX-free; EUR is derived.** `buildHolding` takes each
  holding's `valueUsd` natively from its own USD price (`shares × price`, no FX
  conversion), and `totalValueUsd` / `holdingsValueUsd` are summed from those
  native USD figures plus native USD cash — not re-derived by converting the EUR
  pivot back through EUR/USD. A holding that only has an EUR export fallback still
  derives USD from EUR, matching previous behaviour for that narrow case.
- **FX observation timestamp on the overview hero.** `loadEurUsd` now returns an
  `at` epoch-ms alongside the rate; this timestamp is plumbed through
  `buildDashboard` into `OverviewView.fxObservedAt`. The hero FX line renders
  `FX <time>` (clock time when from today, a date once older) with the exact
  instant on hover. The existing "end-of-day FX" tag still covers the
  timestamp-less ECB fallback.

## [4.3.1] — 2026-06-25

### Fixed

- **1D and 1W intraday charts now read like a broker terminal.** The "1 Day"
  curve (`web/src/chart.ts`) gained **regular, clock-aligned axis ticks** instead
  of ticks placed at arbitrary sample positions, so the time axis lands on tidy
  wall-clock boundaries. The "1 Week" view previously broke its line per session
  and added an inter-band gutter, which left a sparse week as disconnected
  "islands" of price action surrounded by distracting whitespace. The session
  bands are now packed **directly adjacent (no gutter)** with **one continuous
  line** connecting across days, while a vertical **separator rule** is still
  drawn at each day boundary. A named `DAY_MS` constant and a more robust
  modulo in the axis test back the change.

## [4.3.0] — 2026-06-25

### Added

- **Smart internal-gap refill for the "1 Day" and "1 Week" intraday curves.** The
  desktop reconstruction (`services/intraday_snapshots_service.py`) already filled
  *trailing* gaps, but a transient **midday hole** — live captures that stalled
  around lunch and resumed, or a session whose morning was never captured — slipped
  through: the coverage guard only measured the first→last *span*, so a curve with
  a wide hole in the middle still read as "covered" and was drawn as a flat
  straight line across the gap for the rest of the session. `_session_is_covered`
  now also rejects any session whose open→first or consecutive-sample gap exceeds
  `RECONSTRUCT_MAX_GAP_SECONDS` (45 min ≈ 3 reconstruction bars), so the next
  render re-pulls and lays its 15-minute grid across the hole. The "1 Week" curve
  applies the same idea per *finished* session: a day whose cached points don't
  reach across at least `WEEK_COVERAGE_FRACTION` (60%) of its open→close — e.g. five
  points all clustered in the morning — is re-pulled to source the day's full set
  of 30-minute bars rather than frozen at a morning-only stub.

### Changed

- **1W graph session-axis redesign (PR #141, previously shipped without a
  changelog entry).** The "1 Week" chart now reads like a broker terminal:
  non-trading time (overnights, weekends, holidays) is collapsed off the x-axis,
  light vertical separators divide trading days, and the line **breaks** between
  sessions instead of drawing a smoothing line across a closed period. On both
  platforms the per-session minimum is raised to **5 points/session**, and the
  Python week curve now **keeps every sourced 30-minute bar** (~13/day, via
  `_pick_session_points`) for each day's real intraday shape, with a build-once
  binary-search forward-fill (`_make_forward_fill`) so repricing many instants no
  longer re-sorts each symbol's bars per point. The web 1W graph drops its
  synthetic interior points (open/close only). See
  `docs/history/weekly_chart_session_axis_plan.md`.

## [4.2.0] — 2026-06-24

### Added

- **Per-provider 429 circuit breaker (`web/src/provider-breaker.ts`).** A Twelve
  Data `429` zeroes its live minute budget for ~60s (escalating to ~2min on a
  second consecutive strike); a Tiingo `429` defers its overflow until the next
  clock `:00`. The hard-refresh escape hatches still only clear the soft Tier-1
  backoff and freshness TTLs — never the budget or the breaker.

### Changed

- **Twelve Data is now always the preferred live provider; Tiingo only catches
  the overflow.** Every metered live-graph provider call flows through a single
  reservation authority (`web/src/reservation.ts`). An independent rate-limit
  audit on `main` (`docs/provider_rate_limit_audit.md`) found that the 1D/1W
  graph and FX layer *counted* every credit it spent but never *limited* the
  scarce Tiingo hourly/daily budget, and that budget reads were non-atomic across
  legs and overlapping builds — so a market-open burst could collectively
  overshoot the per-minute cap. Every graph bar, FX-history, FX-fallback and NAV
  gap-fill leg now calls `reserve(provider, n, now)`, which **atomically
  reads-and-debits** the shared credit ledger (folding in the per-provider 429
  freezes) and returns how many credits were granted; callers fetch only the
  granted count and let the rest degrade to flat quote values. The graph spend
  meters are demoted to **observation-only** (a refund releases credits back to
  the authority) so nothing is double-booked. This closes audit Flags 1–6 and
  Recommendations 1–4; the prefetch/warm-up path now routes through the gated
  capacity split rather than the legacy ungated Tiingo-first pipe.
- **Market-open token-burn fix.** The intraday staleness gate now treats a fresh,
  just-opened session as expected-empty, so a cold start at the US open issues
  **0** intraday-bar requests and derives headline quotes from the sliced daily
  (1W) bars. The prefetch/warm-up bar path routes through the capacity split
  (Twelve Data leads, sliced to the live minute budget; Tiingo takes only the
  overflow) and carries the per-symbol Tier-1 series backoff. See
  `docs/market_open_token_burn_fix_plan.md`.

### Fixed

- **A hard refresh during a provider 429 freeze now issues zero calls to the
  frozen provider** — the breaker is authoritative through the reservation
  authority, so mashing refresh while rate-limited no longer burns wasted calls.

## [4.1.0] — 2026-06-24

### Added

- **Mutual-fund NAVs now move the 1-week curve on both the desktop app and the
  web companion.** Roughly half a typical portfolio can sit in NAV-priced funds,
  whose daily close changes were previously folded into a single flat base for
  the 1W range — so a week of real NAV drift rendered as a straight line. The 1W
  base is now computed per-day across the week window from stored fund closes
  (already persisted to `price_history` / the cache, so no backfill or new table
  was needed), while genuinely static sleeves — cash, savings, and money-market
  funds — correctly stay flat. The 1D curve is unchanged.
- **The web companion gap-fills moving-fund NAV history on quiet days and
  rebases its 1W breadcrumbs against the enriched curve.** Cached per-day fine
  bars are reused first; only the still-missing days are fetched, and a
  capacity-aware split decides how aggressively to pull. Money-market funds are
  explicitly excluded from gap-fill and stay flat.
- **Tiingo is now a budget-gated secondary FX provider on the desktop, on both
  FX paths.** For the live EUR→USD spot, Tiingo backs up the existing keyless
  yfinance primary when yfinance is unavailable or returns a stale (pre-today)
  reading. For the 1D/1W FX history week-base, a Tiingo "today-tip" fill closes
  the most recent day's gap when Frankfurter/ECB errors or returns nothing.
  Both are single, budget-gated calls that never fire on a vanilla install (no
  Tiingo token) and degrade gracefully without any retry storm; Frankfurter/ECB
  remains the sole source of record for FX history.

### Changed

- **Live graph backfill now spends Twelve Data first and lets Tiingo catch the
  overflow.** A capacity-aware provider split routes each 1D/1W time-series pull
  to Twelve Data while its per-minute quota has headroom, pushing only the excess
  to Tiingo — preserving the rarer Tiingo budget while keeping graphs instant
  because prefetch loads everything before a graph renders.
- **Tiingo/Twelve Data budgeting is now provider-aware with two-phase
  reserve/settle accounting.** Credits are reserved worst-case on dispatch (so
  concurrent fan-out can't overcommit) and settled on result — kept or trued-up
  when the provider actually billed, refunded when it didn't (e.g. a non-billing
  error). This mirrors each provider's real metering rather than counting local
  attempts.
- **Overview pull status messages are trimmed and de-duplicated** so a single
  refresh no longer emits repeated or redundant progress lines.

### Fixed

- **A failed or partial intraday fetch is now retried instead of being treated
  as covered.** Both the desktop week-coverage check and the 1D session check
  previously used a presence test — any single cached sample marked a session
  "done" — so a day stuck with one stray point was never re-fetched and rendered
  with a gap. Completed sessions now require their full point coverage to count
  as covered; the current anchor session stays lenient.
- **Repeatedly failing symbols no longer hammer the providers.** A timestamp-
  based, per-symbol 3-strike backoff isolates a misbehaving 1D/1W time-series
  symbol after three consecutive failures, preventing it from burning budget or
  spamming the poll log while leaving healthy symbols unaffected.
- **Quiet-day NAV gap-fills are now self-explaining in the data-polling log** via
  an `onNavBackfill` hook, so a backfill that runs on a day with no live quotes
  no longer looks like an unexplained pull.
- **Legacy yfinance-sourced FX-history rows are purged on boot** so the
  ECB/Frankfurter reference rates remain the single source of record for
  historical FX after the short-lived yfinance overlay was reverted.

## [4.0.4] — 2026-06-24

### Fixed

- **Reopening the desktop app no longer re-downloads the 1D/1W intraday curves
  or re-computes the entire portfolio-lifetime snapshot history on every boot.**
  The deferred network refresh hardcoded `force=True` on the intraday 1D/1W
  re-pull and on the snapshot warm, so a routine reopen of an already-warm cache
  redundantly re-fetched both intraday curves and force-recomputed every settled
  (immutable) day of history — the chief reason boot felt slow even moments after
  closing the app. The three steps now share a single `_is_large_pull()` decision
  (a from-scratch / post-reset / long-absence re-download): a large pull still
  forces a complete rebuild, while a routine reopen runs the intraday re-pulls
  cache-first and warms only the still-missing older days plus a force-refreshed
  trailing 7-day tail (the only window a non-forced warm could leave stale).
- **The 1-week curve now re-pulls a completed past session that is missing
  intraday points.** The week-coverage check treated a session as covered if it
  had *any* cached sample, so a past day stuck with a single stray point was
  never re-fetched and rendered with a gap. A *completed* (non-anchor) session
  now requires its full open/mid/close point triplet to count as covered; the
  current anchor session stays lenient (it is reused via live captures).

## [4.0.3] — 2026-06-24

### Fixed

- **The 1D/1W graph download no longer spends Tiingo twice, skips the
  data-polling log, or flattens the secondary-currency line.** Several fixes to
  the web companion's live graph-bar backfill:
  - **Smart Tiingo gate (`web/src/app.ts`).** Any rapid-fire quote pull that
    leans on Tiingo for speed — the "via backup" round or a from-scratch reset —
    now primes the quote cache from any *stale* 1D/1W graph package first. Each
    bar's newest point doubles as the quote, so the quote pull skips those
    symbols and Tiingo is never spent on both the rapid-fire quote *and* the
    1D/1W graph for one symbol. It self-gates on staleness, so a fully-loaded
    closed-market book downloads nothing.
  - **Fallback usage is now counted live and logged.** The Overview's Tiingo
    "used fallback" line now reads the budget live from the credit log
    (`tiingoBudgetView`) so the graph-bar and FX-history pulls — which spend the
    same Tiingo budget — are tallied too, and the warm-up backfill's spends are
    written to the data-polling log instead of being recorded silently.
  - **Secondary-currency refill (`web/src/intraday.ts`, `web/src/week.ts`).**
    When a curve's price bars are already cached but its FX track is missing, the
    builder now pulls the FX track once so the rebased EUR/USD secondary line
    genuinely diverges from the primary instead of collapsing onto it. Gated on
    having bars to rebase and on not having just attempted FX, so a fully-loaded
    closed-market curve never re-fires once its FX is in hand.

## [4.0.2] — 2026-06-24

### Fixed

- **Money-market / settlement funds no longer show a daily growth value
  (#131).** Funds like VMFXX hold a constant $1.00 NAV by design and genuinely
  never move in price, yet both the desktop and the web companion had started
  rendering a daily move/growth for them (the desktop reported a flat `0`; the
  web derived a spurious move from a repeated $1.00 previous-close bar). Both now
  leave the per-holding daily figure blank (an em dash) — a money-market fund has
  no daily price move to report. Total growth (driven by reinvested dividends) is
  unchanged.
- **The 1D/1W graph no longer over-trusts a sparse exported blob (#127).** The
  web companion springboards its live "1 Day" / "1 Week" curves off the desktop's
  exported session, but it only gated on *freshness* (the blob's `session_date` /
  `end_date`), never on whether the blob actually covered the span it claimed. A
  recent export that shipped just the last day of the week (or only the tail of a
  session) was therefore painted as a full curve, leaving the 1W graph showing a
  single day instead of the week. Both deciders (`web/src/springboard.ts`) now add
  a **completeness gate**: the 1W springboard requires the exported points to span
  nearly all of the trading sessions the window expects up to `end_date`
  (`MIN_WEEK_DAY_COVERAGE`, 90%), and the 1D springboard requires the earliest
  point to begin within the session's opening sliver (`MIN_SESSION_COVERAGE`,
  90%). When the blob is too sparse, the web falls back to building its own curve
  (the live daily/intraday backfill) rather than trusting the stunted export. The
  bar is deliberately strict — a blob must cover almost the whole window, with the
  live tip bridging only the final missing point.

## [4.0.1] — 2026-06-24

### Fixed

- **The 1D/1W value graph now scales its x-axis by elapsed time, not point
  count.** Points were placed by their ordinal index, so a window that happened
  to carry more samples (e.g. extra blob-backed data points concentrated in the
  final hour) stretched across the plot — making that final hour look like the
  whole day. The shared chart now positions each point along a true time axis
  (and spaces the x-axis tick labels evenly along that axis) whenever the labels
  parse as a non-decreasing timeline, falling back to even index spacing
  otherwise. Applies to both the live **1D** and **1W** curves.
- **"Reset cache & re-pull everything" now actually clears the 1D/1W graph's
  saved in-between values (#121).** The Settings reset fired the intraday
  IndexedDB wipe as fire-and-forget and started the from-scratch refresh in the
  same tick; the refresh's smart-backfill read that same store and re-persisted
  the live-tip breadcrumbs, racing the un-awaited `clear()` — so the stale data
  was written straight back and the reset appeared to do nothing. The wipe is now
  `await`ed *before* the rebuild refresh is triggered, guaranteeing it starts
  from an empty store. UI responsiveness is unchanged (the exit + toast still
  fire synchronously; only the data pull waits on the wipe).
- **The login kickoff no longer double-pulls EUR/USD, saving a free-tier credit
  (#122).** At login the warm-up pulls a live EUR/USD spot, then the coalesced
  kickoff refresh fired ~5s later and re-pulled the same unchanged pair because
  the refresh FX call passed `ttlMs: 0`, forcing a fresh pull. The refresh now
  uses a short reuse window (`REFRESH_EURUSD_REUSE_MS`, 45s — deliberately under
  the 60s burst cadence) so only the warm-up→kickoff (and overlapping
  online/visibility ticks) dedupe, while every genuine refresh round and manual
  tap (`force`/`forceAll`) still re-polls a live spot.

## [4.0.0] — 2026-06-24

### Changed
- **Live 1D and 1W are now the default value graphs; the experimental toggle is
  gone.** The Overview "Value over time" chart now ships with the live **1D** and
  **1W** curves always on — no Settings opt-in required. The old
  "Settings → Experimental → Live graphs" toggle has been removed entirely.
- **3M and 6M are now optional ranges, off by default for a cleaner look.** The
  default range strip is `1D · 1W · 1M · 1Y · All`. A new
  "Settings → Graphs → Extra ranges" toggle (**off by default**) adds the longer
  `3M` and `6M` history slices back for anyone who wants them, so the standard
  chart stays uncluttered while power users can opt in.
- **The prefetch FX pull is now logged.** It was previously silent; the login
  warm-up's EUR/USD pull now writes its value, source (live/Tiingo/EOD) and
  fresh-vs-cached status to the `FX` polling-log category, and the routing
  decision itself is spelled out under `LOGIN`. The unlock-screen status line and
  the one-off refresh-glyph spin now also count freshly backfilled graph bars as
  genuinely "pulled".
- **The Settings page is reorganised into tidy, collapsible groups (desktop
  app).** The long flat list of always-expanded sections is now clustered under
  labelled headings (Preferences, Data & connectivity, Portfolio setup, Storage &
  sync, Diagnostics & logging, Reset data). The two everyday controls — display
  preferences and data refresh — stay open; everything else folds away so the
  page is far easier to scan.

### Added
- **Deduplicated value-chart legend and a 1D previous-close reference line
  (web, incorporates #119).** `chartWithTimeframe` now owns the single chart
  legend and redraws it for every preset (history *and* live), so a live preset
  no longer prints the currency legend twice. The live **1D** curve also gains
  the previous-session close reference line the desktop "1 Day" chart draws:
  `buildLineChart` takes an optional `referenceLine` folded into the y-axis range
  and rendered as a muted dashed rule (neutral slate, carrying no gain/loss
  meaning), and `liveCurveToChart` emits it in the active display currency (USD
  verbatim, EUR FX-derived). (Its precision and anchor are refined under
  *Fixed*, below.)
- **Smart-routing login prefetch.** The login warm-up no longer blindly fetches
  quotes — it now decides, entirely from cached state before the blob is even
  decrypted, the *minimum* worth pulling and the cheapest route for it:
  - **NAV funds always route to Twelve Data, never Tiingo.** A mutual fund has no
    intraday series and the 1D/1W graphs never plot it, so spending a scarce
    (hourly-capped) Tiingo credit on one is pure waste. The plan now splits NAVs
    out of any Tiingo rapid-fire and warms them on the cheap Twelve Data primary —
    e.g. "closed market, only 3 mutual funds behind → Twelve Data, funds only".
  - **Stale 1D/1W graphs are backfilled in the same expensive pass.** When a live
    graph is out of date and a Tiingo pipe is available, the warm-up pulls the
    market sleeve's intraday/daily bars (and the matching FX track) now, so the
    graph is warm on first paint instead of triggering a second on-demand pull.
  - **Bars double as quotes (no double-buy).** Each freshly fetched bar's newest
    point is a current mark, primed straight back into the quote cache, so the
    symbols a graph pull covered are dropped from the quote set — one spend serves
    both the graph and the holdings table. Bars merge into the device store, so the
    later dashboard build reuses them rather than re-spending the hourly-capped
    Tiingo budget.
- **A session-status snapshot** is saved on log-out and after every pull (coverage
  flags + market phase + on-device graph day; no prices or secrets), so the next
  login's pre-flight can log the delta against what we last held.
- **Logging verbosity is now a Settings option (desktop app).** A new
  *Diagnostics & logging → Logging* control flips between **Normal** (`INFO`) and
  **Verbose** (`DEBUG`) logging. The change applies immediately (no restart) and
  is remembered across restarts. The section also shows the on-disk log file path
  and offers a one-tap support-bundle download, so capturing *why* something
  misbehaved is: turn on Verbose, reproduce, download the bundle.
- **Much richer debug logging across the data-pull and calculation internals.**
  Price and FX refreshes now log how many symbols/pairs are being pulled, over
  which window, and how many new rows landed; intraday capture and session
  reconstruction log each sample/backfill; the deferred boot refresh logs its
  phases and total duration; and the database reset logs exactly which tables it
  wiped and the per-table row counts.

### Fixed
- **The live 1D "Prev close" reference line now reads in full and sits at the
  right height (web).** Its label was rounded to a k/M axis figure (e.g.
  `$54k`), so the number barely matched where the line was drawn; it now shows
  the exact, locale-grouped amount with cents (e.g. `$53,800.00`), mirroring the
  desktop "1 Day" chart annotation. The rule itself is now anchored on the live
  "today" baseline (`totalValue − todayMove`, per currency) rather than the last
  exported settled point, so it lands exactly where the headline "% today" is
  measured from instead of drifting to hug the live value; it falls back to the
  last exported point only when no live move is known.
- **A refresh no longer claims to be "updating" when there is no connection
  (web).** With the device offline — or online but with no pricing service
  reachable — a cache-fresh round used to sail through silently and read as
  "up to date", and the auto/manual pill still said "Auto-updating prices…".
  The refresh layer now derives an explicit connectivity verdict
  (`classifyConnectivity` → offline / unreachable / online): an offline tick
  skips the network pass entirely and repaints last-known values behind a clear
  **"No internet connection — showing last known prices."** banner (and a
  confirming toast on a manual tap), while a round that landed nothing because
  every provider errored shows **"Couldn't reach any price service — showing
  last known prices."** The false "all prices live" confirmation is suppressed
  unless a service genuinely answered, and the dashboard auto-refreshes the
  instant the browser fires its `online` event.
- **"Reset cached market data" now also clears the 1D/1W intraday curves
  (desktop app).** The cache reset wiped prices, FX and position snapshots but
  left the within-day intraday samples (and the cached split factors) in place,
  so a stale or malformed "1 Day"/"1 Week" graph survived the very reset meant
  to fix it. Both the `intraday_value` and `price_split` cache tables are now
  cleared alongside the rest, so the short-range graphs rebuild from scratch on
  the next refresh.
- **"Reset cache & re-pull everything" now also clears the live 1D/1W store
  (web companion).** The browser companion keeps its intraday bars/tips in a
  separate IndexedDB store that the price-cache wipe never touched, so the same
  stale-1D/1W-graph problem could persist there too. The reset now clears that
  store as well (`TimeSeriesStore.clear()`).

## [3.20.2] — 2026-06-24

### Fixed

- **FX history refresh no longer reports a spurious "Failed" before the ECB
  publishes (desktop app).** When the price refresh runs early in the day, the
  Frankfurter backfill asks for the only missing day — *today* — as a single-day
  window. The ECB doesn't publish its daily reference rate until ~16:00 CET, so
  Frankfurter answers that empty window with `HTTP 404 {"message":"not found"}`,
  which surfaced as a red `EUR/USD fetch failed` provider-status badge even
  though nothing was actually wrong. The adapter now treats a `404` on a date
  range as a benign "no published rates in this window yet" and returns an empty
  series, so the backfill cleanly no-ops instead of recording an error. Today's
  displayed EUR/USD rate is unaffected — it already comes from the live intraday
  spot (yfinance, with a Tiingo backup), independent of the ECB daily history.
  Genuine failures (5xx, network, malformed payloads) still raise as before. The
  ECB-only `fx_history` golden-master invariant is preserved; no fallback rows
  are written into it.

## [3.20.1] — 2026-06-24

### Added
- **Live 1D/1W value graphs now write to the Settings data-polling log.** Every
  graph backfill is recorded under a new `GRAPH` category: which provider it hit
  (Twelve Data Pipe A or Tiingo Pipe B), how many price series it pulled, and the
  credit cost — plus an explicit zero-credit line whenever a render reused the
  exported session/week or the already-stored bars instead of pulling. This makes
  the live graphs' provider traffic visible in the downloadable log alongside the
  quote/FX/blob activity, so it's clear exactly what gets pulled where and when.

### Changed
- **Live 1D breadcrumbs now fully replace the open-market bar re-fetch.** Once a
  session's intraday bars have been fetched once, the free live-tip *breadcrumb*
  trail (roughly one point a minute — finer than the 5-minute bars) carries the
  curve forward on every subsequent build at zero credits. The slow 15-minute
  cadence re-fetch is therefore gone by default: leaving the dashboard open for
  hours now adds **no further bar pulls**, using the data already on the device
  over re-buying near-identical bars. A finite `minRefetchMs` still opts into a
  periodic interior top-up; missing symbols are always backfilled.
- **The live 1D curve now repulls the whole session when you log back in after
  being away.** The breadcrumb trail only grows while the tab is open and
  refreshing; locking the app or hiding the tab pauses refresh, so an absence used
  to leave a flat straight jump from where the curve was left to the live tip. The
  build now tracks how long since the session was actually touched (the later of
  the last bar fetch and the newest breadcrumb) and, while the market is open,
  re-pulls every symbol's bars plus the session FX track once that gap exceeds a
  10-minute window — bridging the dead span with real data instead of a jump.
  Staying open keeps laying breadcrumbs faster than the window, so a
  continuously-watched dashboard never triggers it and spends nothing; only a true
  log-out/log-in-again does, and since the credit is spent anyway the repull grabs
  the full session for the best possible curve.

## [3.20.0] — 2026-06-23

### Changed

- **The login warm-up (live companion) is now market-aware and FX-first.** The
  pre-unlock prefetch used to warm the *same* symbol list every time regardless
  of whether the market was open, and held a per-minute credit back "in reserve"
  for the following EUR/USD pull. It now puts **FX first in line** instead — the
  forex market trades longest and values the whole book, so it is warmed before
  any ticker with no credit reserved away from the quotes — and only spends quote
  credits on what can actually have changed since the last session:
  - **Market open** → only the stocks/ETFs (their once-a-day fund NAVs can't move
    intraday).
  - **Market closed and up to date** → nothing (FX only); no credits spent.
  - **After the close / pre-NAV** → the mutual-fund NAVs still awaiting today's
    publish, plus any market symbol still missing its latest settled close.
  A large (>8) closed-market catch-up rapid-fires through Tiingo in one batched
  request instead of trickling ~8/min through the Twelve Data primary. A new pure
  `planPrefetch` helper captures the policy with unit tests.
- **The login warm-up now pulls the live Twelve Data EUR/USD spot first**, not
  just the keyless ECB end-of-day base rates. Currency is the most relevant mark
  for a USD-booked book, so the prefetch warms the genuine intraday EUR/USD spot
  (one credit, Tiingo backup then ECB end-of-day as graceful fallbacks) ahead of
  any ticker. A still-fresh cached spot (< 15 min) is reused for free, so a
  re-login moments after a refresh spends nothing.

## [3.19.2] — 2026-06-24

### Fixed

- **Manual refresh no longer raises spurious "Data Health" warnings (desktop
  app).** Tapping Refresh always re-pulls every holding to double-check its
  latest value, but the fetch window used to run to *today* unconditionally — so
  on a weekend/holiday, or for a NAV fund during market hours, the request
  covered only non-trading days and yfinance returned an empty frame, which
  surfaced as a `no data` Data Health warning. Each holding's window is now
  *anchored* to the most recent date it can actually be priced: live intraday
  for market holdings while the session is open, otherwise the latest settled
  close, and the latest settled NAV for mutual funds (which never have an
  intraday value). The refresh still re-downloads the newest close/NAV for every
  holding, but never asks for a window that can only come back empty.
- **Automatic price refresh now respects market hours.** The background refresh
  no longer fires off fetches for windows the market can't fill (e.g. repeatedly
  re-requesting a closed session), using the same settled-session logic as the
  manual path via a new `market_hours.latest_settled_session_date()` helper.
- **FX Tiingo budget no longer crashes on `app_config`.** The desktop FX
  fallback charged its daily Tiingo budget against the cache tier, where the
  `app_config` table does not live, raising `no such table: app_config`. It now
  uses the ledger tier, matching the canonical Tiingo fallback wiring.
- **Loop watchdog stops crying wolf after sleep/suspension.** The event-loop lag
  watchdog treated any large wall-clock gap as a stall, so resuming the laptop
  from sleep triggered a false warning. It now also checks that the process
  actually consumed CPU during the gap (`is_cpu_bound_stall`), so a suspended —
  rather than genuinely blocked — loop no longer reports.

## [3.19.1] — 2026-06-23

### Fixed

- **Chart axis labels are now dark-mode proof (desktop app).** The Plotly
  value-over-time graphs were rendered with a fixed *light* template, so their
  ink-coloured axis tick labels, titles, legend and gridlines were drawn for a
  white background and all but vanished against the dark card surface in dark
  mode. Because the server can't know the resolved theme at render time (it may
  be "auto" / follow-the-device), the chart text is now recoloured from the live
  theme tokens in CSS (`--inv-muted` / `--inv-ink` / `--inv-hairline`, which
  already flip with `.body--dark`) — making every chart legible in light, dark
  **and** auto modes. A coloured secondary axis (the dual-currency right axis,
  whose `y2tick` / `y2title` text is intentionally pink) keeps its own colour.

### Changed

- **Value-over-time graphs no longer plot non-market days.** The Overview
  Month / YTD / Year / All ranges and the Yearly history chart drew one point
  per *calendar* day, so weekends and NYSE holidays added flat steps that merely
  repeated the previous session's close. Those non-trading days are now dropped
  from the series and the line's own smoothing bridges the gap, giving a cleaner
  curve. The live "today" tip is always kept so the graph still ends at the
  current value even when opened on a weekend. The intraday Day / Week curves
  already plotted market-time points only. A new `market_hours.is_trading_day()`
  helper centralises the weekday-and-not-a-holiday test.

## [3.19.0] — 2026-06-23

### Added

- **Downloadable data-polling log for the web companion
  (`web/src/polling-log.ts`).** Every meaningful step of a refresh round — which
  symbols were served from cache, which were fetched live, which fell to the
  Tiingo backup (and why), what the per-minute/day budgets were, and where the
  encrypted blob stood — is now recorded in plain language, persisted across
  reloads, and exportable from Settings. It is best-effort and dependency-free:
  in private mode it keeps a small in-memory tail and never throws into the
  refresh hot path, so a number on screen can always be traced to *what actually
  happened*.
- **Honest login prefetch signal.** The post-unlock prefetch now distinguishes a
  symbol that genuinely *failed* a live fetch from one that was merely *deferred*
  by the free-tier budget, reports real coverage on unlock, and only spins the
  Refresh glyph when the prefetch actually pulled something newer — so the login
  signal means something instead of spinning on every unlock.

### Changed

- **Data pipeline audit + hardening pass.** Reviewed the entire data
  pulling / update / "letting me know about updates" pipeline (quote and FX
  loading, free-tier credit budgeting, burst-then-slow auto-refresh cadence,
  market-hours / settled-close handling, the Tiingo secondary provider and its
  NAV canary, and the user-facing degradation toasts/banners). The
  `loadEurUsd` budget computation now clamps remaining per-minute/day credits
  with `Math.max(0, …)`, matching `loadQuotes`' `budget()` so the two budget
  paths stay consistent and a momentary over-spend can never surface a negative
  "credits remaining".

## [3.17.0] — 2026-06-23

### Added

- **Live "1D" and "1W" value-over-time graphs on the web companion, springboarded
  off the desktop's exported session.** The browser companion can now draw the
  intraday "1 Day" curve and the multi-day "1 Week" sleeve, painting them
  *instantly* from data the desktop already captured and only spending live-data
  credits to extend the curve to the current tip. This is gated behind an
  experimental Settings toggle so the default preset row is unchanged.
  - **Export (schema v1 → v2):** the mobile export gains an optional
    `live_graphs` section (`src/investment_dashboard/readmodels/live_graphs.py`).
    The desktop serialises its already-computed 1D session and 1W sleeve as
    **whole-book** points in *both* currencies, produced by the very same desktop
    builders (`build_intraday_value_series` / `build_week_value_series`) so the
    springboarded curve is byte-for-byte the desktop's line. `value_usd` is the
    booked, FX-free figure; `value_eur` carries each point's *own* per-minute
    EUR→USD rate, so the two lines genuinely diverge (never a uniform rescale).
    Points are down-sampled to at most 80 to keep the blob small, and the section
    is stamped with a `Z`-suffixed `captured_at` for honest freshness. The
    section is **absent-tolerant**, so older (v1) blobs keep loading unchanged.
  - **Springboard pipeline (web):** `web/src/springboard.ts` seeds the curve from
    the export and bridges only to the live tip, falling back to a full live
    rebuild (`web/src/intraday.ts` / `web/src/week.ts`) when the export is absent
    or stale. Staleness is **trading-calendar based**, not wall-clock: a 1D
    session is trusted while `session_date === lastSessionDate(now)` (covering
    the fresh, same-session-but-hours-old, and pre-market "yesterday's completed
    session" cases, while flipping to a live rebuild the moment today opens); a
    1W sleeve is trusted while it ends on the current or previous trading
    session, with the live tip supplying the missing latest point.
  - **Live rebuild + caching:** when no usable export exists, the curve is built
    live from Tiingo intraday/daily bars batched through the Cloudflare Worker
    (`web/src/intraday-tiingo.ts`, `web/src/tiingo.ts`) and per-minute FX history,
    cached in a `TimeSeriesStore` (`web/src/timeseries-store.ts`) so repeat opens
    reuse the bars instead of re-fetching them. **Both** the 1D and 1W price
    backfills prefer Tiingo (the 1W curve pulls its daily closes via Tiingo's
    `?daily=` branch, not Twelve Data) and fall back to Twelve Data only when
    Tiingo is unavailable — so a short (2–3 min) session still paints promptly
    without waiting on the Twelve Data per-minute cap.
  - **Worker routes (unified):** the live 1D/1W graph backfills run through the
    single `/price` route via `?intraday=<ticker>` (pinned `resampleFreq=1hour`)
    and `?daily=<ticker>` branches, alongside the `?fxHistory=<pair>&resampleFreq=…`
    batched FX-history backfill — all on Tiingo's hourly reserve so the bulk
    history fetch never steals the live price's Twelve Data slots. Every
    caller-supplied ticker/pair/date/frequency is charset-validated, so the proxy
    stays a closed, non-SSRF target. (There is no longer a separate
    `/iex-intraday` route — the deployed `/price` route serves every Tiingo feed.)
  - **Settings toggle:** an experimental "live 1D & 1W graphs" switch
    (`iv.web.experimentalGraphs`) adds the `1D`/`1W` presets to the chart
    timeframe row; off by default.

### Fixed

- **The live "1D" graph no longer repeats a single date across its x-axis.**
  `web/src/chart.ts` now renders **time-of-day** labels (e.g. `9:30 … 4:00 PM`,
  honouring the device's 12h/24h preference) for sub-day windows — gated on
  `spanDays(dates) < 1 && hasClockTime(...)` — instead of stamping the same
  calendar date on every tick.

## [3.16.0] — 2026-06-23

### Added

- **Tiingo is now the backup live FX provider (EUR→USD) on both platforms.**
  The home-currency spot rate previously had a single live source on each stack
  (yfinance on desktop, Twelve Data on the web companion) with only the ECB
  end-of-day rate as a fallback. Now, when the primary live source can't be
  reached, both apps transparently fall back to Tiingo's `eurusd` mid price
  before dropping to the slower end-of-day rate — mirroring the existing Tiingo
  secondary *price* provider.
  - **Cloudflare Worker:** the `/price` proxy gains an `?fx=<pair>` route that
    proxies `tiingo/fx/top?tickers=<pair>` (pair validated to six letters). It
    reuses the existing `TIINGO_TOKEN` secret, so **enabling it is a redeploy
    only — no new secret or route to configure.** Step-by-step instructions live
    in `docs/tiingo_fx_worker_update.md`.
  - **Web companion** (`src/tiingo.ts` `fetchTiingoEurUsd`, `src/quotes.ts`
    `loadEurUsd`): Tiingo's `midPrice` is consumed directly as USD-per-EUR (no
    inversion) and charged to the same 40/hr·800/day web Tiingo budget. The new
    `tiingo` FX source surfaces as “FX live (backup)”.
  - **Desktop app** (`adapters/tiingo_client.py` `fetch_fx_rate`,
    `services/fx_service.py` `refresh_live_spot`): yfinance stays primary; the
    Tiingo FX backup is budget-gated against the desktop 10/hr·200/day Tiingo cap
    and rejects weekend/holiday (non-today) readings for parity with the primary.
  - **Web companion FX-failure banner:** the live EUR→USD spot pull
    (`loadEurUsd`, now including the Tiingo backup) reports its own `error`,
    which was previously discarded. It is now wired into the degradation banner:
    when the live spot fetch fails and the app falls back to the flat ECB
    end-of-day rate, a "Live FX rate is unavailable — values use the last known
    exchange rate" line appears; if there is no rate at all, it instead warns
    that "portfolio values may be incomplete". A fresh live/backup spot, or a
    still-fresh cached one, stays silent.

## [3.15.1] — 2026-06-23

### Added

- **A visible "backup price source unreachable" signal on both platforms.** The
  Tiingo secondary provider could fail silently: if it was needed (e.g. to price
  a NAV fund like FSKAX that the primary couldn't) but the proxy/Worker was down,
  misconfigured, or serving the wrong payload, the app simply left the holding
  blank with no explanation. Now a Tiingo failure is surfaced explicitly.
  - **Web companion:** the degradation banner gains a clear "Backup price source
    (Tiingo) is unreachable — showing last-known prices" line, and a manual tap of
    the Refresh / "Try the backup data provider now" button toasts the same.
  - **Desktop app:** the automatic fallback path now records a red runtime error
    (toast + Data Health page) when the backup raises, instead of only writing a
    vague line to the log. The manual "Refresh via Tiingo now" button already
    surfaced failures.
  - **Rate-limit aware:** an HTTP 429 (Tiingo's own hourly/daily API quota spent —
    e.g. our self-budget had room but independent use of the same token burned the
    real account quota) is reported distinctly as "rate-limited — API credits look
    used up" rather than the generic "unreachable" message, so the cause is clear.

### Fixed

- **Web Tiingo client no longer swallows a non-array proxy response.** A genuine
  Tiingo IEX reply is always a JSON array; a non-array `200` means the price proxy
  isn't relaying Tiingo (e.g. an un-redeployed Worker serving the encrypted blob
  for `/price`, or a relayed upstream error object). That case previously returned
  silently with no error — masking exactly the misconfiguration above. It now
  raises a classified `PriceError`, which drives the new unreachable signal while
  still preserving cached/last-known quotes.

## [3.15.0] — 2026-06-23

### Changed

- **The first-run "Set up the companion" screen is down to three core fields.**
  It previously presented seven inputs as equals, but for the hosted app only the
  Twelve Data API key and a CORS-enabled data-source URL (the Cloudflare Worker)
  genuinely matter — a raw GitHub release-asset path can't be fetched
  cross-origin, so framing **Data repository** as the primary source was
  misleading and unusable. Setup is now **Price API key**, **Data source URL**
  (primary/required), and **Update prices every N minutes**. The repo, release
  tag and version-file URL inputs are retired (UI + `AppConfig` + storage); the
  meta sidecar auto-derives from the data URL.
- **Quote-cache and auto-refresh merged into one `updateMinutes` interval** that
  drives both the background wake cadence and how stale a cached quote may get,
  so a single knob replaces two that controlled one perceived thing.
- **Theme, Clock format and Auto-lock now appear on the setup screen**, so the
  core preferences are set once, up front, before login.

### Added

- **Portable config export / import (Plan A).** Export the setup to a private
  JSON packet and import it on another device, then review or edit the fields
  before continuing. The packet is `type`/`version` stamped (and the importer
  rejects unsupported versions) so a future passphrase-encrypted, Worker-published
  variant (Plan B) can drop in without breaking older files.

### Migration

- On `loadConfig`, legacy `repo` + `tag` rebuild into the data-source URL and the
  legacy `quoteCacheMinutes` / `autoRefreshMinutes` fold into `updateMinutes`; the
  old storage keys are retired on the first save, so existing installs upgrade
  with no data loss.

## [3.14.0] — 2026-06-23

### Added

- **Tiingo secondary-provider fallback on the web companion.** Twelve Data
  remains the web primary; when it leaves a US ticker missing/stale (including an
  upstream data-quality gap like the FSKAX incident) or its free-tier budget is
  spent, the app now falls back to **Tiingo** for that symbol, reached through the
  existing `web/proxy/` Cloudflare Worker on a new, equally-pinned `…/price`
  route. The Worker injects a `TIINGO_TOKEN` secret server-side, so the browser
  stays Tiingo-keyless. Tiingo self-caps at **40 calls/hour · 800/day** (its 80 %
  share of the shared account, reset at midnight US/Eastern), tracked separately
  from the Twelve Data budget. NAV-priced funds use a **peer-confirmation +
  canary** path so a late evening NAV cycle costs at most one probe before
  fetching confirmed laggards. A discreet caption notes when a price came via the
  fallback, and the Overview footer shows the **Tiingo hourly/daily usage** beside
  the existing Twelve Data budget line. A startup quick-refresh uses the
  (per-minute-uncapped) fallback to repopulate fast when prices are badly
  outdated, throttled to ~once/hour. An optional **Settings → Price proxy URL**
  override is provided; by default it is auto-derived from the blob Worker origin.
  Deploy once with `wrangler secret put TIINGO_TOKEN` (see `web/proxy/README.md`).

## [3.13.2] — 2026-06-23

### Fixed

- **The web Overview/Risk currency overlay (and benchmark line) now rebase to
  whichever time window you pick, not just "All".** The rebased "other currency"
  and benchmark lines were anchored once to the full-history starting value, so
  after slicing to a shorter preset (1M/3M/6M/1Y) the overlay no longer started
  together with the portfolio line — the two lines sat offset and the divergence
  no longer read as the FX move *within that window*. The window slicer now
  re-anchors every rebased overlay (`series-currency`, `series-benchmark`) to the
  selected window's first portfolio point, so the lines always start together and
  the gap between them is the genuine EUR/USD (or benchmark) divergence over the
  chosen duration. Because re-anchoring an already-rebased series only rescales by
  a constant, this is mathematically identical to rebasing the raw series to the
  window start; the "All" view is unchanged.

## [3.13.1] — 2026-06-23

### Fixed

- **A blob-priced mutual fund (e.g. FSKAX) now shows today's move and is
  eligible for the winners/losers movers list, instead of silently dropping
  out.** Previously "today's move" was computed *only* from a live quote's
  `previous_close`, so when the live feed was stale or missing for a holding
  (as Twelve Data's NAV feed currently is for FSKAX, lagging several sessions
  behind yfinance) and the displayed price fell back to the encrypted blob's
  last-known close, the move was `null` — no growth percentage rendered and
  `buildMovers` excluded it. The mobile export now carries a
  `previous_close_native` / `previous_close_date` pair per holding (it fetches
  two recent closes instead of one), and `compute.ts` generalizes the move
  calculation to a current-mark / prior-mark pair: it uses the live quote when
  it applies, otherwise derives the move from the blob's prior close when the
  displayed price is the blob fallback. The existing staleness gate (move date
  vs. the freshest peer session) and movers eligibility then include the fund
  automatically. This is purely a fallback-path fix; live-quoted holdings are
  unchanged.

## [3.13.0] — 2026-06-23

### Added

- **The web Overview and Risk charts now overlay the *other* currency as a
  second line.** When EUR is displayed the USD companion is drawn (and vice
  versa), rebased to share the primary line's starting value — exactly the
  technique the benchmark line already uses — so the two currency lines start
  together and visibly *diverge* by the EUR/USD move over the window instead of
  sitting a meaningless ~1.08× apart on the shared y-axis. The overlay is
  opt-in and uncluttered: it appears only when a live FX rate is known and the
  other currency actually has data, otherwise it is silently skipped (no empty
  toggles), consistent with how presets and the benchmark line appear only when
  meaningful. A "USD (rebased)" / "EUR (rebased)" legend entry and a
  `series-currency` style accompany it.

### Changed

- **The desktop "1 Week" chart now reuses the intraday samples already cached
  for "1 Day" and persists what it fetches.** Intraday-cache retention was
  widened from a single session to a rolling week (the prune cutoff is now the
  start of the oldest recent trading session), so the dense live captures
  recorded for "1 Day" survive into the week window. `week_series_with_fx` now
  reads stored samples first and only fetches sessions with no cached coverage,
  guarding each missing day with a per-session "already fetched" marker so the
  feed is hit at most once per session per missing day. The bars it does fetch
  are written back (same decomposed EUR market-component + per-instant
  `fx_eur_usd` shape the Day path uses), so the week survives reopening instead
  of being recomputed each render. The currency/FX model is unchanged: stored
  samples remain the EUR market component, and USD-native/EUR-derived
  conversion is reapplied at render.

## [3.12.0] — 2026-06-23

### Fixed

- **Risk/Returns info tooltips no longer spill off-screen.** The "i" popovers are
  now measured the moment they open and nudged back inside the viewport on every
  grid column and screen width, replacing the brittle `:nth-child` edge anchoring
  that still let edge-column and narrow-phone tips overflow.

### Changed

- **Calculator overview KPIs span the full width on desktop.** The three summary
  cards (Portfolio value / Holdings / Categories) now lay out as an even
  three-across instead of leaving an empty fourth column.
- **Contributions show how much, not just how many.** A folded contribution year
  now displays the year's total contributed (in both currencies) next to the
  count, and each unfolded ledger row shows both the primary and a smaller
  secondary currency at once — each leg at its own trade-date FX rate, so
  currency drift is visible without toggling.
- **UI selections persist across a currency switch.** Expanded sections
  (Allocation, contribution years, calculator fund lists), the selected chart
  timeframe, the Yearly/Monthly and category/fund toggles, and typed calculator
  inputs are now remembered, so flipping EUR ↔ USD no longer resets where you
  were. Money inputs are stored currency-neutrally (in EUR) and re-seed into the
  active currency.

## [3.11.2] — 2026-06-23

### Fixed

- **Overview "1 Day" graph no longer crashes with `no such column:
  intraday_value.market_value_eur`.** The v3.9.3 rename of the cache-tier
  `intraday_value` column (`total_value_eur` → `market_value_eur`) was applied
  only by Alembic, which migrates the *ledger* tier; a split-DB or packaged
  install (whose cache database is created by `create_all`, which never alters
  an existing table) kept the legacy column, so every intraday query failed.
  Boot now reconciles the pure-cache `intraday_value` table on every start
  across whichever database backs the cache tier — dropping a legacy
  `total_value_eur` table so it is rebuilt on the current schema, and adding the
  per-sample `fx_eur_usd` rate column when a single-file Alembic `head` left it
  off. The table is regenerable (pruned to the current session), so the rebuild
  is safe.

### Changed

- **The support bundle now actually includes the errors it is meant to help
  diagnose.** Alongside the log tail it now embeds the recorded background
  errors and warnings (the Data Health "Recent errors" list, which otherwise
  lives only in process memory and never reached the shared file), a Data Health
  snapshot from the app's own diagnostics, the per-tier database file sizes, and
  the resolved storage paths — all still secret-redacted.

## [3.11.1] — 2026-06-23

### Changed

- **Per-year dividend yield is now trailing-twelve-month, not calendar
  year-to-date.** The Overview footnote and Holdings "Dividend yield" tile
  divide the *last 12 months* of cash dividends by today's value instead of
  this calendar year's. A calendar-YTD window collapses to ~0% in early
  January (e.g. on 2 Jan, before any distribution lands), which made the
  "yield" misleading at the year boundary; a rolling 12-month window stays a
  meaningful annual rate all year round. The footnote/tile now read
  *"… (last 12 mo X)"* rather than *"… (YTD X)"*. The underlying metrics were
  renamed `dividends_ytd_eur`/`dividends_ytd_usd` → `dividends_ttm_eur`/
  `dividends_ttm_usd` and `dividend_yield_ytd_pct` → `dividend_yield_ttm_pct`.

## [3.11.0] — 2026-06-23

### Added

- **Holdings page now leads with a second row of headline KPIs.** Below the
  Total Value / Total Growth / XIRR / Capital Gain row sit four income-and-cost
  tiles, each pairing a rate with the matching money figure in the selected
  display currency:
  - **Dividend return** — lifetime cumulative dividend return, with total cash
    dividends earned underneath.
  - **Dividend yield** — current-year dividend yield, with the year-to-date
    dividends underneath.
  - **Weighted expense** — value-weighted fund fee, with the annual cost per
    year underneath.
  - **Current FX** — live EUR→USD spot, with the change since the previous
    completed trading day underneath.
- **`dividend_yield_ytd_pct` metric** — this calendar year's cash dividends ÷
  current value, a true per-year yield distinct from the lifetime dividend
  return, surfaced on both the Overview and Holdings pages.

### Changed

- **Overview dividend footnote now shows both figures.** It reads
  *"Dividend total return: X% · Dividend yield: Y% (YTD …)"* — the lifetime
  cumulative return next to the per-year yield with the year-to-date dividends.
- **Holdings "Portfolio shape" strip trimmed to four boxes.** Weighted expense
  moved up into the new headline KPI row, leaving Holdings / Best / Worst /
  Most concentrated.

### Fixed

- **Holdings table is no longer cut off — every position is shown in full.**
  NiceGUI's default `.nicegui-aggrid { height: 16rem }` was pinning the grid to
  a short, scrolling viewport despite `domLayout: autoHeight`; an inline
  `height: auto` override lets the grid grow to fit all rows, so the whole
  holdings table is visible at once with no vertical scrolling.

### Added

- **Two distinct hard refreshes in the web Settings → Maintenance section.**
  - **"Force-fetch every price now"** re-pulls *every* symbol immediately,
    ignoring the NAV publish schedules and the market-closed skips that normally
    keep a tap from spending credits on a price that cannot have changed — i.e.
    it behaves as if all holdings were expected to have a brand-new price. It
    keeps the caches and the learned NAV publish windows intact.
  - **"Reset cache & re-pull everything"** (the former "Update all data now")
    still clears every cached price, forgets the learned NAV publish windows,
    re-checks the data file, and re-fetches all quotes and FX from scratch.
  Both still respect the hard free-tier per-minute/day budget (overflow defers).

### Changed

- **"Div. yield" renamed to "Div. return" (web) / "Dividend return (lifetime)"
  (desktop).** The figure is the cumulative *lifetime* cash dividends (incl.
  reinvested) ÷ current value — a lifetime total, not an annualised yield —
  matching the spreadsheet's `Dividends ÷ Closing Balance`. The old "yield"
  label implied a per-year rate and overstated the income rate for portfolios
  held more than a year. The underlying number is unchanged; only the label and
  its documentation were corrected.

### Fixed

- **Settings dropdowns (e.g. the "Clock format" picker) now match the form
  styling.** The `.select` control previously had no CSS and fell back to the
  raw native widget, which looked out of place; it now shares the inputs'
  border, radius, padding, fill and a custom chevron.

## [3.9.6] — 2026-06-23

### Fixed

- **Shutdown now gives instant feedback and reliably ends the session.**
  Confirming "Shut down" used to run the live-web upload synchronously before
  any UI update reached the browser, so the click appeared to do nothing while
  the app kept loading in the background. The confirm now paints a full-screen
  "Shutting down…" overlay immediately, then defers the upload (and the server
  stop) so the overlay actually appears first; the overlay stays up until the
  upload result is reported. When the server stops, the overlay swaps to a final
  "App shut down — you can close this tab" frame that never triggers the
  reconnect machinery and offers a manual close button if the browser refuses to
  auto-close the tab.

## [3.9.5] — 2026-06-23

### Changed

- **Value / equity / drawdown graphs are now currency-correct (USD-native).**
  USD is the booked currency — spot prices arrive in USD — so the USD curve is
  now computed natively with **no FX applied**, and EUR is the FX-derived view
  (not the other way around). Analytics exports a true per-day USD value series
  (`portfolio_value_usd`, built from the desktop USD snapshot bundle) instead of
  rescaling the EUR curve by today's spot, so each currency's history reflects
  the actual rate on every day rather than a single uniform conversion. The web
  companion renders each chart natively in the active currency; the live "today"
  tip uses the live intraday EUR/USD spot, so the USD and EUR graphs legitimately
  differ point-by-point as the FX market moves.
- **End-of-day FX history is sourced from the ECB (Frankfurter), intraday from
  yfinance.** Historical end-of-day EUR/USD marks come from the ECB reference
  rates; an earlier yfinance `EURUSD=X` end-of-day overlay has been reverted (and
  any rows it left behind are purged on boot so the ECB backfill owns those
  dates). yfinance is now used only for the *live and intraday* rates that feed
  the "1 Day" curve. Every figure is still converted at its own point in time —
  each day at that day's ECB rate, never today's.
- **Overview "1 Day" graph uses true per-minute EUR/USD FX.** When the curve is
  reconstructed (now every 15 minutes, down from 30), each back-filled point is
  converted at the EUR/USD rate actually struck at that minute — pulled from
  yfinance's `EURUSD=X` intraday bars — and live samples record the rate they
  were captured at (new nullable cache-tier `fx_eur_usd` column on
  `intraday_value`, added in place). USD stays the booked currency (FX-free); the
  EUR view diverges from it minute-by-minute as the FX market moves, instead of a
  single uniform conversion. Missing bars fall back to the day's settled rate.

### Fixed

- **Overview "1 Day" graph no longer spikes or steps from mutual-fund NAVs.**
  The intraday curve now stores only the *intraday-priced* (market) component of
  the portfolio — stocks/ETFs — and reapplies the constant cash + NAV base
  (mutual funds, money-market funds, cash) at render time. Because once-a-day-NAV
  holdings never enter the intraday variation, a mutual fund's post-close NAV
  revaluation shifts the whole curve uniformly instead of spiking the points
  captured live before it, and a session watched live for only part of the day
  joins its reconstructed remainder on a single consistent basis (no misleading
  step where the two meet). Cache-tier `intraday_value` gains a renamed
  `market_value_eur` column (migration `0014`); the table is regenerable, so it
  is recreated rather than back-filled.

## [3.9.4] — 2026-06-23

### Changed

- **Headline "Total gain" now matches the desktop's capital gain.** The web
  companion previously showed a bare value−cost unrealised P/L, which was too
  small because it ignored cash dividends. The export now carries the
  portfolio-level offsets (net contributions, realized cash dividends and
  lifetime dividend income), so the web reconstructs the desktop's capital-gain
  identity (`live total value + cash dividends − net contributions`) against its
  own live prices. The redundant percentage line was removed from the stat (the
  "Total growth" stat sits right next to it).
- **"Div. yield" now matches the desktop's trailing lifetime yield.** It uses
  the exported lifetime dividend income (incl. reinvested) over the live total
  value instead of a YTD-only figure, fixing the large web/desktop mismatch.
- **Live-data status text is sentence-cased and now reports FX freshness.** The
  coverage notes no longer use all-lowercase fragments and append the FX state
  (`FX live` / `FX end of day` / `FX recent` / `awaiting FX`).

### Fixed

- **Header "Quit" performs a clean shutdown.** The desktop header quit action
  now goes through a dedicated shutdown flow so the app exits cleanly instead
  of leaving the process in an inconsistent state.
- **Refresh-chip tooltip is scoped to the chip.** The refresh indicator's
  tooltip is now attached to the chip itself rather than bleeding onto
  surrounding layout elements.
- **Closed-market price pulls are skipped on manual refresh too.** The "market
  closed, last close already held → don't re-pull" economy now applies to both
  automatic and manual refreshes, before *and* after the close, so we stop
  wasting free-tier credits re-pulling stocks/ETFs whose last settled close is
  already cached.
- **A NAV symbol that returns no price no longer poisons the cache.** Quotes that
  come back without a price are not written to the cache and are not counted as
  fetched, so a single failing fund (e.g. FSKAX) keeps its last-known value and
  is retried instead of overwriting good data with a blank.
- **"Update all data now" resets learned NAV publish windows.** A from-scratch
  re-poll now also clears the learned publish windows so a fund stuck on an old
  NAV re-learns cleanly.

### Removed

- **Colorful border around the "Today's movers" section.** Each mover stays
  colored, but the accent border/glow around the whole section is gone.

## [3.9.3] — 2026-06-23

### Added

- **Settings → "Update all data now".** A maintenance button in the web
  companion's settings that clears all cached prices/FX and re-polls every
  holding from scratch, for the rare case the incremental refresh logic gets
  into a bad state.

### Fixed

- **Late-arriving NAV prices are attributed to the correct US trading day.**
  Mutual-fund / money-market NAVs often publish around (EU) midnight. The
  "expected NAV date" is now anchored to the latest *settled US session*
  (`latestSettledSessionDate`) rather than the viewer's local (EU) calendar
  date, so a NAV arriving at 02:00 CET is back-dated to the right US date and
  the local date roll-over no longer triggers spurious polling or
  mis-attribution.
- **Daily live-data credit budget resets at 00:00 UTC.** The free-tier daily
  allowance is now counted per UTC calendar day (`creditsSpentToday`) to match
  Twelve Data's reset, instead of a rolling trailing-24h window that could
  appear inflated in the morning.

## [3.9.2] — 2026-06-23

### Fixed

- **"Live" now only shows when prices are genuinely live (web + desktop).** The
  live badge/caption is suppressed unless the market is truly open *and* fresh
  data was actually accessed:
  - The Python market clock (`domain.market_hours`) is now **holiday-aware**
    (full NYSE calendar incl. Good Friday, Juneteenth and the observed-day
    rule), matching the web companion — so a randomly-closed (holiday) session
    never reads "live".
  - A shared **live-recency window** (`feed_is_fresh`, 15 min) now gates the
    desktop per-row "As Of" badge and the Daily Growth caption (not just the
    header chip), so a stalled or unreachable feed honestly settles to
    "today"/"as of …" instead of claiming "live".
  - The web headline "Live" badge gains a freshness ceiling (a stale cache no
    longer reads live) and honours Twelve Data's own `is_market_open=false`
    ground truth (catching unscheduled or early-close sessions the modelled
    clock would miss).

## [3.9.1] — 2026-06-22

### Changed

- **"Today's movers" now sits below the value graph on the web too.** It used to
  render above the chart; it now follows the chart and the stats block whose
  notes explain how fresh the data is ("data last pulled…", live coverage,
  budget), matching the desktop, which already places the band directly under
  the value graph. On both apps the leaderboard now reads right after the graph
  (and, on web, the update text) that frame it, and still above the Holdings
  list.

## [3.9.0] — 2026-06-22

### Changed

- **"Today's movers" redesigned (web + desktop).** The winners/losers board is
  now a distinct, attention-grabbing "special notice" band that lays its movers
  out as up to four blocks across on wider screens. Each block leads with the
  stat it was ranked on (the money move for "biggest move", the percentage for
  "top %") shown large on top, with the secondary figure below. On the web the
  band sits just above the Holdings list; on the desktop it moved to directly
  under the value graph.
- Each holding that tops today's movers leaderboard now carries a small badge
  ("Top gainer" / "Top % gainer" / "Top loser" / "Top % loser") in the holdings
  list, so the winners/losers are recognisable in context too.

### Fixed

- **Today's movers now rank in the active display currency.** The biggest-%
  pick is genuinely FX-variant (EUR and USD daily percentages differ as the
  day's FX drifts), so ranking always in EUR could disagree with the figures on
  screen — and the desktop and web apps could name different movers. Both apps
  now rank in the chosen currency, so the EUR/USD views and the two apps agree.

## [3.8.1] — 2026-06-22

### Fixed

- Desktop daily-growth FX caption now matches the web app's rolled-back FX
  display: USD view shows EUR/USD (`€1≈$…`) and EUR view shows USD/EUR
  (`$1≈€…`). The foreign-currency strength percentage convention is unchanged.

## [3.8.0] — 2026-06-22

### Added

- **"Today's movers" overview (web + desktop).** A new dedicated section near the
  top of the Overview gives an at-a-glance read of the day's winners and losers
  without scrolling. Each side shows up to two names: the **biggest money move**
  and the **biggest percentage move** — and when one holding tops both, the
  second slot becomes the **percentage runner-up** so two distinct names always
  show. The board is measured on the freshest price date across the book, so
  before the market opens it reflects the last completed session, and during the
  session only holdings that have already printed today.

### Changed

- **Today's growth is greyed out for holdings that haven't updated yet.** When
  some holdings have repriced more recently than others (e.g. ETFs printing
  intraday while a mutual fund is still on yesterday's NAV), the lagging
  holdings' daily-move figure is greyed with a "not updated today" hint, so a
  glance cleanly separates today's numbers from the ones still to refresh.
  Before the market opens every holding shares the same close, so nothing is
  greyed. Applies to both the web companion and the desktop app.

## [3.7.2] — 2026-06-22

### Fixed

- **Web Calculator no longer overflows its boxes.** Long fund names, category
  labels, large currency amounts, share counts and the live-total hint now wrap
  or shrink within their cards instead of spilling out, across the builder rows,
  per-category fund pickers, summary stats and the generated buy/rebalance plan
  (mobile-first). Achieved with `min-width: 0` / `overflow-wrap` and flexible
  flex-basis on the affected rows.
- **Calculator categories read like the main app.** A holding the user filed
  under an explicit category in the desktop app keeps that category on the web
  (it already rides along in the encrypted export blob); holdings with no
  explicit category now fall back to a friendly, humanised asset-class label
  ("Bonds", "Money market", "ETFs") instead of a raw lowercase slug.

### Changed

- **The web companion version is now shown on the site** (a small `vX.Y.Z` chip
  next to the brand) and is kept in lock-step with the main app's version — both
  are bumped together and a test fails if they ever drift.

## [3.7.1] — 2026-06-22

### Fixed

- **Today's growth is no longer inflated.** The overview "today's move" is now
  valued on a single global price step (holdings off the latest print date are
  forward-filled so they contribute FX-only) instead of summing each holding's
  own previous-close window, which a lagged NAV session could inflate in both
  EUR and USD.
- **FX % now tracks foreign-currency strength** so its sign correctly reflects
  whether EUR/USD rose, with live FX pulled first and the display-relative FX
  conversion flipped (web + desktop).

## [3.7.0] — 2026-06-22

### Changed

- **Web Calculator tab is now an allocation/invest planner** (a port of the
  desktop app's calculator), replacing the previous forward-projection
  simulator. You set a **target mix** — by category (e.g. "20% International")
  or by individual fund — and a cash contribution, and it returns a concrete
  buy-only plan (or, with rebalancing enabled, a buy/sell plan) showing **how
  much to invest** in each fund. It supports per-category value/equal splits,
  fractional or whole shares, "match current mix" / "equal
  weight" presets, and a one-tap **"Load saved target…"** picker that reads the
  target allocations stored in the encrypted export blob. The forward
  projection it replaced still lives **under the Periods tab** (Projection),
  unchanged.
- **Web Calculator now matches the desktop's selected-only category split.**
  A category's % is divided across only the funds you tick — the funds you do
  invest in absorb the whole category target between them, while an un-ticked
  fund keeps its current holding (left to dilute over time) instead of being
  handed a target it never tops up. A category with a positive target but no
  ticked funds is now rejected with a clear prompt.
- **Web Calculator remembers its "allow fractional shares" and "rebalance"
  toggles across reloads** (parity with the desktop's persisted `calc.*`
  settings), and **auto-loads the active saved target on open** so your
  last-saved mix is ready without a manual "Load" click.
- The mobile-export holdings payload now includes a nullable `category` field so
  the web calculator can group holdings into the same category buckets the
  desktop uses (falling back to `asset_class`, then "Uncategorized").

## [3.6.8] — 2026-06-22

Desktop holdings and calculator polish from user feedback (T2, T4).

### Changed

- **Holdings table shows every row, no vertical scrolling.** The AG-Grid
  positions table now uses `domLayout: autoHeight`, growing to fit all holdings
  in full instead of being capped at a fixed-height viewport.
- **Calculator: "Load saved target" button restored with auto-apply.** The saved
  target still auto-loads on open, and a "Load saved target" button re-applies it
  on demand. The redundant "Clear saved target" button is removed since the
  existing "Clear" button already resets the inputs.

## [3.6.7] — 2026-06-22

Live web companion: a cleaner, currency-correct overview hero, a manual
"refresh now" that actually pulls fresh prices, an honest "up to date" signal,
a configurable auto-refresh cadence, and a NAV cache that stops chasing prices
that cannot change.

### Added

- **Manual Refresh forces a fresh market pull.** Tapping Refresh now re-fetches
  market (non-NAV) symbols even when their cached quote is still inside its
  freshness window — the "pull new prices now" path. NAV holdings (mutual
  funds / money-market) are deliberately exempt, since their once-a-day NAV
  cannot have changed, so a tap never wastes credits chasing it. A credit
  reserve guards the free tier: below 10% of the day's budget a tap falls back
  to the normal cache-respecting refresh (with a toast) rather than spending the
  last of the budget at once. A descriptive summary toast reports the outcome
  (e.g. how many holdings were freshly pulled).
- **Configurable auto-refresh cadence.** Settings gains an "Auto-refresh
  (minutes)" field (default 5, max 120) controlling the steady-state gap between
  automatic live refreshes once everything is fresh. An off-cycle manual tap
  also pushes the next automatic refresh out by this interval.

### Changed

- **EUR display shows the FX rate inverted instead of hiding it.** The overview
  hero previously dropped all FX context in EUR display. It now shows the same
  line as USD display, just from the euro holder's side: the reciprocal
  `USD/EUR` quote with the today-deviation percentage flipped (USD display still
  shows `EUR/USD`). The freshness line's FX rate is quoted from the same side so
  the two never disagree. The intraday FX profit/loss money line stays out of
  the hero — that slice lives only in the Risk tab's Currency panel.
- **"Today" growth is currency-correct.** The hero's daily move, the "Today"
  return segment, and each holding's daily change now follow the display
  currency (EUR vs USD) instead of rescaling one from the other, so the figure
  changes honestly with the currency toggle — matching the desktop's
  per-currency daily growth.
- **Cleaner value-basis chip on the hero.** The old "as of …" caption is
  replaced by a compact top-right chip that reads "Live" while the NYSE session
  is open and we hold a same-day quote, "Today" when the freshest price is from
  today, or the date it is from otherwise — so a settled close, weekend, or
  holiday value reads honestly as the day it applies to.
- **"Up to date" is only claimed when data was actually just pulled.** The
  live-coverage summary now asserts holdings are up to date only when a network
  pull landed within the last 60 seconds; a refresh served entirely from cache
  no longer dresses old prices up as current.
- **NAV freshness window widened to 24 hours (was 12).** Outside the evening
  publish window a fund's NAV is never re-fetched until its cached value is more
  than a day old — there is no new price to chase in between, so the longer
  window saves free-tier credits without hiding any update.

## [3.6.6] — 2026-06-22

The Periods tab is reorganised into a two-column layout that keeps the year
groups and the contributions + projection stack visually distinct.

### Changed

- **Periods tab restructured into a two-column layout.** The left column holds
  the per-year groups while the right column stacks the recent contributions and
  an independent projection. On mobile each column collapses to a single
  vertical stack so the tab stays phone-first.

## [3.6.5] — 2026-06-22

### Fixed

- **Patch release.** Routine bug-fix version bump; no functional changes to
  existing behavior.

## [3.6.4] — 2026-06-22

Keep the new "1 Day" close-aware chart strictly colourblind-safe.

### Fixed

- **"1 Day" chart honours the red-green colourblind-safe palette.** The
  previous-close-aware intraday curve added in 3.6.x is now guaranteed to use
  only the Wong colourblind-safe palette and to never rely on colour alone:
  - The "below previous close" tint used a hard-coded vermillion fill
    (`rgba(213,94,0,…)`) that did not match the documented loss **orange**
    (`#E69F00`); the fill now matches `LOSS_COLOR` exactly
    (`rgba(230,159,0,…)`), so the curve is **blue** above yesterday's close and
    **orange** below — never red/green.
  - The previous-close reference line was drawn in the loss orange (implying a
    direction of its own); it is now a **neutral muted slate**, leaving the
    gain/loss read to the curve alone.
  - Direction is now encoded **redundantly, not by colour alone**: the latest
    point is marked with an up/down **triangle** (▲/▼) — a shape cue that
    survives any colour-vision deficiency — in addition to the curve's position
    versus the dashed reference line.
- **Allocation Calculator contribution bar drops its green fallback.** The
  "added contribution" slice resolved to the colourblind-safe `--inv-gain` blue
  in-app, but its hard-coded fallback colour was green (`#21ba45`); the fallback
  is now the Wong gain blue (`#0072B2`) so the bar stays colourblind-safe even
  when the stylesheet variable is unavailable.

## [3.6.3] — 2026-06-22

The settled-day caption is dated by the market, not by our fetch.

### Changed

- **Daily Growth caption stamps the *market* time a settled price is from.**
  In the "TODAY" state (US market closed, today's close already in) the caption
  previously stamped *when we pulled* the price — which simply echoed the
  visible refresh time. It now stamps **when the price is from on the exchange**:
  the data provider's market time (yfinance's `regularMarketTime`, e.g. the
  moment a mutual fund's NAV finally publishes), with our own pull instant
  trailing as "· updated HH:MM". So a settled figure reads, for example,
  "as of 21:59 · updated 22:16" in your display timezone. When the provider
  publishes no market time the caption falls back to the pull instant and then
  to the modelled 16:00 session close, and the clock is still omitted while the
  session is *live* (where it would merely echo the "· live" flag).

### Added

- **Per-instrument provider market time is cached.** The live price refresh now
  records yfinance's `regularMarketTime` alongside the pull timestamp in a new
  nullable `price_cache_metadata.price_market_time` column (Alembic migration
  0013, with a boot `create_all` guard for packaged installs). The capture is
  best-effort and isolated — a quote-timing hiccup never disturbs the price
  refresh.

## [3.6.2] — 2026-06-22

A clearer Daily Growth caption.

### Fixed

- **Daily Growth caption stamps when a settled price is from.** When the US
  market is closed but today's close is already in (the "TODAY" state), the
  caption now stamps *when the price is from* — the moment we last pulled it
  from the data provider, e.g. "as of 22:07" in your display timezone — instead
  of the vague "as of today" (falling back to the modelled 16:00 session close
  when no pull time is recorded). The clock is omitted only while the session is
  *live*, where it would merely echo the "· live" flag.
- **Exchange rate kept under Daily Growth, just tightened — now with its move.**
  The display-relative spot is no longer dropped from the caption; it returns in
  a compact form with its percentage change versus the prior trading day
  (`€1≈$1.0830 (+0.10%)` for USD users, `$1≈€0.9234 (−0.10%)` for EUR users).
  The move is a *percentage only* (no absolute) and reads live while the session
  is open, dropping the verbose absolute/“live FX” detail that made the line
  noisy.

## [3.6.1] — 2026-06-22

A calmer, more legible Analytics tab.

### Changed

- **Single-currency XIRR headline.** The Analytics summary now shows the
  money-weighted return (XIRR) in just the selected display currency. The
  second-currency figure added noise without insight — the headline already
  implies the currency lens — so the stat reads as one clear value.
- **Five-up KPI grid.** The Analytics scalar KPIs are laid out on a tidy
  five-across grid so the headline numbers line up instead of wrapping
  unevenly.
- **Paginated attribution table.** The per-instrument attribution grid now
  paginates (like the other tables) at a fixed height instead of growing the
  grid to fit every row, so a long holdings list scrolls through pages rather
  than overflowing and pushing the surrounding text off-screen.

## [3.6.0] — 2026-06-22

Daily Growth that knows whether the market is open, graphs that remember your
time range, and a Data Health page that tells warnings apart from errors.

### Added

- **Live vs. settled Daily Growth.** While the US market is open (today's stock
  prices are in), the Overview's Daily Growth caption shows the **live** FX rate
  and value with an "as of TIME" stamp plus the day's FX move. After the close
  (or on weekends/holidays) it falls back to the **last open-market day**, that
  day's settled FX rate and change, and an "as of DATE" stamp ("today" written
  out when it was today) — using live FX only if the settled rate hasn't been
  published yet.
- **Sticky graph time ranges.** The Overview value range, Analytics lookback,
  and Projection granularity selections are now remembered across reloads
  (persisted via `app_config`), so a graph keeps the window you last chose.
- **Fetched-symbol report in Settings.** The connectivity card now lists which
  symbols each provider (yfinance / Frankfurter) last fetched.
- **Scroll position restored on refresh.** The Update button (and any reload)
  now returns you to where you were on the page.

### Changed

- **Warnings are no longer shown as errors in Data Health.** `WARNING`-level log
  lines and stray `stderr` chatter (e.g. "returned no data", a UI-responsiveness
  stall) now surface as amber **warnings** — in the toast and on the Data Health
  page — instead of red errors. `BackgroundError` carries a `severity`, set from
  the log record's level and from a `WARNING`-line classifier on the stderr tee.

Saved target allocations now remember how you built them.

### Added

- **No-buy distinction persisted in saved targets.** The Calculator's central
  no-buy flag — funds that count toward the target percentages but never
  receive fresh cash — is now stored per fund on each saved target
  (`target_allocation_items.no_buy`). Loading a saved target restores the exact
  ticked/un-ticked state instead of re-ticking every member.
- **Calculator settings frozen with the target.** Saving also records the
  rebalance toggle (`target_allocations.allow_sell`, off = buy-only) and the
  entry/display currency (`target_allocations.display_currency`), and loading a
  saved target reapplies both so the plan reproduces what you built.

### Migration

- `0011_v3_5_3_allocation_settings` adds the three columns idempotently;
  packaged/split-DB installs gain them through the boot `create_all` guard,
  which now also runs against the config tier.

## [3.5.2] — 2026-06-22

Sharper Analytics, an honest benchmark, a new currency lens, and a Data Health
surface that cleans up after itself.

### Added

- **Currency (EUR ↔ USD) section on Analytics.** A new band of stats spells out
  how the exchange-rate move has affected a euro-based investor who holds dollar
  assets: the current rate vs the average rate you invested at, how far the euro
  has moved since, the slice of your EUR return that came from currency (EUR
  return minus USD return), the FX gain/loss baked into your EUR value, and what
  you'd receive converting the whole portfolio back to EUR now. Backed by the
  pure, unit-tested `domain.currency_effect` module.
- **"vs Benchmark (funded)" KPI.** A money-terms "did I beat the market?" tile
  that compares the portfolio to the *funded* benchmark (see below).

### Changed

- **The benchmark is now funded by your own contributions.** The Analytics
  equity-curve overlay (and the new KPI) invest the *same* deposits/withdrawals
  into the index on the same dates, instead of a single lump sum rebased to the
  window's start — so a dollar-cost-averaged portfolio no longer looks like it
  automatically beats a flat benchmark line over long horizons.
- **Smarter equity curve.** The old cumulative-contributions overlay is now a
  clear **Net invested** (cost-basis) line, with the band between it and the
  portfolio value shaded green when you're ahead and red when you're under
  water — your profit/loss reads at a glance.
- **Analytics headline redesigned.** The lone full-width "Total Growth" card
  (which stretched across the row and left a wall of whitespace) is replaced by
  a tidy three-tile hero band — Portfolio value · Total Growth · Capital gain —
  in the same uniform KPI grid as the rest of the page.
- **Per-instrument attribution table overhauled.** Columns now flex to fit (no
  more horizontal cut-off), P&L and % are sign-coloured, and a pinned **Total**
  row ties the per-instrument P&L back to the portfolio headline. Every holding
  is shown, sorted by P&L.
- **Monthly & Yearly tables read newest-first.** Both period tables are now in
  reverse-chronological order so the most recent period is at the top; the
  charts keep their natural left-to-right flow.

### Fixed

- **Data Health no longer keeps stale notices forever.** Background-error
  notices (e.g. "outdated prices") can now be **dismissed** individually or all
  at once, and they **auto-resolve**: a successful price/FX refresh clears its
  own earlier failure, so a notice disappears once the prices are actually
  flowing again instead of lingering until restart.

## [3.5.1] — 2026-06-22

Web companion: currency-aware growth and risk, a descriptive live-coverage
status, a heads-up when a new desktop export lands (now on automatic checks
too), a "prices all live" confirmation when the staged fill completes, and a
sensible FX line.

### Added

- **Live-coverage status that actually tells you something.** The overview now
  carries a calm inline note — e.g. "13/18 up to date · stocks & ETFs done, 5
  funds still refreshing" or "All 18 holdings up to date" — instead of either a
  60-second floating banner or the opaque "some prices aren't updated". The
  manual-refresh toast uses the same descriptive summary, naming the once-a-day
  NAV funds that lag rather than showing a bare count.
- **Heads-up when a larger update is on the wire.** A manual refresh now always
  performs the cheap encrypted-blob check (the moment you ask "is there anything
  new?"), and loading a genuinely new export pops a small "New data found —
  loading the latest portfolio…" toast. The silent 304/unchanged check stays
  silent. This toast now also fires when the **automatic** background check
  discovers a new export, not just a manual tap, so a fresh desktop publish
  always announces itself.
- **"Prices all live" confirmation.** When a portfolio is large enough that
  prices fill in over several refresh rounds (the free-tier per-minute cap), the
  moment the **last** still-pending holding catches up the app pops a brief
  "All prices live — every holding is now on a fresh price" toast, so the staged
  fill ends with a clear "you're fully up to date" signal instead of silence.
- **FX rate deviation in the hero.** The EUR/USD line now shows both the spot
  rate and how far it has moved today (e.g. "EUR/USD 1.0832 (+0.30% today)"),
  the cause behind the FX P/L slice.

### Changed

- **Growth and risk stats follow the currency toggle.** Period growth (monthly
  and yearly), and the risk/return metrics (volatility, Sharpe, Sortino, max
  drawdown, VaR, beta, alpha, …) now switch between EUR and USD with the display
  currency, matching XIRR and the per-stock growth. The mobile export gained a
  per-trade-date `cost_basis_eur` for each holding and `*_usd` companions for
  the currency-sensitive analytics metrics so the web can show currency-correct
  figures instead of rescaling EUR at today's spot.
- **FX P/L is no longer shown in USD.** The FX-revaluation slice of today's move
  is intrinsically a EUR-side effect (a USD-booked holding only changes in EUR
  when EUR/USD moves; its USD value is unaffected), so USD display now says "FX
  moves your EUR value, not USD" instead of rescaling a meaningless number.

## [3.5.0] — 2026-06-22

A from-scratch redesign of the **Calculator** tab: build a target mix right on
the page (no more trip to Settings), think in **categories** that auto-group
your funds, and read the plan visually.

### Added

- **In-page allocation builder.** The Calculator now defines its own target
  mix — no need to create and activate an allocation in Settings first. Two
  modes: **By category** (e.g. "10 % International", with the funds in that
  category sharing the slice automatically) and **By fund**. Every row shows
  *how much percent it currently has* next to the target input, with a bar that
  overlays the current weight under a target marker.
- **Category fund picker + fair split.** Inside each category you can tick which
  funds to actively invest in and choose how the category's weight is divided:
  **Fair by value** (proportional to current holdings) or **Even**. New domain
  helper `expand_category_weights` does the math (covered by unit tests).
- **Presets & live total.** One-click **Match current mix**, **Equal weight**,
  **Load saved target**, and **Clear**, plus a live total bar. Targets are
  normalised to 100 % on compute, so you can sketch freely without the old
  "weights must sum to 100" friction.
- **Visual buy plan.** The plan now leads with KPI tiles (investing / allocated
  / left over) and a per-fund list showing the add amount (EUR + USD + shares)
  and a bar of the resulting weight versus target.
- **Save as target.** Persist the mix you built as a named target allocation
  (optionally activating it) so it still drives the allocation-drift views.

### Changed

- **Settings de-cluttered.** The busy per-instrument weight-entry dialog has
  been removed from Settings; the *Target allocations* section now lists saved
  targets and links to the Calculator to build new ones.
- **Calculator computes off the event loop.** The page now uses the `deferred`
  `compute` hook (as the other heavy pages do since 3.4.2): it paints its shell
  and a spinner first and gathers the calculator data + active allocation on a
  worker thread (via `nicegui.run.io_bound`), so building a target mix on a
  large portfolio no longer stalls the websocket or trips the reconnect storm.
- Calculator share math now prices holdings in **EUR** (converting USD closes at
  the current rate) so share counts line up with the EUR buy amounts.

## [3.4.2] — 2026-06-22

Keep the desktop UI responsive under load: every heavy page now gathers its
data **off the event loop**, and the slow update/upload tasks were moved off it
too — so one slow calculation, scan or import can no longer stall the websocket
and trip the "disconnected" / reconnect storm on every open tab.

### Changed

- **All heavy pages now compute off the event loop.** The `deferred` `compute`
  hook (introduced for Overview in 3.3.0) is now used by **Holdings**,
  **Analytics**, **Monthly**, **Yearly** and **Projection** as well: each
  page's DB + metrics gathering runs on a worker thread (via
  `nicegui.run.io_bound`) and only the rendering happens back on the loop. The
  websocket stays free to answer heartbeats while the numbers crunch.
- **Data Health gathers off the loop too.** The page now paints its shell and
  spinner first and runs the whole-database health scan on a worker thread,
  instead of blocking the loop before the page could paint.
- **CSV import runs off the loop.** Importing a broker history (parsing + DB
  inserts) and the follow-up live-web republish now run on a worker thread, with
  the Import button disabled and an "Importing…" status while it works — a long
  history no longer freezes every connected tab mid-import.
- **Support-bundle download builds off the loop.** Packaging the log file and
  app context for the "Report an issue" download now runs on a worker thread, so
  a large log can't stall the UI.

## [3.4.1] — 2026-06-22

Minor reliability fixes to the main app: timezone-aware "last update" stamps, a
live refresh that actually advances those stamps, per-holding total growth that
matches the compounded XIRR figure, and an analytics tab that loads again.

### Fixed

- **Timezone-aware "last update" times.** The overview holding card's price
  freshness and the connectivity section's timestamps now render in the user's
  configured timezone instead of naive/hard-coded UTC.
- **Live price refresh advances the "updated" time.** The live tick now writes
  cached closes and the per-symbol `last_refreshed_at` stamps through the cache
  database tier (the one the overview reads under split-DB layouts), so the
  on-screen prices and "updated" time move when live prices update.
- **Per-holding total growth uses the compounded XIRR formula.** Each holding's
  total growth is now the compounded `(1 + XIRR) ^ years` figure (matching the
  portfolio headline) rather than a plain gain/cost ratio, which had badly
  deflated the growth of holdings funded by regular, ongoing contributions. The
  same fix is mirrored in the web companion.
- **Analytics tab loads again.** The equity-curve build now bounds its live
  recompute to a recent trailing window (filling deeper history from the
  background snapshot warm) instead of synchronously revaluing every uncached
  day on the request thread, which had hung the tab on long lookbacks / a cold
  cache.

## [3.4.0] — 2026-06-22

FX-aware, live "today's growth". Today's move now captures the EUR↔USD
revaluation of held positions, not just the security's price move, and tracks
live intraday EUR/USD on both apps.

- **Desktop** sources the live EUR/USD spot keylessly from yfinance
  (`EURUSD=X`) during each price refresh and overlays it onto the ECB daily
  history for *today only* — the headline and per-holding "today" figures move
  intraday with the currency, while every historical mark (and the
  golden-master daily figures) stays byte-stable. The live spot is in-memory
  only and never written to `fx_history`.
- **Web companion** fetches live EUR/USD from Twelve Data (the same provider as
  prices, one credit/min within the free-tier budget) with a graceful fallback
  to the ECB daily rate. Today's move is recomputed as a value delta
  (`value_now` at the live rate minus `value_prevClose` at the prior-close
  rate), the USD move stays FX-neutral, and the hero surfaces the live EUR/USD,
  an "incl. … from FX" split, and an "end-of-day FX" tag when the live rate is
  unavailable.

## [3.3.0] — 2026-06-22

Desktop live-web companion workflow polish — quieter, smarter auto-publishing
and shutdown — plus a money-market profit/loss correction that now flows through
to the web companion, and a smarter update button.

### Added

- **Resilience against disconnects and long calculations.** Several safeguards
  so a single slow calculation no longer takes the whole desktop app down:
  - The **Reconnect now** button now first attempts an *in-place* socket
    reconnect (preserving the page's state) and only falls back to a full reload
    if the socket stays down — it no longer kills a page that was merely busy.
  - A brief websocket stall is ridden out behind the calm "Still working…" hint
    for a short grace window; the alarming "connection lost" banner only appears
    if the drop persists, so it no longer flashes the instant something loads.
  - Heavy page builds can now run their data gathering **off the event loop**
    (new `compute` hook on the `deferred` helper), keeping the websocket
    responsive while metrics crunch; the Overview page uses it.
  - A new **event-loop stall watchdog** surfaces a heads-up (Data Health + log)
    when a long synchronous calculation blocks the UI, turning an invisible
    freeze into an explicit, actionable signal.

- **Debounced auto-publish after manual edits.** Editing, adding or deleting a
  transaction now schedules a single live-web republish 120 seconds after the
  *last* edit, so a burst of manual corrections coalesces into one upload
  instead of publishing on every keystroke. The pending publish is cancelled on
  shutdown (which publishes once itself).
- **Publish notifications.** After an import-triggered or shutdown-triggered
  auto-publish, a short toast reports whether the snapshot was published or
  failed (with a non-sensitive reason). Skipped/disabled publishes stay silent.

### Changed

- **Money-market profit/loss now counts reinvested dividends.** Settlement
  funds (VMFXX, SPAXX …) price at par ($1), so their reinvested dividends were
  folded into the cost basis and cancelled out, pinning gain and growth at zero.
  Those reinvest legs are now excluded from money-market cost basis, surfacing
  the earned dividends as the holding's gain/growth in the desktop overview,
  the mobile export, **and** the web companion.
- **The update button reloads the page as well as the prices.** A user-initiated
  refresh now repaints the page "page first" if prices are slow to arrive, then
  reloads again once the fresh prices land, so the view never feels stale.
- **"Last published" time is shown in your configured timezone** (no longer in
  raw UTC), and the header clock drops its timezone suffix (set the zone in
  Settings instead).

### Changed — shutdown

- **Cleaner log-off.** Shutting down now auto-closes the tab and shows a calm
  "Shutting down… you can close this tab." message instead of the alarming
  "connection lost" reconnect screen.

### Fixed

- **Web: a transient HTTP 404 no longer dead-ends the dashboard.** Only true
  config/auth failures (HTTP 401/403) now route to the Settings error screen;
  every other live-price hiccup keeps the last-known values and shows a soft
  banner, so a refresh can't strand the app on a full-screen error.
- **Web: guard against rate-limit (HTTP 429) self-inflicted bursts.** Free-tier
  credits are now reserved *before* the network fetch, so the login prefetch and
  the first scheduled refresh can no longer each spend a full per-minute budget
  at once (the concurrent double-spend that tripped the 429).
- **Web: quieter refresh status.** The live-degradation banner is now a single,
  non-duplicative line, and the auto-update pill no longer lingers on screen
  between staged burst rounds.
- **Desktop: today's EUR growth no longer inflated by a stale FX gap.** When the
  prior price date's exchange rate is forward-filled from far in the past, the
  EUR daily-growth figure is neutralised to the USD figure instead of absorbing
  months of currency drift into a single day's move.

## [3.2.1] — 2026-06-22

Web companion: a batch of mobile-first UI polish around the chart axis, the live
update animation, and free-tier budget awareness, plus a desktop equity-curve fix.

### Changed — web companion

- **Chart Y-axis now uses "nice" round ticks.** The growth chart picks evenly
  spaced, human-friendly gridline values (1/2/5 × 10ⁿ family) instead of the raw
  data min/max, giving more exact number ticks without widening the axis gutter.
- **The update indicator now actually animates and shows real progress.** The
  Refresh glyph spins for every update (not just manual ones) and stays alive
  across the per-minute burst rounds, filling in an "N of M symbols" count so a
  large watchlist that can't refresh in one free-tier minute still feels alive.
  The deferral banner is calmer and explains symbols will keep filling in.
- **Daily free-tier budget is now paced and surfaced.** Refresh cadence eases off
  automatically as the day's credit usage approaches the 800/day cap, the footer
  shows "Live-data budget today: X / Y credits used", and the status line warns
  when usage is very close to or over the limit.

### Fixed — desktop analytics

- **Contribution equity curve no longer stays flat for transfer-funded
  portfolios.** The analytics equity curve now counts `transfer_in`/`transfer_out`
  as external contributions/withdrawals (matching the metrics service), so
  accounts funded via transfers show a rising contribution line.

## [3.2.0] — 2026-06-22

Web companion: currency-correct growth, clearer data-freshness wording, and a
batch of chart and tooltip fixes — all mobile-first.

### Changed — web companion: growth figures now follow the display currency

- **Growth, gain and XIRR are currency-dependent again.** Percentages and gains
  on the Overview KPIs (Total gain, Total growth, XIRR, this-month / this-year
  returns) and on each holding card (growth, P/L, XIRR) previously stayed on the
  EUR figure even when the display was switched to USD. Because the EUR→USD rate
  drifts between the cash-flow dates and today, EUR- and USD-denominated growth
  genuinely differ, so the companion now exposes both and shows the one matching
  the selected currency — mirroring the desktop's per-currency KPIs. The mobile
  export now carries the USD primitives this needs (`cost_basis_usd` per holding,
  `amount_usd` per cash flow, and USD period openings). When the USD figure can't
  be derived it falls back to the EUR value.

- **The Plan-tab projection input follows the display currency too.** The
  "Annual contribution" field is now labelled with the active currency, seeds its
  default in that currency, and converts what you type back to EUR before
  projecting, so the projection stays consistent in USD as well as EUR.

### Changed — web companion: "prices updated" footer now reports the last data pull

- **The footer states when data was last pulled, not when prices are from.** The
  per-holding "as of" chips already say when each price is from, so the footer
  above Holdings now reports when the app last fetched live data — with a
  "today" / "yesterday" keyword so, for example, a Sunday refresh clearly reads
  as today's pull. The Refresh button's hover tooltip shows the same last-update
  time.

### Fixed — web companion: chart range labels, axis ticks, and the contribution line

- **Charts no longer mislabel a one-year view as "All".** The equity / value
  curve is now exported from inception, so the "All" range really does span the
  whole history and the 1Y / 6M / 3M / 1M presets slice it correctly.
- **The contribution line is no longer flatlined.** With the full-history curve,
  cumulative contributions rise from zero instead of looking flat inside a
  one-year window where existing wealth dwarfs recent contributions.
- **Short-range charts label the x-axis by day.** A one-month view now shows day
  ticks instead of a single month label, with an extra tick or two when there is
  room.

### Fixed — web companion: Risk-tab info tooltips no longer linger

- **Tapping an info "i" now dismisses like a normal tooltip.** On touch devices a
  pinned definition stayed on screen until tapped again; it now closes on an
  outside tap, on Escape, or when focus leaves. On hover-capable devices the tip
  simply follows the pointer and vanishes on mouse-leave.

### Fixed — local app: editing a cash move no longer desyncs its settlement leg

- **Editing or deleting a transaction now keeps its paired money-market
  settlement leg in lock-step.** A deposit/withdrawal/transfer (and every
  imported cash move) is mirrored by an equal-and-opposite settlement-fund leg
  that is hidden from the ledger by default. Previously, editing the visible
  parent left that hidden leg untouched, so the settlement balance silently
  diverged; deleting the parent stranded the leg. The editor now re-derives the
  leg from the edited amount/date (or removes it if the edit zeroes the cash
  flow), and deleting a parent removes its leg too.
- **Works for existing entries.** Imported rows are matched through their
  `:vmfxx` external-id link; legacy manually-added settlement legs (which had no
  link) are matched by their auto-description, account, date and opposite
  amount, so editing transactions already in your database stays correct.
- Newly auto-created manual settlement legs are now linked to their parent and
  hidden by default like the importer's sweeps (reveal them with **Show
  settlement sweeps**); opening the editor directly on a settlement leg now
  steers you to edit its parent instead.
- **Transactions toolbar stays on one line.** The filter/action bar under the
  KPI tiles no longer wraps the **Import** button onto a second row — the action
  buttons are kept clustered on a single, non-wrapping line.

## [3.2.0] — 2026-06-22

### Analytics page
- **Equity curve** now has labelled x/y axes (Date, Value) with gridlines and roomy margins instead of edge-clipped axes; the cumulative-contributions overlay is hidden when no deposits/withdrawals are logged so it no longer renders as a confusing flat line pinned to the bottom.
- **Per-instrument attribution** now uses the same Alpine table theme as the rest of the app (no more out-of-place styling / clipping) and carries a one-line caption explaining it is the per-holding breakdown behind the totals above.
- **Risk metrics** are regrouped into tidy, uniform-width tiles under labelled bands — *Returns*, *Risk & volatility*, *Drawdown & tail risk*, *Benchmark & market* — replacing the ragged, mismatched-size flex rows.

### Holdings page
- Added **Total Growth** and **XIRR** KPI cards to the headline row.
- Portfolio shape now fits on a single row instead of wrapping a lone tile to a second line.
- Re-ordered the per-holding growth columns to **XIRR → Total → YTD → MTD → Today**, adding the previously-missing **MTD** column.
- Roomier table spacing so figures and labels are no longer clipped.

### Added — local app: edit transactions & a much easier manual entry

- **Transactions are now editable (and deletable) right from the ledger.** Each
  row carries a small ✏️ action in a pinned left column — clicking it opens the
  same form pre-filled, so you can correct any row (especially manually-added
  ones) or delete it behind an "are you sure?" gate. There is no toolbar edit
  button; the action lives in the table next to the row it edits.
- **Manual entry no longer makes you do the arithmetic or pick a sign.** You type
  **quantity, price and total** and the form fills in whichever one you leave
  blank and checks the three agree (within a small rounding tolerance) before it
  will save — catching the "these don't reconcile" mistake that previously slipped
  through silently. The **+/- sign is now derived from the kind**: a *Sell* is
  always cash in, a *Buy* always cash out, and a sale's share count is stored
  negative automatically, so logging a sale with the wrong sign is no longer
  possible.
- **Cash transfers fill / deplete the money-market fund automatically.** When an
  account holds a settlement / core money-market fund (VMFXX, SPAXX, …), a
  deposit / withdrawal / transfer in or out now also buys or sells that fund at
  its $1.00 NAV, so the uninvested-cash balance stays correct without you logging
  the move twice. This mirrors the importer's Vanguard settlement-sweep logic and
  can be switched off per entry.

### Changed — local app: broker import is upload-first and more forgiving

- **Import flow reordered so you upload first, then choose the account.** The
  importer modal previously fired the moment a file was picked and dropped the
  file entirely if no account was selected yet. Now the file is stashed on
  upload, the broker/account can be chosen in any order, and the import runs only
  when you press an explicit **Import** button (disabled until a file is staged).

### Changed — local app: live price refresh

- **One refresh indicator, not two.** The duplicate refresh animation in the
  header was removed; the live-update indicator is the single source of truth, and
  it is now clickable to force a manual refresh.
- **Page refreshes now refresh prices too**, and the **auto-update interval is
  editable in Settings** (15 s – 1 h) with a small animated bar at the top of the
  page while an update is in flight.
- **The per-symbol "last updated" time no longer sticks.** Every instrument that
  is actually queried in a refresh is now stamped, so the overview's freshness
  times advance even when the feed returns no new closing price.

### Changed — local app: projection & monthly overview

- **The projection screen shows a single currency** (USD *or* EUR, matching your
  current display choice) instead of always rendering both.
- **The monthly overview now includes the current, in-progress month** and
  computes its month-to-date growth rather than ending at the last completed
  month.

### Fixed — local app: Data Health no longer reports benign Alembic noise

- **Routine Alembic migration log lines are no longer surfaced as "recent
  errors".** The embedded migration runner no longer routes Alembic's INFO logging
  to stderr, and the error reporter additionally ignores INFO/DEBUG-only chunks,
  so the Data Health screen stops flagging a healthy startup as a problem.

### Fixed — web companion: correct USD contribution / period figures

- **Contributions and monthly/yearly figures are now correct in USD.** The
  web companion previously took every figure in EUR and rescaled it to USD by
  *today's* spot rate. For sums of historical cash flows (contributions, period
  net flows/dividends/interest) and point-in-time valuations this double-
  converted any amount originally booked in USD, so the totals did not match
  the desktop. The companion now uses the per-trade-date USD figures the export
  already carries: the `deposits` read-model's `*_usd` / `amount_usd` fields,
  and — newly — the monthly/yearly `*_display` (USD) fields, which the mobile
  export now always emits (it builds the period read-models against a USD
  context) regardless of the desktop's own display currency. When FX history is
  too sparse to convert a figure, the companion falls back to the EUR value.

### Fixed — manual refresh feedback was invisible on mobile

- **Tapping the web Refresh button now always shows feedback.** Two gaps made a
  phone tap look completely inert: (1) a refresh fully served from cache resolves
  in a few milliseconds, so the spinner + "Refreshing prices…" pill flashed for
  less than a frame, and (2) a tap that landed while an automatic background pull
  was already running was silently dropped. The manual feedback is now held on
  screen for a short minimum so it is always perceptible, a tap during an
  in-flight auto-refresh is acknowledged instead of ignored, and every manual
  refresh ends with a brief toast stating the outcome (prices updated, already
  up to date, queued, or a fallback when live data couldn't be reached).
- **The local app's Settings refresh spinner no longer flashes by.** The same
  root cause applied on desktop: `Refresh prices` / `Refresh FX rates` early-
  return without a network call when the data is already current, so the
  button's in-place spinner could appear and vanish within a single frame. The
  spinner is now held for a short minimum so a manual refresh is always
  perceptible there too (the outcome toast was already shown).

## [3.1.1] — 2026-06-21

Desktop price-freshness transparency and a holdings redesign that mirrors the
live-web companion, plus a small web tweak so the per-holding chip shows the
stat that actually matters — and visible feedback for manual and automatic
price refresh across both apps.

### Added — desktop: price-freshness transparency

- **Every holding now says when its price is from.** The desktop app reads the
  same two facts the web companion surfaces — the observation date of the
  latest cached print (`PriceHistory.date`) and the saved fetch time
  (`PriceCacheMetadata.last_refreshed_at`) — and shows them per holding. Money-
  market funds (par $1.00, no feed) are labelled as such instead of faking a
  date.

### Changed — desktop: overview redesign + new Holdings tab

- **The outdated positions table on `/overview` is gone.** In its place every
  holding gets a card (like the web companion's holding rows) with value, daily
  move, total growth, P/L, XIRR, YTD, price, shares, cost basis, expense ratio,
  and its "as of" / "updated" freshness line. Cards are sorted by EUR value,
  largest first.
- **New `/holdings` tab.** The full sortable table moved here, joined by deeper
  detail: a portfolio-**weight** column, an "As Of" column, headline KPI cards,
  and a summary strip (best/worst performer, gainers vs. losers, most-
  concentrated holding, weighted expense ratio).

### Changed — live-web companion

- **The per-holding chip now shows total growth instead of portfolio weight.**
  Growth (unrealised P/L over cost) is the primary read; weight is a secondary
  stat and now lives in the desktop Holdings table.

### Added — visible feedback for manual and automatic price refresh

- **Manual refresh now shows in-progress feedback.** On the web app, tapping
  the header **Refresh** button spins the button glyph and shows a
  "Refreshing prices…" pill until the live data lands. On the local app, the
  Settings **Refresh prices** (and **Refresh FX rates**) buttons show a spinner
  and disable while the refresh runs — the work is offloaded to a worker thread
  so the spinner keeps animating instead of the click silently blocking.
- **Automatic background price pulls are now visible too, and distinct from a
  manual refresh.** On the web app the scheduler's auto-refresh shows a separate
  accent-tinted "Auto-updating prices…" pill. On the local app a new header
  "Live / Auto-updating…" chip (backed by a small `refresh_status` service)
  spins while the post-boot deferred refresh or the periodic live-price tick is
  running and shows the last automatic-update time when idle — so it's clear the
  automatic features are working.

## [3.1.0] — 2026-06-21

Live-web companion (`web/`): mutual-fund (NAV) pricing, the value-over-time
chart, and the benchmark line. This release lands the work from PR #34 (which
had not been recorded here) **and** the follow-up fixes that finally make NAV
freshness correct around market closures.

### Fixed — live-web companion: overview hero & live NAV override

- **The date stamp at the very top of the overview is gone.** The "Updated …"
  line that sat above "Total value" has been removed; freshness now lives only
  where it is actionable — the per-holding "as of" chips and the footer note —
  so the hero is just the headline value and today's move.
- **A fresh Twelve Data pull now overrides a stale or wrong exported NAV on the
  same trading day.** Previously a live NAV only superseded the exported value
  when its value-date was *strictly newer* than the export, so a re-fetch could
  not correct a bad value baked into the export/blob for the current day. A live
  NAV bar now wins whenever it is for the **same or a newer** trading day than
  the exported price; the export is kept only when the live bar is strictly
  *older* (a closed-day carry-forward), so the value never swaps backward onto a
  stale basis.

### Fixed — live-web companion: value chart & holding dates

- **The "Value over time" chart no longer drops off a cliff at the live tip.**
  The exported analytics equity curve was serialized in the desktop's *display*
  currency, but the web companion works in EUR internally (its FX pivot) and converts to the display
  currency at render time — so the curve was effectively converted twice,
  inflating the whole line by the EUR→display factor and leaving a ~16% vertical
  drop where the (correctly-EUR) live total joined the (display-currency)
  history. The export now always emits the curve in EUR, matching every other
  figure in the bundle. Risk/return metrics are scale-invariant, so they are
  unchanged.
- **Removed the redundant date stamp under the chart.** The
  "`<date>` → today · live tip from your current total value." caption is gone;
  a note now appears only when there is something to flag (an incomplete live
  total or a stale holding).
- **Each holding's "as of" date moved to the top row.** It now sits in the space
  between the symbol/NAV pill and the price, instead of on a line under the name.
- **Fallback (non-live) holding dates now show when the value was actually last
  updated.** The export carries a per-holding `last_price_date` (the trading day
  the exported price came from); the web uses it instead of the export date, so
  a fund priced from Friday's NAV no longer reads as "today" when the export was
  taken on a weekend.

- **NAV is now priced from the daily `time_series` endpoint, not `quote`.**
  Twelve Data's `/quote` carries a fund's last NAV forward and stamps it with
  *today's* date even when the market is closed — so on a Sunday (or a mid-week
  market holiday) it looked like a fresh price and revalued the fund onto the
  wrong basis. NAV symbols are now fetched from `/time_series`
  (`interval=1day`), which only emits a bar for a **real trading day**. A
  weekend or holiday produces no new bar, so the exported NAV is correctly kept
  until the fund actually re-strikes. This needs no hand-maintained holiday
  calendar.
- **The exported NAV is superseded by a same-or-newer value-date**, and a live
  value is never stamped with the fetch time — its "as of" is
  the NAV's real strike date. Together with the `time_series` source this fixes
  the "Twelve Data says the fund updated today even though markets are closed"
  bug.
- **Per-fund publish window is learned from observed value-date flips** (PR
  #34) rather than a fixed guess, with a sensible Europe-close bootstrap, so
  NAV polling happens around when each fund actually publishes.

### Fixed — live-web companion: value-over-time chart & benchmark

- **The end-of-line "cliff" is gone.** The chart's final, live point no longer
  drops far below the historical line. It was caused by the bogus closed-day NAV
  above revaluing a fund onto a wrong basis; with NAV freshness fixed the live
  tip sits on the same basis as history.
- **The live tip is only appended when today's total is complete** (PR #34).
  If a holding drops out (missing price/FX), the incomplete sum is no longer
  drawn as a false final-day dip.
- **The benchmark series is rebased to the portfolio's scale** (PR #34) so the
  comparison line is visible alongside the portfolio instead of being pinned to
  the axis floor.

### Changed — live-web companion: freshness shown at the top

- **The last-updated time/date now appears at the very top of the screen.** It
  shows the **exact market time** when a live holding (stock/ETF) updated today
  and live-refreshes, and falls back to a **date** for mutual funds and for
  markets that are closed — matching how a neobroker shows freshness.
- **The "last known" badge is removed.** That bubble is replaced everywhere by
  the price's actual date or time, so the top of the screen always states when
  the figure is from.

### Added — live-web companion: fingerprint-first unlock & idle auto-lock

- **Fingerprint-first unlock.** Once fingerprint unlock is enrolled, the unlock
  screen leads with a single prominent "Unlock with fingerprint" button (with the
  passphrase tucked behind "Use passphrase instead") and **auto-prompts** the
  platform authenticator on load, so a returning user is in with one touch and no
  extra tap.
- **Idle auto-lock.** After a configurable period of inactivity (default **5
  min**, `0` disables) the session clears the in-memory passphrase and returns to
  the unlock screen, so an unattended phone doesn't sit on an open dashboard.

### Changed — live-web companion: Settings reorganised, dark-mode-friendly defaults

- **Settings are grouped and reordered** to lead with **Appearance** (the
  System → Light → Dark theme control), then **Security** (the idle auto-lock
  timeout and a fingerprint-unlock toggle), and finally **Data source** (data
  source, quote cache, blob URL override), so the most-used controls come first.

## [3.0.1] — 2026-06-21

Patch release collecting the post-v3.0.0 follow-up work through PR #36: local-app
responsiveness and diagnostics, live-web companion fixes for real-world hosting and
free-tier data limits, and polish for charts, tables, mobile spacing, settings, and
shutdown behavior.

### Added — local app reliability and diagnostics
- **Live navigation and connection feedback.** A top progress bar, long-load hint,
  immediate connection-lost banner, header status dot, and longer NiceGUI
  reconnect window make slow page builds and websocket drops visible instead of
  feeling like the app is stuck.
- **Clean in-app shutdown.** A header power button confirms and requests a graceful
  server shutdown, releasing the single-writer lock without needing a console or
  process kill.
- **Shareable log files and support bundles.** Logging now writes a redacted,
  rotating `dashboard.log` beside the data directory by default, and Data Health
  can download a support bundle with version/platform/config context plus recent
  log output.
- **Every important error surfaces in the browser.** Warning/error logs, uncaught
  exceptions, asyncio loop failures, unraisable/thread exceptions, and stray
  `stderr` tracebacks now funnel into the same in-app Recent errors tracker, with
  de-duplication to avoid toast floods.

### Changed — local app performance and table UX
- **Monthly/Yearly pages paint immediately.** Their heavy roll-ups now run through
  the deferred spinner helper, and abandoned clients are skipped so rapid tab
  switches do not queue work for dead pages.
- **Yearly no longer cold-recomputes the full history on the request thread.**
  Snapshot refreshes rebuild cached daily values in place instead of deleting the
  cache first, and the Yearly full-history curve bounds synchronous recompute to
  a short recent tail while the background warm fills older gaps.
- **Overview positions are easier to scan.** The table opens sorted by holding
  value, capital gains are sign-coloured, and each row gets a gain/loss stripe
  based on total growth in the displayed currency.

### Added — live-web companion hosting and chart polish
- **CORS proxy for the encrypted blob.** Added a pinned Cloudflare Worker under
  `web/proxy/` plus setup docs so the browser companion can fetch the overwritten
  GitHub release asset through a CORS-enabled URL without putting ciphertext in
  Pages builds or git history.
- **Chart time-range presets.** Overview and Risk charts now offer adaptive
  1M/3M/6M/1Y/All buttons that re-slice already-loaded data on both phone and
  desktop.

### Changed — live-web companion data freshness and free-tier behavior
- **Twelve Data free-tier budgeting.** Quote and FX loading is cache-first, tracks
  rolling per-minute/day credit use, defers overflow symbols instead of failing
  the whole dashboard, and retries transient 429/5xx/network errors with backoff.
  Settings now include a quote-cache TTL knob.
- **NAV polling learns from each fund.** The companion records when a fund's NAV
  `valueDate` actually advances and derives a tighter per-symbol publish window;
  the bootstrap guess now starts around the European close instead of polling too
  early.
- **Desktop web layout uses wide screens better.** The Overview hero/chart,
  Periods spacing, Risk tooltips, and Plan projection layout were widened and
  aligned so tabs no longer jump between different content widths.

### Fixed — live-web companion correctness and failures
- **Unlock failures now explain the real CORS problem.** Browser-generic
  `Failed to fetch` errors are translated into an actionable Blob URL / proxy
  hint, while HTTP, JSON, and missing-blob errors remain distinct.
- **The value-over-time chart no longer draws a false final dip.** Holdings that
  cannot be valued live fall back to the last exported EUR value when available,
  get a `stale value` label, and still contribute to totals; only holdings with
  no usable price/FX/fallback are excluded, in which case the chart stops at the
  last fully valued exported point.

### Added — web companion UI: spacing, collapsible lists, period overview, settings (PR #35)
- **Roomier spacing.** Widened the topbar button gaps and the overall
  content/section gaps, and switched the contributions stat grid to
  `minmax(0, 1fr)` columns so the three figures can shrink to fit instead of
  colliding on narrow phones.
- **Collapsible sections.** A `collapsibleSection()` helper (native
  `<details>` + summary header/chevron) now wraps holdings, the monthly/yearly
  period tables, and attribution, so long lists can be folded away; each
  section remembers its open/closed state per device via `localStorage`.
- **Fuller period overview.** The live current month is synthesised when the
  export omits it (carrying the prior period's closing value forward), and a
  missing first-period growth number falls back to a Modified Dietz computation
  mirroring the desktop app's `_period_query` semantics.
- **In-app settings.** A new gear (⚙) topbar button opens a Settings panel that
  is editable while logged in (data source, cache, blob URL); saving re-runs the
  load pipeline in place. The light/dark/system theme control moved into it.

### Fixed — web companion UI regressions from PR #35 (PR #36)
- **Overview cards no longer bleed together.** `.panel-overview` only received
  its grid (with gaps) inside the desktop media query, so on phones the hero,
  return horizons, KPIs, holdings, and allocation stacked flush against each
  other. A base `display: grid; gap` rule now separates them on mobile too.
- **Contribution rows align with their header.** The recent-contributions
  ledger nested inside the allocation `<details>` panel had no horizontal
  padding, so the "Deposit" label sat flush against the card edge instead of
  lining up with the padded summary header.
- **Clearer projection table.** The Plan projection table gained more row
  spacing and zebra striping for visual separation, and its hypothetical
  figures are now rounded to whole currency units (no misleading cents) via a
  new `formatCurrencyWhole` helper.

## [3.1.0] — 2026-06-21

Smarter, cheaper data movement for the live-web companion: the encrypted blob is
only re-downloaded when it has actually changed, live quotes start warming up
**during login** so the dashboard fills in faster, and quotes are fetched in
priority order (biggest ETFs/stocks first, then mutual funds). Includes one
Cloudflare Worker redeploy and an automatic, publisher-controlled version stamp.

### Added — only re-download the blob when there is a newer version
- **HTTP conditional fetch.** `web/src/blob.ts` gains `fetchEnvelopeConditional`,
  which sends `If-None-Match` / `If-Modified-Since` from the cached validators so
  an unchanged blob comes back as a bodyless **304 Not Modified** — no transfer,
  no decrypt. Validators (`ETag`, `Last-Modified`) are cached alongside the
  envelope (`cache.ts` `writeCachedEnvelope`/`readCachedEnvelope`).
- **Publisher-controlled version stamp (robust fallback).** The desktop publisher
  (`services/publish_service.py`) now uploads a tiny `portfolio.meta.json`
  sidecar next to `portfolio.enc` on every publish, carrying a SHA-256 of the
  encrypted blob (`build_meta`). The companion fetches this few-byte file first
  (`fetchBlobMeta`) and skips the blob entirely when the version is unchanged —
  the most reliable "is there a newer export?" signal, fully under your control.
- **Cheapest-signal-first refresh.** `App.maybeRefreshBlob` now checks the meta
  stamp, then a conditional GET, and only pulls ciphertext on a genuine change.
  The old fixed 2-minute re-download guard is removed (the check is now near-free).
- **Near-free freshness polling.** Once the auto-refresh settles into its slow
  steady-state cadence, it piggy-backs the cheap meta/304 check so a fresh
  publish is picked up automatically within minutes — without reopening the app.
- **CORS proxy update (`web/proxy/`).** The Cloudflare Worker forwards the
  conditional headers, relays upstream **304**s, exposes `ETag`/`Last-Modified`
  via `Access-Control-Expose-Headers`, and serves the sidecar on `?meta`. **You
  must redeploy the Worker once** (`wrangler deploy`) — see `web/proxy/README.md`.

### Added — faster live data at login
- **Warm-on-login prefetch.** `App.prefetchLiveData` starts fetching quotes for
  the symbols it already knows about (from a cached plan) **while you type your
  passphrase and the blob decrypts**, so the first post-login paint is live
  instead of starting the per-minute clock from zero. EUR FX is fetched in
  parallel. The work writes into the same caches the real refresh reads and
  honours the shared free-tier credit budget, so it can never double-spend.
- **Cached symbol plan.** A small `iv.web.symbol_plan` cache (`cache.ts`
  `readSymbolPlan`/`writeSymbolPlan`) persists the priority-ordered tickers +
  coarse sizes from the last refresh — tickers/sizes only, never decrypted data.

### Changed — prioritised fetch order
- **Biggest first, ETFs/stocks before funds.** `compute.buildFetchPlan` orders
  the live fetch as: market holdings (ETFs/stocks) largest-EUR-first, then
  fetchable mutual funds largest-first. Money-market funds remain never-requested
  (NAV pinned at $1). Under the free-tier per-minute cap, the most impactful
  prices now land first.

### Settings
- **New "Version-file URL override" field** in the Settings menu, mirroring the
  existing Blob URL override. Leave it blank to derive the sidecar URL from the
  blob URL automatically; set it only if the meta file lives elsewhere
  (`config.ts` `resolveMetaUrl`, new `metaUrl` config key).

## [3.0.0] — 2026-06-21

The **v3.0 live-web companion** lands: an encrypted publish pipeline and an
in-browser dashboard that decrypts and renders your portfolio client-side, plus
an installable PWA, desktop auto-publish triggers, a public-repo security scrub,
and structured per-row broker imports. This release also folds in the portable
bundle first-start fix that shipped under 2.11.x.

### Added — v3.0 live-web companion, Phase 5 "PWA + auto-publish + public scrub"
- **Installable PWA (`web/`).** A web manifest (`public/manifest.webmanifest`),
  a brand SVG icon (`public/icon.svg`), and a service worker (`public/sw.js`)
  make the companion add-to-home-screen capable and offline-ready. The worker
  caches **only the public, static app shell** — never the encrypted blob, the
  live price/FX responses, or any decrypted data (which stays in memory). It is
  registered (production builds only) by `src/pwa.ts`.
- **Auto-publish triggers (desktop).** `services/auto_publish.py` republishes the
  encrypted live-web blob **after every successful import** and **on graceful app
  close** (proposal §5.4). Both triggers are individually toggleable in
  **Settings → Live web companion** and stay dormant until the master switch is
  on. Publishing is best-effort and never raises, so a publish hiccup can never
  break an import or block shutdown.
- **Public-repo security scrub (proposal §7).** Added `SECURITY.md` documenting
  the encrypted-blob trust model ("the ciphertext is public, the passphrase is
  everything"), `.gitignore` blocks so real broker exports / audit snapshots
  can't be re-added, "this repo is PUBLIC" guard-rail headers on
  `mobile_export.py` / `publish_service.py` (§7.4), and an automated
  public-readiness guard (`tests/test_public_readiness.py`) that fails if a
  secret or real-data file is ever tracked.

### Added — v3.0 live-web companion, Phase 3 "web hero"
- **Browser front-end (`web/`).** A Vite + TypeScript single-page app deployed
  to GitHub Pages that downloads the encrypted `portfolio.enc` blob, decrypts it
  **in the browser** with the mobile passphrase (WebCrypto PBKDF2-HMAC-SHA256 →
  AES-256-GCM, mirroring `storage/blob_crypto.py`), fetches live quotes (Twelve
  Data) and EUR FX (Frankfurter), and renders a live **Overview + per-holding**
  dashboard — total value, today's move, total gain, and XIRR (portfolio and
  per holding), all computed client-side.
- **Ported return maths with a parity suite.** `web/src/returns.ts` re-implements
  the `domain/returns.py` leaf functions (XIRR, CAGR, annualise, growth
  variants) on decimal.js. `web/test/returns.parity.test.ts` replays the
  committed `tests/parity/vectors.json` so the browser numbers can never silently
  drift from the desktop, and `web/test/crypto.test.ts` decrypts a committed
  golden envelope produced by the Python crypto to prove interop.
- **Setup + unlock UX.** A device-local setup screen stores the Twelve Data API
  key and data-source repository in `localStorage` (never in the repo); the
  passphrase is held in memory only and dropped on "Lock". NAV-only and
  last-known-price fallbacks are labelled explicitly, and gain/loss colours use
  a colourblind-safe blue↔orange palette.
- **CI + Pages wiring.** A new `web` job in `ci.yml` runs the typecheck, parity +
  unit tests, and production build; `pages.yml` now builds `web/` with Vite and
  publishes `web/dist`.

### Added — v3.0 live-web companion, Phase 2 "crypto + publish"
- **Encrypted publish pipeline for the browser companion.** New
  `services/publish_service.py` orchestrates export → encrypt → publish:
  it builds the minimized mobile export (Phase 1's
  `readmodels.build_mobile_export`), seals it into an AES-256-GCM envelope, and
  overwrites a single `portfolio.enc` asset on a fixed GitHub release so old
  ciphertext never accumulates in git history.
- **AES-256-GCM envelope crypto** (`storage/blob_crypto.py`): PBKDF2-HMAC-SHA256
  at 600,000 iterations, random salt/nonce per publish, ciphertext and tag
  stored separately so the browser's WebCrypto code can recombine and decrypt
  with zero JavaScript crypto dependencies. Tampering is detected on decrypt.
- **Keyring-backed secrets.** The mobile passphrase and the GitHub fine-grained
  PAT are stored in the OS keychain alongside the SQLCipher passphrase — never
  in the repo, `.env`, or logs.
- **New CLI `inv-dashboard-publish-web`** mirrors `inv-dashboard-export-snapshot`
  for manual/scheduled publishing, with `--refresh` and a `--output` dry-run
  that writes the encrypted blob to a local file.
- **Settings → Live web companion panel** captures the repo, passphrase, token
  and include-transactions toggle, and offers a "Publish now" button plus a
  last-published indicator.
- **New settings** (`INV_DASHBOARD_` prefix): `publish_enabled`, `publish_repo`,
  `publish_release_tag`, `publish_token`, `mobile_passphrase`,
  `publish_include_transactions`. All additive and off by default.
- New dependency: `cryptography>=48.0.1` for AES-GCM.

### Fixed — portable bundle first-start

Bug-fix work for the portable bundle's first-start experience.

- **First start no longer crashes with `no such table: app_config`.** A fresh
  install resolves to a split-DB layout (separate `ledger`/`config`/`cache`
  files), and the portable bundle ships no Alembic, so boot falls back to
  `create_all`. That fallback only built each tier's tables in its own file, so
  the ledger database had no `app_config` table — yet config-tier reads (the
  benchmark symbol, display currency, persisted storage paths) still run on the
  back-compat ledger session. The first page render therefore 500'd before the
  user could pick where their database goes. Boot now mirrors Alembic migration
  0001 and builds the full schema on the ledger database, so those reads
  resolve. `create_all` stays idempotent, so existing installs are unaffected.

### Changed
- **The live-web companion now works out of the box — no `[encrypted]` extra
  needed.** The OS-keychain dependency (`keyring`), used to store the mobile
  passphrase and GitHub publish token, moved from the optional `[encrypted]`
  extra into the core dependencies. The `[encrypted]` extra is now *only* the
  SQLCipher driver (`pysqlcipher3`) for optional encryption-at-rest of the local
  synced database tiers. Keychain-related UI messages no longer tell you to
  install an extra.
- **The portable ZIP extracts much faster.** The bundle is now slimmed before
  zipping — bundled `pip`/`setuptools`/`wheel` (unused at runtime; the portable
  launcher never self-updates) and all `__pycache__` bytecode caches
  (regenerated on first import) are pruned, and the archive uses optimal
  compression. This removes thousands of tiny files, the main cause of the slow
  unzip.

### Added — broker import: structured per-row reporting (audit D2–D5)
- **Imports no longer abort on the first bad row (D3).** The Fidelity / Vanguard
  CSV and Vanguard XLSX parsers now collect per-row problems into a structured
  `ParseReport` and keep going, so a single unknown transaction type no longer
  discards an otherwise-good 100-row import. Skipped rows (with their source
  line numbers) are reported in the Transactions import summary.
- **Light row validation (D4).** Parsed rows are checked for a non-negative
  price and that `amount ≈ quantity × price` (± fees) on trade rows; failures
  are surfaced as warnings while the row is still imported.
- **US-locale assumption documented and enforced (D5).** Decimal/date parsing
  is centralised in `adapters/locale_parsing.py`; an EU-locale value (comma
  decimal, `DD/MM` date) now raises `LocaleError` and is reported per-row
  instead of being silently mis-parsed.
- **Unresolved symbols surfaced (D2).** When the data provider returns nothing
  for a symbol (delisted, a typo, or offline), the enrichment service reports it
  and the importer lists it under `unresolved_symbols` in the import summary.

## [2.11.0] — 2026-05-31

Performance pass: the same numbers, computed with far fewer round-trips, and
the heavy historical rebuild moved off the page-render thread. The trading-day
live-price refresh is unchanged — intraday prices keep updating exactly as
before.

### Changed
- **Daily equity curves load in bulk instead of day-by-day.** The Overview
  value-over-time chart and the Analytics equity curve previously walked the
  selected range one calendar day at a time, and *each* day reopened a
  cache-tier session for the snapshot **and** reloaded the entire EUR→display
  FX rate series — roughly 365 cache sessions and 365 full FX scans for the
  default one-year view, all on the request thread. A new
  `snapshots_service.series_in_currency` reads every cached snapshot in the
  window in a single query, loads the FX series once, and only recomputes the
  days genuinely missing from the cache. The plotted values are identical; only
  the round-trips change (`services/snapshots_service.series_in_currency`,
  `ui/pages/_overview_query.build_value_series`,
  `ui/pages/_analytics_query._build_curve`).
- **The snapshot cache is warmed in the background after a refresh.** The
  deferred network refresh drops every cached daily snapshot once fresh prices
  and FX land, so the *first* Overview/Analytics render used to rebuild the
  whole history day by day on the UI thread — the slow first load (and the
  occasional "connection lost"). A new `_warm_snapshots()` boot step now
  recomputes that history over the portfolio lifetime on the post-boot
  background thread, so the first render reads cached values
  (`boot._warm_snapshots`, `services/snapshots_service.warm_range`).
- **Each page navigation opens one chrome session instead of three.** The
  shared `page_frame` header/sidebar read the theme, onboarding gate, display
  currency, and clock in three separate transactions on every tab switch; they
  now share a single session (`ui/layout.page_frame`).

## [2.10.2] — 2026-05-31

Fixes the "vs market" comparison and the empty analytics benchmark overlay, and
removes a double-count that inflated the portfolio XIRR.

### Fixed
- **Benchmark history was invisible in split-DB mode.** `benchmark_service`
  read and wrote the benchmark's close series through the *ledger* session, but
  `price_history` is a cache-tier table — so split-DB installs saw only a
  handful of closes (whatever happened to be in the ledger copy), collapsing the
  analytics comparison curve onto the x-axis and starving the "vs market"
  verdict. `get_series`/`refresh_history` now route through
  `cache_read_session`/`cache_write_session` like the rest of the price feed
  (`services/benchmark_service`).
- **Benchmark history is now backfilled over the portfolio lifetime.** Boot
  never called `refresh_history`, so benchmarks the user doesn't already hold
  had no curve at all. A `_refresh_benchmark()` step now runs in both the
  synchronous and deferred network-refresh paths, fetching from the earliest
  transaction date (`boot`).
- **"Vs market" is now an apples-to-apples XIRR comparison.** The verdict
  compared the portfolio's *legacy simple* growth (`(V−C)/C`) against a raw
  two-close price move of the benchmark — two different methods over two
  different horizons, which is what produced the nonsensical "66 % vs 2.87 %".
  It now simulates the portfolio's own external contributions into the benchmark
  and compares the resulting **benchmark XIRR** against the **portfolio XIRR**,
  expressing both as the compounded total growth `(1 + XIRR) ^ years − 1` the
  overview already headlines (`services/benchmark_service.simulate_benchmark_xirr`,
  `ui/pages/_overview_query.compute_market_verdict`, `ui/pages/overview`).
- **Distributions swept into in-portfolio settlement funds no longer inflate
  XIRR.** Dividends/interest paid into a money-market settlement fund
  (VMFXX/SPAXX) are already captured by that fund's terminal value; counting
  them again as XIRR outflows double-counted the cash. Accounts that hold a
  money-market fund are now treated as cash-retaining
  (`services/metrics_service`).

## [2.10.1] — 2026-05-31

Investigates the residual ~8–10 % gap between the developer audit export and the
authoritative `Investments.xlsx` historic balances, and adds a UI flag for
instruments whose cached price feed is corrupt.

### Added
- **Inaccurate-price-history warning.** When an instrument's cached price
  history contains a non-positive (zero or negative) close — a value yfinance
  occasionally returns for a missing print, which then forward-fills into every
  historical valuation that lands on it — the Overview now shows a red banner
  naming the affected symbols, and the audit export carries a
  `price_data_warning` flag per position. This is distinct from the existing
  zero-*value* warning (which only catches a holding worth zero *today*): the
  new flag surfaces instruments whose *past* numbers are silently understated
  (`prices_repo.instrument_ids_with_nonpositive_close`,
  `prices_service.instruments_with_price_anomalies`, `ui/pages/overview`,
  `ui/pages/_overview_query`, `readmodels/overview`).

### Investigated
- **Historic divergence root cause (split back-adjustment).** The remaining
  divergence is traced to stock splits: yfinance returns *split-adjusted*
  (back-adjusted) closes for all history, but the ledger applies a split as a
  share-count change only on the split date. For any date *before* a split the
  dashboard multiplies the pre-split share count by the post-split-adjusted
  (smaller) price, understating that holding by the split ratio. The two splits
  in the data (SCHK 2:1 on 2024-10-11, VUG on 2026-04-21) each leave a visible
  step in the spreadsheet-vs-dashboard gap, and the gap vanishes once both
  splits are reached — fully explaining the historic understatement. The fix is
  scoped in `docs/history/v2.10.1-plan.md` and shipped below (Option A).

### Fixed
- **Split back-adjustment in historical valuation.** Past-date holdings are now
  valued on the same adjustment basis as the price feed: when valuing an
  as-of date, the share count is scaled by the cumulative split factor of every
  split that occurs *after* that date, so a pre-split date multiplies the
  *adjusted* share count by yfinance's *adjusted* close instead of understating
  the holding by the split ratio. The today path (no future splits ⇒ factor 1)
  and money-market par-pricing are unchanged, and cached daily snapshots are
  already cleared on each boot refresh so historic closing values recompute.
  This closes the ~8–10 % historic gap on `SCHK`/`VUG` against `Investments.xlsx`
  (`services/positions_service.compute_positions`).
- **Splits are corrected even for instruments sold before the split.** The split
  factor is now sourced from the market-data feed's authoritative corporate-action
  history, not only from ledger `split` rows. A split that happens *after* the
  user sells a holding never appears as a ledger row (brokers only record splits
  for shares you still hold), yet yfinance still back-adjusts that instrument's
  whole price history for it — so previously-owned tickers like `SCHD`/`VGT`
  were understated on every date they were held. A new device-local
  `price_split` cache table is populated on each boot refresh
  (`prices_service.refresh_splits`, `adapters/yfinance_client.fetch_splits`),
  and historical valuation prefers the feed factor
  (`prices_service.cumulative_split_factor_after`), falling back to the ledger
  `split` rows only when no feed data is cached yet (offline-safe). Repointing an
  instrument's ticker now also invalidates its cached splits
  (`models/price_split`, `repositories/splits_repo`, migration `0008`).

Reconciles the developer audit export with the authoritative `Investments.xlsx`
after it diverged on four distinct valuation defects, plus two UX/robustness
improvements.

### Added
- **Show settlement sweeps toggle.** Auto-generated Vanguard settlement legs
  (`external_id … :vmfxx`) are now hidden from `/transactions` by default via a
  new `LedgerFilters.hide_settlement_sweeps`, with a **Show settlement sweeps**
  toggle to bring them back. They remain in the ledger, so VMFXX valuation is
  unchanged (`ui/pages/_ledger_query`, `ui/pages/transactions`).

### Fixed
- **Fidelity share distributions are no longer booked as dividends.** Schwab's
  2-for-1 `SCHK` distribution arrives as `DISTRIBUTION, Type=Shares, blank
  price, qty=26.1` and was mapped unconditionally to `dividend_cash` — dropping
  the shares and inventing a ~$728.97 dividend. The `Type=Shares` form (non-zero
  qty, no price) is now reclassified to `split`; genuine cash dividends
  (`Type=Cash`, qty 0) are untouched. Alembic `0007` repairs already-imported
  rows so `SCHK` resolves to 53.145 shares and the 2024 dividend spike is removed
  (`adapters/fidelity/parser`, migration `0007`).
- **Single dividend-income definition.** Dividend income is now recognised once
  per distribution: reinvested legs valued at `quantity × price` (capturing VMFXX
  interest whose cash leg is `$0`), paired cash legs skipped, and un-reinvested
  cash counted. Metrics separate **income** (KPI / yield / yearly) from
  **realized cash** (capital-gain add-back), which previously double-counted
  reinvested dividends (`domain/dividends`, `metrics_service`).
- **Withdrawal sign convention.** The deposits and period queries re-subtracted
  already-negative withdrawals (effectively adding them) while `metrics_service`
  netted them correctly. All paths now net withdrawals once, correcting
  contributions, net flow, growth % and XIRR (`_deposits_query`,
  `_period_query`).
- **Historic valuation leading-gap backfill.** Price / FX refresh only extended
  the cache forward, so a cache starting later than the earliest needed date left
  early months valuing holdings at zero (~11–13% understatement). Refresh now
  refetches from the earliest needed date when a leading gap exists
  (`prices_repo.earliest_price_date`, `fx_repo.earliest_rate_date`,
  `prices_service`, `fx_service`).
- **Early non-reinvested dividends.** Income recognition now treats a
  `dividend_cash` row with no paired reinvest on the same
  `(account, instrument, date)` as income, covering the early cash-dividend
  period (`domain/dividends`).

## [2.9.8] — 2026-05-31

### Added
- **Developer audit export.** Settings → Developer tools can now download the
  full dashboard snapshot — the same read-model the mobile API serves, covering
  overview KPIs and positions, deposits, the raw ledger, the monthly/yearly
  period tables, analytics and the calculator — as a pretty-printed JSON
  document for offline reconciliation. The panel is gated behind a configurable
  developer password (`INV_DASHBOARD_DEV_PASSWORD`), verified with a
  constant-time comparison, and stays hidden/inert when no password is set
  (`services/audit_export_service`, `ui/pages/settings`, `config`).

## [2.9.7] — 2026-05-31

Follow-up to the 2.9.6 valuation bundle: makes preset/imported instruments
fully editable, surfaces held-but-unpriced holdings, and stops money-market
funds showing an inconsistent single-day growth.

### Added
- **Zero-value warning.** When a holding has shares but values to `0` because
  no price could be sourced (e.g. a ticker that stopped pricing), the Overview
  now shows a red banner naming the affected symbols — that state is abnormal
  and understates every downstream total, growth and allocation figure, so the
  numbers can't be trusted until it prices again (`positions_service`,
  `_overview_query.position_rows`, `ui/pages/overview`).

### Fixed
- **Instrument ticker & native currency are now editable.** The Settings →
  Instruments editor only exposed name / asset class / category / TER, so a
  preset or imported line that resolved to the wrong ticker (e.g. a DAX line
  that never priced) could not be repaired from the UI. Symbol and native
  currency are now editable; changing the symbol clears that instrument's
  cached closes so the next refresh repopulates from the new ticker
  (`instruments_repo.update_instrument`, `prices_service`, `ui/pages/settings`).
- **Money-market / settlement funds no longer show an inconsistent daily
  growth.** `SPAXX` / `VMFXX` have no price feed, so their single-day growth
  rendered as an em dash while their other figures were computed — looking
  "strange" next to each other. The par NAV does not move, so their daily
  growth is now a flat `0` in both currencies (`_overview_query`).
- **Re-seeding repairs drifted preset metadata.** An instrument an import had
  created with stub metadata (e.g. `unknown` asset class, no name, no TER) is
  now corrected to the canonical preset facts on the next *seed defaults* run;
  deliberate user customisations are left untouched (`onboarding_service`).

## [2.9.6] — 2026-05-31

Bug-fix bundle for portfolio valuation accuracy: partial-sale growth, money-
market settlement funds, Vanguard cash sweeps, reinvested-dividend
double-counting, and the DAX ticker.

### Fixed
- **Partial sales no longer deflate growth.** A sale released no cost basis, so
  after selling part of a holding the remaining shares kept the *full* original
  basis and the reported growth collapsed. Sales now release a proportional
  slice of the cost basis (average-cost method) in the native, EUR, and USD
  views (`positions_service.compute_positions`,
  `_overview_query.compute_instrument_metrics`).
- **Money-market / settlement funds value at par.** `VMFXX`, `SPAXX`, and peers
  have no tradeable price feed, so their positions valued at `0` — which
  understated monthly/yearly **closing values** by the whole uninvested-cash
  balance and gave the funds an absurd >1000 % growth. They are now priced at
  their constant $1.00 NAV (`domain/money_market.py`).
- **Vanguard deposits sweep into the settlement fund automatically.** The
  Full-History export drops the internal "Sweep In/Out" rows, so uninvested
  cash was invisible. The importer now reconstructs the `VMFXX` settlement legs
  deterministically — deposits/sales/dividends flow **in**, security buys flow
  **out** — so the settlement holding matches what you actually hold
  (`adapters/vanguard/settlement.py`). Fidelity is unaffected (it exports
  `SPAXX` explicitly).
- **Reinvested dividends are no longer double-counted.** A reinvested dividend
  arrives as a cash leg *and* a reinvestment leg; the cash leg was added to
  income while the new shares were also counted, inflating the gain. The cash
  leg of a reinvested dividend is now excluded from cash-dividend income.
- **DAX (and any `EXCHANGE:TICKER` symbol) resolves on yfinance.** A symbol
  pasted as `NASDAQ:DAX` was queried verbatim and failed to price. A recognised
  exchange prefix is now stripped to the bare ticker
  (`ticker_validation_service.normalize_symbol`).

### Notes
- Fidelity `SPAXX` reinvested-dividend shares (e.g. 12.23) faithfully reflect
  the reinvestment rows in the export; the par-pricing and double-count fixes
  bring its growth back to a sane value, but the share count itself mirrors the
  source data.

## [2.9.4] — 2026-05-31

A maintenance round driven by an internal audit: fixes a family of latent
FX-conversion bugs, restores `^IRX` as the default risk-free symbol (with a
resilient fetch), corrects the documentation, and clarifies that near-real-time
intraday quotes are a supported feature.

### Added
- **Daily-snapshot time-weighted return** (`/monthly`, `/yearly`). When daily
  portfolio snapshots exist inside a period, the growth % now chains each
  sub-period's Modified-Dietz return (`Π(1+rᵢ)−1`) instead of approximating the
  whole period with a single flow — so a contribution made between two market
  swings no longer averages the swing away. Degrades to the old single-period
  calc when daily values are sparse (`_period_query`, `snapshots_service`).
- **Dividend-yield KPI** on `/overview` (`cash dividends ÷ closing balance`),
  completing the spreadsheet's `Total` block parity (`metrics_service`,
  `readmodels/overview`, `ui/pages/overview`).
- **Instrument metadata auto-populate.** The Settings "Add instrument" dialog
  gained a *Fetch from market data* button that fills asset class, category,
  expense ratio, name and native currency from yfinance, so those fields are no
  longer hand-typed (`instrument_enrichment_service.suggest_instrument_fields`,
  `adapters/yfinance_client`, `ui/pages/settings`).
- **`transfer_in` / `transfer_out` transaction kinds** are now counted as
  external cash flows (in like a deposit, out like a withdrawal) across metrics,
  deposits and the monthly/yearly aggregation (`metrics_service`,
  `_period_query`, `_deposits_query`).
- **Encryption passphrase onboarding + recovery file.** Settings → Storage and
  the first-run onboarding page now collect the SQLCipher passphrase for the
  synced ledger/config tiers and store it in the OS keychain
  (`store_passphrase_in_keyring`), so the `INV_DASHBOARD_DB_PASSPHRASE` env var
  is no longer the only way to supply it. Both surfaces also offer a downloadable
  **recovery file** (`storage.encryption.build_recovery_file`), closing the
  "encrypted-mode users have no key-recovery path" gap from the v2.0 storage plan.
- **Settings "Move ledger…" picker.** Settings → Storage can now physically
  relocate the ledger and config database files to a folder of your choice. The
  move takes a rolling backup, copies each file with an integrity check, swaps it
  into place atomically, removes the originals (sidecars included), persists the
  new tier paths to `app_config`, and prompts for a restart — implementing the
  v2.0 plan's §4.4 "Move ledger…" flow (`storage/move.py`, `ui/pages/settings`).

### Fixed
- **USD figures no longer silently relabel EUR as USD when an FX rate is
  missing.** Overview instrument/portfolio metrics and the monthly/yearly period
  tables now degrade the USD column to a blank (`—`) instead of showing the EUR
  amount under a USD label (`_overview_query`, `metrics_service`,
  `_period_query`). XIRR/growth/YTD in USD are suppressed alongside the value so
  no metric is computed against a mislabelled terminal value.
- **Per-currency FX conversion.** Positions and cash balances now convert each
  non-EUR account with its *own* EUR→native rate instead of reusing the USD
  rate for every currency (`positions_service`). Harmless today (only EUR+USD
  are live) but correct for any future currency.
- **CAGR of a total loss** (`end_value == 0`) now returns a well-defined −100 %
  instead of `None` (`domain/returns.py`).
- **Future (not-yet-started) periods** report `None` growth instead of running
  Modified-Dietz on forced-zero balances (`_period_query`).
- **Unconvertible cashflows** are left out of a period bucket (`None`) rather
  than folded in as `0`, which had shrunk the Modified-Dietz denominator
  (`_period_query`).
- **Split-DB migrations now stamp every tier.** Boot records the Alembic
  revision in each tier's own `alembic_version` table (not just the ledger),
  so a future config/cache-tier migration is applied instead of silently
  skipped for split-DB users (`boot.py`).

### Changed
- **Default risk-free symbol is `^IRX` again** (13-week US T-bill yield). The
  earlier switch to `^TNX` was a workaround for `yfinance.download` returning
  empty frames for `^IRX`; the real fix is a `Ticker.history` fallback in
  `yfinance_client.fetch_latest_close`, so `^IRX` now fetches reliably and no
  symbol-rewriting deprecation shim is needed.
- **Near-real-time intraday quotes are a documented goal, not a non-goal.**
  ETF/stock prices already refresh roughly every two minutes during market
  hours; the docs/comments that described prices as "end-of-day only" have been
  corrected (`requirements_and_project_overview.md`, `docs/user_guide.md`,
  `models/price_history.py`).

### Removed
- **Dead/uncalled helpers** confirmed unreferenced by the audit: the
  single-file `get_engine` / `get_session_factory` accessors (`db.py`),
  `snapshots_repo.list_snapshots`, `transactions_repo.delete_transaction`,
  `transaction_fx_service.list_accounts_currency_map`,
  `encryption.driver_available`, and `money_format.fmt_pair`. No call sites
  remained, so removing them shrinks the surface without behaviour change.

### Docs
- Brought `README` status, `docs/user_guide.md` (pages, risk-free, editable
  storage folder), `docs/architecture.md` / `CONTRIBUTING.md` (UI may read
  repositories directly), and `requirements_and_project_overview.md` (3-tier
  storage, standalone projection page, historical roadmap) back in line with the
  code. Refreshed the in-app **Help** page so the Storage entry lists the
  sync-folder, move-ledger, passphrase and recovery-file controls instead of the
  stale "nothing here is editable" note (`ui/pages/help`). Marked the
  fully-shipped v2.0/v2.2/v2.8 plan docs as historical.
- Normalised the changelog: every prior `— Unreleased` heading now carries its
  release date.

## [2.9.3] — 2026-05-31

Adds a robust way to stop the local server and release the single-writer lock,
so the packaged desktop build no longer has to be killed from Task Manager (and
no longer strands the writer lock held against a cloud-synced ledger).

### Added
- **Clean shutdown + writer-lock handoff** (`investment_dashboard.shutdown`).
  Settings → **Server** gains three controls: **Shut down server** (releases the
  lock and stops the process), **Release writer lock** (drops this window to
  read-only so another instance — e.g. another device — can take over writes
  without stopping the server), and a **"Quit when I close the last tab"** toggle
  that auto-stops the server a short grace period after the final browser tab
  disconnects (the grace period ignores the brief disconnect from in-app
  navigation). The writer lock is now *always* released on server shutdown via
  an `app.on_shutdown` hook (`boot.release_writer_lock`), regardless of how the
  server stops. The tab-close default is configurable with
  `INV_DASHBOARD_SHUTDOWN_ON_TAB_CLOSE`; the in-app toggle is persisted and
  wins over the env default.

## [2.9.1] — 2026-05-31

Fixes the monthly/yearly value calculations that the v2.8 attempt left broken,
makes the period tables single-currency (matching the overview), and brings the
table typography back down to a readable size.

### Fixed
- **Closing values were `0` for every month and year.** The web UI opens before
  the deferred FX/price backfill finishes, so the first render of `/monthly` and
  `/yearly` computed each period's closing value against an empty price + FX
  cache and persisted those zeros as daily snapshots. Nothing ever invalidated
  them, so the zeros stuck permanently and every downstream figure (growth %,
  Total Growth, the yearly value line) was wrong. Boot now clears the snapshot
  cache after the FX/price refresh (`boot._invalidate_snapshots` /
  `snapshots_service.invalidate_all`), forcing each period to recompute against
  the now-complete history. Portfolio value at a past date is therefore a robust
  function of each holding's quantity, its as-of close, and the trade/period FX
  rate.

### Changed
- **Monthly & Yearly tables now show one currency at a time**, flipped by the
  header currency toggle — the same decision the overview table adopted — instead
  of carrying an EUR+USD pair for every money column. EUR ⇄ USD conversion is
  exercised on every column (money companions in both currencies, period growth
  and Total Growth per currency) so either currency reads correctly and
  completely, with no empty/`0` EUR cells.
- **Period growth is now per currency** and **Total Growth is the last column**
  on both period tables (previously Total Growth sat before a single, shared
  Growth % column).
- **Table typography dialed back** from the oversized v2.8.1 values (18px text /
  62px rows) to a roomy-but-sensible 15px text / 44px rows with 12px headers.
  Long column titles now wrap onto two lines (`wrapHeaderText` /
  `autoHeaderHeight` plus header white-space CSS) so a column's numbers and its
  header both stay fully readable.

## [2.9.0] — 2026-05-31

Makes trade-date FX values **persistent** instead of re-derived on every
render, and flips the stored perspective so the **native** leg (almost always
USD) is frozen verbatim and EUR is derived. Once a transaction is booked its
currency legs never need recomputing — only today's value (and capital gain
derived from it) stays live.

### Added
- **`transactions.net_usd`** column (Alembic migration `0006`): every cash
  movement now stores *both* frozen legs — `net_eur` and `net_usd` — valued at
  the EUR→USD rate on the row's own trade date. For USD-native accounts
  `net_usd` is the booked amount verbatim (no FX round-trip); EUR is derived.
  Existing rows are backfilled by the migration, and on packaged installs (no
  Alembic) a boot-time column guard adds the column and a backfill pass fills
  the legs.
- **Safe-FX import.** The importer now ensures FX history actually covers the
  earliest trade *before* freezing any leg, retrying the refresh so a transient
  network/server glitch can't bake in a wrong or missing rate. Any unresolved
  gap is reported back to the user, and the affected legs stay re-derivable.
- **Settings → "Recalculate FX-derived values"** forces a full rebuild of every
  transaction's frozen legs from current FX history — use it after a partial
  import or once FX data has been corrected.

### Changed
- **Manual transaction entry** now freezes both currency legs on save (it
  previously stored neither), so manual rows match imported ones.
- **Read paths** (overview, deposits, ledger, monthly/yearly periods,
  portfolio KPIs/XIRR) prefer the stored legs and only fall back to live FX
  derivation for rows still missing a value, removing the repeated full
  FX-history load on the common path.

## [2.8.2] — 2026-05-31

Patch fixing the **currency / FX math** that regressed in v2.8 (v2.8.1 is the
parallel UI overhaul). The unifying rule: store the **native** amount (almost
always USD) and always derive the *other* currency from the EUR→USD rate **of
the row's own trade/deposit date** — never current spot, never parity. All
money is rounded to the cent and every percentage is rendered as a rounded
percent.

### Fixed
- **Transactions & Deposits FX.** Both pages now compute the converted value
  from the exchange rate of the transaction/deposit date via the shared
  `domain.currency.dual_currency_amounts` helper. This fixes deposits showing
  USD and EUR at parity and transactions leaving the EUR column empty when a
  manually entered row had no stored `net_eur`.
- **Overview cost basis** is now accumulated **transaction by transaction** at
  each trade's own FX rate (not a single current rate) and rounded to the cent
  in both wallets.
- **Overview capital gain** is rounded to the cent and computed as today's value
  (at today's FX) minus the trade-date cost basis. The redundant "native"
  column was removed — native is USD, shown in the USD view.

### Changed
- **One currency at a time.** Every Overview money/percentage value is computed
  per currency but the table renders only the active display currency; the
  header toggle flips the whole table. This keeps the grid compact.
- **Total Growth and XIRR are now per currency** and shown as rounded
  percentages rather than a single raw decimal.

### Added
- **Per-instrument Daily Growth** column in the Overview positions table, per
  currency (mirroring the top-of-page daily-growth KPI).

## [2.8.1] — 2026-05-31

Follow-up patch tightening the **Overview** page polish that v2.8 set out to
deliver, plus a table-readability and timezone fix that span the whole app.

### Changed
- **Unified Overview KPI grid.** The KPI tiles previously sat in two
  ragged flex-wrap rows that left mismatched sizes and uneven gaps. They now
  share one responsive CSS grid (`.inv-kpi-grid`) so every card is the same
  width, lines up in tidy columns, and keeps a uniform headline size — the
  big value font was trimmed (2rem → 1.6rem) so long figures stay on one
  line instead of wrapping.
- **YTD → MTD → Daily ordering.** The three period-growth cards are now kept
  adjacent and in that order so they read as a consistent group.
- **Modern, larger tables.** Every AG-Grid table (Overview, Transactions,
  Deposits, Monthly, Yearly, Calculator, Projection) was restyled for
  readability: a larger 18px data font, taller rows with vertically-centred
  cells, more cell padding, a tinted uppercase header band over a crisp 2px
  rule, subtle zebra striping on alternating rows, and an accent-tinted row
  hover — so the tables read as crisp, stylish and modern rather than thin,
  flat and faint.
- **Header clock follows your timezone.** The header timestamp no longer
  hard-codes UTC. It defaults to this computer's local timezone and can be
  pointed at any IANA zone (or UTC) from the new **Timezone** picker under
  Settings → Display preferences, persisted via `timezone_service`.
- **Better portfolio-value chart.** The Overview "Value over time" graph now
  renders the way mainstream investing apps do: a soft accent area under the
  line, a money-formatted left axis with a currency prefix and visible tick
  marks, an adaptive date axis, a unified hover read-out, and a horizontal
  spike line for reading a value off any date.

### Removed
- **Duplicate gain line on Total Growth.** The Total Growth KPI no longer
  repeats the capital-gain money as a sub-line — that figure already has its
  own dedicated **Capital Gain** card.

## [2.8.0] — 2026-05-31

This release lands the full **v2.8 whole-app cleanup** — a broad sweep of
correctness and UX fixes spanning Overview, Deposits, Transactions, Monthly,
Yearly, Projection, Analytics, Settings and onboarding. The work was delivered
as one branch / one PR organised into seven themed steps; the step-by-step
plan and root-cause analysis live in `docs/history/v2.8-cleanup-plan.md`.

### Added
- **Standalone Projection page.** The interactive dual-currency projection
  tool — previously embedded *identically* on both `/monthly` and `/yearly`
  — now lives in exactly one place on its own `/projection` route, wired into
  the navigation and router. A Yearly/Monthly granularity toggle rebuilds the
  seed and re-renders the forecast in place, the EUR and USD cones each carry
  proper chart **axis titles**, and the "Total contributed" line was renamed
  to **"Additionally contributed"** to make clear it is future, not
  historical, money.
- **Validated ticker selection (`ticker_validation_service`).** A new service
  confirms that a free-form symbol actually *resolves and prices* on the
  market-data provider before it is written to the ledger — a symbol is only
  accepted when the provider returns recognisable metadata **and** at least
  one recent close. The resolved name / asset class / native currency are
  returned so the UI can pre-fill the add form and the user can eyeball the
  match (e.g. confirm "Global X DAX Germany ETF" rather than a German-listed
  clone). Onboarding and Settings both gate on this so a typo or wrong-exchange
  suffix can no longer seed an instrument that never prices.
- **Cloud / sync link picker in onboarding.** The OneDrive/cloud sync folder
  can now be chosen *during* onboarding alongside the benchmark / portfolio
  ETF, in addition to being editable later in Settings.
- **Editable cloud / sync folder in Settings.** The sync-folder path is now a
  writable field that persists `ledger_path` / `config_path` into the
  config-tier `app_config` table, overriding the auto-detected cloud folder on
  the next launch; clearing it falls back to auto-detection.
- **Transactions summary KPIs.** The Transactions page gained a summary strip
  — total transaction count, buy count, sell count, and dual-currency average
  trade size — via the new `summarize_ledger()` query.
- **Daily growth metric.** `PortfolioMetrics` gained dual-currency
  `daily_growth_pct{,_usd}` plus `daily_growth_as_of`: single-day portfolio
  growth measured on the most recent *completed* trading day (the latest date
  any held instrument repriced), so it skips weekends / holidays and tolerates
  the one-day NAV lag of mutual funds versus ETFs. Backed by a new
  `prices_repo.recent_price_dates()` helper.
- **MTD growth in USD.** `PortfolioMetrics.mtd_growth_pct_usd` adds a USD
  parallel to the existing EUR month-to-date figure, valuing the month's
  external flows at per-trade-date FX, so the Overview MTD card now reports
  both currencies.
- **As-of pricing helper.** `prices_repo.close_as_of()` returns the most
  recent close on or before a given date (forward-filling across weekends /
  holidays / sparse history), the building block that makes historical
  valuations price past dates with past prices.
- Regression tests for historical (as-of) valuation, the Overview value
  series, single-symbol grouped yfinance frames, and ticker validation.

### Changed
- **Overview page redesign.** Cards were reordered to put **Total Value
  first** and **Total Growth second**, and Total Growth now shows actual
  compounded growth % rather than echoing total value; the legacy **Simple
  Growth** KPI was removed. XIRR / YTD / MTD / Daily are rendered as
  dual-currency cards with the display currency large and the other currency
  shown smaller as a secondary line, coloured / arrowed by the primary sign.
  The allocation treemap now rounds values to the cent (`ROUND_HALF_UP`), and
  the positions table exposes numeric per-currency columns so each currency
  sorts independently, alongside per-row growth / XIRR / YTD-growth stats.
- **Equal-height KPI cards and more readable tables.** KPI cards were unified
  to consistent value / label / secondary sizing across the app, and table
  fonts were bumped to a readable-but-compact modern size.
- **Monthly table paginates per calendar year.** The Monthly view now shows
  one whole calendar year per page via `aggregate(fill_gaps=True)`, padding
  the empty Jan/Feb 2023 buckets (investing started March 2023) so each year
  renders complete.
- **Yearly chart is now a cumulative value line.** The per-year **bar** chart
  was replaced with a cumulative **value-over-time line** chart with proper
  axes.
- **Slimmer Monthly & Yearly KPIs.** The redundant top "main" KPIs and the
  "Periods" / "Years" count KPIs were dropped from both pages.
- **Settings layout.** The **Reset data** action was moved to the last
  settings section, and the DAX preset was confirmed as "Global X DAX
  Germany".

### Fixed
- **Benchmark and market-data lookups.** Single-symbol yfinance downloads
  assumed an ungrouped frame, but `group_by="ticker"` returns a column
  `MultiIndex` even for one ticker — so every single-symbol fetch raised a
  silently-swallowed `KeyError`. This single bug was the root cause of all
  Analytics benchmark failures **and** the stale VT ~2.2 "Beating the market"
  number on Overview; `_download_window` now branches on the actual column
  shape so both grouped and ungrouped frames resolve.
- **Historical valuation and period math.** Past-date portfolio values now use
  the close *and* FX history that were actually in effect on each as-of date
  (via `positions_service` + `prices_service.close_as_of`), which corrects the
  YTD sign, the month-to-date / year closing balances, and the Overview
  value-over-time curve — these previously leaked today's price into every
  historical point.

### Removed
- **The "interest" concept on Deposits.** The erroneous interest kind, summary
  fields (`interest_ytd_eur` / `interest_ytd_usd`), readmodel keys and KPI were
  removed — Deposits is a contributions view, not an interest-bearing account.

### Notes
- Several originally-reported items — per-trade-date FX across Deposits /
  Transactions / metrics, the removal of the silent `Decimal(1)` spot
  fallback, and historical share-count closing balances — were already
  corrected by earlier work on this branch (v2.4–v2.5) and are **verified**
  here rather than re-implemented.

## [2.7.2] — 2026-05-31

### Added
- **The installed launcher now writes a diagnostics log so a failed start is
  no longer invisible.** The Start-menu / Desktop shortcut (and the portable
  `.cmd`) run the app via `pythonw.exe`, which has **no console** — so every
  message and crash traceback from the launcher, `pip`, and NiceGUI/uvicorn
  was silently discarded, making "installs fine but never runs" impossible to
  diagnose. Both `installer/launcher.py` and `installer/portable_launcher.py`
  now mirror all output to a `launcher.log` file (in
  `%LOCALAPPDATA%\InvestmentDashboard\` for the installed app, next to the
  portable `.cmd` for the bundle), record the runtime environment (Python
  version/path, platform, install location, installed dashboard version) up
  front, and catch **every** startup failure — failed update checks, import
  errors, and crashes while the web server starts (e.g. port 8080 already in
  use) — writing a full traceback instead of dying with no trace. Set
  `INV_DASHBOARD_LAUNCHER_DEBUG=1` to raise the app log level to `DEBUG`. See
  `docs/windows_install_troubleshooting.md` for the bug-test plan.
- **The release now tests the real Windows installer `.exe`.** PyInstaller
  produces `InvestmentDashboard-Setup.exe` only on the release runner, so
  packaging regressions (a missing bundled wheel, a missing `launcher.py`
  data file, broken frozen imports) were invisible until an end-user ran
  the download — which is exactly how earlier releases shipped broken. The
  bootstrapper gained an offline self-test mode (`INV_DASHBOARD_INSTALLER_SELFTEST`)
  that makes the frozen executable verify it can extract and resolve its
  bundled dashboard wheel and `launcher.py` from its own one-file bundle,
  and the release workflow now runs the freshly built `.exe` in that mode
  immediately after building it. A non-zero result fails the release, so a
  broken installer can no longer be published. Verified locally by freezing
  the exact `installer/installer.spec` and running the frozen binary, which
  resolved the bundled `investment_dashboard-2.7.2` wheel and `launcher.py`
  and reported `SELF-TEST OK`.

### Fixed
- **Installer and portable bundle verified working end-to-end.** The
  Windows one-file installer (`InvestmentDashboard-Setup.exe`) and the
  portable bundle (`InvestmentDashboard-Portable.zip`) were re-tested top to
  bottom against a freshly built wheel: the standalone `launcher.py` /
  `portable_launcher.py` import with **no** `installer` package on
  `sys.path`, boot creates the full schema via the `create_all` fallback
  when Alembic is unavailable, and the dashboard server starts and serves
  `/` and `/overview` successfully. This is the first release in which both
  distribution channels are confirmed fully functional.

### Fixed (carried over from 2.7.1)
- **Installed app now starts (release flow works end-to-end).** Two
  release-only bugs that left the installed program broken on launch are
  fixed:
  - The steady-state `installer/launcher.py` is copied **standalone** into
    the install root, but it imported the `installer` package (`installer.paths`,
    `installer.version`) which is never installed there — so every launch
    died with `ModuleNotFoundError: No module named 'installer'`. The
    launcher is now fully self-contained, depending only on the standard
    library and the installed `investment_dashboard` wheel.
  - A freshly installed app created **no database tables**: the wheel does
    not ship `alembic.ini` or the `migrations/` tree, so boot skipped
    migrations and every page failed with `no such table`. Boot now falls
    back to creating the current schema with `create_all` across all storage
    tiers when Alembic is unavailable (the packaged installer / portable
    bundle), while continuing to run real Alembic migrations in a developer
    checkout. Verified end-to-end by installing the wheel into an isolated
    interpreter and launching exactly as the desktop shortcut does.

### Added
- **Faster startup with a responsive loading experience.** The dashboard
  now serves its UI immediately on launch instead of blocking the console
  while it downloads FX rates and prices. The slow, best-effort network
  refresh runs on a background thread after the server is up; the page
  renders from cached data and updates as fresh figures arrive (the periodic
  live-refresh timer keeps it current). The double-click launcher therefore
  opens the browser in about a second rather than after the network round-trips.
- **Database reset in Settings.** A new *Reset data* section offers three
  confirmation-gated levels so you can start over or re-import cleanly:
  *Reset cached market data* (prices/FX/snapshots — rebuilt on next refresh),
  *Clear all transactions* (wipe the ledger to re-import, keeping accounts,
  instruments, allocations and settings), and *Reset everything* (a factory
  reset back to onboarding, which additionally requires typing `RESET`).
  Backed by a new `services/database_reset_service.py` that deletes rows in a
  foreign-key-safe order across the correct storage tiers.
- **In-app Help page.** New `/help` page and navigation entry providing an
  overview of the dashboard, a section-by-section walkthrough and KPI
  glossary, plus a companion `docs/user_guide.md`. Documentation-only
  addition with no change to portfolio calculations or stored data.
- **Settings explanations.** The Settings page now documents what each
  configurable option does, alongside the existing controls.

## [2.7.0] — 2026-05-31

### Added
- **Spreadsheet-to-dashboard parity comparison.** New
  `docs/spreadsheet_parity_comparison.md` documenting, KPI by KPI, how the
  dashboard reproduces the original tracking spreadsheet and where it
  deliberately diverges.
- **MTD growth KPI.** `PortfolioMetrics.mtd_growth_pct` mirrors the
  spreadsheet's month-to-date block — simple growth since the 1st of the
  current month, net of this month's external cashflows. Surfaced as a new
  Overview KPI card with the `mtd_growth` tooltip.
- **Fund-fee metrics.** `PortfolioMetrics` gained `weighted_expense_ratio`
  (value-weighted average TER, spreadsheet `Total!E15`) and
  `annual_expense_cost_eur` (estimated €/yr fee cost, `Total!E17`), shown
  in a new `Expense Ratio` KPI card with the `expense_ratio` tooltip.
- **Per-instrument return figures.** New `InstrumentMetrics` /
  `compute_instrument_metrics` compute per-holding XIRR, dividend-inclusive
  total growth, YTD growth, capital gain and expense ratio (mirroring the
  spreadsheet's `Lots` block). The Overview positions table gained
  `Expense`, `Capital Gain (native)`, `XIRR` and `YTD Growth` columns; the
  same figures are exposed in the `/overview` read model.
- **"Vs Market" verdict.** New `MarketVerdict` / `compute_market_verdict`
  compare the portfolio's since-inception total growth against a
  buy-and-hold of the benchmark index (spreadsheet `Total!Z23`), rendered
  as a KPI card with the `market_verdict` tooltip.

### Changed
- Overview positions table now colours signed return cells with the
  colorblind-safe `.inv-cell-pos` / `.inv-cell-neg` styles via AG-Grid
  `cellClassRules`.

## [2.6.0] — 2026-05-31

### Added
- **Interactive projection tool (Monthly & Yearly).** The old blank
  "hypothetical projection" grid is replaced by a live forward
  projection. The expected return defaults to the portfolio's own
  historical XIRR ("assuming existing performance continues") with
  adjustable optimistic/pessimistic bands, editable contributions and
  future step-ups, optional inflation-adjusted (real) values, a
  goal-seek (time-to-target / required contribution), and an outcome-cone
  chart. Each currency is projected natively with its own XIRR, so the
  EUR and USD cones — and the implied future EUR→USD drift — fall out of
  the model rather than a single static spot conversion. New tooltip keys
  `projection_*` explain each control.

## [2.5.0] — 2026-05-31

### Added
- **Dual-currency everywhere.** Every monetary KPI, table cell and tile
  on Overview, Monthly, Yearly, Deposits and Analytics now renders both
  EUR and USD side-by-side via the new shared helpers `dual_money`,
  `dual_pct` and `dual_kpi_card`. The Display Currency setting now only
  controls which currency appears first; the other is always shown next
  to it (not hidden behind a toggle).
- **Total Growth headline metric.** A canonical
  `total_growth_pct_compounded = (1 + XIRR) ^ years − 1` (with
  `years = (as_of − first_cashflow_date) / 365.25`) is computed
  independently per currency in `domain/returns.py` and exposed on
  `PortfolioMetrics` as `total_growth_compounded_{eur,usd}`. It is the
  leftmost / headline KPI on every page that reports performance.
- `PortfolioMetrics` gained full USD parallels for
  `total_value`, `total_contributions`, `total_dividends_cash`,
  `capital_gain`, `xirr`, `ytd_xirr`, `ytd_growth_pct` plus the new
  `total_growth_compounded_*` and `first_cashflow_date` fields.
- Monthly / Yearly rows gained cumulative `total_growth_compounded_{eur,usd}`
  plus matching `Total Growth (EUR)` / `Total Growth (USD)` table
  columns. The per-period Modified Dietz is kept as the trailing
  `Growth % (period)` column.
- Overview positions table gained dual `Cost Basis`, `Value` and
  `Capital Gain` columns (inline `$X / €Y`) plus a `Total Growth %` column.
- Tooltip key `total_growth_compounded` explaining the formula.

### Changed
- Deposits drops the `Amount (native)` + `Currency` columns in favour
  of explicit `Amount (EUR)` + `Amount (USD)`; the native amount is now
  surfaced via cell tooltip (matches PR #18 on Transactions).
- Overview KPI strip reorders: `Total Growth` (new) is leftmost and
  shows EUR + USD value with the compounded growth pct underneath.

### Removed
- Dropped DKK from the display-currency picker, FX defaults
  (`DEFAULT_QUOTES`), and the money symbol map. The app now ships with
  EUR and USD only; v2.2's tri-currency rollout regressed the UX
  without delivering anything most users wanted.

### Changed
- **Risk-free rate ticker.** The default switched from `^IRX` (CBOE
  13-week T-bill yield, which yfinance has been returning as empty
  frames since the upstream CSV restructured) to `^TNX` (10-year US
  Treasury yield, a reliably-published series quoted in the same
  percent convention so existing normalisation still works). Existing
  installs that have `^IRX` persisted in `app_config` are silently
  bumped to `^TNX` on read so analytics auto-heal without a Settings
  visit.
- **FX history backfills from the earliest transaction date.** Boot
  previously only refreshed the last 14 days, which left historical
  trade dates without a rate and forced the FX-aware aggregators to
  fall back to EUR — so the "growth shifts with currency" feature
  produced identical numbers for EUR and USD. Boot now caps the
  refresh window at `earliest_transaction_date()` (or 14 days,
  whichever is older), so per-trade-date FX is actually available.
- **Monthly and yearly charts now plot Growth % per period**, not
  contributions/dividends bars (which were redundant with the table).
  Green/orange bars; uses the display-currency growth when available.
- **Overview redesign.** Added a "Total Growth" KPI card and removed
  the "Cost Basis (native)" and "Value (native)" columns from the
  positions grid — the page now shows only EUR and the selected
  display currency, matching the rest of the app.
- **Larger default fonts** (root 18→20 px, KPI value 1.75→2 rem) and
  AG-Grid columns now use `flex` with a `minWidth` floor so wide
  tables scroll internally instead of overflowing the section card.
- **Deposits page is FX-aware per trade date.** The KPI cards and the
  per-row "Amount (USD)" column are computed by walking each
  transaction with the EUR→USD rate that was in force on its own
  date; USD-native deposits short-circuit FX entirely and use
  `net_native`, fixing the v2.3 bug where a $1000 deposit displayed
  as ~$950 after a EUR→USD→EUR→USD round-trip through today's spot.
- **Monthly / yearly aggregation hardened against missing FX.** When
  `Transaction.net_eur` is `NULL` (e.g. importer ran while FX cache
  was cold), the aggregator now converts `net_native` via the
  trade-date EUR→USD rate instead of treating dollars as euros —
  which v2.3 did and which produced the inflated "everything is EUR"
  totals with empty/zero buckets users were seeing.

### Fixed
- Section cards (`.inv-section`) now set `overflow:hidden;
  min-width:0` so AG-Grids inside them scroll horizontally instead of
  pushing the layout sideways (the analytics attribution table no
  longer overhangs the viewport).

## [2.3.1] — 2026-05-31

### Fixed
- Windows installer (`InvestmentDashboard-Setup.exe`) crashed at the end of installation with `FileNotFoundError: [WinError 3]` in `write_launcher`, because `installer/launcher.py` was declared only as a PyInstaller `hiddenimport` (embedded in the PYZ) and was therefore never extracted to `sys._MEIPASS` for `shutil.copy2` to read. The launcher source is now bundled as a PyInstaller data file at `<_MEIPASS>/installer/launcher.py`, matching the path `bootstrap.write_launcher` resolves at install time.

## [2.3.0] — 2026-05-31

### Added
- Shared JSON read-model layer for overview, deposits, transactions, monthly, yearly, analytics, calculator and full mobile snapshots, reusing existing domain/services calculations without adding business logic.
- Optional headless FastAPI `/api` surface and `inv-dashboard-api` entry point for read-only dashboard sections and full snapshot delivery.
- `inv-dashboard-export-snapshot` CLI for atomic JSON snapshot export to a cloud-synced/offline mobile handoff folder.
- Android companion design proposal covering Kotlin/Jetpack Compose, cloud-sync delivery, JSON contract, security model and phased APK packaging.

### Changed
- Deposits and ledger presentation queries now expose raw record fetchers used by both the web UI and read-model serialization, while preserving the existing formatted table row output.
- API access is opt-in via `INV_DASHBOARD_API_ENABLED`; optional bearer-token auth via `INV_DASHBOARD_API_TOKEN` keeps `/api/health` open for local health checks.

## [2.2.0] — 2026-05-31

This release lands the full v2.2 "data-scientist analytics + FX-aware
growth + instrument auto-detect" feature bump, in three slices:

* **(a)** Historical FX in every snapshot/aggregation and **DKK** as a
  first-class display currency.
* **(b)** Instrument auto-detection from imports + per-instrument
  display overrides (name / asset class / TER).
* **(c)** New `/Analytics` page with Calmar, Ulcer, VaR/CVaR, Skew,
  Excess Kurtosis, Beta and Alpha on top of the existing
  CAGR/TWR/XIRR/Sharpe/Sortino/Max-Drawdown grid, plus a configurable
  benchmark (default `VT`) and a **live** risk-free rate sourced from
  the 13-week US T-bill (`^IRX`) with an optional manual override.

### Added — phase (c) "analytics deep-dive"
- **`/analytics` page** registered in `main` and the sidebar nav.
  Renders three rows of KPI cards (returns / drawdown shape /
  benchmark-relative), an equity-curve plot with cumulative
  contributions and a rebased benchmark overlay, and a per-instrument
  attribution table. Lookback selectable from 1M to 5Y.
- **`domain/risk_extras.py`** — pure, strictly-typed implementations
  of `calmar_ratio`, `ulcer_index`, `historical_var`,
  `historical_cvar`, `skewness`, and `excess_kurtosis` (Fisher
  convention).
- **`domain/attribution.py`** — `attribute_portfolio_return` produces
  per-instrument P&L and `% of total return` rows from start / end /
  net-contribution / dividend triples.
- **`services/benchmark_service.py`** — configurable benchmark symbol
  via `app_config['benchmark_symbol']` (default `VT`); fetches closes
  through the existing yfinance adapter and stores them in
  `price_history` like any other instrument. Settings page exposes
  the picker.
- **`services/risk_free_service.py`** — live fetch of the 13-week US
  T-bill yield from yfinance `^IRX`, normalised from percent to
  decimal fraction, cached in `app_config` with a 24h TTL. Supports a
  user-set manual override that wins over the fetched value. Returns
  ``None`` on first-ever failure (no hypothetical fallback —
  Sharpe/Sortino/Alpha simply render as "—" until a real number is
  available). Settings page exposes symbol, last-fetched timestamp,
  manual override and a "refresh now" button.
- **Tooltips** for Calmar, Ulcer, VaR, CVaR, Skew, Kurtosis,
  risk-free rate, benchmark and attribution.

### Added — phase (b) "instrument auto-detect + overrides"
- **`services/instrument_enrichment_service.py`** — override → ledger
  precedence helper (`effective_instrument`) and yfinance-backed
  gap-filler (`enrich_instrument` / `ensure_instrument`). The importer
  now creates instruments via this service so unknown symbols arrive
  with a real `name` / `asset_class` / `native_currency` / TER.
- **`name` / `asset_class` / `expense_ratio` columns on
  `instrument_overrides`** so users can re-label an instrument
  ("VTI" → "US Total Market") and re-bucket it (stock → etf) without
  editing the ledger.
- **"Edit instrument" dialog on the Transactions page** lets users
  apply the overrides interactively with a live preview of the
  effective value.
- **Overview positions table and treemap now use the effective
  values**, so phase-(b) corrections show up everywhere instead of
  only in Settings.
- **CSV importers populate `ParsedTransactionRow.name`** from
  `investment name` (Vanguard), the workbook name (Vanguard XLSX) and
  `security description` (Fidelity), so a freshly-imported instrument
  has a real display name even before yfinance enrichment runs.
- **`instruments.asset_class` CHECK constraint** now accepts
  `'unknown'` and the importer's default; downgrade coerces
  `'unknown'` → `'etf'` to preserve the v2.1 constraint.

### Migrations
- **`0005_v2_2_instrument_enrichment`** (`9e4b3f6c2a17`, parent
  `8d3a2e5b14c6`) widens the asset-class CHECK and adds the three
  override columns via `batch_alter_table`.

### Added — phase (a) "historical FX + DKK"
- **DKK as a display currency.** `display_currency_service.SUPPORTED_CURRENCIES`
  now contains `EUR`, `USD`, `DKK`; the Settings → Display currency
  picker exposes all three. `money_format.currency_symbol` formats DKK
  with a `kr ` prefix.
- **Multi-quote FX backfill.** `fx_service.refresh_fx_history` accepts
  a `quotes` iterable (default `("USD", "DKK")`) and refreshes each
  series independently. Boot calls it with the default, so DKK history
  starts accumulating from the next launch with no configuration.
- **Per-currency snapshot conversion.** New
  `snapshots_service.get_or_compute_in_currency(session, date, ccy)`
  returns the cached EUR snapshot converted at the FX rate **on the
  snapshot date** (forward-filled to the most recent prior business
  day). Drives the FX-aware equity curve.
- **FX-aware period aggregation.** `ui.pages._period_query.aggregate`
  accepts `display_currency=…`. When set to a non-EUR currency, each
  `PeriodRow` carries `contributions_display`, `dividends_display`,
  `interest_display`, `net_flow_display`, `closing_value_display`,
  `opening_value_display`, and `growth_pct_display` computed using
  per-trade-date FX (cashflows) and per-period-end FX (balances). The
  Modified Dietz growth % is then computed in the display currency, so
  USD/DKK readers see the return their wallet actually experienced
  including FX drift.

### Fixed
- **Yearly/Monthly USD and DKK columns and bars previously scaled the
  EUR series by today's spot rate**, making the entire historical
  curve a uniform rescaling that hid FX swings. Both pages now drive
  their primary-currency column and chart bars from the FX-aware
  aggregation above; the secondary EUR column shows the underlying
  ledger value for cross-reference. EUR-display callers see no diff.
- **Overview FX caption was hard-coded to EUR→USD** even when the
  user's display currency was something else; the caption now follows
  the active display currency, and KPI cards convert via the EUR→that
  currency rate rather than re-using the EUR→USD rate.
- **Deposits page KPIs reused the EUR→USD rate to render the user's
  display currency**, producing USD numbers under a "DKK" label once
  DKK is selected. The KPIs now pull the rate for the active display
  currency; the auxiliary EUR/USD ledger column keeps using EUR→USD.

## [2.1.4] — 2026-05-28

### Fixed
- **v1.5 "neo-fintech" facelift CSS never reached page renders, leaving the
  UI looking like raw Quasar defaults.** `ui.style.install()` injected the
  whole stylesheet via `ui.add_head_html(...)` without `shared=True`. In
  NiceGUI 2.x that defaults to `shared=False`, which scopes the snippet to
  the auto-index client at startup time only. Every `@ui.page` route gets
  its own client, so the entire neo-fintech stylesheet was silently dropped
  on every real page render — producing the solid blue header, borderless
  KPI tiles, plain-text version "pill", unstyled currency toggle, squished
  AG-Grid columns and missing sidebar active state shown in the v2.1.3 bug
  report. The stylesheet is now attached with `shared=True` so it reaches
  every page client and the intended chrome actually applies.

## [2.1.3] — 2026-05-28

### Fixed
- **Fresh split-storage startups migrated the wrong SQLite file.** The boot
  sequence correctly injected the resolved ledger database URL into Alembic,
  but `migrations/env.py` overwrote it with the legacy `db.sqlite` URL. On
  first launch with the v2 split ledger/config/cache layout, migrations created
  `transactions` in `db.sqlite` while the `/overview` page queried
  `ledger.sqlite`, producing a 500 `sqlite3.OperationalError: no such table:
  transactions`. Alembic now preserves the boot-provided URL and falls back to
  `settings.ledger_url` for direct migration CLI use, so the active ledger file
  is initialized before the UI queries it.

## [2.1.2] — 2026-05-28

### Fixed
- **`InvestmentDashboard-Setup.exe` "Bad Image" crash on launch (really
  this time).** The 2.1.1 release attempted to fix the
  `ucrtbase.dll` / `0xc0e90002` "Bad Image" dialog by disabling UPX
  compression in the PyInstaller spec, but UPX was never actually
  installed on the GitHub Actions Windows runner, so that flag had no
  effect on the shipped binary and the installer continued to crash.
  The real root cause is that `.github/workflows/release.yml` built the
  installer on `windows-latest`, which now resolves to **Windows Server
  2025**. PyInstaller bundles the build machine's Universal C Runtime
  into the one-file binary, and Windows Server 2025's `ucrtbase.dll`
  plus its api-set forwarder DLLs are incompatible with the loader on
  Windows 10 / 11 client SKUs — when the bootloader extracts them into
  the per-run `_MEI…` temp directory, the client loader refuses the
  image and aborts with `Error status 0xc0e90002`. The
  `build-windows-installer` job is now pinned to `windows-2022`, whose
  UCRT payload is compatible with all currently supported client
  Windows versions, so the installer launches cleanly. `upx=False` is
  retained in the spec as defence in depth.

## [2.1.1] — 2026-05-28

### Fixed
- **`InvestmentDashboard-Setup.exe` "Bad Image" crash on launch.** The
  PyInstaller spec was building the one-file installer with UPX
  compression enabled (`upx=True`), which mangled the bundled Windows
  Universal C Runtime DLLs (notably `ucrtbase.dll`). When the
  bootloader extracted them to the per-run `_MEI…` temp directory,
  Windows refused to load the corrupt image and aborted with
  `Error status 0xc0e90002`. UPX is now disabled in
  `installer/installer.spec` so runtime DLLs are bundled verbatim and
  the installer launches cleanly on end-user machines.

## [2.1.0] — 2026-05-28

### Added
- **Single-file Windows installer (`InvestmentDashboard-Setup.exe`).** New
  `installer/` package builds a tiny PyInstaller one-file binary that, on
  first launch, downloads an embeddable CPython 3.12, installs `pip`,
  pulls the latest `investment-dashboard` release from the GitHub
  Releases API, drops Start-menu and Desktop shortcuts, and launches the
  dashboard — no unzipping or admin rights required. See
  `installer/README.md` for the full design.
- **Self-updating launcher.** After the first install the shortcut runs
  `installer/launcher.py`, which compares the installed version against
  the latest GitHub release and silently `pip install --upgrade`s before
  starting the dashboard. Update failures are non-fatal.
- **Release pipeline.** New `.github/workflows/release.yml` builds the
  wheel, sdist, and `InvestmentDashboard-Setup.exe` on every `v*` tag
  push (and via `workflow_dispatch`) and attaches all three artifacts to
  a GitHub Release. Because the installer is version-agnostic at runtime,
  the same `.exe` keeps working for every future v2.x release without
  being rebuilt.

## [2.0.0] — 2026-05-28

### Added
- **v2.0 plan Phase 3 — cloud-sync-aware storage paths.**
  `investment_dashboard.storage.cloud.detect_cloud_sync_root` recognises
  OneDrive, iCloud, Dropbox (including relocated installs via
  `info.json`) and Google Drive (including the macOS
  `~/Library/CloudStorage` layout).
  `investment_dashboard.storage.paths.resolve_storage_layout` resolves
  ledger / config / cache paths through the precedence chain
  env > persisted `app_config` > cloud default > local default. Boot
  applies the layout before opening engines, and the Settings page
  surfaces the resolved paths plus their source.
- **v2.0 plan Phase 4 — optional SQLCipher encryption.** New
  `[encrypted]` install extra (pysqlcipher3 + keyring).
  `investment_dashboard.storage.encryption.resolve_encryption` resolves
  driver availability and the passphrase (env var → OS keychain) and
  fails fast with a clear message if either is missing.
  `set_active_encryption` on `db.py` rewrites engine URLs to
  `sqlite+pysqlcipher://` and applies `PRAGMA key` on each connect.
  `split_db` gained `--encrypt-ledger`, `--encrypt-config`, and
  `--passphrase` flags that wrap the produced files via
  `sqlcipher_export`.
- **v2.0 plan Phase 5 — sidecar guard, writer lock, integrity, backups.**
  `storage.sidecar.should_use_truncate_journal` flips SQLite to
  `journal_mode=TRUNCATE` for files inside a cloud folder;
  `assert_no_sidecars_in_cloud` blocks boot if stray `-wal` / `-shm`
  files are present. `storage.lock.acquire_write_lock` takes a
  non-blocking `flock`/`msvcrt.locking` advisory lock with a
  read-only fallback (`boot.is_read_only`). `storage.integrity` runs
  `PRAGMA integrity_check` against ledger and config on boot.
  `storage.backup.snapshot` writes rolling backups
  (hourly/daily/monthly with 24/14/12 retention) using
  `sqlite3.Connection.backup`. New CLIs:
  `inv-dashboard-repair-sidecar` and `inv-dashboard-backup --verify`.

## [1.5.0] — 2026-05-27

### Changed

- **Massive UI facelift — "neo-fintech" chrome.** The dashboard now
  reads as a 2026-era professional product (think Linear / Stripe
  Dashboard / Mercury) instead of stock Quasar/Material defaults.
  Strictly cosmetic: no domain, service, repository, query, or import
  logic was touched.
  - New design-token system (`investment_dashboard.ui.theme`):
    brand accent (deep indigo/teal `#0F4C81`), surface palette,
    spacing / radius / shadow / type scales.
  - New global stylesheet (`investment_dashboard.ui.style`) injecting
    CSS custom properties for light **and dark** themes, AG-Grid
    theme overrides, thin styled scrollbars, accessible focus rings,
    flatter toast styling and rounded dialog corners.
  - Header rebuilt: sticky frosted bar with a custom inline brand
    mark, product name + version pill, compact currency segmented
    control, **light / dark toggle**, refresh button, and a subtle
    "as of UTC" timestamp.
  - Sidebar rebuilt: 240 px surface drawer, rounded active-state
    pill with 3 px accent bar, hover state, footer build-version
    line.
  - Page chrome: shared `page_header(title, subtitle=…)`,
    `section(title)` card wrapper, `empty_state(icon, title, hint)`
    placeholder, `chip(...)` pill, and a tabular-num aware
    metric/KPI card with optional sparkline slot.
  - Charts: new `colorblind_modern` and `colorblind_dark` Plotly
    templates (transparent paper, hairline grid, Inter 13 px,
    modern legend). The legacy `colorblind` template is preserved
    as an alias so existing call-sites keep working.
  - Every page (`overview`, `deposits`, `transactions`, `monthly`,
    `yearly`, `calculator`, `settings`, `onboarding`) was rewired to
    use the shared helpers; no copy or behaviour changed.

### Notes

- All financial numbers now render with tabular figures so columns
  visually align without monospacing.
- Gain/loss colours are still the Wong colorblind-safe pair
  (`#0072B2` / `#E69F00`) with redundant ↑/↓ arrows. WCAG-AA contrast
  is preserved in both light and dark modes.

## [1.4.0] — 2026-05-27

### Added

- **Vanguard "Full History" XLSX import.** Vanguard's web "Activity →
  Download" only exposes the last 18 months of transactions; the
  user-facing workaround is to run an *Activity report* in the Reports
  area with a custom date range and export to Excel. The importer now
  accepts that workbook directly — bytes are detected by the standard
  ZIP magic (`PK\x03\x04`) and routed through a new
  `adapters/vanguard/xlsx_parser.py`. Headers are located dynamically
  (the export prepends a "Custom report created on …" banner),
  `Amount` cells like `-$10,000.0000` and `Commission & fees**`
  values like `"Free"` are parsed, sells keep the export's already-
  negative quantity, and sweep rows are dropped with a count.
- **`Stock split` and `Funds Received (adjustment)`** are now mapped
  in the Vanguard action map (split → `split`, adjustment →
  `deposit`); both appear in the Full-History export but are absent
  from the brokerage CSV.
- **Fidelity capital-gain distributions** — `LONG-TERM CAP GAIN`,
  `SHORT-TERM CAP GAIN` and `DISTRIBUTION` Action strings now map to
  `dividend_cash`. These rows previously aborted real-world Fidelity
  imports with `UnknownActionError`.

### Changed

- `services.importer_service.import_csv` now accepts `bytes` as well
  as `str` content so the UI can hand XLSX bytes through unchanged.
- The Transactions page's *Import* dialog accepts `.xlsx` in addition
  to `.csv` (Vanguard only — Fidelity remains CSV).
- `openpyxl` added as a runtime dependency (already a transitive
  dependency of `pandas`'s Excel support).

### Tests

- 16 new tests covering the XLSX parser (synthetic workbook + real
  fixture under `docs/Comparison Files/`), the importer dispatch on
  ZIP magic bytes, the new Fidelity / Vanguard action-map entries,
  and end-to-end re-import deduping. 222 total pass.

## [1.3.2] — 2026-05-27

### Fixed

- Fixed launcher recovery for existing `.venv` environments that do not have
  `pip` installed by bootstrapping pip with `ensurepip` before running package
  install or upgrade commands.

## [1.3.1] — 2026-05-27

### Fixed

- Fixed the Windows launcher release refresh path end to end: it now treats
  stale installed project metadata as needing an editable reinstall and stops
  an already-running same-project server on the configured dashboard port
  before starting, so double-clicking `run_dashboard.bat` serves the current
  release instead of an older in-memory process.

## [1.3.0] — 2026-05-27

### Added

- **Onboarding wizard.** First-run users now land on `/onboarding`, which
  detects an empty database and offers a one-click "Seed default setup"
  action — creating the Vanguard, Fidelity and Savings Bank accounts and the
  19 default instruments from the spec — or a "Set up manually" jump to
  Settings.
- **Display-currency toggle (EUR / USD) on every page.** A header switch in
  the layout flips the dashboard's primary display currency; the value is
  persisted in `app_config` so it survives restarts. Overview, Deposits,
  Monthly, Yearly, Transactions, Calculator and Settings all honour the
  toggle and, where space allows, render both EUR and USD side-by-side
  rather than choosing one.
- **Settings — accounts, instruments and allocations are now creatable
  from the UI.** New "+ Add account", "+ Add instrument" and
  "+ New allocation" dialogs cover the onboarding gap when a user wants to
  add things outside the seed; a "Seed default setup" button re-runs the
  spec defaults idempotently.
- **Calculator currency selector.** The cash-to-invest input accepts EUR
  or USD; the buy plan is shown in both currencies side-by-side.

### Changed

- Transactions page exposes both `Net EUR` and `Net USD` columns.
- `run_dashboard.py` also installs `pytest` into the launcher's virtualenv
  and gates the re-launch check on it, so the project test suite can be run
  straight from the bootstrapped `.venv` without an extra install step.

## [1.2.1] — 2026-05-27

### Fixed

- `run_dashboard.py` now owns first-run setup: it creates/repairs `.venv`,
  installs the app editable, verifies required runtime modules, and re-launches
  through the virtualenv Python before importing NiceGUI.
- `run_dashboard.bat` now delegates setup to the Python launcher so both
  double-click entry points follow the same dependency bootstrap path.
- Pinned NiceGUI to the compatible 2.x line (`nicegui>=2.10,<3`) so the app's
  existing multi-page registration works instead of installing incompatible
  NiceGUI 3.x.
- Fresh installs now create the SQLite database parent directory before Alembic
  migrations run, fixing first-run `unable to open database file` errors.

## [1.2.0] — 2026-05-26

### Added — items deferred from v1.1

- **Daily snapshots cache** (`position_snapshots` table). New
  `snapshots_repo`, `snapshots_service.get_or_compute` reads-through
  the cache: historical days are returned in O(1); today's row is
  always recomputed (intraday prices still move). `_period_query`
  uses it so `/monthly` and `/yearly` close out N periods in O(N)
  cache hits instead of N full-ledger roll-ups.
- **Smart per-symbol refresh** (`price_cache_metadata` table). New
  `prices_service.refresh_due_prices` and
  `instruments_due_for_refresh` consult per-asset-class TTLs
  (`REFRESH_TTL_SECONDS`):
  - `etf` / `stock`: **2 minutes** — near-live during market hours.
  - `mutual_fund`: 6 hours.
  - `cash` / `savings`: opt-out (no yfinance ticker).
  A 60-second `ui.timer` in `main.run()` triggers the refresh; it
  only hits the network for instruments past their TTL.
- **Monthly hypothetical projection block** on `/monthly` —
  `project_monthly` (compound at the per-month equivalent of each
  annual rate) and `project_monthly_from_session`. 36-month default
  horizon at 4 / 7 / 10 % p.a.
- **Per-period growth %** column on `/monthly` and `/yearly` —
  Modified Dietz computed from opening + closing snapshot values and
  the period's net external flow.
- **Settings inline editing expanded**:
  - Instrument: edit `expense_ratio` and toggle `active`.
  - Account: toggle `active` (new column, default `True`,
    migration `0002`).
- **Best-effort `ytd_start_value` fallback** in
  `compute_portfolio_metrics`: walks forward up to 31 days from
  Jan 1 looking for the first non-zero portfolio valuation — closes
  the v1.1 caveat for portfolios opened mid-year.
- **One-click launcher** — `run_dashboard.py` /
  `run_dashboard.bat` / `run_dashboard.sh`. The shell launchers
  bootstrap a venv on first run, install the package editable, then
  start the server and open the browser automatically. No command
  line required.
- 17 new unit tests (snapshots service, smart-refresh TTL logic,
  monthly projection, Modified Dietz, repo updates for the new
  fields). All 188 tests pass.

### Changed
- `main.run` now uses `ui.run(show=True)` so the launcher pops the
  default browser straight at the dashboard, and registers a 60-second
  background `ui.timer` that drives the near-live ETF refresh.

### Known caveats / deferred to v1.3
- TWR-by-period is exposed as a Modified-Dietz approximation only
  (the full daily-snapshot TWR in `domain/returns.py` would need
  daily snapshots — easy follow-up now that the snapshots table
  exists).
- Savings Bank CSV importer is *explicitly out of scope* per user
  request (the broker has no CSV export). Savings deposits remain
  manual via `/transactions`.

## [1.1.0] — 2026-05-26

### Added — deferred items from v1.0

- **Mark-to-market closing balances** on `/monthly` and `/yearly`.
  `PeriodRow.closing_value_eur` is now computed via
  `positions_service.total_portfolio_value` evaluated at the last day of
  each bucket (capped at today). Toggleable via the new
  `with_closing_value` flag on `aggregate()` so unit tests can opt out
  of the per-period roll-up.
- **Hypothetical projection** block on `/yearly`. New
  `ui/pages/_projection_query.py` exposes `project()` (pure math) and
  `project_from_session()`. Renders 10 years of compound growth at
  4 / 7 / 10 % p.a. against the average historical annual contribution,
  with the cumulative contributed column for reference.
- **Inline editing in `/settings`**:
  - Edit account label / type via dialog (broker + currency stay
    immutable — they're keyed by the ledger).
  - Edit instrument name / category / asset class via dialog.
  - Activate a target allocation in one click.
  - Backed by new `accounts_repo.update_account` and
    `instruments_repo.update_instrument` helpers.
- 8 new unit tests (projection math, period closing balance, repo
  update helpers). All 166 tests pass.

### Changed
- `/monthly` and `/yearly` tables gained a "Closing value (EUR)" column.
- `/settings` now renders cards-with-buttons instead of read-only
  AG-Grids for easier inline mutation.

### Known caveats / deferred to v1.2
- The `ytd_start_value` in `compute_portfolio_metrics` still relies on
  having a January-1 price tick; new portfolios may see best-effort
  values until history is backfilled.
- No snapshots table yet (spec §4.1) — every metrics page recomputes
  positions from the full ledger.

## [1.0.0] — 2026-05-26

### First UI-testable release 🎉

Cumulative result of v0.2–v0.9. The app now boots end-to-end:

```bash
uv sync
uv run alembic upgrade head
uv run investment-dashboard   # NiceGUI on http://0.0.0.0:8080
```

All seven pages from spec §8 are live (`/overview`, `/deposits`,
`/transactions`, `/monthly`, `/yearly`, `/calculator`, `/settings`).
CSV import (Fidelity + Vanguard) round-trips through the importer
service into the ledger; the Overview page renders portfolio XIRR,
total gain, YTD growth, per-instrument positions and an allocation
treemap.

### Added in v1.0.0 specifically
- `tests/e2e/test_app_smoke.py`: zero-network smoke that runs the same
  boot + page-registration sequence as `main.run()` so any import-time
  regression is caught in CI.
- README updated to reflect the v1.0 status, capabilities, and roadmap
  position.
- 157 total tests pass; lint, format, mypy (strict on `domain/`) all
  clean.

### Known caveats / deferred to v1.1
- `/monthly` and `/yearly` show contribution/dividend buckets but not
  end-of-period mark-to-market closing balances.
- `/yearly` "Hypothetical projection" sub-table is not yet wired.
- `/settings` is read-only (inline editing of accounts/instruments/
  allocations comes in v1.1).
- The `ytd_start_value` used by `compute_portfolio_metrics` requires
  historical prices on January 1, which may be missing for new
  portfolios — treated as best-effort.

## [0.9.0] — 2026-05-26

### Added — Monthly, Yearly, Calculator, Settings pages
- `ui/pages/_period_query.py`: shared monthly/yearly aggregation
  (`aggregate(session, monthly=…)`) bucketing cashflow ledger rows into
  contributions, dividends, interest, and net-flow. Used by both
  `/monthly` and `/yearly`.
- `ui/pages/monthly.py`: contributions bar chart (Plotly, colorblind
  template) + paginated AG-Grid of monthly buckets.
- `ui/pages/yearly.py`: stacked-bar chart (contributions + dividends +
  interest) + AG-Grid of yearly buckets.
- `ui/pages/calculator.py`: investment calculator using
  `domain.allocation.plan_rebalance`. Reads the **active** target
  allocation, pulls current per-instrument EUR values from
  `compute_positions`, looks up latest prices, supports fractional-share
  toggle, and renders a per-instrument buy plan + residual cash.
- `ui/pages/settings.py`: read-only listing of accounts, instruments and
  target allocations; **Refresh FX** / **Refresh prices** buttons wired
  to the service layer.
- 2 new aggregation tests. 155 total pass.

## [0.8.0] — 2026-05-26

### Added — `/overview` page (the v1.0-critical page)
- `ui/pages/_overview_query.py`: thin layer wrapping
  `metrics_service.compute_portfolio_metrics` /
  `positions_service.compute_positions`, plus `position_rows`,
  `allocation_treemap`, and a `TreemapDatum` dataclass.
- `ui/pages/overview.py` upgraded from stub to a working dashboard:
  - 4 KPI cards (Total Value · Total Gain · XIRR · YTD Growth) with the
    colorblind-safe gain/loss color and ↑/↓ arrow.
  - Per-instrument AG-Grid (10 columns including category, cost basis,
    current value EUR, total growth %).
  - Plotly treemap of allocation by `instrument.category`, using the
    `colorblind` template.
  - Helpful empty-state when no positions exist.
- 3 new tests for the position-row shape and treemap aggregation. 153
  total pass.

## [0.7.0] — 2026-05-26

### Added — `/deposits` page
- `ui/pages/_deposits_query.py`: `DepositSummary` dataclass + helpers
  `compute_summary` and `list_deposit_rows` (cash-flow filter: only
  ``deposit`` / ``withdrawal`` / ``interest`` ledger rows).
- `ui/pages/deposits.py` upgraded from stub to a working page:
  - 4 KPI cards at the top: Total contributed (EUR), YTD contributions,
    MTD contributions, Interest YTD.
  - AG-Grid below with all cash-flow rows (newest first).
- 3 new tests for the deposit aggregation logic (table filter,
  summary totals, empty-data safety). 150 total pass.

## [0.6.0] — 2026-05-26

### Added — `/transactions` page
- `ui/pages/_ledger_query.py`: `LedgerFilters` dataclass + `list_ledger_rows`
  helper that joins `Transaction → Account → Instrument` and formats
  Decimals for AG-Grid. Unit-testable without NiceGUI.
- `ui/pages/transactions.py` upgraded from stub to a functional page:
  - AG-Grid ledger (10 columns: Date · Account · Kind · Symbol · Qty ·
    Price · Fees · Net · Net EUR · Source), paginated, resizable.
  - Filter chips: account dropdown, kind dropdown, symbol text input.
  - **+ New Transaction** modal — manual entry with account/kind/date/
    symbol/qty/price/fees/net/description.
  - **Import CSV** modal — broker dropdown, account picker, file upload
    that pipes content into `services.importer_service.import_csv` and
    reports inserted / duplicates / sweeps / unknown actions.
- 4 new tests covering `list_ledger_rows` filtering + ordering. 147
  total pass.

## [0.5.0] — 2026-05-26

### Added — UI shell
- `ui/theme.py`: Wong colorblind-safe palette (gain=blue `#0072B2`,
  loss=orange `#E69F00`) plus a registered Plotly `colorblind` template
  set as default. `color_for_signed`/`arrow_for_signed` helpers for
  redundant directional cues.
- `ui/layout.py`: `page_frame()` context manager rendering a consistent
  header + sidebar across every page. `NAV_ITEMS` covers the seven
  spec'd pages (Overview / Deposits / Transactions / Monthly / Yearly /
  Calculator / Settings).
- `ui/copy/tooltips.py`: single source of truth for tooltip wording, all
  copy ≤ 3 sentences (spec §10).
- `ui/components/`: `kpi_card` and `tooltip_label` reusable components.
- `ui/pages/`: scaffolded page modules for all seven routes; each module
  exposes a `register()` function and a `PATH` constant.
- `boot.py`: idempotent boot sequence — Alembic upgrade → Plotly template
  registration → best-effort FX refresh → best-effort price refresh.
  `skip_network=True` for offline development.
- `main.py` rewired to run the boot sequence and register all pages
  before `ui.run()`. `/` redirects to `/overview`.
- 11 new tests (palette, tooltip copy length budget, boot offline
  short-circuit, nav coverage). 143 total pass.

## [0.4.0] — 2026-05-26

### Added — CSV importers
- `adapters/importer_types.py`: shared `ParsedTransactionRow` dataclass
  and `UnknownActionError`.
- `adapters/fidelity/`:
  - `action_map.py` mapping Fidelity Action substrings to ledger kinds
    (spec §5.1).
  - `parser.py` reading the Fidelity activity-download CSV, skipping
    disclaimer preamble, recomputing prices to handle the May-2024
    2-decimal change, generating sha256 `external_id` for dedup.
- `adapters/vanguard/`:
  - `action_map.py` mapping Vanguard transaction types, including the
    explicit drop of `Sweep In`/`Sweep Out` rows (spec §5.2).
  - `parser.py` with sweep counting and sign-convention enforcement
    (sells get negated quantity).
- `services/importer_service.py`: parser-agnostic glue that resolves
  symbols via `instruments_repo.get_or_create`, looks up FX with
  forward-fill, and writes via savepoint-aware
  `transactions_repo.insert_transaction` for idempotent re-import.
- `repositories/transactions_repo.insert_transaction` now uses a
  SAVEPOINT so duplicate inserts don't roll back the surrounding
  transaction.
- 36 new tests, two sample CSV fixtures, 132 total tests pass.

## [0.3.0] — 2026-05-26

### Added — repositories + services
- `repositories/`:
  - `accounts_repo`: CRUD + filter by broker.
  - `instruments_repo`: `get_or_create()` for CSV importers.
  - `transactions_repo`: filtered listing (by account / instrument /
    kind / date range) + dedup-on-`external_id` insert.
  - `prices_repo` and `fx_repo`: idempotent SQLite
    `ON CONFLICT … DO UPDATE` upserts.
  - `allocations_repo`: target-allocation CRUD with `set_active()` flip.
- `services/`:
  - `fx_service`: incremental Frankfurter backfill + EUR→quote lookup
    with forward-fill on weekends/holidays.
  - `prices_service`: per-instrument incremental yfinance refresh,
    skipping synthetic cash/savings tickers.
  - `positions_service`: rolls up the ledger into per-instrument
    holdings with cost basis, current price, and EUR-converted value;
    plus `compute_cash_balance` and `total_portfolio_value`.
  - `metrics_service`: assembles cashflow streams from the ledger and
    calls the domain layer for portfolio XIRR, YTD XIRR, total growth
    %, capital gain, and YTD growth %.
- 15 new tests across repos and services; 96 tests pass overall.

## [0.2.0] — 2026-05-26

### Added — Phase 2 domain math layer
- `domain/currency.py`: `native_to_eur`, `eur_to_native`, and
  `lookup_rate_with_forward_fill` (weekend / holiday inheritance) — all
  Decimal-based.
- `domain/returns.py`:
  - `Cashflow` and `DailyValuation` dataclasses.
  - `xirr()` via Newton-Raphson with a bisection fallback on
    `[-0.9999, 100.0]`; handles degenerate same-sign streams (returns
    `None`) and non-convergence.
  - `twr()` daily-snapshot time-weighted return (spec §6.3).
  - `cagr()`, `annualize_return()`, `total_growth_pct()`, `capital_gain()`.
- `domain/risk.py`: `annualized_volatility`, `sharpe_ratio`,
  `sortino_ratio`, `max_drawdown`, `best_worst_month`,
  `monthly_win_rate`, `beta`, `alpha` (spec §6.6).
- `domain/allocation.py`: `plan_rebalance()` — buy-only rebalance planner
  with proportional scaling and floored- or fractional-share modes
  (spec §6.8).
- 60 new unit tests under `tests/domain/`, including a self-verifying NPV
  check on an irregular cashflow stream.
- Ruff config: ignore `RUF002`/`RUF003` (mathematical Unicode in
  docstrings is intentional), and relax `PLR0911`/`PLR0912` in
  `domain/returns.py` (XIRR is inherently branchy).

## [0.1.0] — 2026-05-26

### Added — Phase 0 + 1 scaffolding
- Project bootstrap with `uv`, `pyproject.toml`, `.python-version`, `.editorconfig`,
  `.env.example`, `.pre-commit-config.yaml`, and extended `.gitignore`.
- Layered package skeleton under `src/investment_dashboard/`:
  `domain/`, `adapters/`, `repositories/`, `services/`, `ui/`, `models/`.
- `config.py` (pydantic-settings, Windows-aware default DB path), `db.py`
  (SQLite WAL pragmas + session factory), `logging.py`, and a NiceGUI
  smoke entry point `main.py` bound to `0.0.0.0:8080`.
- All ORM models from spec §4: `accounts`, `instruments`, `transactions`
  (with `kind` and `source` enums, `unique(account_id, external_id)`, and
  date/instrument indexes), `price_history`, `fx_history`,
  `target_allocations`, `target_allocation_items`, `app_config`.
- Alembic configured against the app's `Settings.db_url` with an autogenerated
  baseline migration (`0001_initial_schema.py`) using batch operations for
  SQLite compatibility.
- Frankfurter FX adapter (`adapters/frankfurter_client.py`) with `fetch_rates`
  and `fetch_latest`, typed `FrankfurterError`, Decimal precision preserved.
- yfinance market-data adapter (`adapters/yfinance_client.py`) with
  `auto_adjust=False`, batched downloads, graceful handling of empty frames
  and missing symbols, Decimal returns.
- Pytest test suite: in-memory SQLite fixture, schema round-trip tests, FK
  enforcement check, unique-constraint check, mocked-HTTP tests for both
  adapters via `respx` and `monkeypatch`, plus opt-in `@pytest.mark.network`
  smokes (skipped unless `--run-network`).
- GitHub Actions CI: ruff lint + format check, mypy (strict on `domain/`),
  pytest with coverage.
- Docs: `README.md` (quickstart + architecture diagram), `CONTRIBUTING.md`,
  `docs/architecture.md`.

[2.9.4]: https://github.com/DJH961/Investment-Overview/compare/v2.9.3...v2.9.4
[1.4.0]: https://github.com/DJH961/Investment-Overview/compare/v1.3.2...v1.4.0
[1.1.0]: https://github.com/DJH961/Investment-Overview/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/DJH961/Investment-Overview/compare/v0.9.0...v1.0.0
[0.9.0]: https://github.com/DJH961/Investment-Overview/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/DJH961/Investment-Overview/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/DJH961/Investment-Overview/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/DJH961/Investment-Overview/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/DJH961/Investment-Overview/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/DJH961/Investment-Overview/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/DJH961/Investment-Overview/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/DJH961/Investment-Overview/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/DJH961/Investment-Overview/releases/tag/v0.1.0
