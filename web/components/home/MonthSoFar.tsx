import Link from "next/link";
import { fastestCategory } from "@/lib/fastest";
import { categoryLabel } from "@/lib/labels";
import { formatRupees, toNumber } from "@/lib/rupees";
import type { SpendingMonth } from "@/lib/types";
import { monthName } from "./words";
import styles from "./SideCards.module.css";

/** Where the usual sits on a bar as long as the pace, for drawing only. */
function usualAt(pace: string, usual: string): number {
  const p = toNumber(pace);
  return p > 0 ? Math.min(100, (toNumber(usual) / p) * 100) : 0;
}

/** Spent this month so far, and the category running furthest above its usual. */
export function MonthSoFar({ spending }: { spending: SpendingMonth }) {
  const fast = fastestCategory(spending.lines);
  const name = monthName(spending.month);
  return (
    <Link href="/insights" className={`tile card ${styles.tile}`}>
      <span className={styles.label}>{spending.complete ? name : `${name} so far`}</span>
      <span className={`n ${styles.big}`}>{formatRupees(spending.spent_rupees)}</span>
      {fast !== null && fast.pace_rupees !== null && fast.usual_rupees !== null ? (
        <>
          <span className="hb" aria-hidden="true">
            <span className={`tr ${styles.track}`}>
              <i className={styles.pace} />
              <span
                className={styles.usual}
                style={{ left: `${usualAt(fast.pace_rupees, fast.usual_rupees)}%` }}
              />
            </span>
          </span>
          <span className={styles.text}>
            {categoryLabel(fast.category)} on pace for {formatRupees(fast.pace_rupees)},{" "}
            <b className="warn">above</b> your usual {formatRupees(fast.usual_rupees)}.
          </span>
        </>
      ) : (
        <span className={styles.text}>
          {spending.has_usual
            ? "No category stands out this month."
            : "Not enough months yet to know what is usual."}
        </span>
      )}
    </Link>
  );
}
