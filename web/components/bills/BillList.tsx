import { plural } from "@/components/home/words";
import { Card } from "@/components/ui/Card";
import { Chip } from "@/components/ui/Chip";
import { formatDay } from "@/lib/dates";
import { formatRupees } from "@/lib/rupees";
import type { BillStatus } from "@/lib/types";
import styles from "./bills.module.css";

function chip(bill: BillStatus) {
  switch (bill.status) {
    case "due":
      return (
        <Chip tone="due">
          {bill.days_left <= 0 ? "Due today" : `Due in ${plural(bill.days_left, "day")}`}
        </Chip>
      );
    case "past_due":
      return <Chip tone="due">{`${plural(Math.abs(bill.days_left), "day")} overdue`}</Chip>;
    case "paid_seen":
      return (
        <Chip tone="ok">{bill.paid_on === null ? "Paid" : `Paid ${formatDay(bill.paid_on)}`}</Chip>
      );
    case "nothing_due":
      return <Chip tone="muted">Nothing due</Chip>;
  }
}

/** Card bills found in email, one row each, with a chip for where each stands. */
export function BillList({ bills }: { bills: BillStatus[] }) {
  return (
    <Card className={styles.section} aria-labelledby="bills-title">
      <h2 id="bills-title" className={`h ${styles.sectionTitle}`}>
        Card bills
      </h2>
      <ul className={styles.list}>
        {bills.map((bill) => (
          <li key={bill.bill_id} className={styles.item}>
            <span className={styles.what}>
              <span className={styles.name}>
                {bill.card} · <span className="n">{bill.last4}</span>
              </span>
              <span className={styles.sub}>
                Statement {formatDay(bill.statement_date)} · due {formatDay(bill.due_date)}
              </span>
              {bill.minimum_rupees !== null && (
                <span className={styles.sub}>
                  Minimum <span className="n">{formatRupees(bill.minimum_rupees)}</span>
                </span>
              )}
            </span>
            <span className={styles.figures}>
              <span className={`n ${styles.total}`}>{formatRupees(bill.total_rupees)}</span>
              {chip(bill)}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}
