"use client";

import { formatRupees, toNumber } from "@/lib/rupees";
import styles from "./charts.module.css";
import { Tip, useActiveMark } from "./Tip";

type Part = { label: string; amount: string };

/** The colours a split may wear. Coral is never one of them, so it can never touch ochre. */
type Tones = { left: "teal" | "blue"; right: "ochre" | "grey" };

const TONE = {
  teal: "var(--bar)",
  blue: "var(--bar2)",
  ochre: "var(--ochre)",
  grey: "var(--grey)",
} as const;

type Props = { left: Part; right: Part; tones?: Tones };

/** One bar split in two: teal on the left, ochre on the right (or the tones given), a 2 px
 * gap between, each part as long as its amount. The labels and amounts sit underneath. */
export function SplitBar({ left, right, tones = { left: "teal", right: "ochre" } }: Props) {
  const { active, bind } = useActiveMark();
  const leftGrow = Math.max(0, toNumber(left.amount));
  const rightGrow = Math.max(0, toNumber(right.amount));
  const empty = leftGrow === 0 && rightGrow === 0;
  const parts = [
    { part: left, grow: empty ? 1 : leftGrow, color: TONE[tones.left], side: styles.segLeft },
    { part: right, grow: empty ? 1 : rightGrow, color: TONE[tones.right], side: styles.segRight },
  ];
  const sentence = `${left.label} ${formatRupees(left.amount)}, ${right.label} ${formatRupees(right.amount)}.`;

  return (
    <div role="figure" aria-label={sentence}>
      <div className={styles.split}>
        {parts.map(({ part, grow, color, side }, i) => (
          <div
            key={side}
            role="img"
            aria-label={`${part.label}: ${formatRupees(part.amount)}`}
            className={`${styles.seg} ${side} ${styles.htmlMark} ${styles.lift}`}
            style={{ flexGrow: grow, background: color }}
            {...bind(i)}
          >
            {active === i && <Tip value={formatRupees(part.amount)} label={part.label} />}
          </div>
        ))}
      </div>
      <div className={styles.splitKey} aria-hidden="true">
        {parts.map(({ part, color, side }) => (
          <p key={side}>
            <span className={styles.swatch} style={{ background: color }} />
            <b>{part.label}</b> <span className="n">{formatRupees(part.amount)}</span>
          </p>
        ))}
      </div>
    </div>
  );
}
