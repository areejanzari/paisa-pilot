"use client";

import { useId, useState } from "react";
import { ChartFrame } from "@/components/charts/ChartFrame";
import { TrendLine } from "@/components/charts/TrendLine";
import { monthName } from "@/components/home/words";
import { fastestCategory } from "@/lib/fastest";
import { categoryLabel } from "@/lib/labels";
import { formatRupees } from "@/lib/rupees";
import type { SpendingMonth, TrendMonth } from "@/lib/types";
import styles from "./insights.module.css";

type Props = { trend: TrendMonth[]; spending: SpendingMonth };

type Point = { label: string; amount: string };

const short = (month: string) => monthName(month).slice(0, 3);

/** This month's categories first (they have a usual and a pace), then any others the trend
 * has seen. */
function categoriesOf(trend: TrendMonth[], spending: SpendingMonth): string[] {
  const seen = new Set<string>(spending.lines.map((l) => l.category));
  for (const month of [...trend].reverse()) for (const l of month.lines) seen.add(l.category);
  return [...seen];
}

/** One category's complete months from the trend (a month without it spent nothing on it),
 * its usual, and its pace when the current month is not over yet. */
function seriesOf(category: string, trend: TrendMonth[], spending: SpendingMonth) {
  const points: Point[] = trend
    .filter((m) => m.complete)
    .map((m) => ({
      label: short(m.month),
      amount: m.lines.find((l) => l.category === category)?.total_rupees ?? "0.00",
    }));
  const line = spending.lines.find((l) => l.category === category) ?? null;
  const projection =
    !spending.complete && line !== null && line.pace_rupees !== null
      ? { label: `${short(spending.month)} pace`, amount: line.pace_rupees }
      : null;
  return { points, projection, usual: line?.usual_rupees ?? null, above: line?.above_usual };
}

/** A category's monthly totals against its usual, starting on the category running fastest
 * this month (the same rule as Home), with a picker to look at any other. */
export function CategoryVsUsual({ trend, spending }: Props) {
  const options = categoriesOf(trend, spending);
  const first = fastestCategory(spending.lines)?.category ?? options[0] ?? null;
  const [category, setCategory] = useState(first);
  const id = useId();
  if (category === null) return null;

  const { points, projection, usual, above } = seriesOf(category, trend, spending);
  const legend = [
    { label: "Spent", color: "var(--bar)" },
    ...(usual === null ? [] : [{ label: "Usual", color: "var(--muted)" }]),
    ...(projection === null ? [] : [{ label: "On pace for", color: "var(--hi)", dashed: true }]),
  ];
  const rows = [...points, ...(projection === null ? [] : [projection])].map((p) => [
    p.label,
    formatRupees(p.amount),
  ]);
  if (usual !== null) rows.push(["Usual", formatRupees(usual)]);

  return (
    <ChartFrame
      title={`${categoryLabel(category)} against usual`}
      table={{ head: ["Month", "Spent"], rows }}
      legend={legend.length > 1 ? legend : undefined}
    >
      <div className={styles.picked}>
        <label htmlFor={id}>Category</label>
        <select
          id={id}
          className={styles.select}
          value={category}
          onChange={(event) => setCategory(event.target.value)}
        >
          {options.map((c) => (
            <option key={c} value={c}>
              {categoryLabel(c)}
            </option>
          ))}
        </select>
      </div>
      {projection !== null && (
        <p className={styles.note}>
          {monthName(spending.month)} is heading for {formatRupees(projection.amount)}
          {usual === null ? (
            "."
          ) : above === true ? (
            <>
              , <b className="warn">above</b> your usual {formatRupees(usual)}.
            </>
          ) : (
            `, within your usual ${formatRupees(usual)}.`
          )}
        </p>
      )}
      <TrendLine points={points} usual={usual} projection={projection} />
    </ChartFrame>
  );
}
