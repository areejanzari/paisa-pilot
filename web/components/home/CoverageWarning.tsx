import Link from "next/link";
import { formatDay } from "@/lib/dates";
import type { AccountCoverage } from "@/lib/types";
import { plural } from "./words";
import styles from "./CoverageWarning.module.css";

/** Above the calendar when any account has days no statement covers, or its statements stop
 * too long ago. Nothing otherwise. */
export function CoverageWarning({ coverage }: { coverage: AccountCoverage[] }) {
  const gaps = coverage.flatMap((account) => account.gaps);
  const old = coverage.filter((account) => account.stale);
  if (gaps.length === 0 && old.length === 0) return null;
  return (
    <div className={styles.warning} role="note">
      {gaps.length > 0 && (
        <>
          <p className={styles.head}>Some days have no statement, so their spending is missing.</p>
          <ul className={styles.list}>
            {gaps.map((gap) => (
              <li key={`${gap.account}:${gap.start}`}>
                {`${gap.account}: ${formatDay(gap.start)} to ${formatDay(gap.end)}`}
              </li>
            ))}
          </ul>
        </>
      )}
      {old.length > 0 && (
        <>
          <p className={styles.head}>Some accounts have no recent statement.</p>
          <ul className={styles.list}>
            {old.map((account) => (
              <li key={account.account}>
                {`${account.account}: statements end ${formatDay(account.last_day)}, ${plural(account.days_old, "day")} ago`}
              </li>
            ))}
          </ul>
        </>
      )}
      <Link href="/settings#upload">Upload the missing statements</Link>
    </div>
  );
}
