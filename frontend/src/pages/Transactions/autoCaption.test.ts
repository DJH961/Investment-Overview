import { describe, expect, it } from "vitest";
import { autoCaption } from "./EstChip";

describe("autoCaption", () => {
  it("words the plan label as a caption", () => {
    expect(autoCaption("Deposit plan, every month")).toBe("Added by your monthly deposit plan");
    expect(autoCaption("Buy plan, every week")).toBe("Added by your weekly buy plan");
    expect(autoCaption("Deposit plan, every 2 weeks")).toBe("Added by your deposit plan, every 2 weeks");
    expect(autoCaption(null)).toBe("Added by a recurring plan");
  });
});
