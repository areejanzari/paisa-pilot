import { formatDay, formatInstantDay } from "@/lib/dates";
import type { GmailStatus as Gmail } from "@/lib/types";
import styles from "./bills.module.css";

/** What the Gmail connection is doing, in one plain line. */
export function gmailWords(gmail: Gmail): string {
  switch (gmail.status) {
    case "demo":
      return "Demo: sample bills";
    case "connected":
      return gmail.last_synced_at === null
        ? "Connected · not checked yet"
        : `Connected · last checked ${formatInstantDay(gmail.last_synced_at)}`;
    case "needs_reconnect":
      return "Gmail needs reconnecting";
    case "not_connected":
      return "Gmail not connected";
  }
}

export function GmailStatus({ gmail }: { gmail: Gmail }) {
  return (
    <div className={styles.status}>
      <span className={styles.statusLine}>{gmailWords(gmail)}</span>
      {gmail.status === "needs_reconnect" && gmail.reconnect_by !== null && (
        <span className={styles.sub}>Google ended the link on {formatDay(gmail.reconnect_by)}.</span>
      )}
    </div>
  );
}
