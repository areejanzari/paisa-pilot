import { formatDay } from "@/lib/dates";
import styles from "./DataAge.module.css";

type Props = { dataUpTo: string; stale: boolean };

/** "Data up to 10 Dec", in coral once the data is older than the stale-data days. The words
 * are in the body font; only the date is a figure. */
export function DataAge({ dataUpTo, stale }: Props) {
  return (
    <span className={stale ? `${styles.age} ${styles.stale}` : styles.age}>
      Data up to <span className="n">{formatDay(dataUpTo)}</span>
      {stale && <span className="sr-only"> (out of date)</span>}
    </span>
  );
}
