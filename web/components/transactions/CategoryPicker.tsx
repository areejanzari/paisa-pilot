"use client";

import { useRouter } from "next/navigation";
import {
  useEffect,
  useId,
  useRef,
  useState,
  useTransition,
  type KeyboardEvent,
} from "react";
import { apiSend } from "@/lib/client";
import { formatDay } from "@/lib/dates";
import { categoryLabel } from "@/lib/labels";
import type { TxnRow } from "@/lib/types";
import styles from "./transactions.module.css";

type Props = { row: TxnRow; categories: string[] };

/** A payment's category as a picker. Picking a new one asks whether the payee's other
 * payments change too, then sends it. The picker keeps the old value until the API agrees. */
export function CategoryPicker({ row, categories }: Props) {
  const router = useRouter();
  // The row's own category is the truth. After a successful change it is shown at once, until
  // the refreshed row says the same (or something else).
  const [changed, setChanged] = useState<{ from: string; to: string } | null>(
    null,
  );
  const own = row.category ?? "";
  // Once the row differs from where the change started, the data has spoken: drop the override.
  if (changed !== null && changed.from !== own) setChanged(null);
  const shown = changed !== null && changed.from === own ? changed.to : own;
  const [asking, setAsking] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [, startTransition] = useTransition();
  const select = useRef<HTMLSelectElement>(null);
  const dialog = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const payee = row.payee_name ?? row.narration;

  useEffect(() => {
    if (asking !== null) dialog.current?.querySelector("button")?.focus();
  }, [asking]);

  function cancel() {
    if (busy) return;
    setAsking(null);
    select.current?.focus();
  }

  async function save(samePayee: boolean) {
    if (busy || asking === null) return;
    const category = asking;
    setBusy(true);
    setError(null);
    const result = await apiSend<{ changed: number }>(
      "PUT",
      `/transactions/${row.id}/category`,
      {
        category,
        same_payee: samePayee,
      },
    );
    if (result.ok) {
      setChanged({ from: own, to: category });
      startTransition(() => router.refresh());
    } else {
      setError(result.detail);
    }
    setAsking(null);
    setBusy(false);
    select.current?.focus();
  }

  function keys(event: KeyboardEvent) {
    if (event.key === "Escape") {
      event.preventDefault(); // handled here: the open chat panel leaves it alone
      event.stopPropagation();
      cancel();
    } else if (event.key === "Tab") {
      // Keep the focus inside the dialog.
      const buttons = Array.from(
        dialog.current?.querySelectorAll("button") ?? [],
      );
      const first = buttons[0];
      const last = buttons[buttons.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    }
  }

  return (
    <div className={styles.picker}>
      <select
        ref={select}
        value={shown}
        aria-label={`Category for ${payee}, ${formatDay(row.txn_date)}`}
        aria-invalid={error !== null}
        onChange={(e) => {
          setError(null);
          if (e.target.value !== shown) setAsking(e.target.value);
        }}
      >
        {row.category === null && (
          <option value="" disabled>
            {categoryLabel(null)}
          </option>
        )}
        {categories.map((c) => (
          <option key={c} value={c}>
            {categoryLabel(c)}
          </option>
        ))}
      </select>
      {error !== null && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
      {asking !== null && (
        <div className={styles.backdrop} onClick={cancel}>
          <div
            ref={dialog}
            role="dialog"
            aria-modal="true"
            aria-labelledby={titleId}
            className={`card ${styles.dialog}`}
            onKeyDown={keys}
            onClick={(e) => e.stopPropagation()}
          >
            <h2 id={titleId} className={`h ${styles.dialogTitle}`}>
              Change the other payments from {payee} too?
            </h2>
            <p className={styles.note}>
              {categoryLabel(row.category)} to {categoryLabel(asking)}.
            </p>
            <div className={styles.actions}>
              <button
                type="button"
                className="btn"
                disabled={busy}
                onClick={() => save(false)}
              >
                Just this one
              </button>
              <button
                type="button"
                className="btn"
                disabled={busy}
                onClick={() => save(true)}
              >
                All from {payee}
              </button>
              <button
                type="button"
                className={styles.ghost}
                disabled={busy}
                onClick={cancel}
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
