// Bills: card bills found in email, whether Gmail is connected, and the cards being watched.
import { BillList } from "@/components/bills/BillList";
import { CardsList } from "@/components/bills/CardsList";
import { CheckEmail } from "@/components/bills/CheckEmail";
import { GmailStatus } from "@/components/bills/GmailStatus";
import { GoogleSignIn } from "@/components/bills/GoogleSignIn";
import { UnreadEmails } from "@/components/bills/UnreadEmails";
import styles from "@/components/bills/bills.module.css";
import { EmptyState } from "@/components/ui/EmptyState";
import { Notice } from "@/components/ui/Notice";
import { apiGet } from "@/lib/api";
import type { BillsReply } from "@/lib/types";

export default async function BillsPage() {
  const result = await apiGet<BillsReply>("/bills");
  if (!result.ok) return <Notice>{result.detail}</Notice>;
  const { gmail, bills, unread, cards } = result.data;
  const canCheck = gmail.status === "connected" || gmail.status === "demo";

  return (
    <div className={styles.page}>
      <h1 className={`h ${styles.heading}`}>Bills</h1>
      <div className={`card ${styles.top}`}>
        <GmailStatus gmail={gmail} />
        <div className={styles.actions}>
          {canCheck && <CheckEmail />}
          {gmail.status !== "connected" && <GoogleSignIn />}
        </div>
      </div>
      {bills.length === 0 ? <EmptyState message="No card bills found yet." /> : <BillList bills={bills} />}
      <UnreadEmails unread={unread} />
      <CardsList cards={cards} />
    </div>
  );
}
