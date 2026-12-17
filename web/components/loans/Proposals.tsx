"use client";

import { useState } from "react";
import { Card } from "@/components/ui/Card";
import { formatDay } from "@/lib/dates";
import { formatRupees } from "@/lib/rupees";
import type { Recurring } from "@/lib/types";
import { LoanForm } from "./LoanForm";
import styles from "./loans.module.css";

/** Regular payments that look like loan EMIs. "This is a loan" opens the form to confirm one. */
export function Proposals({ proposals }: { proposals: Recurring[] }) {
  const [open, setOpen] = useState<string | null>(null);
  if (proposals.length === 0) return null;

  return (
    <Card className={styles.section} aria-labelledby="found-title">
      <h2 id="found-title" className={`h ${styles.sectionTitle}`}>
        EMIs found in your statements
      </h2>
      <ul className={styles.list}>
        {proposals.map((p) => (
          <li key={p.payee_key} className={styles.item}>
            <div className={styles.head}>
              <span>
                <span className={styles.name}>{p.name}</span>
                <p className={styles.sub}>
                  <span className="n">{formatRupees(p.median_rupees)}</span> a month · last paid{" "}
                  {formatDay(p.last_date)}
                </p>
              </span>
              {open !== p.payee_key && (
                <button type="button" className={styles.small} onClick={() => setOpen(p.payee_key)}>
                  This is a loan
                </button>
              )}
            </div>
            {open === p.payee_key && <LoanForm proposal={p} onClose={() => setOpen(null)} />}
          </li>
        ))}
      </ul>
    </Card>
  );
}
