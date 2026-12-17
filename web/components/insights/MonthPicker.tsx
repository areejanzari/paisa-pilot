import Link from "next/link";
import { formatDay, formatMonth } from "@/lib/dates";
import styles from "./insights.module.css";

type Props = {
  /** The trend's months, oldest first, as ISO first days ("2026-11-01"). */
  months: string[];
  /** The month shown, "YYYY-MM". */
  current: string;
  complete: boolean;
  dataTo: string;
};

function Arrow({ month, label, glyph }: { month: string | null; label: string; glyph: string }) {
  if (month === null) {
    // Past the trend's ends there is nothing to show, so no link.
    return (
      <span className={`ib ${styles.arrow} ${styles.off}`} aria-hidden="true">
        {glyph}
      </span>
    );
  }
  return (
    <Link
      href={`/insights?month=${month.slice(0, 7)}`}
      className={`ib ${styles.arrow}`}
      aria-label={label}
    >
      {glyph}
    </Link>
  );
}

/** The month as the page title, with arrows to the trend's months either side. */
export function MonthPicker({ months, current, complete, dataTo }: Props) {
  const at = months.findIndex((m) => m.startsWith(`${current}-`));
  const before = at > 0 ? months[at - 1] : null;
  const after = at >= 0 && at < months.length - 1 ? months[at + 1] : null;
  return (
    <div className={styles.picker}>
      <Arrow month={before} label="Previous month" glyph="‹" />
      <h1 className={`h ${styles.month}`}>{formatMonth(current)}</h1>
      <Arrow month={after} label="Next month" glyph="›" />
      <span className={styles.state}>
        {complete ? "Complete month" : `So far, up to ${formatDay(dataTo)}`}
      </span>
    </div>
  );
}
