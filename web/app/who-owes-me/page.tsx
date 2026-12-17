import { Candidates } from "@/components/ious/Candidates";
import { IouList } from "@/components/ious/IouList";
import styles from "@/components/ious/ious.module.css";
import { EmptyState } from "@/components/ui/EmptyState";
import { Notice } from "@/components/ui/Notice";
import { apiGet } from "@/lib/api";
import { formatRupees } from "@/lib/rupees";
import type { IouCandidate, IousReport } from "@/lib/types";

export default async function WhoOwesMePage() {
  const [report, candidates] = await Promise.all([
    apiGet<IousReport>("/ious"),
    apiGet<IouCandidate[]>("/ious/candidates"),
  ]);
  if (!report.ok) return <Notice>{report.detail}</Notice>;
  if (!candidates.ok) return <Notice>{candidates.detail}</Notice>;
  const { ious, owed_rupees } = report.data;

  return (
    <div className={styles.page}>
      <h1 className={`h ${styles.heading}`}>Who owes me</h1>
      {ious.length === 0 ? (
        <EmptyState message="Nobody owes you anything right now." />
      ) : (
        <>
          <p className={styles.intro}>
            In total, <span className={`n ${styles.total}`} data-total>{formatRupees(owed_rupees)}</span>
          </p>
          <IouList ious={ious} />
        </>
      )}
      <Candidates candidates={candidates.data} />
    </div>
  );
}
