"use client";

import { useState, type KeyboardEvent } from "react";
import styles from "./charts.module.css";

/** Which mark (by index) the pointer or keyboard is on, and the handlers that set it. Hover
 * and focus show the same tooltip; a tap focuses the mark, so it works on touch too. Escape
 * hides the open tooltip and leaves the focus where it is. */
export function useActiveMark() {
  const [active, setActive] = useState<number | null>(null);
  const clear = (i: number) => setActive((current) => (current === i ? null : current));
  const bind = (i: number) => ({
    tabIndex: 0,
    onMouseEnter: () => setActive(i),
    onMouseLeave: () => clear(i),
    onFocus: () => setActive(i),
    onBlur: () => clear(i),
    onKeyDown: (e: KeyboardEvent) => {
      if (e.key !== "Escape" || active === null) return;
      // Used up, so the chat panel's Escape (which skips used events) doesn't also close it.
      e.preventDefault();
      setActive(null);
    },
  });
  return { active, bind };
}

type Props = {
  /** The figure, e.g. "₹61,200"; it leads. */
  value: string;
  /** What it is, e.g. "Nov spent". */
  label: string;
  /** Extra detail in muted text. */
  note?: string;
  /** Where to point, in percent of the plot box (SVG charts). Without it the tip sits above
   * its parent, which must be positioned (HTML charts). */
  at?: { x: number; y: number };
};

/** The tooltip for one mark. Near the top it opens downwards; near an edge it leans inwards. */
export function Tip({ value, label, note, at }: Props) {
  if (at === undefined) {
    return (
      <span role="tooltip" className={`${styles.tip} ${styles.tipAbove}`}>
        <b>{value}</b>
        <span>{label}</span>
        {note && <span>{note}</span>}
      </span>
    );
  }
  const across = at.x < 15 ? "0%" : at.x > 85 ? "-100%" : "-50%";
  const down = at.y < 35 ? "12px" : "calc(-100% - 12px)";
  return (
    <span
      role="tooltip"
      className={styles.tip}
      style={{ left: `${at.x}%`, top: `${at.y}%`, transform: `translate(${across}, ${down})` }}
    >
      <b>{value}</b>
      <span>{label}</span>
      {note && <span>{note}</span>}
    </span>
  );
}
