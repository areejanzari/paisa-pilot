import { Card } from "@/components/ui/Card";
import { MarkLent } from "@/components/transactions/MarkLent";
import { formatDay } from "@/lib/dates";
import { formatRupees } from "@/lib/rupees";
import type { IouCandidate } from "@/lib/types";
import styles from "./ious.module.css";

/** Transfers to people that are not marked yet. "Lent" and "Split" are the same buttons the
 * Transactions tab has. */
export function Candidates({ candidates }: { candidates: IouCandidate[] }) {
  if (candidates.length === 0) return null;
  return (
    <Card className={styles.section} aria-labelledby="candidates-title">
      <h2 id="candidates-title" className={`h ${styles.sectionTitle}`}>
        Did you lend any of these?
      </h2>
      <p className={styles.intro}>
        Marking a transfer as lent, or as a split, lets Paisa Pilot watch for the money coming back.
      </p>
      <ul className={styles.list}>
        {candidates.map((c) => (
          <li key={c.txn_id} className={styles.item}>
            <div className={styles.head}>
              <span>
                <span className={styles.name}>{c.counterparty}</span>
                <p className={styles.sub}>
                  {formatDay(c.txn_date)} · {c.account}
                </p>
              </span>
              <span className={`n ${styles.name}`}>{formatRupees(c.amount_rupees)}</span>
            </div>
            <MarkLent
              row={{ id: c.txn_id, payee_name: c.counterparty, narration: c.counterparty }}
            />
          </li>
        ))}
      </ul>
    </Card>
  );
}
