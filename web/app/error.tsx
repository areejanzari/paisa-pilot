"use client";

// Shown in place of a page that broke while it was being drawn. It sits inside the root
// layout, so the header and tabs stay. The raw error is never shown.
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";

type Props = {
  error: unknown;
  /** Next.js: fetch the page again and redraw it. */
  retry?: () => void;
  /** Next.js: redraw the page without fetching it again. */
  reset: () => void;
};

export default function ErrorPage({ retry, reset }: Props) {
  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 12 }}>
      <Notice>Something went wrong, so this page can&apos;t be shown right now.</Notice>
      <Button onClick={() => (retry ?? reset)()}>Try again</Button>
    </div>
  );
}
