"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import styles from "./Ask.module.css";

type Props = {
  label: string;
  children: ReactNode;
  yes: string;
  busy: boolean;
  onYes: () => void | Promise<unknown>;
  onCancel: () => void;
};

/** An in-page question with the safe answer ("Keep it") focused, and Esc to cancel. The parent
 * puts the focus back on the button that opened it. */
export function Ask({ label, children, yes, busy, onYes, onCancel }: Props) {
  const keep = useRef<HTMLButtonElement>(null);
  const yesButton = useRef<HTMLButtonElement>(null);
  const [answered, setAnswered] = useState(0);
  useEffect(() => keep.current?.focus(), []);
  // After a "Yes" that did not close this (it failed), the buttons come back: focus "Yes" again.
  useEffect(() => {
    if (answered > 0 && !busy) yesButton.current?.focus();
  }, [answered, busy]);
  return (
    <fieldset
      className={styles.ask}
      aria-label={label}
      onKeyDown={(e) => {
        if (e.key === "Escape" && !busy) {
          e.preventDefault(); // handled here: the open chat panel leaves it alone
          onCancel();
        }
      }}
    >
      <span>{children}</span>
      <button
        type="button"
        ref={yesButton}
        disabled={busy}
        onClick={async () => {
          await onYes();
          setAnswered((n) => n + 1);
        }}
      >
        {yes}
      </button>
      <button type="button" ref={keep} disabled={busy} onClick={onCancel}>
        Keep it
      </button>
    </fieldset>
  );
}
