"use client";

import styles from "./charts.module.css";
import { Tip, useActiveMark } from "./Tip";

type Props = { count: number; compareCount: number | null; label: string; compareLabel: string };

const purchases = (n: number) => `${n} ${n === 1 ? "purchase" : "purchases"}`;

/** One 14 px dot per purchase: ochre for this month, grey for the month before. */
export function DotStrip({ count, compareCount, label, compareLabel }: Props) {
  const { active, bind } = useActiveMark();
  const rows = [{ n: count, name: label, color: "var(--ochre)" }];
  if (compareCount !== null) rows.push({ n: compareCount, name: compareLabel, color: "var(--grey)" });
  const sentence = rows.map((r) => `${r.name}: ${purchases(r.n)}.`).join(" ");

  return (
    <div role="figure" aria-label={sentence} className={styles.dotStrip}>
      {rows.map((r, i) => (
        <div key={i} className={styles.dotRow}>
          <span className={styles.dotLabel} aria-hidden="true">
            {r.name}
          </span>
          <div
            role="img"
            aria-label={`${r.name}: ${purchases(r.n)}`}
            className={`${styles.dots} ${styles.htmlMark}`}
            {...bind(i)}
          >
            {Array.from({ length: Math.max(0, r.n) }, (_, d) => (
              <span key={d} className={styles.dot} style={{ background: r.color }} />
            ))}
            {active === i && <Tip value={purchases(r.n)} label={r.name} />}
          </div>
        </div>
      ))}
    </div>
  );
}
