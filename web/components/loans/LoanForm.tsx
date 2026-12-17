"use client";

import { useRouter } from "next/navigation";
import { useId, useState, useTransition, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import { apiSend } from "@/lib/client";
import { categoryLabel } from "@/lib/labels";
import type { LoanStatus, Recurring } from "@/lib/types";
import { checkRate, checkRupees } from "./checks";
import styles from "./loans.module.css";

const KINDS: LoanStatus["terms"]["kind"][] = ["home", "car", "personal", "education", "gold", "other"];
const WHOLE_MONTHS = /^[1-9]\d{0,2}$/;

type Props = {
  /** A found EMI being confirmed as a loan (a new loan). */
  proposal?: Recurring;
  /** An existing loan being edited. */
  loan?: LoanStatus["terms"];
  onClose: () => void;
};

function today(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

/** Confirm a found EMI as a loan, or change a loan's figures. Amounts and rates go as text. */
export function LoanForm({ proposal, loan, onClose }: Props) {
  const router = useRouter();
  const ids = useId();
  const [lender, setLender] = useState(loan?.lender ?? proposal?.name ?? "");
  const [kind, setKind] = useState(loan?.kind ?? "personal");
  const [purpose, setPurpose] = useState(loan?.purpose ?? "");
  const [rate, setRate] = useState(loan?.rate_pct ?? "");
  const [owed, setOwed] = useState(loan?.outstanding_rupees ?? "");
  const [months, setMonths] = useState(loan === undefined ? "" : String(loan.remaining_months));
  const [asOf, setAsOf] = useState(loan?.as_of ?? today());
  const [emi, setEmi] = useState(loan?.emi_rupees ?? proposal?.median_rupees ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [, startTransition] = useTransition();

  const payeeKey = loan?.payee_key ?? proposal?.payee_key ?? "";

  function problem(): string | null {
    if (lender.trim() === "") return "Say who the loan is from.";
    if (purpose.trim().length > 64 || lender.trim().length > 64) return "Keep names to 64 letters.";
    const rateProblem = checkRate(rate);
    if (rateProblem !== null) return rateProblem;
    const owedProblem = checkRupees(owed);
    if (owedProblem !== null) return owedProblem;
    if (!WHOLE_MONTHS.test(months.trim()) || Number(months) > 600) {
      return "Months left must be a whole number from 1 to 600.";
    }
    const emiProblem = checkRupees(emi);
    if (emiProblem !== null) return emiProblem;
    if (asOf === "") return "Pick the date the balance is from.";
    return null;
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    const found = problem();
    if (found !== null) {
      setError(found);
      return;
    }
    setBusy(true);
    setError(null);
    const body = {
      payee_key: payeeKey,
      lender: lender.trim(),
      kind,
      purpose: purpose.trim() === "" ? null : purpose.trim(),
      rate_pct: rate.trim(),
      outstanding_rupees: owed.trim(),
      remaining_months: Number(months),
      as_of: asOf,
      emi_rupees: emi.trim(),
    };
    const result =
      loan === undefined
        ? await apiSend<unknown>("POST", "/loans", body)
        : await apiSend<unknown>("PUT", `/loans/${loan.id}`, body);
    if (result.ok) {
      startTransition(() => router.refresh());
      onClose();
    } else {
      setError(result.detail);
    }
    setBusy(false);
  }

  const id = (name: string) => `${ids}-${name}`;

  return (
    <form className={styles.form} onSubmit={save} noValidate>
      <h3 className={`h ${styles.formTitle}`}>
        {loan === undefined ? `Add ${proposal?.name ?? "a loan"} as a loan` : `Edit ${loan.lender}`}
      </h3>
      <div className={styles.field}>
        <label htmlFor={id("lender")}>Lender</label>
        <input id={id("lender")} value={lender} onChange={(e) => setLender(e.target.value)} />
      </div>
      <div className={styles.field}>
        <label htmlFor={id("kind")}>Kind of loan</label>
        <select
          id={id("kind")}
          value={kind}
          onChange={(e) => setKind(e.target.value as typeof kind)}
        >
          {KINDS.map((k) => (
            <option key={k} value={k}>
              {categoryLabel(k)}
            </option>
          ))}
        </select>
      </div>
      <div className={styles.field}>
        <label htmlFor={id("purpose")}>What it is for (optional)</label>
        <input id={id("purpose")} value={purpose} onChange={(e) => setPurpose(e.target.value)} />
      </div>
      <div className={styles.field}>
        <label htmlFor={id("rate")}>Yearly interest rate (%)</label>
        <input
          id={id("rate")}
          inputMode="decimal"
          className="n"
          value={rate}
          onChange={(e) => setRate(e.target.value)}
        />
      </div>
      <div className={styles.field}>
        <label htmlFor={id("owed")}>Amount still owed (₹)</label>
        <input
          id={id("owed")}
          inputMode="decimal"
          className="n"
          value={owed}
          onChange={(e) => setOwed(e.target.value)}
        />
      </div>
      <div className={styles.field}>
        <label htmlFor={id("months")}>Months left</label>
        <input
          id={id("months")}
          inputMode="numeric"
          className="n"
          value={months}
          onChange={(e) => setMonths(e.target.value)}
        />
      </div>
      <div className={styles.field}>
        <label htmlFor={id("emi")}>Monthly EMI (₹)</label>
        <input
          id={id("emi")}
          inputMode="decimal"
          className="n"
          value={emi}
          onChange={(e) => setEmi(e.target.value)}
        />
      </div>
      <div className={styles.field}>
        <label htmlFor={id("asof")}>Balance as of</label>
        <input id={id("asof")} type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} />
      </div>
      {error !== null && (
        <p className={styles.formError} role="alert">
          {error}
        </p>
      )}
      <div className={styles.formActions}>
        <Button type="submit" disabled={busy}>
          Save loan
        </Button>
        <button type="button" className={styles.ghost} disabled={busy} onClick={onClose}>
          Cancel
        </button>
      </div>
    </form>
  );
}
