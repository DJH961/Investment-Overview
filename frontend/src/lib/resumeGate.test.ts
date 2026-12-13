import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  RESUME_AFTER_MS,
  SETTLE_GRACE_MS,
  STAGE_TIMEOUT_MS,
  beginResume,
  isResuming,
  noteCacheRestored,
  releaseResume,
  runInTier,
  tierForPath,
  waitForTier,
} from "./resumeGate";

function deferred() {
  let resolve!: () => void;
  const promise = new Promise<void>((r) => (resolve = r));
  return { promise, resolve };
}

describe("resumeGate", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    releaseResume();
    vi.useRealTimers();
  });

  it("puts the above-the-fold endpoints in tier 1", () => {
    expect(tierForPath("/api/overview/both")).toBe(1);
    expect(tierForPath("/api/refresh/status")).toBe(1);
    expect(tierForPath("/api/graphs/1d/both")).toBe(2);
    expect(tierForPath("/api/holdings/both?group=none")).toBe(2);
  });

  it("runs everything at once when no resume is staged", async () => {
    const order: string[] = [];
    await runInTier(2, async () => void order.push("two"));
    await runInTier(1, async () => void order.push("one"));
    expect(order).toEqual(["two", "one"]);
    expect(isResuming()).toBe(false);
  });

  it("runs tier 1, then tier 2, then tier 3 in order", async () => {
    const order: string[] = [];
    const one = deferred();
    beginResume();
    const p3 = waitForTier(3).then(() => order.push("3"));
    const p2 = runInTier(2, async () => void order.push("2"));
    const p1 = runInTier(1, async () => {
      order.push("1");
      await one.promise;
    });
    await vi.advanceTimersByTimeAsync(1000);
    expect(order).toEqual(["1"]); // tier 1 still loading: the rest waits
    one.resolve();
    await vi.advanceTimersByTimeAsync(SETTLE_GRACE_MS + 10);
    expect(order).toEqual(["1", "2"]);
    await vi.advanceTimersByTimeAsync(SETTLE_GRACE_MS + 10);
    await Promise.all([p1, p2, p3]);
    expect(order).toEqual(["1", "2", "3"]);
    await vi.advanceTimersByTimeAsync(SETTLE_GRACE_MS + 10);
    expect(isResuming()).toBe(false);
  });

  it("lets tier 2 go after the timeout when tier 1 never settles", async () => {
    const order: string[] = [];
    beginResume();
    const hang = deferred();
    void runInTier(1, () => hang.promise); // hangs until the end of the test
    void runInTier(2, async () => void order.push("2"));
    await vi.advanceTimersByTimeAsync(STAGE_TIMEOUT_MS - 10);
    expect(order).toEqual([]);
    await vi.advanceTimersByTimeAsync(20);
    expect(order).toEqual(["2"]);
    hang.resolve();
  });

  it("moves on quickly when nothing is loading in tier 1", async () => {
    const order: string[] = [];
    beginResume();
    void runInTier(2, async () => void order.push("2"));
    await vi.advanceTimersByTimeAsync(SETTLE_GRACE_MS + 10);
    expect(order).toEqual(["2"]);
  });

  it("opens at once on user input and on abort", async () => {
    beginResume();
    const order: string[] = [];
    void runInTier(2, async () => void order.push("2"));
    window.dispatchEvent(new Event("pointerdown"));
    await vi.advanceTimersByTimeAsync(0);
    expect(order).toEqual(["2"]);
    expect(isResuming()).toBe(false);

    beginResume();
    const ctl = new AbortController();
    const held = waitForTier(3, ctl.signal);
    ctl.abort(new Error("stop"));
    await expect(held).rejects.toThrow("stop");
  });

  it("stages only after a long absence", () => {
    const now = 1_000_000;
    noteCacheRestored(now - (RESUME_AFTER_MS - 1000), now); // quick return
    expect(isResuming()).toBe(false);
    noteCacheRestored(null, now); // nothing saved: a first visit
    expect(isResuming()).toBe(false);
    noteCacheRestored(now - RESUME_AFTER_MS, now);
    expect(isResuming()).toBe(true);
  });

  it("stages after the tab was hidden for a minute, not for a few seconds", () => {
    const vis = vi.spyOn(document, "visibilityState", "get");
    const flip = (state: "hidden" | "visible") => {
      vis.mockReturnValue(state);
      document.dispatchEvent(new Event("visibilitychange"));
    };
    flip("hidden");
    vi.advanceTimersByTime(5000);
    flip("visible");
    expect(isResuming()).toBe(false);
    flip("hidden");
    vi.advanceTimersByTime(RESUME_AFTER_MS + 1000);
    flip("visible");
    expect(isResuming()).toBe(true);
    vis.mockRestore();
  });
});
