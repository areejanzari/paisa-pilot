"use client";

import { useRef, useState } from "react";
import { Ask } from "@/components/ui/Ask";
import { Card } from "@/components/ui/Card";
import { Chip } from "@/components/ui/Chip";
import { useAction } from "@/components/ui/useAction";
import { formatDay, toldDay } from "@/lib/dates";
import type { Fact } from "@/lib/types";
import styles from "./settings.module.css";

/** What the assistant remembers, with "Forget" on each fact and "Forget everything" behind a
 * question inside the page. */
export function Remembered({ facts }: { facts: Fact[] }) {
  const { busy, error, act } = useAction();
  const [asking, setAsking] = useState(false);
  const forgetAll = useRef<HTMLButtonElement>(null);

  function cancelAsk() {
    setAsking(false);
    forgetAll.current?.focus();
  }

  return (
    <Card className={styles.section} aria-labelledby="remember-title">
      <h2 id="remember-title" className={`h ${styles.sectionTitle}`}>
        What I remember
      </h2>
      {facts.length === 0 ? (
        <p className={styles.intro}>Nothing remembered yet.</p>
      ) : (
        <>
          <ul className={styles.list}>
            {facts.map((fact) => (
              <li key={fact.id} className={styles.item}>
                <span className={styles.itemText}>
                  <span>
                    <Chip tone="muted">{fact.subject}</Chip> {fact.text}
                  </span>
                  <span className={styles.sub}>
                    Told {toldDay(fact.told_on)} · Last used {formatDay(fact.last_used)}
                  </span>
                </span>
                <button
                  type="button"
                  className={styles.small}
                  aria-label={`Forget: ${fact.text}`}
                  disabled={busy}
                  onClick={() => act("DELETE", `/memory/facts/${fact.id}`)}
                >
                  Forget
                </button>
              </li>
            ))}
          </ul>
          <div className={styles.actions}>
            <button
              type="button"
              className={styles.small}
              ref={forgetAll}
              disabled={busy}
              onClick={() => setAsking(true)}
            >
              Forget everything
            </button>
          </div>
        </>
      )}
      {asking && (
        <Ask
          label="Forget everything?"
          yes="Yes, forget everything"
          busy={busy}
          onCancel={cancelAsk}
          onYes={async () => {
            if (await act("DELETE", "/memory/facts")) setAsking(false);
          }}
        >
          Forget everything I remember about you? This can&apos;t be undone.
        </Ask>
      )}
      {error !== null && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
    </Card>
  );
}
