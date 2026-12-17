"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { Button } from "@/components/ui/Button";
import { apiSend } from "@/lib/client";
import { plural } from "@/components/home/words";
import styles from "./bills.module.css";

type Sync = { status: "ok" | "needs_reconnect" | "not_connected"; new_bills: number; unread: number };

function words(sync: Sync): string {
  if (sync.status === "needs_reconnect") return "Gmail needs reconnecting.";
  if (sync.status === "not_connected") return "Gmail is not connected.";
  const found = `Found ${plural(sync.new_bills, "new bill")}`;
  return sync.unread === 0 ? `${found}.` : `${found}; ${plural(sync.unread, "email")} couldn't be read.`;
}

/** "Check email now": asks the server to look for new card bills. */
export function CheckEmail() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<string | null>(null);
  const [, startTransition] = useTransition();

  async function check() {
    if (busy) return;
    setBusy(true);
    setError(null);
    setResult(null);
    const reply = await apiSend<Sync>("POST", "/bills/sync");
    if (reply.ok) {
      setResult(words(reply.data));
      startTransition(() => router.refresh());
    } else {
      setError(reply.detail);
    }
    setBusy(false);
  }

  return (
    <>
      <Button disabled={busy} onClick={check}>
        {busy ? "Checking…" : "Check email now"}
      </Button>
      {result !== null && <p className={styles.result}>{result}</p>}
      {error !== null && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
    </>
  );
}
