import Link from "next/link";

type Props = { message: string; action?: { href: string; label: string } };

/** What a screen shows when there is nothing to show yet, with the next step as a link. */
export function EmptyState({ message, action }: Props) {
  return (
    <div className="card empty">
      <p>{message}</p>
      {action && (
        <Link href={action.href} className="btn">
          {action.label}
        </Link>
      )}
    </div>
  );
}
