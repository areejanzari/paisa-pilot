import { describe, expect, it } from "vitest";
import { fastestCategory } from "./fastest";
import type { CategoryLine } from "./types";

function line(category: string, pace: string | null, usual: string | null, above: boolean | null) {
  const result: CategoryLine = {
    category,
    spent_rupees: "1000.00",
    pace_rupees: pace,
    usual_rupees: usual,
    budget_rupees: null,
    budget_left_rupees: null,
    above_usual: above,
    over_budget: null,
    nudge_ready: false,
  };
  return result;
}

describe("fastestCategory", () => {
  it("test fastest category: picks the highest pace/usual among above-usual lines", () => {
    const lines = [
      line("shopping", "5500.00", "5000.00", true), // 1.10
      line("food", "10200.00", "7500.00", true), // 1.36
      line("groceries", "9000.00", "3000.00", false), // 3.00, but not above usual
    ];
    expect(fastestCategory(lines)?.category).toBe("food");
  });

  it("gives null when no line is above usual", () => {
    expect(fastestCategory([line("food", "9000.00", "3000.00", false)])).toBeNull();
    expect(fastestCategory([])).toBeNull();
  });

  it("skips lines with no pace or no usual", () => {
    const lines = [line("travel", null, "1000.00", true), line("bills", "900.00", null, null)];
    expect(fastestCategory(lines)).toBeNull();
  });

  it("skips a usual of nothing", () => {
    const lines = [
      line("food", "10200.00", "7500.00", true),
      line("charges", "500.00", "0.00", true),
    ];
    expect(fastestCategory(lines)?.category).toBe("food");
    expect(fastestCategory([line("charges", "500.00", "0.00", true)])).toBeNull();
  });

  it("skips rent even with the highest ratio", () => {
    const lines = [
      line("rent", "56833.33", "22000.00", true), // 2.58
      line("food", "10200.00", "7500.00", true), // 1.36
    ];
    expect(fastestCategory(lines)?.category).toBe("food");
  });

  it("skips every once-a-month commitment", () => {
    for (const category of ["rent", "emi", "insurance", "investment", "education"]) {
      expect(fastestCategory([line(category, "9000.00", "1000.00", true)])).toBeNull();
    }
  });

  it("picks shopping from the demo's lines", () => {
    const lines = [
      line("rent", "56833.33", "22000.00", true),
      line("emi", "21829.17", "8450.00", true),
      line("shopping", "10276.50", "4878.00", true),
      line("food", "8964.17", "4838.00", true),
      line("groceries", "8620.58", "8836.00", false),
      line("entertainment", "2113.17", "1271.00", true),
      line("charges", "1521.12", "0.00", true),
    ];
    expect(fastestCategory(lines)?.category).toBe("shopping");
  });
});
