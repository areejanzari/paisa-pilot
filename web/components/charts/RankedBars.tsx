"use client";

import { formatRupees, toNumber } from "@/lib/rupees";
import styles from "./charts.module.css";
import { Tip, useActiveMark } from "./Tip";

type Item = { label: string; amount: string; highlight?: boolean };

function sentence(items: Item[]): string {
  if (items.length === 0) return "Nothing to rank yet.";
  const list = items.map((it) => `${it.label} ${formatRupees(it.amount)}`).join(", ");
  if (items.length === 1) return `${list}.`;
  const top = items.reduce((a, b) => (toNumber(b.amount) > toNumber(a.amount) ? b : a));
  return `${list}. Largest: ${top.label} at ${formatRupees(top.amount)}.`;
}

/** One row per item, in the order given: the label, a teal bar sized by amount (coral for the
 * highlighted item), and the amount beside it. */
export function RankedBars({ items }: { items: Item[] }) {
  const { active, bind } = useActiveMark();
  const biggest = Math.max(0, ...items.map((it) => toNumber(it.amount)));
  const width = (text: string) =>
    biggest > 0 ? Math.round((Math.max(0, toNumber(text)) / biggest) * 1000) / 10 : 0;

  return (
    <div role="figure" aria-label={sentence(items)} className={styles.ranked}>
      {items.map((it, i) => {
        const shown = formatRupees(it.amount);
        return (
          <div
            key={`${i}-${it.label}`}
            role="img"
            aria-label={`${it.label}: ${shown}`}
            className={`${styles.row} ${styles.htmlMark}`}
            {...bind(i)}
          >
            <span className={styles.rankLabel}>{it.label}</span>
            <span className={styles.track}>
              <i
                className={`${styles.rankFill} ${styles.lift}`}
                style={{
                  width: `${width(it.amount)}%`,
                  background: it.highlight ? "var(--hi)" : "var(--bar)",
                }}
              />
            </span>
            <span className={`n ${styles.rankAmount}`}>{shown}</span>
            {active === i && <Tip value={shown} label={it.label} />}
          </div>
        );
      })}
    </div>
  );
}
