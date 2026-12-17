import { render as rtlRender, screen, within } from "@testing-library/react";
import type { ReactElement } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ChatProvider } from "@/components/chat/ChatProvider";
import type { Meta } from "@/lib/types";
import { Header } from "./Header";

/** The header's Ask box needs the chat provider the layout puts around it. */
function render(ui: ReactElement) {
  return rtlRender(ui, { wrapper: ChatProvider });
}

const path = vi.hoisted(() => ({ current: "/" }));
vi.mock("next/navigation", () => ({ usePathname: () => path.current }));

const META: Meta = {
  mode: "real",
  has_data: true,
  data_up_to: "2026-12-10",
  days_old: 4,
  stale: false,
  accounts: ["hdfc-savings"],
  categories: ["food", "salary"],
  small_purchase_limit_rupees: "500.00",
};

/** The "Data up to 10 Dec" line (its date sits in a span of its own). */
function dataAge(): HTMLElement {
  return screen.getByText(
    (_, el) => el?.tagName === "SPAN" && /^Data up to 10 Dec/.test(el.textContent ?? ""),
  );
}

beforeEach(() => {
  path.current = "/";
});

describe("Header", () => {
  it("shows the demo tag in demo mode", () => {
    render(<Header meta={{ ...META, mode: "demo" }} />);
    expect(screen.getByText("Demo · Priya")).toBeInTheDocument();
  });

  it("has no demo tag in real mode", () => {
    render(<Header meta={META} />);
    expect(screen.queryByText("Demo · Priya")).not.toBeInTheDocument();
  });

  it("shows how far the data goes, marked when it is stale", () => {
    const { rerender } = render(<Header meta={META} />);
    expect(dataAge().className).not.toMatch(/stale/);
    rerender(<Header meta={{ ...META, stale: true, days_old: 30 }} />);
    expect(dataAge().className).toMatch(/stale/);
    expect(dataAge()).toHaveTextContent("Data up to 10 Dec (out of date)");
  });

  it("puts only the date in the figures font", () => {
    render(<Header meta={META} />);
    expect(dataAge()).not.toHaveClass("n");
    expect(within(dataAge()).getByText("10 Dec")).toHaveClass("n");
  });

  it("marks the current tab", () => {
    path.current = "/insights";
    render(<Header meta={META} />);
    expect(screen.getByRole("link", { name: "Insights" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Home" })).not.toHaveAttribute("aria-current");
  });

  it("lists the seven tabs in order", () => {
    render(<Header meta={META} />);
    const nav = screen.getByRole("navigation", { name: "Main" });
    const tabs = Array.from(nav.querySelectorAll("a")).map((a) => [
      a.textContent,
      a.getAttribute("href"),
    ]);
    expect(tabs).toEqual([
      ["Home", "/"],
      ["Insights", "/insights"],
      ["Transactions", "/transactions"],
      ["Bills", "/bills"],
      ["Loans", "/loans"],
      ["Who owes me", "/who-owes-me"],
      ["Settings", "/settings"],
    ]);
  });

  it("still shows the logo and tabs when /meta failed", () => {
    render(<Header meta={null} />);
    expect(screen.getByRole("img", { name: "Paisa Pilot" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Settings" })).toBeInTheDocument();
    expect(screen.queryByText(/Data up to/)).not.toBeInTheDocument();
  });

  it("has the Ask box at the end of the row, after the data date", () => {
    render(<Header meta={META} />);
    const box = screen.getByRole("textbox", { name: "Ask about your money" });
    expect(dataAge().compareDocumentPosition(box) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByRole("navigation", { name: "Main" })).not.toContainElement(box);
  });

  it("keeps the Ask box when /meta failed", () => {
    render(<Header meta={null} />);
    expect(screen.getByRole("textbox", { name: "Ask about your money" })).toBeInTheDocument();
  });

  it("shows no data date before the first statement", () => {
    render(<Header meta={{ ...META, has_data: false, data_up_to: null, days_old: null }} />);
    expect(screen.queryByText(/Data up to/)).not.toBeInTheDocument();
  });
});
