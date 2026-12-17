import { Filters } from "@/components/transactions/Filters";
import { Pager, TxnTable } from "@/components/transactions/TxnTable";
import { txnHref, type TxnQuery } from "@/components/transactions/url";
import styles from "@/components/transactions/transactions.module.css";
import { EmptyState } from "@/components/ui/EmptyState";
import { Notice } from "@/components/ui/Notice";
import { apiGet } from "@/lib/api";
import type { Meta, TxnPage } from "@/lib/types";

const MONTH = /^\d{4}-(0[1-9]|1[0-2])$/;
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const WHOLE = /^[1-9]\d{0,8}$/;

type Query = { [key: string]: string | string[] | undefined };

function one(value: string | string[] | undefined): string | null {
  return typeof value === "string" ? value : null;
}

/** A real calendar day, so "2026-02-31" is ignored rather than sent to the API. */
function realDay(text: string): boolean {
  if (!DAY.test(text)) return false;
  const when = new Date(`${text}T00:00:00Z`);
  return !Number.isNaN(when.getTime()) && when.toISOString().startsWith(text);
}

/** Only values that are usable are kept; a bad one is ignored, never an error. */
function readQuery(query: Query, meta: Meta): TxnQuery {
  const out: TxnQuery = {};
  const month = one(query.month);
  if (month !== null && MONTH.test(month)) out.month = month;
  const day = one(query.day);
  if (day !== null && realDay(day)) out.day = day;
  const account = one(query.account);
  if (account !== null && meta.accounts.includes(account))
    out.account = account;
  const category = one(query.category);
  if (category !== null && meta.categories.includes(category))
    out.category = category;
  const q = one(query.q)?.trim().slice(0, 100);
  if (q) out.q = q;
  const under = one(query.under);
  if (under !== null && WHOLE.test(under)) out.under = under;
  const page = one(query.page);
  if (page !== null && /^[1-9]\d{0,5}$/.test(page)) out.page = page;
  return out;
}

export default async function TransactionsPage({
  searchParams,
}: {
  searchParams: Promise<Query>;
}) {
  const query = await searchParams;
  const meta = await apiGet<Meta>("/meta");
  if (!meta.ok) return <Notice>{meta.detail}</Notice>;
  if (!meta.data.has_data) {
    return (
      <EmptyState
        message="Upload your first statement to see your payments."
        action={{ href: "/settings#upload", label: "Go to Settings" }}
      />
    );
  }

  const current = readQuery(query, meta.data);
  // The whole-rupee part of the limit, read as text ("500.00" -> "500").
  const under = meta.data.small_purchase_limit_rupees.split(".")[0];
  const result = await apiGet<TxnPage>(
    `/transactions${txnHref(current).replace("/transactions", "")}`,
  );

  return (
    <div className={styles.page}>
      <h1 className={`h ${styles.heading}`}>Transactions</h1>
      <Filters current={current} meta={meta.data} under={under} />
      {!result.ok ? (
        <Notice>{result.detail}</Notice>
      ) : result.data.rows.length === 0 ? (
        <EmptyState message="No payments match these filters." />
      ) : (
        <>
          <div className={`card ${styles.tableCard}`}>
            <TxnTable
              rows={result.data.rows}
              categories={meta.data.categories}
            />
          </div>
          <Pager
            query={current}
            page={result.data.page}
            pageSize={result.data.page_size}
            total={result.data.total}
          />
        </>
      )}
    </div>
  );
}
