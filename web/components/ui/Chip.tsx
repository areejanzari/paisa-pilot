import type { ReactNode } from "react";

type Tone = "due" | "ok" | "muted";

/** A small label: "due" is coral on dark red (card bills), "ok" is teal (salary, on track),
 * "muted" is a grey outline (regular payments). */
export function Chip({ tone, children }: { tone: Tone; children: ReactNode }) {
  return <span className={`chip ${tone}`}>{children}</span>;
}
