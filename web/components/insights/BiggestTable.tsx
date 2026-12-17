import { monthName } from "@/components/home/words";
import { formatDay } from "@/lib/dates";
import { formatRupees } from "@/lib/rupees";
import type { BigDebit } from "@/lib/types";
import styles from "./insights.module.css";

/** The month's biggest payments, as the API ranks them. */
export function BiggestTable({ month, biggest }: { month: string; biggest: BigDebit[] }) {
  const title = `Biggest payments in ${monthName(month)}`;
  return (
    <section className={`card ${styles.card}`} aria-label={title}>
      <h2 className={`h ${styles.title}`}>{title}</h2>
      {biggest.length === 0 ? (
        <p className={styles.note}>No payments this month.</p>
      ) : (
        <div className={styles.tableWrap}>
          <table className={`t n ${styles.table}`}>
            <thead>
              <tr>
                <th scope="col" className={styles.colDate}>
                  Date
                </th>
                <th scope="col" className={styles.colPayee}>
                  Paid to
                </th>
                <th scope="col" className={styles.amount}>
                  Amount
                </th>
              </tr>
            </thead>
            <tbody>
              {biggest.map((b, i) => (
                <tr key={`${i}-${b.txn_date}`}>
                  <td>{formatDay(b.txn_date)}</td>
                  <th scope="row">{b.merchant}</th>
                  <td className={styles.amount}>{formatRupees(b.amount_rupees)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
