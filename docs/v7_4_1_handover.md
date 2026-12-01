# 7.4.1 / 7.5.0 handover (2026-12-01, end of session)

**Approved plan:** `C:\Users\danie\.claude\plans\big-changes-you-can-cozy-parrot-of-5ac7a28f-b9d8-4d10-9f9f-18c6e39854f3.md`.
Read it first. It holds the scope, the owner decisions and the extended-hours spec,
including the OPEN day-switch question.

**Opus 23/5 research:**
- `C:\Users\danie\AppData\Local\Temp\claude\c89a9f0e6b1d7dea\5ac7a28f-b9d8-4d10-9f9f-18c6e39854f3\scratchpad\planner-235\plan_23x5.md`
- Vanguard follow-up: `C:\Users\danie\.claude\plans\big-changes-you-can-cozy-parrot-of-5ac7a28f-b9d8-4d10-9f9f-18c6e39854f3-agent-ac7b6f690d6f13571.md`
- Copy both into `docs/v7_235_plan.md` during 7.5.

## Where things are
- **Integration branch `fix/v7.4.1`:** worktree `.claude/worktrees/v7-4-1`, based on
  origin/main 7.4.0. Not pushed, no PR yet.
- **Merged into it** (all lanes are worktrees under `.claude/worktrees/741-*`):
  - **Contract** `c15cb1b7`: `TransactionOut.is_auto/plan_id/plan_name`.
  - **Date-test fix** (`fix/date-dependent-tests`): a real bug.
    `records.lifetime_effect` lacked today's live move while the market was open
    (`readmodels/currency_effect.py`).
  - **lane/741-recurring:**
    - Plans keep their holdings; leg ids are stable across edits (`replace_legs`
      matches by instrument).
    - SetupFlow no longer wipes picked holdings.
    - Zero-holding buy plans are refused.
    - The plan card lists its holdings.
  - **lane/741-txn** (2 rounds):
    - Deposit edit fixed (net_native preload).
    - Settlement legs follow edits (create, delete, move, relink).
    - Decimals trimmed.
    - "Auto" badge.
    - Receipt-style phone detail.
  - My fix `25bb9b1c`: values wrap, source in words, no Source line on Auto rows.
  - **lane/741-market** (4 rounds):
    - Chip wording "Open until 4 PM" / "Closed until Mon"; the dot only below 320 px.
    - Countdown starts 1 h before a bell and ends on the server's settled event.
    - Holidays as a long overnight ("Holiday until Fri", hero "Holiday FX").
    - MMF never sent to yfinance; NAV "not out yet" message.
    - `guard_daily_closes` on refresh, Tiingo and intraday.
    - Header status line uses the chip words.
    - One-button "≈ est." chip.
    - New setting `display.market_chip_countdown` (hour / quarter / countdown / times).
  - **lane/741-ui** (2 rounds):
    - Conversions/Activity phone overflow fixed.
    - Activity description.
    - Auto badges, incl. the `/api/deposits` and conversions schema.
    - Month-in-review folded at the bottom of Periods, with prefetch and a server cache.
    - Approved receipt-style details with Paid-from links
      (`/conversions?open=ID#conversion-ID`).
  - **Owner correction:** the no-dot rule is ONLY for the open/closed chip (and the
    header status line). "Last session · Wed" etc. stay. My sweep was reverted
    (`4cdc4049`).

## Still running / open at handover
1. **lane/741-ui round 3: DONE and merged** (24c8c5a8, 571a20a7). An opened deposit at 390 is about 395 px (was 610). Left over: the 390 conversion button row wraps the "…" menu onto its own line; `--el` crops are clipped by the tab bar (shoot.mjs needs the pin); not shot: the opened deposit at 1440. Final shots: scratchpad/lane-ui/r5. The items below are done:
   - Pending items:
     - (a) `?edit=<id>` handler on Transactions.
     - (b) wide Conversions opened row uses the receipt header.
     - (c) ECB inset pair in `tokens.cvd.test.ts`.
     - (d) OWNER: Activity "too vertical": "Show more" to the right on the description
       line, tighter Paid-from rows, smaller gaps; one transaction takes less space.
       Report before/after px at 390.
     - (e) `--el` crop shots of the opened conversion.
   - Check its branch `lane/741-ui` for commits after `210769e1`, merge it, finish any
     part that's missing.
2. **Tiny fix not done:** Settings shows "Default: hour." because
   `frontend/src/pages/Settings/SettingField.tsx:344` prints the raw value. Print the
   choice label ("Last hour before a bell").
3. **Not yet shown to the owner:** the opened conversion (no usable crop yet), the
   est chip and countdown setting shots (`scratchpad/lane-market/shots/r5`, `r6`; they
   look fine), and the Transactions detail.

## To release 7.4.1 (next steps)
1. Merge lane/741-ui round 3. Run the targeted tests: `scripts/test_changed.py`,
   `npm run typecheck` and `vitest` in frontend, then ruff, mypy domain and
   lint-imports.
2. **Shots to the owner first** (shots-first rule): Activity and Conversions opened rows
   at 390, Transactions opened at 390, and Overview chip moments.
3. CHANGELOG `## [7.4.1] — <date>` (Fixed/Added).
4. Bump versions in lockstep: `backend/pyproject.toml`, `web/package.json` and
   `frontend/package.json`, then `uv lock`, `npm install` in web/ and frontend/, and
   regenerate `openapi.json` and `api-types.ts`.
5. Push, open the PR early, merge on green.
6. **Dependabot, after 7.4.1 merges:**
   - `@dependabot rebase` #437 #438 #439 #442 #443 and merge them when green. Their
     only failure was the date bug, now fixed.
   - #441: ruff fixes (46 errors from the new ruff).
   - Close #436 (Python 3.15 / Node 25) and #440 (TypeScript 7 / react-router 8) with
     `@dependabot ignore this major version`.

## 7.5.0 (right after; see the plan)
- **23/5 session model:**
  - `session_at`, three display bands, the API `phase`, the compressed 1D axis.
  - The day switch is UNDECIDED: keep the 9:30 rule unless the owner decides.
  - Probe script for yfinance overnight data, Dec 7-8, public symbols only.
- **Recurring plan page (must-have):** every run plus the next run with a live price
  estimate.
- **Buy time:** manual setting plus learning from confirmed fills.
- **Confirm flow:** one "To confirm" entry point. Editing an estimate does NOT confirm it
  today; offer "Confirm with these figures?".
- Activity → conversion links (done in 7.4.1), direction filters plus the step-3 test,
  middle widths 640-767.
- **Docs:** renumber v7_plan (tax → 7.6, finish → 7.7) and record the overnight value
  layer as committed for 7.7.

## Rules reminder
- No real ledger, no server, no heredocs, one subagent layer, US English.
- No dot in the open/closed chip.
- Design-critique every shot before showing it (the owner rejected the first
  receipt-less details).
