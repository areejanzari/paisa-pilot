"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import styles from "./TabNav.module.css";

const TABS = [
  { label: "Home", href: "/" },
  { label: "Insights", href: "/insights" },
  { label: "Transactions", href: "/transactions" },
  { label: "Bills", href: "/bills" },
  { label: "Loans", href: "/loans" },
  { label: "Who owes me", href: "/who-owes-me" },
  { label: "Settings", href: "/settings" },
];

function isCurrent(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function TabNav() {
  const pathname = usePathname() ?? "/";
  return (
    <nav aria-label="Main" className={styles.nav}>
      {TABS.map((tab) => (
        <Link
          key={tab.href}
          href={tab.href}
          className={styles.tab}
          aria-current={isCurrent(pathname, tab.href) ? "page" : undefined}
        >
          {tab.label}
        </Link>
      ))}
    </nav>
  );
}
