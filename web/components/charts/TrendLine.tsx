"use client";

import { formatRupees, toNumber } from "@/lib/rupees";
import styles from "./charts.module.css";
import { Tip, useActiveMark } from "./Tip";

type Point = { label: string; amount: string };

type Props = {
  points: Point[];
  /** The usual month, drawn as a flat muted line. */
  usual: string | null;
  /** Where this month is heading, drawn dashed from the last point. */
  projection: Point | null;
};

// Plot box, in SVG units (shapes from night-insights.html "Food delivery against usual").
const W = 480;
const H = 225;
const LEFT = 40;
const RIGHT = 440;
const TOP = 30;
const BOTTOM = 180;

const round = (v: number) => Math.round(v * 100) / 100;

function sentence({ points, usual, projection }: Props): string {
  const parts: string[] = [];
  parts.push(
    points.length > 0
      ? `${points.map((p) => `${p.label} ${formatRupees(p.amount)}`).join(", ")}.`
      : "No months yet.",
  );
  if (projection) parts.push(`${projection.label} ${formatRupees(projection.amount)}, projected.`);
  if (usual !== null) parts.push(`Usual ${formatRupees(usual)}.`);
  return parts.join(" ");
}

/** A solid teal line through the months, the usual level as a flat muted line, and a dashed
 * line from the last month to where this month is heading. */
export function TrendLine({ points, usual, projection }: Props) {
  const { active, bind } = useActiveMark();
  const all = projection ? [...points, projection] : points;
  const values = [...all.map((p) => toNumber(p.amount)), ...(usual === null ? [] : [toNumber(usual)])];
  let lo = values.length > 0 ? Math.min(...values) : 0;
  let hi = values.length > 0 ? Math.max(...values) : 1;
  if (hi === lo) {
    lo -= 1;
    hi += 1;
  }
  const yOf = (text: string) => round(BOTTOM - ((toNumber(text) - lo) / (hi - lo)) * (BOTTOM - TOP));
  const xOf = (i: number) =>
    all.length === 1 ? (LEFT + RIGHT) / 2 : round(LEFT + (i * (RIGHT - LEFT)) / (all.length - 1));

  const marks = all.map((p, i) => ({
    p,
    i,
    x: xOf(i),
    y: yOf(p.amount),
    projected: projection !== null && i === all.length - 1,
  }));
  const actual = marks.filter((m) => !m.projected);
  const last = actual[actual.length - 1];
  const proj = marks.find((m) => m.projected);
  const usualY = usual === null ? null : yOf(usual);
  const shown = active === null ? null : marks[active];

  return (
    <div role="figure" aria-label={sentence({ points, usual, projection })} className={styles.scroll}>
      <div className={styles.plot} style={{ minWidth: 460 }}>
        <svg viewBox={`0 0 ${W} ${H}`} className={styles.svg}>
          {usual !== null && usualY !== null && (
            <>
              <line
                className={styles.usual}
                x1="0"
                y1={usualY}
                x2={W - 10}
                y2={usualY}
                strokeWidth="1"
                style={{ stroke: "var(--muted)" }}
              />
              <text
                x={W - 10}
                y={usualY + 19 > BOTTOM + 15 ? usualY - 8 : usualY + 19}
                textAnchor="end"
                className={styles.svgNote}
              >
                {`usual ${formatRupees(usual)}`}
              </text>
            </>
          )}
          {actual.length > 1 && (
            <path
              className={styles.line}
              d={actual.map((m, i) => `${i === 0 ? "M" : "L"}${m.x},${m.y}`).join(" ")}
              fill="none"
              strokeWidth="2"
              strokeLinejoin="round"
              style={{ stroke: "var(--bar)" }}
            />
          )}
          {last && proj && (
            <path
              className={styles.projection}
              d={`M${last.x},${last.y} L${proj.x},${proj.y}`}
              fill="none"
              strokeWidth="2"
              strokeDasharray="6 5"
              style={{ stroke: "var(--hi)" }}
            />
          )}
          {proj && (
            <text
              x={proj.x - 12}
              y={Math.max(14, proj.y - 14)}
              textAnchor="end"
              className={`${styles.svgFigure} ${styles.strong} ${styles.projInk}`}
            >
              {formatRupees(proj.p.amount)}
            </text>
          )}
          {marks.map(({ p, i, x, y, projected }) => (
            <g
              key={`${i}-${p.label}`}
              role="img"
              aria-label={`${p.label}: ${formatRupees(p.amount)}${projected ? " (projected)" : ""}`}
              className={styles.mark}
              {...bind(i)}
            >
              <circle className={styles.hit} cx={x} cy={y} r="14" />
              <circle
                className={`${styles.dot} ${styles.lift}`}
                cx={x}
                cy={y}
                r="5"
                strokeWidth="2"
                style={
                  projected
                    ? { fill: "var(--surface)", stroke: "var(--hi)" }
                    : { fill: "var(--bar)", stroke: "var(--surface)" }
                }
              />
              <text x={x} y="212" textAnchor="middle" className={styles.svgWord}>
                {p.label}
              </text>
            </g>
          ))}
        </svg>
        {shown && (
          <Tip
            value={formatRupees(shown.p.amount)}
            label={shown.projected ? `${shown.p.label}, projected` : shown.p.label}
            at={{ x: (shown.x / W) * 100, y: (shown.y / H) * 100 }}
          />
        )}
      </div>
    </div>
  );
}
