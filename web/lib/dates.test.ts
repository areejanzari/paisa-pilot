import { describe, expect, it } from "vitest";
import { formatDay, formatInstantDay, formatMonth } from "./dates";

describe("dates", () => {
  it("gives the day and short month", () => {
    expect(formatDay("2026-12-14")).toBe("14 Dec");
    expect(formatDay("2027-01-01")).toBe("1 Jan");
  });

  it("refuses a day that is missing or not a number", () => {
    expect(() => formatDay("2026-12")).toThrow();
    expect(() => formatDay("2026-12-1x")).toThrow();
  });

  it("gives the month name and year", () => {
    expect(formatMonth("2026-12-01")).toBe("December 2026");
    expect(formatMonth("2026-12")).toBe("December 2026");
  });

  it("gives the Indian day for a moment in time", () => {
    expect(formatInstantDay("2026-12-11T20:00:00+00:00")).toBe("12 Dec");
    expect(formatInstantDay("2026-12-11T18:29:00+00:00")).toBe("11 Dec");
    expect(formatInstantDay("2026-12-31T19:00:00Z")).toBe("1 Jan");
    expect(() => formatInstantDay("nonsense")).toThrow();
  });
});
