import type { ComponentPropsWithoutRef } from "react";

type Props = ComponentPropsWithoutRef<"button"> & { variant?: "main" | "icon" };

/** "main" is the amber button for a screen's main action; "icon" is the square 44 px one. */
export function Button({ variant = "main", className, type = "button", ...rest }: Props) {
  const base = variant === "icon" ? "ib" : "btn";
  return <button type={type} className={className ? `${base} ${className}` : base} {...rest} />;
}
