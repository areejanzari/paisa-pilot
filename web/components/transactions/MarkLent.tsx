"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { apiSend } from "@/lib/client";
import { rupeeTextToPaise } from "@/lib/rupees";
import type { TxnRow } from "@/lib/types";
import styles from "./transactions.module.css";

const PERSON_MAX = 40; // the API's limit on a name (PERSON_MAX in api/ious.py)

/** For a transfer to a person: say who it was, then mark it all as lent, or say how much of
 * it is owed (a split). The name starts as the payee and can be edited. Sent to /ious; the
 * amount stays the rupee text the owner typed. */
export function MarkLent({ row }: { row: Pick<TxnRow, "id" | "payee_name" | "narration"> }) {
  const router = useRouter();
  const [who, setWho] = useState(
    (row.payee_name ?? row.narration).slice(0, PERSON_MAX),
  );
  const [splitting, setSplitting] = useState(false);
  const [owed, setOwed] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const [whoError, setWhoError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [, startTransition] = useTransition();

  async function mark(kind: "lent" | "split") {
    if (busy || done !== null) return;
    setWhoError(null);
    setError(null);
    // Spaces collapsed, as the API does before it checks the length.
    const person = who.split(/\s+/).filter(Boolean).join(" ");
    if (person.length < 1 || person.length > PERSON_MAX) {
      setWhoError(`Give the person's name, up to ${PERSON_MAX} characters.`);
      return;
    }
    const body: Record<string, unknown> = { txn_id: row.id, kind, person };
    if (kind === "split") {
      const typed = owed.trim();
      try {
        if (rupeeTextToPaise(typed) === 0) throw new Error("zero");
      } catch (e) {
        const zero = e instanceof Error && e.message === "zero";
        setError(
          zero
            ? "The amount owed must be above 0."
            : "Use rupees like 600 or 600.50.",
        );
        return;
      }
      body.owed_rupees = typed;
    }
    setBusy(true);
    const result = await apiSend<unknown>("POST", "/ious", body);
    if (result.ok) {
      setDone(kind === "lent" ? "Marked as lent" : "Marked as split");
      startTransition(() => router.refresh());
    } else {
      setError(result.detail);
    }
    setBusy(false);
  }

  if (done !== null) return <p className={styles.note}>{done}</p>;

  return (
    <div className={styles.lent}>
      <label className={styles.field}>
        <span>Who?</span>
        <input
          value={who}
          aria-invalid={whoError !== null}
          onChange={(e) => setWho(e.target.value)}
        />
      </label>
      {whoError !== null && (
        <p className={`${styles.error} ${styles.fullRow}`} role="alert">
          {whoError}
        </p>
      )}
      {splitting ? (
        <>
          <label className={styles.field}>
            <span>Amount owed to you</span>
            <input
              inputMode="decimal"
              value={owed}
              placeholder="600.50"
              onChange={(e) => setOwed(e.target.value)}
            />
          </label>
          <button
            type="button"
            className={styles.small}
            disabled={busy}
            onClick={() => mark("split")}
          >
            Save split
          </button>
          <button
            type="button"
            className={styles.ghost}
            disabled={busy}
            onClick={() => {
              setSplitting(false);
              setError(null);
            }}
          >
            Cancel
          </button>
        </>
      ) : (
        <>
          <button
            type="button"
            className={styles.small}
            disabled={busy}
            onClick={() => mark("lent")}
          >
            Lent
          </button>
          <button
            type="button"
            className={styles.small}
            disabled={busy}
            onClick={() => setSplitting(true)}
          >
            Split
          </button>
        </>
      )}
      {error !== null && (
        <p className={`${styles.error} ${styles.fullRow}`} role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
