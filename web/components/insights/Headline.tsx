import { monthName } from "@/components/home/words";
import { formatRupees } from "@/lib/rupees";
import type { Paragraph, TrendMonth } from "@/lib/types";
import styles from "./insights.module.css";

type Props = { month: TrendMonth; previous: TrendMonth | null; paragraph: Paragraph | null };

/** "up from", "down from" or "the same as": the two percent texts are read as numbers only to
 * choose the word; the sentence shows the API's own text. */
function direction(rate: string, before: string): string {
  const now = Number(rate);
  const then = Number(before);
  if (now > then) return "up from";
  if (now < then) return "down from";
  return "the same as";
}

/** One sentence about the month, every figure from the trend, then the checked paragraph. */
export function Headline({ month, previous, paragraph }: Props) {
  const rate = month.savings_rate_pct;
  const before = previous?.savings_rate_pct ?? null;
  return (
    <div className={styles.headline}>
      <p className={`h ${styles.sentence}`}>
        You spent <b className="n">{formatRupees(month.spending_rupees)}</b> in{" "}
        {monthName(month.month)} and kept <b className="n">{formatRupees(month.kept_rupees)}</b> of
        your <span className="n">{formatRupees(month.income_rupees)}</span> income.
        {rate !== null && (
          <>
            {" "}
            That&apos;s <b className="n">{rate}%</b> saved
            {previous !== null && before !== null
              ? `, ${direction(rate, before)} ${before}% in ${monthName(previous.month)}.`
              : "."}
          </>
        )}
      </p>
      {paragraph?.status === "checked" && paragraph.text !== null && (
        <p className={styles.paragraph}>{paragraph.text}</p>
      )}
    </div>
  );
}
