"use client";

import type { useAction } from "@/components/ui/useAction";
import { formatDay } from "@/lib/dates";
import { formatRupees } from "@/lib/rupees";
import type { Suggestion } from "@/lib/types";
import styles from "./ious.module.css";

type Props = {
  iouId: number;
  suggestions: Suggestion[];
  action: ReturnType<typeof useAction>;
};

/** Money that came in later and may be a repayment: the owner says yes ("Confirm") or no. */
export function Suggestions({ iouId, suggestions, action }: Props) {
  if (suggestions.length === 0) return null;
  const { busy, act } = action;
  return (
    <div>
      <p className={styles.subhead}>Is this a repayment?</p>
      <ul className={styles.rows}>
        {suggestions.map((s) => (
          <li key={s.txn_id} className={styles.row}>
            <span>
              <span className="n">{formatRupees(s.credit_rupees)}</span> received on{" "}
              {formatDay(s.txn_date)} in {s.account}
              {s.unused_rupees !== s.credit_rupees && (
                <>
                  {" "}
                  (<span className="n">{formatRupees(s.unused_rupees)}</span> still free)
                </>
              )}
            </span>
            <span className={styles.buttons}>
              <button
                type="button"
                className={styles.small}
                disabled={busy}
                onClick={() => act("POST", `/ious/${iouId}/repayments`, { txn_id: s.txn_id })}
              >
                Confirm
              </button>
              <button
                type="button"
                className={styles.small}
                disabled={busy}
                onClick={() => act("POST", `/ious/${iouId}/suggestions/${s.txn_id}/dismiss`)}
              >
                Not this one
              </button>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
