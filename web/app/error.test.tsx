import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import ErrorPage from "./error";

describe("the root error page", () => {
  it("says it in plain words, never the raw error, and offers a retry", () => {
    const reset = vi.fn();
    const error = Object.assign(new Error("formatDay: not a day: 2026-13-45"), { digest: "x1" });
    render(<ErrorPage error={error} reset={reset} />);
    expect(screen.getByRole("status")).toHaveTextContent(
      "Something went wrong, so this page can't be shown right now.",
    );
    expect(screen.queryByText(/formatDay/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(reset).toHaveBeenCalledTimes(1);
  });

  it("fetches the page again when Next.js offers that", () => {
    const reset = vi.fn();
    const retry = vi.fn();
    render(<ErrorPage error={new Error("x")} reset={reset} retry={retry} />);
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(retry).toHaveBeenCalledTimes(1);
    expect(reset).not.toHaveBeenCalled();
  });
});
