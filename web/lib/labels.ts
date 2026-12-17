// Category names as people read them. The API sends raw names ("card_payment"); the screens
// show these.

const NAMED: Record<string, string> = {
  emi: "Loan EMI",
  card_payment: "Card bills paid",
  person_transfer: "Sent to people",
  self_transfer: "Own accounts",
  unknown: "Not sorted yet",
};

/** "emi" -> "Loan EMI", "card_payment" -> "Card bills paid", "food" -> "Food", and no
 * category yet (null) -> "Not sorted yet". */
export function categoryLabel(category: string | null): string {
  if (category === null) return NAMED.unknown;
  const named = NAMED[category];
  if (named !== undefined) return named;
  const words = category.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

// Never spending: money coming in (CREDIT_ONLY in categoriser.py) and what insights/spending.py
// leaves out or treats apart (card bills, moving money between own accounts, investments).
const NEVER_SPENDING = new Set([
  "salary",
  "interest",
  "refund",
  "card_payment",
  "self_transfer",
  "investment",
]);

/** The categories to offer for "essentials" and "nudge me about": every one except those that
 * are never spending. A hidden one the saved settings already hold stays, so saving never drops it. */
export function spendingChoices(categories: string[], saved: string[]): string[] {
  return categories.filter((c) => !NEVER_SPENDING.has(c) || saved.includes(c));
}
