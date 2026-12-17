"use client";

import { useRef, useState } from "react";
import { Ask } from "@/components/ui/Ask";
import { Card } from "@/components/ui/Card";
import { Chip } from "@/components/ui/Chip";
import { useAction } from "@/components/ui/useAction";
import { formatDay } from "@/lib/dates";
import { formatRupees } from "@/lib/rupees";
import type { IouStatus } from "@/lib/types";
import { Suggestions } from "./Suggestions";
import styles from "./ious.module.css";

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className={styles.fact}>
      <dt>{label}</dt>
      <dd className="n">{children}</dd>
    </div>
  );
}

function IouItem({ status }: { status: IouStatus }) {
  const { iou } = status;
  const action = useAction();
  const { busy, error, act } = action;
  const [asking, setAsking] = useState(false);
  const stopButton = useRef<HTMLButtonElement>(null);

  function cancelAsk() {
    setAsking(false);
    stopButton.current?.focus();
  }

  return (
    <li className={styles.item} aria-label={iou.person}>
      <div className={styles.head}>
        <span>
          <span className={styles.name}>{iou.person}</span>{" "}
          <Chip tone="muted">{iou.kind === "lent" ? "Lent" : "Split"}</Chip>
          <p className={styles.sub}>
            Sent {formatDay(status.lent_on)} from {status.account}
            {iou.note !== null && ` · ${iou.note}`}
          </p>
        </span>
        <button
          type="button"
          className={styles.small}
          ref={stopButton}
          aria-label={`Stop tracking ${iou.person}`}
          disabled={busy}
          onClick={() => setAsking(true)}
        >
          Stop tracking
        </button>
      </div>
      <dl className={styles.facts}>
        <Fact label="Owed to you">{formatRupees(iou.owed_rupees)}</Fact>
        <Fact label="Paid back">{formatRupees(status.repaid_rupees)}</Fact>
        <Fact label="Still owed">{formatRupees(status.outstanding_rupees)}</Fact>
      </dl>
      {status.repayments.length > 0 && (
        <div>
          <p className={styles.subhead}>Repayments</p>
          <ul className={styles.rows}>
            {status.repayments.map((r) => (
              <li key={r.txn_id} className={styles.row}>
                <span>
                  {formatDay(r.txn_date)} · <span className="n">{formatRupees(r.amount_rupees)}</span>
                </span>
                <button
                  type="button"
                  className={styles.ghost}
                  aria-label={`Undo repayment of ${formatRupees(r.amount_rupees)}`}
                  disabled={busy}
                  onClick={() => act("DELETE", `/ious/${iou.id}/repayments/${r.txn_id}`)}
                >
                  Undo
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <Suggestions iouId={iou.id} suggestions={status.suggestions} action={action} />
      {asking && (
        <Ask
          label={`Stop tracking ${iou.person}?`}
          yes="Yes, stop"
          busy={busy}
          onCancel={cancelAsk}
          onYes={async () => {
            if (await act("DELETE", `/ious/${iou.id}`)) setAsking(false);
          }}
        >
          Stop tracking this? The transfer stays in your statements.
        </Ask>
      )}
      {error !== null && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
    </li>
  );
}

/** Money lent to people: what each owes, repayments so far, and what is still outstanding. */
export function IouList({ ious }: { ious: IouStatus[] }) {
  if (ious.length === 0) return null;
  return (
    <Card className={styles.section} aria-labelledby="ious-title">
      <h2 id="ious-title" className={`h ${styles.sectionTitle}`}>
        Who owes you
      </h2>
      <ul className={styles.list}>
        {ious.map((status) => (
          <IouItem key={status.iou.id} status={status} />
        ))}
      </ul>
    </Card>
  );
}
