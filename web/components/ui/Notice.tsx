import type { ReactNode } from "react";

/** One plain line on the page, such as "Can't reach Paisa Pilot's server right now." */
export function Notice({ children }: { children: ReactNode }) {
  return (
    <p className="notice" role="status">
      {children}
    </p>
  );
}
