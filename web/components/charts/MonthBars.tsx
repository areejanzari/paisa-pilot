"use client";

import { formatRupees, toNumber } from "@/lib/rupees";
import styles from "./charts.module.css";
import { Tip, useActiveMark } from "./Tip";

type Month = {
  /** "Nov", or "Dec so far" for the month still going. */
  label: string;
  /** The month alone ("Dec"): the label on a crowded chart on a phone. */
  short: string;
  spent: string;
  income: string;
  keptPct: string | null;
  selected: boolean;
};

// Plot box, in SVG units (shapes from night-insights.html "Spent each month").
const W = 1000;
const H = 300;
const BASE = 250; // the baseline
const TALLEST = 218; // height of the biggest amount
const MAX_BAR = 90;
// More months than this and the full labels don't fit side by side on a phone (the plot is
// 460 px wide there), so short ones are drawn too and the phone CSS shows those instead.
const ROOMY = 6;

const round = (v: number) => Math.round(v * 100) / 100;

function markName(m: Month): string {
  const kept = m.keptPct === null ? "" : `, ${m.keptPct}% kept`;
  return `${m.label}: ${formatRupees(m.spent)} spent, ${formatRupees(m.income)} came in${kept}`;
}

/** What the label says after the month: "so far" for "Dec so far", else nothing. */
function rest(m: Month): string {
  return m.label.startsWith(m.short) ? m.label.slice(m.short.length).trim() : "";
}

function sentence(months: Month[]): string {
  if (months.length === 0) return "Spent each month: no months yet.";
  const list = months.map((m) => `${m.label} ${formatRupees(m.spent)}`).join(", ");
  if (months.length === 1) return `Spent each month: ${list}.`;
  const top = months.reduce((a, b) => (toNumber(b.spent) > toNumber(a.spent) ? b : a));
  return `Spent each month: ${list}. Highest: ${top.label} at ${formatRupees(top.spent)}.`;
}

/** Spending per month as bars (the chosen month teal, the rest grey), a short tick for what
 * came in that month, and "N% kept" under each bar. */
export function MonthBars({ months }: { months: Month[] }) {
  const { active, bind } = useActiveMark();
  const biggest = Math.max(0, ...months.flatMap((m) => [toNumber(m.spent), toNumber(m.income)]));
  const scale = (text: string) =>
    biggest > 0 ? round((Math.max(0, toNumber(text)) / biggest) * TALLEST) : 0;
  const col = months.length > 0 ? W / months.length : W;
  const barW = round(Math.min(MAX_BAR, col * 0.56));

  const shapes = months.map((m, i) => {
    const x = round(i * col + (col - barW) / 2);
    const h = scale(m.spent);
    const tickY = round(BASE - scale(m.income));
    return { m, i, x, h, y: round(BASE - h), tickY, mid: round(i * col + col / 2) };
  });
  const shown = active === null ? null : shapes[active];
  const dense = months.length > ROOMY;

  return (
    <div
      role="figure"
      aria-label={sentence(months)}
      className={`${styles.scroll} ${styles.barsScroll}`}
    >
      <div className={styles.plot} style={{ minWidth: 460 }}>
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className={dense ? `${styles.svg} ${styles.dense}` : styles.svg}
        >
          <line x1="0" y1={BASE} x2={W} y2={BASE} style={{ stroke: "var(--line)" }} />
          {shapes.map(({ m, i, x, h, y, tickY, mid }) => {
            const fill = m.selected ? "var(--bar)" : "var(--grey)";
            const word = m.selected ? `${styles.svgWord} ${styles.strong}` : styles.svgWord;
            return (
              <g key={`${i}-${m.label}`} role="img" aria-label={markName(m)} className={styles.mark} {...bind(i)}>
                <rect
                  className={styles.hit}
                  x={round(i * col + 2)}
                  y={0}
                  width={round(Math.max(24, col - 4))}
                  height={BASE}
                  rx="4"
                />
                <rect
                  className={`${styles.barFill} ${styles.lift}`}
                  x={x}
                  y={y}
                  width={barW}
                  height={h}
                  rx={Math.min(4, h / 2)}
                  style={{ fill }}
                />
                {/* squares off the bottom corners so the bar sits on the baseline */}
                <rect
                  x={x}
                  y={round(BASE - Math.min(6, h))}
                  width={barW}
                  height={Math.min(6, h)}
                  style={{ fill }}
                />
                <line
                  className={styles.incomeTick}
                  x1={round(x - 10)}
                  y1={tickY}
                  x2={round(x + barW + 10)}
                  y2={tickY}
                  strokeWidth="2"
                  strokeLinecap="round"
                  style={{ stroke: "var(--ink)" }}
                />
                {m.selected && (
                  <text
                    x={mid}
                    y={round(Math.min(y, tickY) - 10)}
                    textAnchor="middle"
                    className={`${styles.svgFigure} ${styles.strong} ${styles.figureRow}`}
                  >
                    {formatRupees(m.spent)}
                  </text>
                )}
                <text
                  x={mid}
                  y="274"
                  textAnchor="middle"
                  className={`${word} ${styles.monthRow} ${styles.full}`}
                >
                  {m.label}
                </text>
                {m.keptPct !== null && (
                  <text
                    x={mid}
                    y="294"
                    textAnchor="middle"
                    className={`${styles.svgNote} ${styles.noteRow} ${styles.full}`}
                  >
                    {`${m.keptPct}% kept`}
                  </text>
                )}
                {/* A crowded phone chart: the month alone, then "N%" or the rest of the label
                    ("so far"). The full words stay in the tooltip and the table. */}
                {dense && (
                  <>
                    <text
                      x={mid}
                      y="274"
                      textAnchor="middle"
                      className={`${word} ${styles.monthRow} ${styles.short}`}
                    >
                      {m.short}
                    </text>
                    <text
                      x={mid}
                      y="294"
                      textAnchor="middle"
                      className={
                        m.keptPct === null
                          ? `${styles.svgNote} ${styles.noteWord} ${styles.noteRow} ${styles.short}`
                          : `${styles.svgNote} ${styles.noteRow} ${styles.short}`
                      }
                    >
                      {m.keptPct === null ? rest(m) : `${m.keptPct}%`}
                    </text>
                  </>
                )}
              </g>
            );
          })}
        </svg>
        {shown && (
          <Tip
            value={formatRupees(shown.m.spent)}
            label={`${shown.m.label} spent`}
            note={`${formatRupees(shown.m.income)} came in`}
            at={{ x: (shown.mid / W) * 100, y: (Math.min(shown.y, shown.tickY) / H) * 100 }}
          />
        )}
      </div>
    </div>
  );
}
