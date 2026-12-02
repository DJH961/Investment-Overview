import { describe, expect, it } from "vitest";
import { trimDecimal } from "./numbers";

describe("trimDecimal", () => {
  it("trims trailing zeros but keeps two decimals for money", () => {
    expect(trimDecimal("100.00000000")).toBe("100.00");
    expect(trimDecimal("12.50000000")).toBe("12.50");
    expect(trimDecimal("0.12345678")).toBe("0.12345678");
    expect(trimDecimal("1000")).toBe("1000.00");
    expect(trimDecimal("1000.1")).toBe("1000.10");
  });
  it("allows zero minimum decimals for quantities", () => {
    expect(trimDecimal("100.00000000", 0)).toBe("100");
    expect(trimDecimal("2.50000000", 0)).toBe("2.5");
  });
  it("leaves empty and odd input alone", () => {
    expect(trimDecimal(null)).toBe("");
    expect(trimDecimal("abc")).toBe("abc");
  });
});
