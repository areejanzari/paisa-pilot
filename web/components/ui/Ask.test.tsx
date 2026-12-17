import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { Ask } from "./Ask";

function Harness({ works }: { works: boolean }) {
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(true);
  if (!open) return <p>closed</p>;
  return (
    <Ask
      label="Sure?"
      yes="Yes, do it"
      busy={busy}
      onCancel={() => setOpen(false)}
      onYes={async () => {
        setBusy(true);
        await Promise.resolve();
        setBusy(false);
        if (works) setOpen(false);
      }}
    >
      Really?
    </Ask>
  );
}

describe("Ask", () => {
  it("marks Escape as handled, so the open chat panel leaves it alone", () => {
    render(<Harness works />);
    const handled = !fireEvent.keyDown(screen.getByRole("button", { name: "Keep it" }), {
      key: "Escape",
    });
    expect(handled).toBe(true);
    expect(screen.getByText("closed")).toBeInTheDocument();
  });

  it("starts with Keep it focused", () => {
    render(<Harness works />);
    expect(screen.getByRole("button", { name: "Keep it" })).toHaveFocus();
  });

  it("puts the focus back on Yes after a failed Yes, so the keyboard is not dropped", async () => {
    render(<Harness works={false} />);
    fireEvent.click(screen.getByRole("button", { name: "Yes, do it" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Yes, do it" })).toHaveFocus());
  });

  it("closes when Yes works", async () => {
    render(<Harness works />);
    fireEvent.click(screen.getByRole("button", { name: "Yes, do it" }));
    expect(await screen.findByText("closed")).toBeInTheDocument();
  });
});
