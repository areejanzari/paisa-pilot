import { Card } from "@/components/ui/Card";
import type { Card as CardRow } from "@/lib/types";
import styles from "./bills.module.css";

/** The cards whose bills are looked for, and the email addresses they come from. */
export function CardsList({ cards }: { cards: CardRow[] }) {
  if (cards.length === 0) return null;
  return (
    <Card className={styles.section} aria-labelledby="cards-title">
      <h2 id="cards-title" className={`h ${styles.sectionTitle}`}>
        Cards
      </h2>
      <ul className={styles.list}>
        {cards.map((card) => (
          <li key={card.id} className={styles.item}>
            <span className={styles.what}>
              <span className={styles.name}>{card.label}</span>
              <span className={styles.sub}>
                Card ending <span className="n">{card.last4}</span> · bills from{" "}
                {card.senders.join(", ")}
              </span>
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}
