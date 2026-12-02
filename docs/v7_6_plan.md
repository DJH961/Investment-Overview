# v7.6 — US tax information (push 9 of `docs/v7_plan.md`)

> Planned 2026-12-02 and approved by the owner; to be built later. This file
> supersedes push 9 in `v7_plan.md` §8 and the "Push 9" notes in
> `v7_implementation_notes.md` where they differ. Information only, not tax advice.

## Context

7.6 is the "US tax pack" (moved from 7.5; see the 7.5.0 status line). The plan items: realised gains by holding period, wash sales (including the one dividend reinvestment causes), a sell planner, the loss list, a tax-year page with CSV, the 1099 check and a withholding column (§6.2, §8 push 9, §9a P1–P3, C3). Today the app has FIFO tranches (`domain/tranches.py`) but **no per-sale realised gain, no cap-gain-distribution / return-of-capital / withholding data, and no cost-basis method setting**.

Owner decisions (2026-12-02):
- One new **Taxes** page (sidebar group "Dig in"). The holding page keeps Tranches and links over.
- **Teach, don't assume.** The owner cannot check tax rules, so every figure gets a one-line "what this means" and a "?" panel with plain English plus an IRS source link, and the page ends in a **Learn** guide.
- **Replicate the broker's cost-basis method** per account and holding, tax-optimizing ones included (Vanguard MinTax).

Scope fence (unchanged, decision 16): information from the ledger, never tax advice, no tax-owed estimate, no German tax, no FBAR or forms. Calculated in USD; the EUR view shows euro worth beside the dollars (C3).

7.5.0 is merged (PR #445). To build, start a new branch `feat/v7.6.0` from `main`, `DEPLOY_MODE=scheduled`, entries under `[Unreleased]`, then one release at the end.

## Research findings the build relies on (sourced; goes into `docs/v7_6_tax_research.md`)

All points below were checked against IRS Pub 550/514, the Form 8949, 1099-B and 1099-DIV instructions, Treas. Reg. 1.1091-1, 1.1012-1 and 1.988-2, Rev. Proc. 2025-32 and the brokers' own help pages.

- **Short vs long term:** a sale is long-term only if `sale_date > anniversary`, counted on the trade date. A sale on the anniversary is still short-term (matches `tranches.long_term_on`). Every weekly buy and every reinvestment is its own lot. Splits keep the acquisition date.
- **Wash sale:**
  - Applies to a loss sale with a purchase of the same security (reinvestments included, in any of the owner's accounts) within 30 days before or after.
  - Disallowed share = loss × matched qty ÷ sold qty. Purchases are matched earliest first, and a purchase can only be used once. Chains resolve in date order.
  - The disallowed loss is added to the replacement lot's basis, and the replacement's holding period is moved back by the sold lot's days.
  - Brokers' box 1g only covers the same account and the same CUSIP, so the app may find more. Same-index funds from different issuers are a *hint* only (no IRS ruling).
- **Dividend holding check:** more than 60 days held in the 121-day window around the ex-date. Shown as "holding period met", never "qualified". Money-market and bond-fund dividends are essentially non-qualified.
- **Capital-gain distributions** are always long-term. **6-month rule:** a loss on fund shares held 6 months or less is long-term up to the capital-gain distributions received on them. **Return of capital** lowers basis.
- **Money-market funds:** income is a dividend on the 1099-DIV, and there is no 1099-B. Exclude them from gains, and warn if the price is not $1.
- **EUR-priced securities:** USD basis and proceeds use each settlement date's rate, so the USD gain includes the currency move (G11).
- **Educational constants:** $3,000 loss limit with carryover; 2026 long-term rates 0/15/20% by income (Rev. Proc. 2025-32); NIIT 3.8%. Each is shown with its source and date.
- **For a US person abroad:** foreign tax credit (Form 1116, or the $300/$600 shortcut), the treaty saving clause, and the **PFIC warning for EU/UCITS funds**.
- **Broker methods:**
  - **Vanguard:**
    - Automated FIFO, **MinTax** or HIFO. SpecID is only chosen per trade.
    - Defaults: average cost for mutual funds, FIFO for everything else. Average cost locks once covered shares are sold.
    - MinTax order: short-term losses largest first, long-term losses largest first, zero-gain lots, long-term gains smallest first, short-term gains smallest first.
  - **Fidelity:**
    - FIFO by default (average cost for mutual funds).
    - Also LIFO, High/Low-Cost (plus long-term and short-term variants), **Tax-Sensitive** (tax per share = gain × 35% short-term or 15% long-term, lowest first) and Tax-Sensitive Short-Term.
  - Ties go to the earliest acquisition. Where to find the method: Vanguard › Portfolio › Cost basis; Fidelity › Update Accounts/Features › Cost Basis Information Tracking.
- The first pass left some points open. Every one is now settled; see "Open questions: settled" (S1–S17) below.

## Design (impeccable `shape`; Operate + Read inside the existing DESIGN.md world)

- **`/taxes` page.** A sticky `SectionBar` with six sections: **Tax year** (default) · **Gains** · **Losses & wash sales** · **Sell planner** · **1099 check** · **Learn**. The year choice is a persistent `Select`, as on Activity.
- **The one serif lead figure:** net realised gain for the year (year to date while the year runs). In USD view it is shown in dollars. In EUR view it is shown as euro worth with "taxable: $X" beside it. A fixed header line: *"Information from your ledger, not tax advice; your broker's 1099 is what counts."* plus the C3 sentence.
- **Teaching layers:**
  1. A muted one-line "what this means" under each figure.
  2. An `InfoTip` backed by `GLOSSARY`.
  3. A new `components/Explainer/` (collapsible Card with plain text and "Source: IRS Pub 550 ↗").
  4. **Learn**: about 9 topic cards: short vs long term, cost basis & methods, wash sales, dividends & the holding check, capital-gain distributions & return of capital, losses & the $3,000 limit, EUR-priced investments, living abroad (FTC, treaty, PFIC), reading your 1099.
- **Statuses** always carry an icon and a word: wash sale, holding met / not met / unknown, long-term in N days. Any new warn pair goes into `tokens.cvd.test.ts`.
- **Sell planner** (Operate):
  - Inputs: holding, account, shares, method (defaults to the configured one).
  - Output: which lots are consumed, the short- and long-term gain, and wash-sale collisions. Collisions come from buys and reinvestments in the last 30 days, the next recurring buy, and an expected reinvestment estimated from ex-dates. A "wait until X for long-term" hint.
  - EUR view: **Taxable gain** and **Your gain in euros** side by side.
- **Phone:** the same content, with `DataTable` phone modes. Nothing may reflow on the EUR/USD switch.
- **Settings › Cost-basis methods card:** method per account, override per holding, "not confirmed" until the owner ticks it, and the Vanguard/Fidelity "find your method" steps.

## Backend

**Pure domain** (new; `tranches.py` stays unchanged and only `long_term_on`, `DUST` and the split rule are reused):
- `domain/tax_lots.py`:
  - Runs per instrument across all accounts. Input `TaxTxn` (tranche fields plus `settlement_date`, `tax_class`, `withheld_native`, `fx_usd`).
  - Produces `Lot` (`acquired_on` adjusted by wash sales, `original_acquired_on`, `basis_usd`, `wash_adj_usd`, `cgd_per_share_lt`, `covered`) and per-sale `Disposition` slices: proceeds, basis, gain, term, wash links with scope `same_account|other_account`, the 6-month long-term part, and `method_used`.
  - Also handles return of capital, capital-gain distributions and in-kind transfer pairs (unmatched transfers are flagged).
- `domain/tax_methods.py`: `fifo, lifo, hifo, high_cost_lt/st, low_cost(+lt/st), min_tax, tax_sensitive, tax_sensitive_st, average`. Average cost keeps one pool per (account, instrument, covered); short- and long-term are split FIFO over the underlying lots.
- `domain/wash_sales.py`: the ±30-day pass described above, inside the run.
- `domain/tax_dividends.py`: holding check (`met|partly|not_met|unknown|n/a`) and the year aggregation.
- `domain/kinds.py`: `TaxClass` = `cap_gain_lt, cap_gain_st, return_of_capital, foreign_tax, section_199a` (NULL = ordinary).

**Data:**
- Migration `0035_v76_tax_fields.py` (revises `b7e2c4f9a1d3`, with a working downgrade) adds `transactions.withheld_native` and `transactions.tax_class`. **A column instead of new kinds**, so the existing cash pool, ledger walk and dividend maths stay byte-identical. Also add both to `boot.py` `_ADDED_COLUMNS` and the guard test.
- Importers: `ParsedTransactionRow` gains the two fields.
  - Fidelity: CAP GAIN, RETURN OF CAPITAL and FOREIGN TAX PAID get classes.
  - Vanguard and Fidelity: the new transaction names listed in S14 and S15.
  - Tabular: a regex for these rows.
- Existing rows: editable "Tax type" and "Tax withheld" fields in the transaction form, plus a Data Health hint "N rows look like capital-gain distributions" with a repair button. Never reclassify silently.
- Config tier (copy `services/broker_share_counts_service.py`):
  - `tax_method_service` (`tax.cost_basis_methods`: accounts, holdings, per-sale overrides). Defaults are average cost for mutual funds and FIFO otherwise, marked unconfirmed.
  - `tax_1099_service` (`tax.form_1099` per year and account: DIV 1a, 1b, 2a, 3, 5, 7; INT 1, 3; B by category A/B/D/E with 1d, 1e, 1g).

**API** (`api/tax.py`, `api/schemas/tax.py`, added to `GUARDED_ROUTER_MODULES`):
- Every money figure is `TaxMoney {usd, eur_worth, rate_date, eur_meaningful}`.
  - Realised items use their own date's settled rate, and totals are sums of those.
  - Unrealised and planned items use the payload's `fx_now`.
  - `eur_gain` is a separate field and is never derived from `eur_worth`.
- Endpoints:
  - `GET /api/tax/years`, `/year/{y}`, `/year/{y}.csv`, `/realised?year=`, `/losses`, `/dividends?year=`
  - `GET /plan?instrument_id&account_id&quantity&method&price` (read-only)
  - `GET|PUT /1099/{y}`, `GET|PUT /methods`, `POST /repair-classes`
- Readmodels in `readmodels/tax_*.py` over `services/tax_service.py`, which loads transactions and FX and caches per ledger revision.
- Activity: both PUTs, the repair and the CSV download (`_DOWNLOADS`) log under "changes" with labels. The RUNBOOK table is updated.

## Frontend

- `pages/Taxes/`: `Taxes.tsx/.scss/index.ts`, one component per section, plus:
  - `TaxMoney.tsx` (the C3 pair);
  - `TaxStatus.tsx` (badges);
  - `taxCopy.ts` (all explainer text, IRS links, dated constants).
- New: `components/Explainer/`, `lib/queries/tax.ts`, `pages/Settings/TaxMethodsCard.tsx`, the transaction form's tax fields, `GLOSSARY` entries, Help entries, and a "Plan a sale" link in `TranchesTab.tsx` to `/taxes?holding=ID#planner`.
- Wiring: `App.tsx`, `routeChunks.ts`, `nav.ts`, `features.ts` (`SHOW_TAXES_PAGE`), `e2e/overflow.check.ts`.

## Golden ledgers (hand-worked; `tests/domain/test_tax_lots_golden.py`)

| | Scenario | Expected |
|---|---|---|
| G1 | 10 @ $100 (10 Jan 25), 10 @ $120 (1 Jun 25), 2:1 split, sell 25 @ $70 (1 Feb 26) | LT +$400 (20 sh), ST +$50 (5 sh) |
| G2 | Buy 100 @ $50 (5 Jan 26), sell 100 @ $40 (2 Mar), reinvest 2 @ $40.50 (10 Mar) | $20 disallowed, $980 allowed; replacement basis $101, acquired-on 13 Jan |
| G3 | Bought 15 Mar 25; bought 29 Feb 24 | 15 Mar 26 ST, 16 Mar 26 LT; 28 Feb 25 ST, 1 Mar 25 LT |
| G4 | MinTax over lots E(ST −10), A(ST −5), B(LT −8), C(LT +2), D(ST +1) | Order E, A, B, C, D |
| G5 | Average: 10 @ 100, 10 @ 140, sell 15 @ 130 (lot 1 LT) | +$150 = $100 LT + $50 ST |
| G6 | $500 loss on 100 sh; 40 bought 10 days before (held), 30 bought 5 days after | $350 disallowed, earlier buy matched first |
| G7 | G2 with the reinvestment in another account | broker-scope $0, app-found $20 |
| G8 | Bought 2 Jan 26, ex-date 15 Feb | Sold 3 Mar: 60 d, not met; 4 Mar: 61 d, met |
| G9 / G10 | Return of capital $50 on $1,000 basis; 6-month rule ($1/sh LT distribution, $200 loss) | $950 basis; $100 LT + $100 ST |
| G11 | €1,000 bought at 1.10, sold at 1.20 | taxable +$100, euro gain €0 |
| G12 / G13 | Money-market sale; Tax-Sensitive ST +$10 vs LT +$20 | no disposition; LT lot first |

Hypothesis properties:
- consumed quantity = sold quantity;
- proceeds are the same under every method;
- basis is conserved (including return of capital and wash adjustments);
- the disallowed amount is ≤ the loss, and 0 when there is no purchase within ±30 days;
- FIFO without wash sales gives the same open lots as `tranches.replay`.

## Lanes (worktrees, disjoint files)

0. **Contract (Opus, first):** schemas and domain stubs, then regenerate `openapi.json` and `api-types.ts`.
1. **Domain (Opus):** `domain/tax_*.py`, `TaxClass`, golden and property tests.
2. **Data (Sonnet, in parallel with 1):** model, migration 0035, boot, importers, the transaction edit schema, adapter tests.
3. **Readmodels/API (Sonnet, after 0; integrates 1):** services, readmodels, `api/tax.py`, API tests, and the `test_usd_is_native` extension.
4. **Frontend (Sonnet, after 0, against an interim `fixtures/v76.ts`):** the page, components and Settings card.
5. **Explainer copy (Sonnet writes, Opus reviews against the research doc):** `taxCopy.ts`, glossary, Help, `docs/v7_6_tax_research.md`. Every claim is cited.
6. **Fixtures and shots, after merging:**
   - seed the G2 wash sale, a capital-gain distribution and a 1099 entry in `make_fixtures.py`;
   - `npm run gen:fixtures -- --only /api/tax`;
   - shots at 360/390/1280 in EUR and USD, both themes. I open every shot myself.

**The orchestrator owns:** CHANGELOG, the version bump and lockfiles, final `openapi.json` and `api-types.ts`, `api/app.py`, activity labels and downloads, the RUNBOOK, `tokens.scss` and the CVD pairs, the nav and route files, and the `v7_plan.md` status line.

Every brief repeats the no-real-data and no-server rules and names a scratch folder. About 2 sessions.

## Verification

- Backend (from `backend/`): `ruff format`, `ruff check --fix`, `mypy src/investment_dashboard/domain`, `lint-imports`, targeted pytest (`tests/domain/test_tax_*`, `tests/api/test_tax*`, `tests/readmodels/test_tax*`, the migration round trip, the added-columns guard, the adapter tests), then CI runs the full suite.
- Frontend: `npm run typecheck` and `npm run test` (Taxes tests, the CVD test), the overflow check including `/taxes`, and `npm run shots --nice --ccy both` at phone and desktop widths.
- Done when: the short/long-term totals match the hand-worked golden ledger, including the G2 reinvestment wash sale; the EUR/USD switch moves nothing; every explainer has a working source link.
- Owner's "check by hand" list (no tax knowledge needed):
  - type in one year's 1099 totals; the page then says which cost-basis method matches and where the ledger differs;
  - open the Taxes page in EUR and USD on the phone.

## Open questions: settled 2026-12-02

A second research pass checked every claim against primary sources: the IRC, the Treasury regulations, Revenue Rulings and Procedures, and IRS publications. 13 of 17 claims were confirmed outright; the rest were corrected or given a cautious rule. Every decision below is final for 7.6, and none needs the owner.

| # | Question | Settled rule for the app | Basis |
|---|---|---|---|
| S1 | Trade or settlement date? | **Trade date** decides the holding period and the tax year. For EUR-priced securities, USD basis and proceeds use the **settlement-date rate**, which is mandatory for cash-basis taxpayers. Flag December trades that settle in January. | Pub 550 ("begins the day after the trade date"); Reg 1.988-2(a)(2)(iv)(A)/(B) |
| S2 | Purchase on Feb 29 | The first long-term day is 1 Mar of the next year, as the code does today. The explainer carries a small "no IRS ruling" note. | No ruling exists; this is the cautious reading |
| S3 | Does a reinvested dividend trigger a wash sale? | **Yes**: it counts as a replacement purchase. Learn says "the law's wording; the IRS gives no example". | §1091(a) "acquired … by purchase"; universal broker practice |
| S4 | Rules for replacement shares | Basis = cost + disallowed loss. Holding period = the old lot's days + the new lot's days. A share that already absorbed one disallowed loss is ignored for any other. | Reg 1.1091-1(c)–(e), 1.1091-2 Ex. 1, §1223(3) |
| S5 | Wash sale under **average cost** | **Don't compute it.** Flag the sale: "wash sale under average cost: your broker adjusts the pool; use the 1099 figure". The averaged basis is shown unchanged. | Reg 1.1012-1(e)(7)(iv) requires the wash-sale rule, but neither the regulations nor the brokers say how to apply it |
| S6 | How MinTax and Tax-Sensitive rank lots | **Per share**: Vanguard says "cost per share", Fidelity says "tax cost per share". Ties go to the earliest acquisition, then the lot id. Rank on the wash-adjusted basis. | Broker pages; the 7.7 lot import will confirm it |
| S7 | Dividends paid in January | Count them in the **prior tax year** when the payer is a fund (mutual fund, ETF or money-market fund), the **ex-date falls in Oct–Dec** and the payment is in January. Since T+1 settlement started (May 2024), the ex-date equals the record date, so it is a fair stand-in. Show a note: "counted in 2025, as on your 1099". Individual stocks always use the pay date. | §852(b)(7), §857(b)(9) |
| S8 | Money-market fund dividends | Non-qualified by default; the holding status shows "n/a". | Pub 550; §854 |
| S9 | REIT dividends under §199A | The holding check needs at least 46 days in the 91-day window. Shown only when `tax_class = section_199a`. | Reg 1.199A-3(c)(2)(ii)(A) |
| S10 | The $200 exemption for currency gains (§988) | It does **not** apply to currency held in an investment account. Learn mentions it; the app computes no currency gains. | §988(e)(3); Reg 1.988-1(a)(9) Ex. 1 |
| S11 | PFIC wording | "A non-US fund that holds securities almost always meets the PFIC tests (§1297); this app does not compute PFIC tax." The fund is flagged as a likely PFIC, never decided. | §1297(a); Form 8621 instructions |
| S12 | Treaty sentence | "Art. 1(4) lets the US tax its citizens anyway; Art. 23(5) gives special credit relief to US citizens living in Germany." | 2006 Protocol (Senate Exec. Rept. 110-5) |
| S13 | Year-dated figures | The 2026 brackets, the $3,000 loss limit, the NIIT and the FTC $300/$600 live in `taxCopy.ts` with their year and source; nothing is computed from them. When the year moves past them, the cards say "figures for 2026" and Data Health adds a note that they need a yearly refresh. | Rev. Proc. 2025-32 (checked line by line); §1211; §1411 |
| S14 | Vanguard transaction names | `capital gain (lt)` / `capital gain (st)` become `dividend_cash` with `cap_gain_lt` / `cap_gain_st`. A `Reinvestment` row paired with one of them (same date, instrument and amount) takes its class. Unknown names still raise `UnknownActionError` with the existing override fix, so a new name surfaces at import instead of slipping through. **No owner screenshot needed.** | Bogleheads export samples (secondary but consistent) |
| S15 | Fidelity transaction names | Matched on prefixes: `RETURN OF CAPITAL` → `dividend_cash` + `return_of_capital`. `FOREIGN TAX PAID` → `fee` + `foreign_tax`, and its amount goes into `withheld_native` on the matching dividend when one pairs. `FED TAX W/H` → `fee` + `us_withholding`. | Fidelity export samples (secondary) |
| S16 | **Which method does my broker use?** | The app works it out. Once the 1099 totals are typed in, it **replays every method and shows which one reproduces the 1099-B totals** (short- and long-term proceeds and basis per category). Example: "Your 1099 matches **MinTax** for Vanguard brokerage". One click adopts it. Until then the defaults stay marked unconfirmed, with the click path to each broker's cost-basis page. | A deterministic replay; needs no tax knowledge from the owner |
| S17 | Professional review | Not required. The Learn copy says "Checked against IRS sources on 2 Dec 2026", with each claim's source link. Points no primary source settles carry a "no IRS ruling" tag. | This two-pass check |

**What this adds to the build:**
- `match_methods(totals_1099, ledger) → [(method, Δ per line)]` in `domain/tax_methods.py`, and its result in the `/1099/{y}` response.
- The S7 year rule in `tax_dividends.py`.
- `us_withholding` added to `TaxClass`.
- New golden cases:
  - G5b: an average-cost wash sale raises the flag and the basis stays unchanged.
  - G14: a January fund dividend with a December ex-date counts in the prior year.
  - G15: the method match picks MinTax from synthetic 1099 totals.

## Later (7.7 and beyond): import the broker's own lot detail

**Yes, brokers publish which lots each sale used.** Parsing those documents gives the broker's own answer, and it is out of scope for 7.6. What the research found:

**Fidelity**
- Every tax form has a **CSV link** next to the PDF, kept for 7 years.
- The **Realized Gain/Loss** page lists, per lot: Date Acquired, Date Sold, Quantity, Proceeds, Cost Basis, Disallowed Loss/Wash Sale and Gain/Loss. The basis is already adjusted for wash sales, and older guides show separate short- and long-term CSV downloads.
- **Closed Positions** shows closed lots, except for mutual-fund accounts.
- The transaction history CSV has no lot columns.

**Vanguard**
- **Cost basis › Realized gains & losses › Show details** lists the lots for each holding. An **Export** to CSV exists (secondary source).
- The consolidated 1099 PDF splits covered and noncovered tax lots.
- Average-cost sales appear as "Various": one line per sale, split short and long. They confirm the method but not individual lots.

**The 1099-B itself** reports each sale, and covered FIFO or SpecID sales usually list their lots.

**Shape of the 7.7+ work**
- A new "realized lots" importer (`adapters/<broker>/realised_lots.py`) that emits `ParsedLotRelief` rows. They are stored as a reconciliation table, never as ledger transactions.
- The tax page then:
  - shows the broker's actual lots per sale;
  - infers the method per account and holding, which upgrades S16 from totals to individual lots;
  - flags every sale where the ledger and the broker disagree.
- CSV first; PDF parsing only as a fallback.
- The column names are not published. The first step is a **header-only sample**: the owner copies the header row with no figures, so the no-real-data rule holds.
- Put it in `docs/v7_plan.md` §8 as a 7.7 candidate; whether it goes in is the owner's call.
