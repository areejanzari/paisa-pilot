"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";
import { apiSend } from "@/lib/client";
import type { Fact, MemorySuggestion } from "@/lib/types";
import styles from "./chat.module.css";

type Shown = "asking" | "saved" | "gone";

type Props = {
  suggestion: MemorySuggestion;
  /** Called once the question is gone (saved or "No thanks"), to put the focus somewhere. */
  onDone: () => void;
};

/** A fact the answer offers to remember. "Save it" saves it (the API checks it first);
 * "No thanks" just hides it. */
export function FactSuggestion({ suggestion, onDone }: Props) {
  const [shown, setShown] = useState<Shown>("asking");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const saving = useRef(false);
  const saveButton = useRef<HTMLButtonElement>(null);
  // After a save that failed, the buttons come back: focus "Save it" again.
  useEffect(() => {
    if (error !== null && !busy) saveButton.current?.focus();
  }, [error, busy]);
  const router = useRouter();
  const [, startTransition] = useTransition();

  async function save() {
    if (saving.current) return;
    saving.current = true;
    setBusy(true);
    setError(null);
    const result = await apiSend<Fact>("POST", "/memory/facts", {
      text: suggestion.text,
      subject: suggestion.subject,
      replaces: suggestion.replaces,
    });
    saving.current = false;
    setBusy(false);
    if (result.ok) {
      setShown("saved");
      onDone();
      startTransition(() => router.refresh()); // Settings lists what is remembered
    } else {
      setError(result.detail);
    }
  }

  if (shown === "gone") return null;
  if (shown === "saved") return <p className={styles.saved}>Saved to what I remember.</p>;
  return (
    <div className={styles.fact} role="group" aria-label="Remember this?">
      <p className={styles.factWords}>
        <span className={styles.factLead}>Remember this?</span> <span>{suggestion.text}</span>
      </p>
      <div className={styles.factButtons}>
        <button
          type="button"
          ref={saveButton}
          className={styles.small}
          disabled={busy}
          onClick={save}
        >
          Save it
        </button>
        <button
          type="button"
          className={styles.small}
          disabled={busy}
          onClick={() => {
            setShown("gone");
            onDone();
          }}
        >
          No thanks
        </button>
      </div>
      {error !== null && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
