// What the loan screens check about typed text before sending it. The same rules the API has;
// the amounts and rates stay text, and nothing here does money arithmetic.
import { rupeeTextToPaise } from "@/lib/rupees";

const RATE = /^\d{1,2}(\.\d{1,2})?$/;

/** null when the text is rupees like "8000" or "8000.50", else the API's own wording. */
export function checkRupees(text: string): string | null {
  try {
    rupeeTextToPaise(text);
    return null;
  } catch {
    return "use rupees like 8000 or 8000.50";
  }
}

/** null when the text is a yearly percent like "10.5", up to 50. */
export function checkRate(text: string): string | null {
  const trimmed = text.trim();
  return RATE.test(trimmed) && Number(trimmed) <= 50 ? null : "use a yearly rate like 10.5, up to 50";
}
