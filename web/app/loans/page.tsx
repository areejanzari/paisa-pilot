import { LoanList } from "@/components/loans/LoanList";
import { Proposals } from "@/components/loans/Proposals";
import styles from "@/components/loans/loans.module.css";
import { EmptyState } from "@/components/ui/EmptyState";
import { Notice } from "@/components/ui/Notice";
import { apiGet } from "@/lib/api";
import type { LoansReport } from "@/lib/types";

export default async function LoansPage() {
  const result = await apiGet<LoansReport>("/loans");
  if (!result.ok) return <Notice>{result.detail}</Notice>;
  const { loans, proposals } = result.data;

  return (
    <div className={styles.page}>
      <h1 className={`h ${styles.heading}`}>Loans</h1>
      {loans.length === 0 && proposals.length === 0 && <EmptyState message="No loans yet." />}
      <LoanList loans={loans} />
      <Proposals proposals={proposals} />
    </div>
  );
}
