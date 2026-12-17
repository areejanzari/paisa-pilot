import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import TransactionsPage from "@/app/transactions/page";
import type { Meta, TxnPage, TxnRow } from "@/lib/types";
import { CategoryPicker } from "./CategoryPicker";
import { Filters } from "./Filters";
import { MarkLent } from "./MarkLent";
import { TxnTable } from "./TxnTable";

const router = vi.hoisted(() => ({ push: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({
  useRouter: () => router,
  usePathname: () => "/transactions",
}));

const send = vi.hoisted(() => vi.fn());
vi.mock("@/lib/client", () => ({ apiSend: send }));

const get = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ apiGet: get }));

const CATEGORIES = ["food", "salary", "person_transfer", "travel"];
const META: Meta = {
  mode: "demo",
  has_data: true,
  data_up_to: "2026-12-12",
  days_old: 2,
  stale: false,
  accounts: ["priya-savings", "priya-card"],
  categories: CATEGORIES,
  small_purchase_limit_rupees: "500.00",
};

function row(over: Partial<TxnRow>): TxnRow {
  return {
    id: 1,
    txn_date: "2026-12-03",
    account: "priya-savings",
    direction: "debit",
    amount_rupees: "486.50",
    narration: "UPI/SWIGGY/123",
    payee_name: "Swiggy",
    category: "food",
    category_source: "llm",
    ...over,
  };
}

const ROWS: TxnRow[] = [
  row({}),
  row({
    id: 2,
    txn_date: "2026-12-01",
    direction: "credit",
    amount_rupees: "85000.00",
    payee_name: null,
    narration: "SALARY ACME",
    category: "salary",
  }),
  row({
    id: 3,
    amount_rupees: "1200.00",
    payee_name: "Rohan",
    category: "person_transfer",
  }),
];

function page(rows: TxnRow[], over: Partial<TxnPage> = {}): TxnPage {
  return { rows, total: rows.length, page: 1, page_size: 50, ...over };
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("Filters", () => {
  const props = { meta: META, under: "500" };

  it("test filters write the url", () => {
    const { rerender } = render(<Filters {...props} current={{}} />);
    fireEvent.change(screen.getByLabelText("Category"), {
      target: { value: "food" },
    });
    expect(router.push).toHaveBeenLastCalledWith("/transactions?category=food");

    fireEvent.click(screen.getByLabelText("Under ₹500"));
    expect(router.push).toHaveBeenLastCalledWith("/transactions?under=500");

    // Other filters stay, and the page number starts again.
    rerender(
      <Filters
        {...props}
        current={{ month: "2026-11", category: "food", page: "3" }}
      />,
    );
    fireEvent.change(screen.getByLabelText("Account"), {
      target: { value: "priya-card" },
    });
    expect(router.push).toHaveBeenLastCalledWith(
      "/transactions?month=2026-11&account=priya-card&category=food",
    );

    fireEvent.change(screen.getByLabelText("Search"), {
      target: { value: "swiggy now" },
    });
    fireEvent.submit(screen.getByRole("search"));
    expect(router.push).toHaveBeenLastCalledWith(
      "/transactions?month=2026-11&category=food&q=swiggy+now",
    );

    fireEvent.change(screen.getByLabelText("Month"), {
      target: { value: "2026-10" },
    });
    expect(router.push).toHaveBeenLastCalledWith(
      expect.stringContaining("month=2026-10"),
    );
  });

  it("follows the url: a cleared search leaves the box empty and is not sent again", () => {
    const { rerender } = render(
      <Filters {...props} current={{ q: "swiggy" }} />,
    );
    expect(screen.getByLabelText("Search")).toHaveValue("swiggy");
    rerender(<Filters {...props} current={{}} />);
    expect(screen.getByLabelText("Search")).toHaveValue("");
    fireEvent.change(screen.getByLabelText("Category"), {
      target: { value: "food" },
    });
    expect(router.push).toHaveBeenLastCalledWith("/transactions?category=food");
  });

  it("leaves a whitespace-only search out of the url when another filter changes", () => {
    render(<Filters {...props} current={{}} />);
    fireEvent.change(screen.getByLabelText("Search"), {
      target: { value: "   " },
    });
    fireEvent.change(screen.getByLabelText("Account"), {
      target: { value: "priya-card" },
    });
    expect(router.push).toHaveBeenLastCalledWith(
      "/transactions?account=priya-card",
    );
  });

  it("unticking under and picking all categories removes them from the url", () => {
    render(<Filters {...props} current={{ category: "food", under: "500" }} />);
    expect(screen.getByLabelText("Under ₹500")).toBeChecked();
    fireEvent.click(screen.getByLabelText("Under ₹500"));
    expect(router.push).toHaveBeenLastCalledWith("/transactions?category=food");
    fireEvent.change(screen.getByLabelText("Category"), {
      target: { value: "" },
    });
    expect(router.push).toHaveBeenLastCalledWith("/transactions?under=500");
  });

  it("shows a day filter that can be removed", () => {
    render(
      <Filters
        {...props}
        current={{ day: "2026-12-03", account: "priya-card" }}
      />,
    );
    expect(screen.getByText("3 Dec")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Remove the day filter" }),
    ).toHaveAttribute("href", "/transactions?account=priya-card");
  });
});

describe("CategoryPicker", () => {
  const swiggy = row({});

  function setup(r: TxnRow = swiggy) {
    render(<CategoryPicker row={r} categories={CATEGORIES} />);
    return screen.getByLabelText(/^Category for /) as HTMLSelectElement;
  }

  it("test category change asks about same payee and sends same_payee true for All from", async () => {
    send.mockResolvedValue({ ok: true, data: { changed: 4 } });
    const select = setup();
    expect(
      within(select).getByRole("option", { name: "Sent to people" }),
    ).toBeInTheDocument();
    fireEvent.change(select, { target: { value: "travel" } });

    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(
      within(dialog).getByText("Change the other payments from Swiggy too?"),
    ).toBeVisible();
    expect(send).not.toHaveBeenCalled();

    fireEvent.click(
      within(dialog).getByRole("button", { name: "All from Swiggy" }),
    );
    await waitFor(() => expect(router.refresh).toHaveBeenCalledTimes(1));
    expect(send).toHaveBeenCalledWith("PUT", "/transactions/1/category", {
      category: "travel",
      same_payee: true,
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("Just this one sends same_payee false", async () => {
    send.mockResolvedValue({ ok: true, data: { changed: 1 } });
    const select = setup();
    fireEvent.change(select, { target: { value: "travel" } });
    fireEvent.click(screen.getByRole("button", { name: "Just this one" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith("PUT", "/transactions/1/category", {
      category: "travel",
      same_payee: false,
    });
  });

  it("shows the row's new category when the refreshed row changes", () => {
    const { rerender } = render(
      <CategoryPicker row={swiggy} categories={CATEGORIES} />,
    );
    const select = screen.getByLabelText(/^Category for /) as HTMLSelectElement;
    expect(select.value).toBe("food");
    rerender(
      <CategoryPicker
        row={{ ...swiggy, category: "travel" }}
        categories={CATEGORIES}
      />,
    );
    expect(select.value).toBe("travel");
  });

  it("after a change, the refreshed row decides what is shown", async () => {
    send.mockResolvedValue({ ok: true, data: { changed: 1 } });
    const { rerender } = render(
      <CategoryPicker row={swiggy} categories={CATEGORIES} />,
    );
    const select = screen.getByLabelText(/^Category for /) as HTMLSelectElement;
    fireEvent.change(select, { target: { value: "travel" } });
    fireEvent.click(screen.getByRole("button", { name: "Just this one" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(select.value).toBe("travel");
    rerender(
      <CategoryPicker
        row={{ ...swiggy, category: "salary" }}
        categories={CATEGORIES}
      />,
    );
    expect(select.value).toBe("salary");
  });

  it("goes back to the data's value when the row returns to its first category", async () => {
    send.mockResolvedValue({ ok: true, data: { changed: 1 } });
    const { rerender } = render(
      <CategoryPicker row={swiggy} categories={CATEGORIES} />,
    );
    const select = screen.getByLabelText(/^Category for /) as HTMLSelectElement;
    fireEvent.change(select, { target: { value: "travel" } });
    fireEvent.click(screen.getByRole("button", { name: "Just this one" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    rerender(
      <CategoryPicker
        row={{ ...swiggy, category: "travel" }}
        categories={CATEGORIES}
      />,
    );
    expect(select.value).toBe("travel");
    // Another payment from the same payee is changed back: this row's data is food again.
    rerender(
      <CategoryPicker
        row={{ ...swiggy, category: "food" }}
        categories={CATEGORIES}
      />,
    );
    expect(select.value).toBe("food");
  });

  it("Esc cancels, keeps the old value and returns focus to the picker", () => {
    const select = setup();
    fireEvent.change(select, { target: { value: "travel" } });
    const dialog = screen.getByRole("dialog");
    expect(dialog.contains(document.activeElement)).toBe(true);
    // false: the Escape is marked as handled, so the open chat panel leaves it alone.
    expect(fireEvent.keyDown(dialog, { key: "Escape" })).toBe(false);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(send).not.toHaveBeenCalled();
    expect(select.value).toBe("food");
    expect(document.activeElement).toBe(select);
  });

  it("test 422 shows message and keeps old value", async () => {
    const detail = "That category is only for money coming in.";
    send.mockResolvedValue({ ok: false, status: 422, detail });
    const select = setup();
    fireEvent.change(select, { target: { value: "salary" } });
    fireEvent.click(screen.getByRole("button", { name: "Just this one" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(detail);
    expect(select.value).toBe("food");
    expect(router.refresh).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("does not send twice while a change is in flight", async () => {
    let finish: (value: unknown) => void = () => {};
    send.mockReturnValue(new Promise((resolve) => (finish = resolve)));
    const select = setup();
    fireEvent.change(select, { target: { value: "travel" } });
    const button = screen.getByRole("button", { name: "Just this one" });
    fireEvent.click(button);
    fireEvent.click(button);
    expect(send).toHaveBeenCalledTimes(1);
    await act(async () => finish({ ok: true, data: { changed: 1 } }));
  });

  it("names the narration when a payment has no payee name", () => {
    const select = setup(row({ payee_name: null, narration: "ATM WDL" }));
    fireEvent.change(select, { target: { value: "travel" } });
    expect(
      screen.getByRole("button", { name: "All from ATM WDL" }),
    ).toBeInTheDocument();
  });
});

describe("MarkLent", () => {
  const transfer = row({
    id: 3,
    amount_rupees: "1200.00",
    payee_name: "Rohan",
    category: "person_transfer",
  });

  it("test mark lent only on person transfers", () => {
    render(
      <TxnTable
        rows={[
          row({}),
          row({
            id: 2,
            direction: "credit",
            category: "person_transfer",
            payee_name: "Asha",
          }),
          transfer,
        ]}
        categories={CATEGORIES}
      />,
    );
    // Only the debit to a person gets the buttons.
    expect(screen.getAllByRole("button", { name: "Lent" })).toHaveLength(1);
    expect(screen.getAllByRole("button", { name: "Split" })).toHaveLength(1);
  });

  it("Lent posts the whole transfer to /ious", async () => {
    send.mockResolvedValue({ ok: true, data: {} });
    render(<MarkLent row={transfer} />);
    fireEvent.click(screen.getByRole("button", { name: "Lent" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith("POST", "/ious", {
      txn_id: 3,
      kind: "lent",
      person: "Rohan",
    });
    expect(
      screen.queryByRole("button", { name: "Lent" }),
    ).not.toBeInTheDocument();
    expect(screen.getByText("Marked as lent")).toBeInTheDocument();
  });

  it("Split asks for the amount as rupee text and sends it as text", async () => {
    send.mockResolvedValue({ ok: true, data: {} });
    render(<MarkLent row={transfer} />);
    fireEvent.click(screen.getByRole("button", { name: "Split" }));
    const input = screen.getByLabelText("Amount owed to you");

    fireEvent.change(input, { target: { value: "abc" } });
    fireEvent.click(screen.getByRole("button", { name: "Save split" }));
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Use rupees like 600 or 600.50",
    );
    fireEvent.change(input, { target: { value: "0" } });
    fireEvent.click(screen.getByRole("button", { name: "Save split" }));
    expect(screen.getByRole("alert")).toHaveTextContent("above 0");
    expect(send).not.toHaveBeenCalled();

    fireEvent.change(input, { target: { value: "600.50" } });
    fireEvent.click(screen.getByRole("button", { name: "Save split" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith("POST", "/ious", {
      txn_id: 3,
      kind: "split",
      person: "Rohan",
      owed_rupees: "600.50",
    });
  });

  it("starts the name from the payee and sends an edited name", async () => {
    send.mockResolvedValue({ ok: true, data: {} });
    render(<MarkLent row={transfer} />);
    const who = screen.getByLabelText("Who?");
    expect(who).toHaveValue("Rohan");
    fireEvent.change(who, { target: { value: "  Rohan   Mehta " } });
    fireEvent.click(screen.getByRole("button", { name: "Lent" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith("POST", "/ious", {
      txn_id: 3,
      kind: "lent",
      person: "Rohan Mehta",
    });
  });

  it("starts from the narration when there is no payee name", () => {
    render(
      <MarkLent
        row={{ ...transfer, payee_name: null, narration: "UPI/ROHAN M" }}
      />,
    );
    expect(screen.getByLabelText("Who?")).toHaveValue("UPI/ROHAN M");
  });

  it("blocks an empty or too long name with a message", () => {
    render(<MarkLent row={transfer} />);
    const who = screen.getByLabelText("Who?");
    fireEvent.change(who, { target: { value: "   " } });
    fireEvent.click(screen.getByRole("button", { name: "Lent" }));
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Give the person's name, up to 40",
    );
    fireEvent.change(who, { target: { value: "x".repeat(41) } });
    fireEvent.click(screen.getByRole("button", { name: "Lent" }));
    expect(screen.getByRole("alert")).toHaveTextContent("up to 40 characters");
    expect(send).not.toHaveBeenCalled();
  });

  it("shows the API's words when it says no", async () => {
    send.mockResolvedValue({
      ok: false,
      status: 409,
      detail: "this transfer is already marked",
    });
    render(<MarkLent row={transfer} />);
    fireEvent.click(screen.getByRole("button", { name: "Lent" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "already marked",
    );
    expect(router.refresh).not.toHaveBeenCalled();
  });
});

describe("TxnTable", () => {
  it("shows date, payee or narration, account, category and amount; credits in teal with +", () => {
    render(<TxnTable rows={ROWS} categories={CATEGORIES} />);
    expect(screen.getAllByText("3 Dec")).toHaveLength(2);
    expect(screen.getByText("Swiggy")).toBeInTheDocument();
    expect(screen.getByText("SALARY ACME")).toBeInTheDocument();
    expect(screen.getAllByText("priya-savings").length).toBeGreaterThan(0);
    expect(screen.getByText("₹486.50")).toBeInTheDocument();
    const credit = screen.getByText("+₹85,000");
    expect(credit.className).toContain("credit");
    expect(screen.getByText("₹486.50").className).not.toContain("credit");
  });
});

describe("TransactionsPage", () => {
  function serve(txns: unknown, meta: unknown = { ok: true, data: META }) {
    get.mockImplementation(async (path: string) =>
      path === "/meta" ? meta : path.startsWith("/transactions") ? txns : null,
    );
  }
  const ok = (data: TxnPage) => ({ ok: true, data });

  async function renderPage(query: Record<string, string | string[]> = {}) {
    render(await TransactionsPage({ searchParams: Promise.resolve(query) }));
  }

  it("asks the API with the filters from the url", async () => {
    serve(ok(page(ROWS)));
    await renderPage({
      month: "2026-11",
      category: "food",
      account: "priya-card",
      q: "swiggy",
      under: "500",
      page: "2",
    });
    expect(get).toHaveBeenCalledWith(
      "/transactions?month=2026-11&account=priya-card&category=food&q=swiggy&under=500&page=2",
    );
    expect(screen.getByLabelText("Under ₹500")).toBeChecked();
  });

  it("passes ?day= on and shows it as a filter", async () => {
    serve(ok(page([ROWS[0]])));
    await renderPage({ day: "2026-12-03" });
    expect(get).toHaveBeenCalledWith("/transactions?day=2026-12-03");
    expect(
      screen.getByRole("link", { name: "Remove the day filter" }),
    ).toBeInTheDocument();
  });

  it("ignores bad month, page, under, day and unknown category or account", async () => {
    serve(ok(page(ROWS)));
    await renderPage({
      month: "2026-13",
      page: "abc",
      under: "-5",
      day: "2026-02-31",
      category: "nonsense",
      account: "nobody",
    });
    expect(get).toHaveBeenCalledWith("/transactions");
    expect(screen.getByText("Swiggy")).toBeInTheDocument();
  });

  it("shows paging links with the filters kept", async () => {
    serve(ok(page(ROWS, { total: 120, page: 2 })));
    await renderPage({ category: "food", page: "2" });
    expect(screen.getByRole("link", { name: "Previous page" })).toHaveAttribute(
      "href",
      "/transactions?category=food",
    );
    expect(screen.getByRole("link", { name: "Next page" })).toHaveAttribute(
      "href",
      "/transactions?category=food&page=3",
    );
    expect(screen.getByText("Page 2 of 3")).toBeInTheDocument();
  });

  it("no rows: says nothing matches", async () => {
    serve(ok(page([], { total: 0 })));
    await renderPage();
    expect(
      screen.getByText("No payments match these filters."),
    ).toBeInTheDocument();
  });

  it("no statements: the upload message, and no list call", async () => {
    serve(null, { ok: true, data: { ...META, has_data: false } });
    await renderPage();
    expect(
      screen.getByText("Upload your first statement to see your payments."),
    ).toBeInTheDocument();
    expect(get).not.toHaveBeenCalledWith(
      expect.stringContaining("/transactions"),
    );
  });

  it("the server being down is one plain line", async () => {
    serve({
      ok: false,
      status: 0,
      detail: "Can't reach Paisa Pilot's server right now.",
    });
    await renderPage();
    expect(
      screen.getByText("Can't reach Paisa Pilot's server right now."),
    ).toBeInTheDocument();
  });
});
