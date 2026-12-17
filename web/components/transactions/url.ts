// The Transactions filters live in the URL. This builds it, always in the same order.

export type TxnQuery = {
  month?: string;
  day?: string;
  account?: string;
  category?: string;
  q?: string;
  under?: string;
  page?: string;
};

const ORDER = [
  "month",
  "day",
  "account",
  "category",
  "q",
  "under",
  "page",
] as const;

/** "/transactions?month=2026-11&category=food"; empty values are left out. */
export function txnHref(query: TxnQuery): string {
  const params = new URLSearchParams();
  for (const key of ORDER) {
    const value = query[key];
    if (value !== undefined && value !== "") params.set(key, value);
  }
  const text = params.toString();
  return text === "" ? "/transactions" : `/transactions?${text}`;
}
