"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";
import { Card } from "@/components/ui/Card";
import { Chip } from "@/components/ui/Chip";
import { apiSend } from "@/lib/client";
import { formatMonth } from "@/lib/dates";
import { categoryLabel } from "@/lib/labels";
import { formatRupees } from "@/lib/rupees";
import type { LoanStatus } from "@/lib/types";
import { LoanForm } from "./LoanForm";
import { Prepay } from "./Prepay";
import styles from "./loans.module.css";

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className={styles.fact}>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

/** Your loans, each with its figures, Edit, Delete (asked inside the page) and a prepay check. */
export function LoanList({ loans }: { loans: LoanStatus[] }) {
  const router = useRouter();
  const [editing, setEditing] = useState<number | null>(null);
  const [asking, setAsking] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ id: number; text: string } | null>(null);
  const [gone, setGone] = useState<ReadonlySet<number>>(new Set());
  const [, startTransition] = useTransition();
  const deleteButtons = useRef(new Map<number, HTMLButtonElement>());
  const keepButton = useRef<HTMLButtonElement>(null);

  // When the question opens, the safe answer has the focus.
  useEffect(() => {
    if (asking !== null) keepButton.current?.focus();
  }, [asking]);

  function cancelAsk(id: number) {
    if (busy) return;
    setAsking(null);
    deleteButtons.current.get(id)?.focus();
  }

  async function remove(id: number) {
    if (busy) return;
    setBusy(true);
    setError(null);
    const result = await apiSend<null>("DELETE", `/loans/${id}`);
    if (result.ok) {
      setGone((ids) => new Set(ids).add(id));
      setAsking(null);
      startTransition(() => router.refresh());
    } else {
      setError({ id, text: result.detail });
    }
    setBusy(false);
  }

  const shown = loans.filter((loan) => !gone.has(loan.terms.id));
  if (shown.length === 0) return null;

  return (
    <Card className={styles.section} aria-labelledby="loans-title">
      <h2 id="loans-title" className={`h ${styles.sectionTitle}`}>
        Your loans
      </h2>
      <ul className={styles.list}>
        {shown.map((loan) => {
          const t = loan.terms;
          return (
            <li key={t.id} className={styles.item}>
              <div className={styles.head}>
                <span>
                  <span className={styles.name}>{t.lender}</span>{" "}
                  <Chip tone="muted">{categoryLabel(t.kind)}</Chip>
                  {t.purpose !== null && <p className={styles.sub}>{t.purpose}</p>}
                </span>
                <span className={styles.buttons}>
                  <button
                    type="button"
                    className={styles.small}
                    aria-label={`Edit ${t.lender}`}
                    disabled={busy}
                    onClick={() => setEditing(t.id)}
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    className={styles.small}
                    aria-label={`Delete ${t.lender}`}
                    ref={(el) => {
                      if (el) deleteButtons.current.set(t.id, el);
                      else deleteButtons.current.delete(t.id);
                    }}
                    disabled={busy}
                    onClick={() => setAsking(t.id)}
                  >
                    Delete
                  </button>
                </span>
              </div>
              <dl className={styles.facts}>
                <Fact label="Still owed">
                  <span className="n">{formatRupees(t.outstanding_rupees)}</span>
                </Fact>
                <Fact label="Monthly EMI">
                  <span className="n">{formatRupees(t.emi_rupees)}</span>
                </Fact>
                <Fact label="Interest rate">
                  <span className="n">{t.rate_pct}%</span> a year
                </Fact>
                <Fact label="Time left">
                  <span className="n">{loan.months_left}</span> months · ends{" "}
                  {formatMonth(loan.payoff_month)}
                </Fact>
                <Fact label="Interest still to pay">
                  <span className="n">{formatRupees(loan.interest_left_rupees)}</span>
                </Fact>
              </dl>
              {loan.check_figures && (
                <p className={styles.warnLine}>
                  Check the figures: the balance, rate and EMI don&apos;t fit together well.
                </p>
              )}
              {asking === t.id && (
                <fieldset
                  className={styles.ask}
                  aria-label="Delete this loan?"
                  onKeyDown={(e) => {
                    if (e.key === "Escape") {
                      e.preventDefault(); // handled here: the open chat panel leaves it alone
                      cancelAsk(t.id);
                    }
                  }}
                >
                  <span>Delete this loan? Your statements stay as they are.</span>
                  <button
                    type="button"
                    className={styles.small}
                    disabled={busy}
                    onClick={() => remove(t.id)}
                  >
                    Yes, delete
                  </button>
                  <button
                    type="button"
                    className={styles.small}
                    ref={keepButton}
                    disabled={busy}
                    onClick={() => cancelAsk(t.id)}
                  >
                    Keep it
                  </button>
                </fieldset>
              )}
              {error !== null && error.id === t.id && (
                <p className={styles.error} role="alert">
                  {error.text}
                </p>
              )}
              {editing === t.id ? (
                <LoanForm loan={t} onClose={() => setEditing(null)} />
              ) : (
                <Prepay loan={loan} />
              )}
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
