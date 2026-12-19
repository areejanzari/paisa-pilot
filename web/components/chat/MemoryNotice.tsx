"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";
import { apiSend } from "@/lib/client";
import { toldDay } from "@/lib/dates";
import type { MemoryNotice as Notice, RememberedFact } from "@/lib/types";
import styles from "./chat.module.css";

type Props = {
  notice: Notice;
  /** Called once Undo has worked, to put the focus somewhere. */
  onDone: () => void;
};

function said(fact: RememberedFact | NonNullable<Notice["previous"]>): string {
  return fact.text.replace(/\.+$/, "");
}

/** The line under an answer saying what it remembered (memory.py notice_line). */
export function noticeLine(notice: Notice): string {
  if (notice.kind === "not_remembered" || notice.fact === null) {
    return `Not remembered: ${notice.reason}`;
  }
  const fact = notice.fact;
  if (notice.kind === "updated" && notice.previous !== null) {
    const old = notice.previous;
    return `Updated: ${said(fact)} (${toldDay(fact.told_on)}), was ${said(old)} (${toldDay(old.told_on)}).`;
  }
  return `Remembered: ${said(fact)} (${toldDay(fact.told_on)}).`;
}

/** What the answer remembered, saved already; Undo takes it back (and puts back the fact an
 * update replaced). */
export function MemoryNotice({ notice, onDone }: Props) {
  const [undone, setUndone] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const undoing = useRef(false);
  const router = useRouter();
  const [, startTransition] = useTransition();
  const saved = notice.fact !== null && notice.kind !== "not_remembered";

  // Settings lists what is remembered: refresh it once the fact is saved.
  useEffect(() => {
    if (saved) startTransition(() => router.refresh());
  }, [saved, router]);

  async function undo() {
    if (undoing.current || notice.fact === null) return;
    undoing.current = true;
    setBusy(true);
    setError(null);
    const body = notice.previous === null ? {} : { previous: notice.previous };
    const result = await apiSend<null>("POST", `/memory/facts/${notice.fact.id}/undo`, body);
    undoing.current = false;
    setBusy(false);
    if (result.ok) {
      setUndone(true);
      onDone();
      startTransition(() => router.refresh());
    } else {
      setError(result.detail);
    }
  }

  if (undone) return <p className={styles.saved}>Undone.</p>;
  return (
    <div className={styles.fact} role="status">
      <p className={styles.factWords}>{noticeLine(notice)}</p>
      {saved && (
        <div className={styles.factButtons}>
          <button type="button" className={styles.small} disabled={busy} onClick={undo}>
            Undo
          </button>
        </div>
      )}
      {error !== null && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
