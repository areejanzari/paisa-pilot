import Link from "next/link";
import { formatDay } from "@/lib/dates";
import { formatRupees } from "@/lib/rupees";
import type { TxnRow } from "@/lib/types";
import { CategoryPicker } from "./CategoryPicker";
import { MarkLent } from "./MarkLent";
import { txnHref, type TxnQuery } from "./url";
import styles from "./transactions.module.css";

/** Payments as a table; on a phone each payment stacks into one block. */
export function TxnTable({
  rows,
  categories,
}: {
  rows: TxnRow[];
  categories: string[];
}) {
  return (
    <table className={`t ${styles.table}`}>
      <thead>
        <tr>
          <th scope="col">Date</th>
          <th scope="col">Payment</th>
          <th scope="col">Account</th>
          <th scope="col">Category</th>
          <th scope="col" className={styles.amountHead}>
            Amount
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => {
          const credit = row.direction === "credit";
          return (
            <tr key={row.id}>
              <td className={`n ${styles.date}`}>{formatDay(row.txn_date)}</td>
              <td className={styles.payee}>
                {row.payee_name ?? row.narration}
              </td>
              <td className={styles.account}>{row.account}</td>
              <td>
                <CategoryPicker row={row} categories={categories} />
                {!credit && row.category === "person_transfer" && (
                  <MarkLent row={row} />
                )}
              </td>
              <td
                className={`n ${styles.amount} ${credit ? styles.credit : ""}`}
              >
                {credit
                  ? `+${formatRupees(row.amount_rupees)}`
                  : formatRupees(row.amount_rupees)}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

type PagerProps = {
  query: TxnQuery;
  page: number;
  pageSize: number;
  total: number;
};

/** Previous and next page links that keep the filters. */
export function Pager({ query, page, pageSize, total }: PagerProps) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const to = (n: number) =>
    txnHref({ ...query, page: n === 1 ? undefined : String(n) });
  return (
    <nav className={styles.pager} aria-label="Pages">
      {page > 1 ? (
        <Link
          href={to(page - 1)}
          className={styles.pageLink}
          aria-label="Previous page"
        >
          ‹ Previous
        </Link>
      ) : (
        <span />
      )}
      <span className={`n ${styles.note}`}>
        Page {page} of {pages}
      </span>
      {page < pages ? (
        <Link
          href={to(page + 1)}
          className={styles.pageLink}
          aria-label="Next page"
        >
          Next ›
        </Link>
      ) : (
        <span />
      )}
    </nav>
  );
}
