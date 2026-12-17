import { describe, expect, it } from "vitest";
import { formatRupees, paiseToRupeeText, rupeeTextToPaise, toNumber } from "./rupees";

describe("formatRupees", () => {
  it("groups digits the Indian way", () => {
    expect(formatRupees("126400.00")).toBe("₹1,26,400");
    expect(formatRupees("10000000.00")).toBe("₹1,00,00,000");
    expect(formatRupees("999.00")).toBe("₹999");
    expect(formatRupees("1000.00")).toBe("₹1,000");
  });

  it("shows paise only when they are not zero", () => {
    expect(formatRupees("486.50")).toBe("₹486.50");
    expect(formatRupees("0.05")).toBe("₹0.05");
    expect(formatRupees("0.00")).toBe("₹0");
  });

  it("puts a real minus sign before the rupee sign", () => {
    expect(formatRupees("-1200.00")).toBe("−₹1,200");
    expect(formatRupees("-0.50")).toBe("−₹0.50");
  });

  it("shows a dash when there is no amount", () => {
    expect(formatRupees(null)).toBe("—");
  });

  it("reads whole-rupee text too", () => {
    expect(formatRupees("500")).toBe("₹500");
    expect(formatRupees("8000.5")).toBe("₹8,000.50");
  });
});

describe("paise and rupee text", () => {
  it("shifts digits without floating-point maths", () => {
    expect(paiseToRupeeText(50000)).toBe("500.00");
    expect(paiseToRupeeText(5)).toBe("0.05");
    expect(paiseToRupeeText(123456789)).toBe("1234567.89");
    expect(rupeeTextToPaise("500")).toBe(50000);
    expect(rupeeTextToPaise("500.5")).toBe(50050);
    expect(rupeeTextToPaise("0.07")).toBe(7);
    expect(rupeeTextToPaise("1234567.89")).toBe(123456789);
  });

  it("refuses text that is not an amount", () => {
    expect(() => rupeeTextToPaise("5.123")).toThrow();
    expect(() => rupeeTextToPaise("abc")).toThrow();
  });
});

describe("toNumber", () => {
  it("gives a number for drawing", () => {
    expect(toNumber("126400.00")).toBe(126400);
    expect(toNumber("-486.50")).toBe(-486.5);
  });
});
