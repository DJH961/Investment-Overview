import { describe, expect, it } from "vitest";
import { applyHidden, DEFAULTS, onItems, parseList, resolveSwitches } from "./switches";

describe("fixture optional-UI switches", () => {
  it("keeps the historic defaults with no switch", () => {
    expect(resolveSwitches("?ccy=USD", null)).toEqual(DEFAULTS);
  });
  it("uses the remembered answer when the URL has no switch", () => {
    const stored = { ...DEFAULTS, brief: false };
    expect(resolveSwitches("", stored).brief).toBe(false);
  });
  it("clean turns everything off", () => {
    expect(onItems(resolveSwitches("?clean=1", null))).toEqual([]);
  });
  it("show after clean forces only those on", () => {
    expect(onItems(resolveSwitches("?clean=1&show=brief,recap", null))).toEqual(["brief", "summary"]);
  });
  it("hide wins over show and works without clean", () => {
    const r = resolveSwitches("?show=tour&hide=tour,brief", null);
    expect(r.tour).toBe(false);
    expect(r.brief).toBe(false);
    expect(r.summary).toBe(true);
  });
  it("parses aliases, all and reports unknown names", () => {
    expect(parseList("onboarding, review ,nope,ALL").unknown).toEqual(["nope"]);
    expect(parseList("onboarding,review").items).toEqual(["setup", "reminders"]);
    expect(parseList("all").items).toHaveLength(6);
  });
  it("hides setup, reminders and warnings in recorded answers", () => {
    const off = resolveSwitches("?clean=1", null);
    expect(applyHidden("/api/onboarding", { complete: false }, off)).toEqual({ complete: true });
    expect(applyHidden("/api/recurring/estimates", { count: 2, groups: [1], rows: [1] }, off)).toEqual({ count: 0, groups: [], rows: [] });
    const ov = applyHidden("/api/overview/both", { EUR: { warnings: { zero_value: ["X"], bad_history: [], missing_fx: [] } } }, off) as { EUR: { warnings: { zero_value: string[] } } };
    expect(ov.EUR.warnings.zero_value).toEqual([]);
    expect(applyHidden("/api/onboarding", { complete: false }, resolveSwitches("?show=setup", null))).toEqual({ complete: false });
  });
});
