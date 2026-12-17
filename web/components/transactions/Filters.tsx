"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { formatDay } from "@/lib/dates";
import { categoryLabel } from "@/lib/labels";
import { formatRupees } from "@/lib/rupees";
import type { Meta } from "@/lib/types";
import { txnHref, type TxnQuery } from "./url";
import styles from "./transactions.module.css";

type Props = {
  current: TxnQuery;
  meta: Pick<Meta, "accounts" | "categories">;
  /** The whole-rupee part of the small purchase limit, like "500". */
  under: string;
};

/** The filters. Each change writes the URL (the page number starts again); the server page
 * reads it back. Search is sent with Enter or the button. */
export function Filters({ current, meta, under }: Props) {
  const router = useRouter();
  const urlQ = current.q ?? "";
  const [text, setText] = useState(urlQ);
  const [seenQ, setSeenQ] = useState(urlQ);
  // The URL changed under us (Clear filters, Back, a link): the box follows it.
  if (seenQ !== urlQ) {
    setSeenQ(urlQ);
    setText(urlQ);
  }

  function go(change: TxnQuery) {
    router.push(
      txnHref({ ...current, q: text.trim(), ...change, page: undefined }),
    );
  }

  function search(event: FormEvent) {
    event.preventDefault();
    go({ q: text.trim() });
  }

  const anyFilter =
    txnHref({ ...current, page: undefined }) !== "/transactions";

  return (
    <form className={`card ${styles.filters}`} role="search" onSubmit={search}>
      <label className={styles.field}>
        <span>Month</span>
        <input
          type="month"
          value={current.month ?? ""}
          onChange={(e) => go({ month: e.target.value, day: undefined })}
        />
      </label>
      <label className={styles.field}>
        <span>Account</span>
        <select
          value={current.account ?? ""}
          onChange={(e) => go({ account: e.target.value })}
        >
          <option value="">All accounts</option>
          {meta.accounts.map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </select>
      </label>
      <label className={styles.field}>
        <span>Category</span>
        <select
          value={current.category ?? ""}
          onChange={(e) => go({ category: e.target.value })}
        >
          <option value="">All categories</option>
          {meta.categories.map((c) => (
            <option key={c} value={c}>
              {categoryLabel(c)}
            </option>
          ))}
        </select>
      </label>
      <label className={`${styles.field} ${styles.grow}`}>
        <span>Search</span>
        <input
          type="search"
          maxLength={100}
          value={text}
          placeholder="Payee or narration"
          onChange={(e) => setText(e.target.value)}
        />
      </label>
      <button type="submit" className="btn">
        Search
      </button>
      <label className={styles.check}>
        <input
          type="checkbox"
          checked={current.under !== undefined}
          onChange={(e) => go({ under: e.target.checked ? under : undefined })}
        />
        <span>Under {formatRupees(under)}</span>
      </label>
      {current.day !== undefined && (
        <span className={`chip muted ${styles.dayChip}`}>
          <span className="n">{formatDay(current.day)}</span>
          <Link
            href={txnHref({ ...current, day: undefined, page: undefined })}
            aria-label="Remove the day filter"
          >
            ×
          </Link>
        </span>
      )}
      {anyFilter && (
        <Link href="/transactions" className={styles.clear}>
          Clear filters
        </Link>
      )}
    </form>
  );
}
