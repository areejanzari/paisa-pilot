// Which spending category is running fastest this month. pace/usual is a ratio used only to
// pick the line: it is never shown; the screens show the line's own rupee text.
import { toNumber } from "./rupees";
import type { CategoryLine } from "./types";

/** Paid once a month: the API projects them as a daily pace, so their pace means nothing. */
const ONCE_A_MONTH = new Set(["rent", "emi", "insurance", "investment", "education"]);

/** The above-usual line with the highest pace/usual, or null. Skipped: lines with no pace,
 * a usual that is missing or nothing, and once-a-month commitments (rent, EMI, ...). */
export function fastestCategory(lines: CategoryLine[]): CategoryLine | null {
  let best: CategoryLine | null = null;
  let bestRatio = 0;
  for (const line of lines) {
    if (line.above_usual !== true || ONCE_A_MONTH.has(line.category)) continue;
    if (line.pace_rupees === null || line.usual_rupees === null) continue;
    const usual = toNumber(line.usual_rupees);
    if (!(usual > 0)) continue;
    const ratio = toNumber(line.pace_rupees) / usual;
    if (best === null || ratio > bestRatio) {
      best = line;
      bestRatio = ratio;
    }
  }
  return best;
}
