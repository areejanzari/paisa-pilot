"use client";

import { useState, type FormEvent } from "react";
import { plural } from "@/components/home/words";
import { Button } from "@/components/ui/Button";
import { apiRead } from "@/lib/client";
import { formatRupees } from "@/lib/rupees";
import type { LoanStatus, PrepayComparison } from "@/lib/types";
import { checkRate, checkRupees } from "./checks";
import styles from "./loans.module.css";

/** Prepay a loan, or invest the same money: both outcomes side by side, each with its
 * assumptions written out. It never says which to pick. All figures come from the API. */
export function Prepay({ loan }: { loan: LoanStatus }) {
  const [amount, setAmount] = useState("");
  const [rate, setRate] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PrepayComparison | null>(null);

  async function compare(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    const problem = checkRupees(amount) ?? checkRate(rate);
    if (problem !== null) {
      setError(problem);
      return;
    }
    setBusy(true);
    setError(null);
    const query = `amount_rupees=${encodeURIComponent(amount.trim())}&return_rate_pct=${encodeURIComponent(rate.trim())}`;
    const reply = await apiRead<PrepayComparison>(`/loans/${loan.terms.id}/prepay?${query}`);
    if (reply.ok) setResult(reply.data);
    else setError(reply.detail);
    setBusy(false);
  }

  const name = `prepay-${loan.terms.id}`;

  return (
    <details className={styles.prepay}>
      <summary>Prepay or invest?</summary>
      <form className={styles.prepayForm} onSubmit={compare} noValidate>
        <div className={styles.field}>
          <label htmlFor={`${name}-amount`}>Amount to prepay or invest (₹)</label>
          <input
            id={`${name}-amount`}
            inputMode="decimal"
            className="n"
            value={amount}
            onChange={(e) => {
              setAmount(e.target.value);
              setResult(null);
            }}
          />
        </div>
        <div className={styles.field}>
          <label htmlFor={`${name}-rate`}>Yearly return if invested (%)</label>
          <input
            id={`${name}-rate`}
            inputMode="decimal"
            className="n"
            value={rate}
            onChange={(e) => {
              setRate(e.target.value);
              setResult(null);
            }}
          />
        </div>
        <Button type="submit" disabled={busy}>
          Compare
        </Button>
      </form>
      {error !== null && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
      <div aria-live="polite">
      {result !== null && (
        <div className={styles.sides}>
          <section className={styles.side} aria-label="If you prepay the loan">
            <h4 className={`h ${styles.sideTitle}`}>
              Prepay <span className="n">{formatRupees(result.prepay_rupees)}</span> on the loan
            </h4>
            <span className={`n ${styles.big}`}>{formatRupees(result.interest_saved_rupees)}</span>
            <span>interest saved</span>
            <span>
              {result.loan_closed
                ? "The loan would be fully paid off."
                : `The loan ends ${plural(result.months_saved, "month")} sooner.`}
            </span>
            <p className={styles.assume}>
              Assumes the loan stays at <span className="n">{result.loan_rate_pct}%</span> a year and
              your EMI stays the same.
            </p>
          </section>
          <section className={styles.side} aria-label="If you invest the same money">
            <h4 className={`h ${styles.sideTitle}`}>
              Invest <span className="n">{formatRupees(result.prepay_rupees)}</span> instead
            </h4>
            <span className={`n ${styles.big}`}>{formatRupees(result.invest_growth_rupees)}</span>
            <span>growth</span>
            <span>
              Worth <span className="n">{formatRupees(result.invest_value_rupees)}</span> after{" "}
              {plural(result.invest_months, "month")}.
            </span>
            <p className={styles.assume}>
              Assumes it grows at <span className="n">{result.return_rate_pct}%</span> a year, added
              monthly, for the {plural(result.invest_months, "month")} left on the loan, before tax
              and fees. Real returns can be lower, or negative.
            </p>
          </section>
        </div>
      )}
      </div>
    </details>
  );
}
