"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { Card } from "@/components/ui/Card";
import { apiSend } from "@/lib/client";
import { formatDay } from "@/lib/dates";
import type { UnreadEmail } from "@/lib/types";
import styles from "./bills.module.css";

const REASONS: Record<string, string> = {
  no_bill_figures: "Couldn't find the bill figures in it",
  conflicting_figures: "The figures in it disagree with each other",
  figures_dont_add_up: "The figures in it don't add up",
  unknown_card: "Couldn't tell which card it is for",
  sender_not_verified: "Couldn't confirm who sent it",
  conflicts_with_earlier_bill: "It disagrees with an earlier bill",
  too_large: "The amount looked too large to trust",
};

/** Emails from your card senders that could not become a bill, each with a Dismiss button. */
export function UnreadEmails({ unread }: { unread: UnreadEmail[] }) {
  const router = useRouter();
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [gone, setGone] = useState<ReadonlySet<number>>(new Set());
  const [, startTransition] = useTransition();

  async function dismiss(id: number) {
    if (busy !== null || gone.has(id)) return;
    setBusy(id);
    setError(null);
    const result = await apiSend<null>("DELETE", `/bills/unread/${id}`);
    if (result.ok) {
      setGone((ids) => new Set(ids).add(id));
      startTransition(() => router.refresh());
    } else {
      setError(result.detail);
    }
    setBusy(null);
  }

  const shown = unread.filter((email) => !gone.has(email.id));
  if (shown.length === 0 && error === null) return null;

  return (
    <Card className={styles.section} aria-labelledby="unread-title">
      <h2 id="unread-title" className={`h ${styles.sectionTitle}`}>
        Emails I couldn&apos;t read
      </h2>
      <ul className={styles.list}>
        {shown.map((email) => (
          <li key={email.id} className={styles.item}>
            <span className={styles.what}>
              <span className={styles.name}>{email.sender}</span>
              <span className={styles.sub}>
                {formatDay(email.received_on)} · {REASONS[email.reason] ?? "Couldn't read it"}
              </span>
            </span>
            <button
              type="button"
              className={styles.small}
              aria-label={`Dismiss email from ${email.sender}, ${formatDay(email.received_on)}`}
              disabled={busy !== null}
              onClick={() => dismiss(email.id)}
            >
              Dismiss
            </button>
          </li>
        ))}
      </ul>
      {error !== null && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
    </Card>
  );
}
