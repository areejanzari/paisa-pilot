import Link from "next/link";
import { formatDay } from "@/lib/dates";
import { formatRupees } from "@/lib/rupees";
import type { Forecast } from "@/lib/types";
import { countWord, dayBefore } from "./words";
import styles from "./UntilSalary.module.css";

/** "Two card bills", "One regular payment", "No card bills". */
function howMany(count: number, thing: string): string {
  return `${countWord(count)} ${thing}${count === 1 ? "" : "s"}`;
}

/** Money taken off, shown with a real minus sign. The API sends it as a positive amount. */
function takenOff(text: string): string {
  return formatRupees(`-${text}`);
}

/** The light feature block: the forecast to the next salary, with every part listed. */
export function UntilSalary({ forecast }: { forecast: Forecast }) {
  const salary = forecast.salary_date;
  const savings = forecast.as_of === null ? "Savings" : `Savings on ${formatDay(forecast.as_of)}`;
  return (
    <section className={styles.feat}>
      <h2 className={`h ${styles.title}`}>
        {salary === null ? "Until salary" : `Until salary on ${formatDay(salary)}`}
      </h2>
      <table className="t n">
        <tbody>
          <tr>
            <th scope="row" className={styles.label}>
              {savings}
            </th>
            <td className={styles.amount}>{formatRupees(forecast.balance_rupees)}</td>
          </tr>
          {salary !== null && (
            <>
              <tr>
                <th scope="row" className={styles.label}>
                  {howMany(forecast.card_bills.length, "card bill")}
                </th>
                <td className={styles.amount}>{takenOff(forecast.card_bills_rupees)}</td>
              </tr>
              <tr>
                <th scope="row" className={styles.label}>
                  {howMany(forecast.expected.length, "regular payment")}
                </th>
                <td className={styles.amount}>{takenOff(forecast.expected_rupees)}</td>
              </tr>
            </>
          )}
        </tbody>
        {salary !== null && (
          <tfoot>
            <tr>
              <th scope="row" className={`${styles.label} ${styles.total}`}>
                {`Left on ${formatDay(dayBefore(salary))}`}
              </th>
              <td className={`${styles.amount} ${styles.total}`}>
                {formatRupees(forecast.forecast_rupees)}
              </td>
            </tr>
          </tfoot>
        )}
      </table>
      {salary === null ? (
        <p className={styles.note}>
          Your salary day isn&apos;t known yet. <Link href="/settings">Set it in Settings</Link>.
        </p>
      ) : (
        <p className={styles.note}>Day-to-day spending is not taken off.</p>
      )}
      {!forecast.card_bills_tracked && (
        <p className={styles.note}>Card bills aren&apos;t being read yet, so none are taken off.</p>
      )}
      {forecast.no_balance.length > 0 && (
        <p className={styles.note}>No balance yet for {forecast.no_balance.join(", ")}.</p>
      )}
      {forecast.stale && forecast.as_of !== null && (
        <p className={`${styles.note} ${styles.stale}`}>
          The balance is from {formatDay(forecast.as_of)}, {forecast.days_old} days old.
        </p>
      )}
    </section>
  );
}
