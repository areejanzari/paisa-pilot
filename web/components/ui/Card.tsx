import type { ComponentPropsWithoutRef } from "react";

/** A surface card (the .card look): 10 px corners, a line border. */
export function Card({ className, ...rest }: ComponentPropsWithoutRef<"section">) {
  return <section className={className ? `card ${className}` : "card"} {...rest} />;
}
