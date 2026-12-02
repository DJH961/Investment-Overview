# 7.4.1 / 7.5.0 handover (2026-12-02, end of session 2)

**Plan:** `C:\Users\danie\.claude\plans\big-changes-you-can-cozy-parrot-of-5ac7a28f-b9d8-4d10-9f9f-18c6e39854f3.md`
**Scratchpad of this session (shots, briefs):** `C:\Users\danie\AppData\Local\Temp\claude\7df278a711484b40\e56e04bf-e158-4409-92a8-7775976c6763\scratchpad\`
(`brief-75-common.md` = the rules block for 7.5 lanes; `mock1.html` = the owner-approved phone mockup).

## Owner rules learned this session (also in memory)
- **Desktop opened-row details = ONE horizontal band across the full row width.** Never content in
  the left third with buttons stranded far right, never stacked buttons, never "label ...... value"
  over 500 px, no bar for a single part. Two rounds were rejected ("GIGANTIC gap"). Judge every
  desktop shot at 1440 AND 1920 for dead space before showing; never call UI "done/good".
- The ECB rate in a receipt is only lightly distinct (muted italics), never a box.
- Phone receipts are APPROVED (first-draft mockup look); they must not change.
- Market band caption is one short line ("Values use the 4 PM close").

## 7.4.1 — branch `fix/v7.4.1`, worktree `.claude/worktrees/v7-4-1` (not pushed, no PR)
Done and committed (tests/typecheck/lint/ruff/mypy/lint-imports green locally):
- Everything from session 1 (contract, date fix, recurring bug, txn, market chip/countdown/holiday/MMF, UI).
- `a0a247a6`: receipts as in the approved mockup (no ECB box; phone look), Settings shows a choice's
  label as default, shots pin the tab bar for `--el` crops, p19 guard knows `is_auto`, 2 lint fixes
  (ReceiptText role, Transactions `?edit=` effect → state set during render).
- `5ee48cce`: desktop receipts "three zones" (`layout="panel"`: `ReceiptPanel`, `ReceiptFact`,
  `RateStrip`, `PaidSplit`). **REJECTED by the owner** — being replaced by round 3.
**Blocker:** desktop receipts round 3 (Opus subagent) on branch `lane/741-desk`, worktree
`.claude/worktrees/741-desk`. Check its commits/shots (scratch `lane-desk/`), judge at 1024/1440/1920
light+dark, verify 390 phone unchanged, then merge into `fix/v7.4.1`. Show the owner; only after his OK:
1. CHANGELOG `## [7.4.1] — <date>` (Fixed/Added), bump `backend/pyproject.toml`, `web/package.json`,
   `frontend/package.json`, `uv lock`, `npm install` in web/ + frontend/, regenerate `openapi.json`
   + `api-types.ts`.
2. Push, open PR, merge on green. Then dependabot: rebase+merge #437 #438 #439 #442 #443; #441 ruff
   fixes; close #436 and #440 with `@dependabot ignore this major version`.

## 7.5.0 — three lanes, all branched from `fix/v7.4.1`, not pushed
- **`lane/75-session`** (`.claude/worktrees/75-session`): DONE. `session_at` / phases (pre, regular,
  post, break, overnight, weekend, holiday, plus `closed` for pre-launch nights) in
  `domain/market_hours.py`, property tests; payload gains phase/phase_ends_at/next_open/next_close/
  session_phases; hard-coded hours removed; clock bands + one-line caption (`ec91b603`); `?at=` moments
  post/break/overnight/weekend; `scripts/probe_overnight.py`. Unconfirmed assumptions: holiday-evening
  overnight flag, no late session on half days. Day split unchanged (9:30, option A).
  **TODO:** run the probe on the night of Dec 7-8 (public SPY/QQQ only); 360 shots, break moment.
- **`lane/75-filters`** (`.claude/worktrees/75-filters`): DONE. `direction=to_usd|to_eur` on
  `/fx-conversions/costs` (server), Conversions filter labels "To USD / To EUR", Currency cost switch,
  step-3 uncovered-buys test (4 cases). No deposits endpoint (deposits are only EUR→USD).
- **`lane/75-recurring`** (`.claude/worktrees/75-recurring`): plan page `/recurring/:id` (one row per
  run, compact phone), buy time (manual + learned, `domain/buy_time.py`), confirm flow (one "N to
  confirm" card, "Confirm with these figures?" after edits), **skip a run** ("Didn't happen",
  `POST/DELETE /api/recurring/plans/{id}/skip`, `recurring_skips` table, never re-generated, Undo toast).
  Migration `0033_v75_recurring_buy_time.py` (down_revision f4d8b2a6c0e1) — re-parent at merge.
  **In flight at handover** (the recurring subagent): "To confirm" chip on Activity rows
  (schema field), estimate banner at the top of the phone edit sheet/conversion dialog, one toast for
  multi-confirm, readable re-shots. Check its last commits on the branch.
  **Then wire (I owned these files):** `onSkip` / "Didn't happen" + "To confirm" in
  `ConversionReceipt.tsx` (when `c.is_estimate && c.plan_id != null && c.plan_due_date`, call
  `useSkipWithUndo().skipRun(plan_id, due)` from `components/SkipRun/useSkipWithUndo`) and in
  `ActivityReceipt.tsx` — do it on top of the round-3 design.
- **Merge order:** 7.4.1 merges to main → merge `lane/75-session`, `lane/75-filters`,
  `lane/75-recurring` into a `feat/v7.5.0` branch from main; conflicts expected in `Transactions.tsx`
  (my `?edit=` lint fix vs recurring edits), generated files (regenerate openapi.json, api-types.ts,
  fixtures via `tools/make_fixtures.py`), migration chain (re-parent 0033), invalidation snapshot.
- **Still to do for 7.5.0:** middle widths 640-767 px use the phone lists (Activity, Conversions,
  Transactions); docs: renumber `docs/v7_plan.md` (tax → 7.6, finish → 7.7, status line), add
  `docs/v7_235_plan.md` from the planner plan (`...c89a9f0e6b1d7dea\...\scratchpad\planner-235\plan_23x5.md`),
  record the 7.7 overnight value layer; shots of every changed view to the owner; CHANGELOG 7.5.0,
  bump, PR, merge on green.

## Housekeeping
- A stray empty folder chain `C:\c\Users\...` was created by a shots path mix-up (with
  `MSYS_NO_PATHCONV=1`, pass `C:/...` Windows paths to `npm run shots`); the owner may delete `C:\c`.
- Subagents used heredocs a few times despite the rule; repeat the rule in every brief.
