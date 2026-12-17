import Link from "next/link";
import { Card } from "@/components/ui/Card";
import { Chip } from "@/components/ui/Chip";
import { formatDay } from "@/lib/dates";
import { categoryLabel } from "@/lib/labels";
import type { ApiResult } from "@/lib/result";
import { formatRupees } from "@/lib/rupees";
import type { CalendarDay, DayEvent, TxnPage } from "@/lib/types";
import { daysBetween, plural, weekday } from "./words";
import styles from "./DayList.module.css";

const TONE = { card_bill: "due", salary: "ok", regular: "muted" } as const;

type Props = {
  day: CalendarDay;
  today: string;
  dataTo: string;
  /** That day's payments from /transactions?day=, or null for a day with no data. */
  txns: ApiResult<TxnPage> | null;
};

function eventTitle(event: DayEvent): string {
  return event.kind === "card_bill" ? `${event.label} bill` : event.label;
}

function eventNote(event: DayEvent): string | null {
  if (event.kind === "salary") return event.expected ? "Expected salary day" : "Salary came in";
  return event.expected ? "Expected" : null;
}

/** One day opened from the calendar: what was spent and on what, and what is due. */
export function DayList({ day, today, dataTo, txns }: Props) {
  const ahead = daysBetween(today, day.day);
  const when = `${weekday(day.day)}, ${formatDay(day.day)}`;
  const whenText = ahead > 0 ? `${when} · in ${plural(ahead, "day")}` : when;
  const single = day.spent_rupees === null && day.events.length === 1 ? day.events[0] : null;
  const showEvents = single === null && day.events.length > 0;
  const hasBill = day.events.some((e) => e.kind === "card_bill");

  let title: string;
  if (day.spent_rupees !== null) {
    title = day.payments === 0 ? "No payments" : plural(day.payments, "payment");
  } else if (single !== null) {
    title = eventTitle(single);
  } else if (day.events.length > 0) {
    title = `${plural(day.events.length, "thing")} due`;
  } else if (day.day > dataTo && day.day <= today) {
    title = "No data yet";
  } else {
    title = "Nothing due";
  }
  const big = day.spent_rupees ?? single?.amount_rupees ?? null;
  const note = single === null ? null : eventNote(single);

  return (
    <Card className={styles.day} aria-label={`Payments on ${formatDay(day.day)}`}>
      <p className={styles.when}>{whenText}</p>
      <h2 className={`h ${styles.title}`}>{title}</h2>
      {big !== null && <p className={`n ${styles.big}`}>{formatRupees(big)}</p>}
      {note !== null && <p className={styles.note}>{note}</p>}

      {showEvents && (
        <ul className={styles.events}>
          {day.events.map((event, i) => (
            <li key={i}>
              <Chip tone={TONE[event.kind]}>{eventTitle(event)}</Chip>
              <span className="n">
                {event.amount_rupees === null ? "" : formatRupees(event.amount_rupees)}
              </span>
            </li>
          ))}
        </ul>
      )}

      {txns !== null && !txns.ok && <p className={styles.note}>{txns.detail}</p>}
      {txns !== null && txns.ok && txns.data.rows.length > 0 && (
        <table className={`t ${styles.rows}`}>
          <tbody>
            {txns.data.rows.map((row) => (
              <tr key={row.id}>
                <th scope="row">
                  <span className={styles.payee}>{row.payee_name ?? row.narration}</span>
                  <span className={styles.cat}>{categoryLabel(row.category)}</span>
                </th>
                <td className="n">
                  {row.direction === "credit"
                    ? `+${formatRupees(row.amount_rupees)}`
                    : formatRupees(row.amount_rupees)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {txns !== null && txns.ok && txns.data.total > txns.data.rows.length && (
        <p className={styles.note}>
          Showing {txns.data.rows.length} of {txns.data.total}.
        </p>
      )}

      <div className={styles.links}>
        {txns !== null && txns.ok && txns.data.total > 0 && (
          <Link href={`/transactions?day=${day.day}`}>Open in Transactions</Link>
        )}
        {hasBill && <Link href="/bills">Open in Bills</Link>}
      </div>
    </Card>
  );
}
