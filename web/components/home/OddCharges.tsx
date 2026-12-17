"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { Card } from "@/components/ui/Card";
import { apiSend } from "@/lib/client";
import { formatDay } from "@/lib/dates";
import { formatRupees } from "@/lib/rupees";
import type { OddCharge } from "@/lib/types";
import { ODD_KIND } from "./words";
import styles from "./SideCards.module.css";

/** What the alert's reference amount means, by kind. */
function reference(charge: OddCharge): string | null {
  if (charge.reference_rupees === null) return null;
  const amount = formatRupees(charge.reference_rupees);
  if (charge.kind === "duplicate") return `First charge ${amount}`;
  if (charge.kind === "charges_above_usual") return `Usual ${amount}`;
  return `Usually ${amount}`;
}

/** Charges worth a second look, each with a Dismiss button. */
export function OddCharges({ charges }: { charges: OddCharge[] }) {
  const router = useRouter();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Dismissed here: hidden at once and never sent again (a second POST would get a 404 and
  // show a false error), whatever the refresh is still doing.
  const [gone, setGone] = useState<ReadonlySet<string>>(new Set());
  const [, startTransition] = useTransition();

  async function dismiss(key: string) {
    if (busy !== null || gone.has(key)) return;
    setBusy(key);
    setError(null);
    const result = await apiSend<null>(
      "POST",
      `/insights/odd-charges/${encodeURIComponent(key)}/dismiss`,
    );
    if (result.ok) {
      setGone((keys) => new Set(keys).add(key));
      startTransition(() => router.refresh());
    } else {
      setError(result.detail);
    }
    setBusy(null);
  }

  const shown = charges.filter((charge) => !gone.has(charge.key));
  if (shown.length === 0 && error === null) return null;

  return (
    <Card className={styles.odd} aria-labelledby="odd-title">
      <h2 id="odd-title" className={styles.title}>
        Worth a second look
      </h2>
      <ul className={styles.list}>
        {shown.map((charge) => {
          const ref = reference(charge);
          return (
            <li key={charge.key} className={styles.item}>
              <span className={styles.what}>
                <span className="warn">{ODD_KIND[charge.kind]}</span>
                <span>
                  {charge.name} · <span className="n">{formatRupees(charge.amount_rupees)}</span>
                </span>
                <span className={styles.sub}>
                  {ref === null
                    ? formatDay(charge.txn_date)
                    : `${formatDay(charge.txn_date)} · ${ref}`}
                </span>
              </span>
              <button
                type="button"
                className={styles.dismiss}
                aria-label={`Dismiss ${charge.name}, ${formatDay(charge.txn_date)}`}
                disabled={busy !== null}
                onClick={() => dismiss(charge.key)}
              >
                Dismiss
              </button>
            </li>
          );
        })}
      </ul>
      {error !== null && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
    </Card>
  );
}
