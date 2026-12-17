"use client";

import { useId, useState, type FormEvent } from "react";
import { checkRupees } from "@/components/loans/checks";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { useAction } from "@/components/ui/useAction";
import { categoryLabel, spendingChoices } from "@/lib/labels";
import { formatRupees, rupeeTextToPaise } from "@/lib/rupees";
import type { Budgets as BudgetMap } from "@/lib/types";
import styles from "./settings.module.css";

/** Monthly limits per category. The limit stays the rupee text that was typed. */
export function Budgets({ budgets, categories }: { budgets: BudgetMap; categories: string[] }) {
  const ids = useId();
  const { busy, error, act, clearError } = useAction();
  const [category, setCategory] = useState("");
  const [limit, setLimit] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  const set = Object.keys(budgets).sort();
  const free = spendingChoices(categories, []).filter((c) => !(c in budgets));

  async function add(event: FormEvent) {
    event.preventDefault();
    clearError();
    const typed = limit.trim();
    const bad = checkRupees(typed);
    if (category === "") return setProblem("Choose a category.");
    if (bad !== null) return setProblem(bad);
    if (rupeeTextToPaise(typed) === 0) return setProblem("a budget must be more than zero");
    setProblem(null);
    if (await act("PUT", `/budgets/${category}`, { monthly_limit_rupees: typed })) {
      setCategory("");
      setLimit("");
    }
  }

  const message = problem ?? error;

  return (
    <Card className={styles.section} aria-labelledby="budgets-title">
      <h2 id="budgets-title" className={`h ${styles.sectionTitle}`}>
        Budgets
      </h2>
      {set.length === 0 ? (
        <p className={styles.intro}>No budgets set.</p>
      ) : (
        <ul className={styles.list}>
          {set.map((c) => (
            <li key={c} className={styles.item}>
              <span className={styles.itemText}>
                <span className={styles.name}>{categoryLabel(c)}</span>
                <span className={`n ${styles.sub}`}>{formatRupees(budgets[c])}</span>
              </span>
              <button
                type="button"
                className={styles.small}
                aria-label={`Remove ${categoryLabel(c)} budget`}
                disabled={busy}
                onClick={() => {
                  setProblem(null);
                  void act("DELETE", `/budgets/${c}`);
                }}
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
      <form className={styles.addRow} onSubmit={add} noValidate>
        <div className={styles.field}>
          <label htmlFor={`${ids}-category`}>Category</label>
          <select
            id={`${ids}-category`}
            value={category}
            onChange={(e) => setCategory(e.target.value)}
          >
            <option value="">Choose…</option>
            {free.map((c) => (
              <option key={c} value={c}>
                {categoryLabel(c)}
              </option>
            ))}
          </select>
        </div>
        <div className={styles.field}>
          <label htmlFor={`${ids}-limit`}>Monthly limit (₹)</label>
          <input
            id={`${ids}-limit`}
            className="n"
            inputMode="decimal"
            value={limit}
            onChange={(e) => setLimit(e.target.value)}
          />
        </div>
        <Button type="submit" disabled={busy}>
          Set budget
        </Button>
      </form>
      {message !== null && (
        <p className={styles.error} role="alert">
          {message}
        </p>
      )}
    </Card>
  );
}
