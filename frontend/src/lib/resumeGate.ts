/**
 * Staged resume. After a long absence (tab hidden or network down for a minute or more,
 * or a cold start from a saved cache that old) many stale queries refetch at once, and
 * the first thing the owner looks at queues behind everything else. This gate holds the
 * lower tiers back until the higher one has settled:
 *
 *   tier 1  top bar status, hero numbers, market chip (`/api/overview`, refresh status, ...)
 *   tier 2  every other read: charts, holdings, review strip, KPIs
 *   tier 3  background work: page prefetch and route chunks (`waitForTier(3)`)
 *
 * Stale data stays on screen the whole time (a held request is just a slower refetch).
 * Nothing can hang: each stage waits at most `STAGE_TIMEOUT_MS`, and any tap or key press
 * opens the gate at once. A short absence or a normal first visit never closes it.
 */

/** Away at least this long and the next resume is staged. */
export const RESUME_AFTER_MS = 60_000;
/** A stage that has not finished by now lets the next one go anyway. */
export const STAGE_TIMEOUT_MS = 4000;
/** A stage with no request in flight for this long counts as settled. */
export const SETTLE_GRACE_MS = 250;

export type Tier = 1 | 2 | 3;

/** Endpoints the above-the-fold view needs; everything else is tier 2. */
const TIER1_PREFIXES = [
  "/api/overview",
  "/api/refresh/status",
  "/api/diagnostics/status",
  "/api/auth/",
  "/api/live",
  "/api/health",
];

export function tierForPath(path: string): Tier {
  return TIER1_PREFIXES.some((p) => path.startsWith(p)) ? 1 : 2;
}

/** 0: no resume in progress (everything open). Otherwise the stage that may run now. */
let stage: 0 | Tier = 0;
const inflight: Record<number, number> = { 1: 0, 2: 0, 3: 0 };
const waiters: Array<{ tier: Tier; release: () => void }> = [];
let settleTimer: ReturnType<typeof setTimeout> | undefined;
let stageTimer: ReturnType<typeof setTimeout> | undefined;

function clearTimers(): void {
  if (settleTimer) clearTimeout(settleTimer);
  if (stageTimer) clearTimeout(stageTimer);
  settleTimer = undefined;
  stageTimer = undefined;
}

function flush(): void {
  for (let i = waiters.length - 1; i >= 0; i--) {
    const w = waiters[i]!;
    if (stage === 0 || w.tier <= stage) {
      waiters.splice(i, 1);
      w.release();
    }
  }
}

function enter(next: 0 | Tier): void {
  clearTimers();
  stage = next;
  flush();
  if (next === 0) return;
  stageTimer = setTimeout(() => enter(next === 3 ? 0 : ((next + 1) as Tier)), STAGE_TIMEOUT_MS);
  armSettle();
}

function armSettle(): void {
  if (stage === 0) return;
  if (settleTimer) clearTimeout(settleTimer);
  settleTimer = setTimeout(() => {
    if (stage !== 0 && inflight[stage] === 0) enter(stage === 3 ? 0 : ((stage + 1) as Tier));
  }, SETTLE_GRACE_MS);
}

/** Start a staged resume (a no-op while one is already running). */
export function beginResume(): void {
  if (stage !== 0) return;
  enter(1);
}

/** Open everything now (user input, tests). */
export function releaseResume(): void {
  enter(0);
}

export function isResuming(): boolean {
  return stage !== 0;
}

/**
 * Resolve when `tier` may run: at once outside a resume, otherwise when the stage reaches
 * it (or the timeouts / a tap open the gate). Tier 3 is for prefetch and chunk preloading.
 */
export function waitForTier(tier: Tier, signal?: AbortSignal): Promise<void> {
  if (stage === 0 || tier <= stage) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const entry = {
      tier,
      release: () => {
        signal?.removeEventListener("abort", onAbort);
        resolve();
      },
    };
    const onAbort = () => {
      const i = waiters.indexOf(entry);
      if (i >= 0) waiters.splice(i, 1);
      reject(signal?.reason);
    };
    if (signal?.aborted) {
      onAbort();
      return;
    }
    signal?.addEventListener("abort", onAbort, { once: true });
    waiters.push(entry);
  });
}

/**
 * Run `fn` (a request) once its tier may go, counting it as in flight so the stage waits
 * for it. Outside a resume this is a plain call.
 */
export function runInTier<T>(tier: Tier, fn: () => Promise<T>, signal?: AbortSignal): Promise<T> {
  const run = async (): Promise<T> => {
    inflight[tier]! += 1;
    try {
      return await fn();
    } finally {
      inflight[tier]! -= 1;
      if (stage === tier) armSettle();
    }
  };
  // Not held: start synchronously, exactly as before the gate existed.
  if (stage === 0 || tier <= stage) return run();
  return waitForTier(tier, signal).then(run);
}

// ---- when to stage ---------------------------------------------------------------

let awaySince: number | null = null;

function noteAway(): void {
  awaySince ??= Date.now();
}

function noteBack(): void {
  const away = awaySince === null ? 0 : Date.now() - awaySince;
  awaySince = null;
  if (away >= RESUME_AFTER_MS) beginResume();
}

/**
 * A cold start from a saved cache: stage it when the newest saved answer is old.
 * `newestUpdatedAt` is the largest `dataUpdatedAt` among the restored queries.
 */
export function noteCacheRestored(newestUpdatedAt: number | null, now = Date.now()): void {
  if (newestUpdatedAt !== null && now - newestUpdatedAt >= RESUME_AFTER_MS) beginResume();
}

if (typeof document !== "undefined" && typeof window !== "undefined") {
  // Registered when `api.ts` loads, i.e. before any listener that refetches on the same event.
  document.addEventListener("visibilitychange", () => (document.visibilityState === "hidden" ? noteAway() : noteBack()));
  window.addEventListener("pageshow", () => noteBack());
  window.addEventListener("offline", noteAway);
  window.addEventListener("online", () => {
    if (document.visibilityState === "visible") noteBack();
  });
  // The owner acting means they want that screen now.
  for (const type of ["pointerdown", "keydown"] as const) {
    window.addEventListener(type, () => stage !== 0 && releaseResume(), { passive: true, capture: true });
  }
}
