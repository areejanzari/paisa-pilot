// Rupee text from the API ("126400.00") is only ever reshaped as text here: the web never
// adds, rounds or converts money through floating point. toNumber is for sizing chart marks.

const AMOUNT = /^(-)?(\d+)(?:\.(\d{1,2}))?$/;
const TYPED = /^(\d+)(?:\.(\d{1,2}))?$/;
const MINUS = "−";

function indianGroups(whole: string): string {
  const digits = whole.replace(/^0+(?=\d)/, "");
  if (digits.length <= 3) return digits;
  const head = digits.slice(0, -3);
  const tail = digits.slice(-3);
  return `${head.replace(/\B(?=(\d{2})+$)/g, ",")},${tail}`;
}

/** "126400.00" -> "₹1,26,400", "486.50" -> "₹486.50", "-1200.00" -> "−₹1,200", null -> "—". */
export function formatRupees(text: string | null): string {
  if (text === null) return "—";
  const match = AMOUNT.exec(text.trim());
  if (match === null) return text;
  const [, minus, whole, fraction = ""] = match;
  const paise = fraction.padEnd(2, "0");
  const grouped = indianGroups(whole);
  const zero = /^0+$/.test(whole) && paise === "00";
  const sign = minus && !zero ? MINUS : "";
  return `${sign}₹${grouped}${paise === "00" ? "" : `.${paise}`}`;
}

/** For drawing only: the result is never shown. */
export function toNumber(text: string): number {
  return Number(text);
}

/** 50000 -> "500.00", by moving the decimal point in the digits. */
export function paiseToRupeeText(paise: number): string {
  if (!Number.isSafeInteger(paise)) throw new Error(`not a whole number of paise: ${paise}`);
  const digits = String(Math.abs(paise)).padStart(3, "0");
  const sign = paise < 0 ? "-" : "";
  return `${sign}${digits.slice(0, -2)}.${digits.slice(-2)}`;
}

/** "500" -> 50000 and "500.5" -> 50050, by moving the decimal point in the digits. */
export function rupeeTextToPaise(text: string): number {
  const match = TYPED.exec(text.trim());
  if (match === null) throw new Error("use rupees like 8000 or 8000.50");
  const [, whole, fraction = ""] = match;
  const paise = Number(whole + fraction.padEnd(2, "0"));
  if (!Number.isSafeInteger(paise)) throw new Error("that amount is too large");
  return paise;
}
