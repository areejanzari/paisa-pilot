import { describe, expect, it } from "vitest";
import { categoryLabel, spendingChoices } from "./labels";

describe("categoryLabel", () => {
  it("names the categories whose raw names read badly", () => {
    expect(categoryLabel("emi")).toBe("Loan EMI");
    expect(categoryLabel("card_payment")).toBe("Card bills paid");
    expect(categoryLabel("person_transfer")).toBe("Sent to people");
    expect(categoryLabel("self_transfer")).toBe("Own accounts");
    expect(categoryLabel("unknown")).toBe("Not sorted yet");
  });

  it("says a payment with no category is not sorted yet", () => {
    expect(categoryLabel(null)).toBe("Not sorted yet");
  });

  it("capitalises any other name and turns underscores into spaces", () => {
    expect(categoryLabel("food")).toBe("Food");
    expect(categoryLabel("groceries")).toBe("Groceries");
    expect(categoryLabel("some_new_thing")).toBe("Some new thing");
    expect(categoryLabel("")).toBe("");
  });
});

describe("spendingChoices", () => {
  const ALL = [
    "salary", "interest", "refund", "food", "card_payment", "self_transfer",
    "investment", "person_transfer", "unknown", "rent",
  ];

  it("leaves out what is never spending, and keeps the rest in order", () => {
    expect(spendingChoices(ALL, [])).toEqual(["food", "person_transfer", "unknown", "rent"]);
  });

  it("still shows a hidden category the saved settings already hold", () => {
    expect(spendingChoices(ALL, ["investment", "rent"])).toEqual([
      "food", "investment", "person_transfer", "unknown", "rent",
    ]);
  });
});
