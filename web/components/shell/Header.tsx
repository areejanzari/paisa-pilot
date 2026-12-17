import Link from "next/link";
import { AskBox } from "@/components/chat/AskBox";
import type { Meta } from "@/lib/types";
import { DataAge } from "./DataAge";
import { DemoTag } from "./DemoTag";
import { Logo } from "./Logo";
import { TabNav } from "./TabNav";
import styles from "./Header.module.css";

/** The header on every page: logo, tabs, how far the data goes, and the Ask box at the right
 * end (its own full-width row under the tabs on a phone). `meta` is null when /meta could not
 * be read: the logo, tabs and Ask box still show. */
export function Header({ meta }: { meta: Meta | null }) {
  return (
    <header className={styles.header}>
      <div className={`wrap ${styles.row}`}>
        <div className={styles.brand}>
          <Link href="/" className={styles.home}>
            <Logo />
          </Link>
          {meta?.mode === "demo" && <DemoTag />}
        </div>
        <TabNav />
        <div className={styles.end}>
          {meta?.data_up_to && (
            <div className={styles.age}>
              <DataAge dataUpTo={meta.data_up_to} stale={meta.stale} />
            </div>
          )}
          <AskBox />
        </div>
      </div>
    </header>
  );
}
