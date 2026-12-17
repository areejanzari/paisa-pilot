"use client";

import { useState, type ReactNode } from "react";
import styles from "./charts.module.css";

type LegendItem = { label: string; color: string; dashed?: boolean };

type Props = {
  title: string;
  /** The same figures as the chart, already written as text (amounts through formatRupees). */
  table: { head: string[]; rows: string[][] };
  /** Only for two or more series. */
  legend?: LegendItem[];
  children: ReactNode;
};

/** A chart card: the title, a "Show as table" switch, an optional legend, then the chart, or
 * a plain table of the same figures when the switch is on. */
export function ChartFrame({ title, table, legend, children }: Props) {
  const [asTable, setAsTable] = useState(false);
  return (
    <figure className={`card ${styles.frame}`}>
      <figcaption className={styles.head}>
        <span className={`h ${styles.title}`}>{title}</span>
        <button
          type="button"
          className={styles.toggle}
          aria-pressed={asTable}
          onClick={() => setAsTable((on) => !on)}
        >
          Show as table
        </button>
      </figcaption>
      {asTable ? (
        <div className={styles.tableWrap}>
          <table className={`t n ${styles.table}`}>
            <thead>
              <tr>
                {table.head.map((h) => (
                  <th key={h} scope="col">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {table.rows.map((row, r) => (
                <tr key={r}>
                  {row.map((cell, c) =>
                    c === 0 ? (
                      <th key={c} scope="row">
                        {cell}
                      </th>
                    ) : (
                      <td key={c}>{cell}</td>
                    ),
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <>
          {legend && legend.length > 0 && (
            <ul className={styles.legend} aria-label="Legend">
              {legend.map((item) => (
                <li key={item.label}>
                  {item.dashed ? (
                    <svg width="18" height="10" aria-hidden="true">
                      <line
                        x1="1"
                        y1="5"
                        x2="17"
                        y2="5"
                        strokeWidth="2"
                        strokeDasharray="4 3"
                        style={{ stroke: item.color }}
                      />
                    </svg>
                  ) : (
                    <span
                      className={styles.swatch}
                      style={{ background: item.color }}
                      aria-hidden="true"
                    />
                  )}
                  {item.label}
                </li>
              ))}
            </ul>
          )}
          {children}
        </>
      )}
    </figure>
  );
}
