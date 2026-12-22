import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import InsightsPage from "@/app/insights/page";
import type { ApiResult } from "@/lib/api";
import { SERVER_DOWN } from "@/lib/result";
import type {
  CategoryLine,
  Meta,
  MonthlySummaryReply,
  Paragraph,
  RecurringReport,
  Recurring,
  SpendingMonth,
  SummaryLine,
  Trend,
  TrendMonth,
} from "@/lib/types";
import { BiggestTable } from "./BiggestTable";
import { CategoryVsUsual } from "./CategoryVsUsual";
import { Headline } from "./Headline";
import { MonthParagraph } from "./MonthParagraph";
import { MonthPicker } from "./MonthPicker";

const get = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ apiGet: get }));

const read = vi.hoisted(() => vi.fn());
vi.mock("@/lib/client", () => ({ apiRead: read }));

// ---- fixtures, Priya-like ----

function trendMonth(
  month: string,
  rate: string | null,
  lines: [string, string][],
  complete = true,
): TrendMonth {
  return {
    month,
    complete,
    data_to: month.replace(/-01$/, complete ? "-28" : "-12"),
    income_rupees: "95000.00",
    spending_rupees: "61200.00",
    kept_rupees: "33800.00",
    savings_rate_pct: rate,
    lines: lines.map(([category, total_rupees]) => ({ category, total_rupees })),
  };
}

const OCT = trendMonth("2026-10-01", "28", [
  ["rent", "22000.00"],
  ["food", "7650.00"],
]);
const NOV = trendMonth("2026-11-01", "36", [
  ["rent", "22000.00"],
  ["food", "7500.00"],
  ["shopping", "6300.00"],
]);
const DEC = trendMonth(
  "2026-12-01",
  "48.2",
  [
    ["rent", "22000.00"],
    ["food", "3470.00"],
  ],
  false,
);
const TREND: Trend = { months: [OCT, NOV, DEC] };

function line(category: string, pace: string, usual: string | null, above: boolean): CategoryLine {
  return {
    category,
    spent_rupees: "3000.00",
    pace_rupees: pace,
    usual_rupees: usual,
    budget_rupees: null,
    budget_left_rupees: null,
    above_usual: above,
    over_budget: null,
    nudge_ready: false,
  };
}

const SPENDING: SpendingMonth = {
  month: "2026-12-01",
  data_to: "2026-12-12",
  complete: false,
  fresh: true,
  accounts: ["priya-savings"],
  behind: [],
  spent_rupees: "42300.00",
  card_bills_paid_rupees: "0.00",
  has_usual: true,
  lines: [
    line("rent", "56833.33", "22000.00", true), // once a month: never the fastest
    line("shopping", "5500.00", "5000.00", true), // 1.10
    line("food", "10230.00", "7500.00", true), // 1.36: the fastest
  ],
  gaps: [],
};

function summaryLine(category: string, total: string, counted: boolean): SummaryLine {
  return {
    category,
    transactions: 1,
    total_rupees: total,
    counted,
    usual_rupees: null,
    budget_rupees: null,
  };
}

function summary(month: string, paragraph: Paragraph, leaks: number): MonthlySummaryReply {
  return {
    month,
    data_to: month.replace(/-01$/, "-30"),
    complete: true,
    accounts: ["priya-savings"],
    behind: [],
    debits_rupees: "66200.00",
    income_rupees: "95000.00",
    spending_rupees: "61200.00",
    card_bills_paid_rupees: "0.00",
    needs_rupees: "45260.00",
    wants_rupees: "15940.00",
    recurring_rupees: "32660.00",
    one_off_rupees: "28540.00",
    savings_rate_pct: "36",
    lines: [
      summaryLine("rent", "22000.00", true),
      summaryLine("investment", "5000.00", false), // not spending: never ranked
      summaryLine("food", "7500.00", true),
      summaryLine("emi", "8450.00", true),
      summaryLine("card_payment", "20091.00", true),
    ],
    merchants: [],
    biggest: [
      { txn_date: "2026-11-01", merchant: "Rent", category: "rent", amount_rupees: "22000.00" },
      { txn_date: "2026-11-14", merchant: "Croma", category: "shopping", amount_rupees: "3890.00" },
    ],
    small_leaks: {
      limit_rupees: "500.00",
      transactions: leaks,
      total_rupees: "6840.00",
      share_pct: 10,
      flagged: true,
    },
    gaps: [],
    paragraph,
  };
}

const CHECKED: Paragraph = { text: "November was calmer than October.", status: "checked" };
const NOT_ASKED: Paragraph = { text: null, status: "not_requested" };

function subscription(name: string, monthly: string, rise: Recurring["price_rise"]): Recurring {
  return {
    payee_key: `debit:${name}`,
    name,
    account: "priya-savings",
    category: "entertainment",
    cadence: "monthly",
    charges: 12,
    first_date: "2026-01-12",
    last_date: "2026-12-12",
    median_rupees: monthly,
    latest_rupees: monthly,
    monthly_rupees: monthly,
    usual_day: 12,
    next_date: "2027-01-12",
    active: true,
    price_rise: rise,
  };
}

const SUBSCRIPTIONS: RecurringReport = {
  subscriptions: {
    // The API's order: biggest a month first (recurring.py sorts them).
    active: [
      subscription("Netflix", "649.00", null),
      subscription("Spotify", "139.00", {
        previous_rupees: "119.00",
        latest_rupees: "139.00",
        since: "2026-11-12",
      }),
    ],
    monthly_total_rupees: "788.00",
    price_rises: 1,
  },
  recurring: [],
};

const META: Meta = {
  mode: "demo",
  has_data: true,
  data_up_to: "2026-12-12",
  days_old: 2,
  stale: false,
  accounts: ["priya-savings"],
  categories: ["food", "rent"],
  small_purchase_limit_rupees: "500.00",
};

function ok<T>(data: T): ApiResult<T> {
  return { ok: true, data };
}

let routes: Record<string, ApiResult<unknown>> = {};

function allRoutes(): Record<string, ApiResult<unknown>> {
  return {
    "/meta": ok(META),
    "/insights/trend?months=6": ok(TREND),
    "/insights/summary/2026-11": ok(summary("2026-11-01", NOT_ASKED, 38)),
    "/insights/summary/2026-11?paragraph=true": ok(summary("2026-11-01", CHECKED, 38)),
    "/insights/summary/2026-10": ok(summary("2026-10-01", NOT_ASKED, 31)),
    "/insights/spending": ok(SPENDING),
    "/insights/subscriptions": ok(SUBSCRIPTIONS),
  };
}

async function renderPage(query: Record<string, string> = {}) {
  return render(await InsightsPage({ searchParams: Promise.resolve(query) }));
}

beforeEach(() => {
  routes = allRoutes();
  get.mockReset();
  get.mockImplementation(
    async (path: string) => routes[path] ?? { ok: false, status: 404, detail: "not found" },
  );
  read.mockReset();
  read.mockImplementation(
    async (path: string) => routes[path] ?? { ok: false, status: 404, detail: "not found" },
  );
});

// ---- Headline ----

describe("Headline", () => {
  it("test headline up and down", () => {
    const { container, rerender } = render(
      <Headline month={NOV} previous={OCT} />,
    );
    expect(container.querySelector("p")).toHaveTextContent(
      "You spent ₹61,200 in November and kept ₹33,800 of your ₹95,000 income. " +
        "That's 36% saved, up from 28% in October.",
    );
    rerender(<Headline month={{ ...NOV, savings_rate_pct: "20" }} previous={OCT} />);
    expect(container.querySelector("p")).toHaveTextContent(
      "That's 20% saved, down from 28% in October.",
    );
  });

  it("says the same when the rates match, and compares as numbers, not as text", () => {
    const { container, rerender } = render(
      <Headline month={{ ...NOV, savings_rate_pct: "28.0" }} previous={OCT} />,
    );
    expect(container.querySelector("p")).toHaveTextContent(
      "That's 28.0% saved, the same as 28% in October.",
    );
    // "9.5" > "28" as text, but 9.5 is lower.
    rerender(<Headline month={{ ...NOV, savings_rate_pct: "9.5" }} previous={OCT} />);
    expect(container.querySelector("p")).toHaveTextContent("down from 28% in October.");
  });

  it("test headline without previous month has no comparison", () => {
    const { container, rerender } = render(
      <Headline month={NOV} previous={null} />,
    );
    const text = () => container.querySelector("p")!.textContent!;
    expect(text()).toMatch(/That's 36% saved\.$/);
    expect(text()).not.toMatch(/up from|down from|same as/);
    // A previous month with no rate: no comparison either.
    rerender(<Headline month={NOV} previous={{ ...OCT, savings_rate_pct: null }} />);
    expect(text()).toMatch(/That's 36% saved\.$/);
    // No rate this month: no "saved" sentence at all.
    rerender(<Headline month={{ ...NOV, savings_rate_pct: null }} previous={OCT} />);
    expect(text()).toMatch(/of your ₹95,000 income\.$/);
    expect(text()).not.toMatch(/saved/);
  });

  it("shows what it is given under the sentence", () => {
    render(
      <Headline month={NOV} previous={OCT}>
        <p>Extra words.</p>
      </Headline>,
    );
    expect(screen.getByText("Extra words.")).toBeInTheDocument();
  });
});

// ---- MonthParagraph ----

describe("MonthParagraph", () => {
  it("test paragraph only when checked", async () => {
    render(<MonthParagraph month="2026-11" />);
    expect(await screen.findByText("November was calmer than October.")).toBeInTheDocument();
    expect(read).toHaveBeenCalledWith("/insights/summary/2026-11?paragraph=true");
  });

  it("shows nothing for a paragraph that is not checked", async () => {
    for (const status of ["not_requested", "not_configured", "failed", "dropped"] as const) {
      const reply = summary("2026-11-01", { text: "Unchecked words.", status }, 38);
      routes["/insights/summary/2026-11?paragraph=true"] = ok(reply);
      read.mockClear();
      const { container, unmount } = render(<MonthParagraph month="2026-11" />);
      await act(async () => {
        await read.mock.results[0].value;
      });
      expect(container).toBeEmptyDOMElement();
      unmount();
    }
  });

  it("shows nothing when the paragraph fails to load", async () => {
    routes["/insights/summary/2026-11?paragraph=true"] = { ok: false, status: 0, detail: SERVER_DOWN };
    const { container } = render(<MonthParagraph month="2026-11" />);
    await act(async () => {
      await read.mock.results[0].value;
    });
    expect(container).toBeEmptyDOMElement();
  });
});

// ---- MonthPicker ----

describe("MonthPicker", () => {
  const MONTHS = ["2026-10-01", "2026-11-01", "2026-12-01"];

  it("links the arrows to the trend's months either side", () => {
    render(<MonthPicker months={MONTHS} current="2026-11" complete dataTo="2026-11-30" />);
    expect(screen.getByRole("heading", { level: 1, name: "November 2026" })).toBeInTheDocument();
    const link = (name: string) => screen.getByRole("link", { name });
    expect(link("Previous month")).toHaveAttribute("href", "/insights?month=2026-10");
    expect(link("Next month")).toHaveAttribute("href", "/insights?month=2026-12");
    expect(screen.getByText("Complete month")).toBeInTheDocument();
  });

  it("has no link past either end of the trend, and says how far a month goes", () => {
    render(<MonthPicker months={MONTHS} current="2026-12" complete={false} dataTo="2026-12-12" />);
    expect(screen.queryByRole("link", { name: "Next month" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Previous month" })).toBeInTheDocument();
    expect(screen.getByText("So far, up to 12 Dec")).toBeInTheDocument();
  });
});

// ---- CategoryVsUsual ----

describe("CategoryVsUsual", () => {
  it("test projection only for incomplete month", () => {
    const { container, rerender } = render(
      <CategoryVsUsual trend={TREND.months} spending={SPENDING} />,
    );
    expect(container.querySelector("path.projection")).not.toBeNull();
    expect(screen.getByRole("img", { name: "Dec pace: ₹10,230 (projected)" })).toBeInTheDocument();
    // The part month is the projection, not a point on the solid line.
    expect(screen.queryByRole("img", { name: /^Dec:/ })).not.toBeInTheDocument();
    expect(screen.getByText(/December is heading for ₹10,230/)).toBeInTheDocument();

    const done = { ...DEC, complete: true };
    rerender(
      <CategoryVsUsual trend={[OCT, NOV, done]} spending={{ ...SPENDING, complete: true }} />,
    );
    expect(container.querySelector("path.projection")).toBeNull();
    expect(screen.queryByRole("img", { name: /projected/ })).not.toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Dec: ₹3,470" })).toBeInTheDocument();
    expect(screen.queryByText(/heading for/)).not.toBeInTheDocument();
  });

  it("starts on the fastest category, with its months and usual", () => {
    render(<CategoryVsUsual trend={TREND.months} spending={SPENDING} />);
    expect(screen.getByText("Food against usual")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Category" })).toHaveValue("food");
    expect(screen.getByRole("img", { name: "Oct: ₹7,650" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Nov: ₹7,500" })).toBeInTheDocument();
    expect(screen.getByText("usual ₹7,500")).toBeInTheDocument();
    const legend = screen.getByRole("list", { name: "Legend" });
    expect(within(legend).getAllByRole("listitem").map((i) => i.textContent)).toEqual([
      "Spent",
      "Usual",
      "On pace for",
    ]);
  });

  it("switches category with the select, and shows a month without it as ₹0", () => {
    render(<CategoryVsUsual trend={TREND.months} spending={SPENDING} />);
    fireEvent.change(screen.getByRole("combobox", { name: "Category" }), {
      target: { value: "shopping" },
    });
    expect(screen.getByText("Shopping against usual")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Oct: ₹0" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Nov: ₹6,300" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Dec pace: ₹5,500 (projected)" })).toBeInTheDocument();
  });

  it("falls back to the biggest line when nothing runs fast", () => {
    const calm = { ...SPENDING, lines: SPENDING.lines.map((l) => ({ ...l, above_usual: false })) };
    render(<CategoryVsUsual trend={TREND.months} spending={calm} />);
    expect(screen.getByRole("combobox", { name: "Category" })).toHaveValue("rent");
  });

  it("names categories in plain words in the title and the picker", () => {
    const withEmi = { ...SPENDING, lines: [line("emi", "21829.17", "8450.00", false)] };
    render(<CategoryVsUsual trend={TREND.months} spending={withEmi} />);
    expect(screen.getByText("Loan EMI against usual")).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Loan EMI" })).toBeInTheDocument();
  });

  it("builds the table from rupee text", () => {
    render(<CategoryVsUsual trend={TREND.months} spending={SPENDING} />);
    fireEvent.click(screen.getByRole("button", { name: "Show as table" }));
    const grid = screen.getByRole("table");
    expect(within(grid).getByText("₹7,650")).toBeInTheDocument();
    expect(within(grid).getByText("Dec pace")).toBeInTheDocument();
    expect(within(grid).getByText("₹10,230")).toBeInTheDocument();
  });
});

// ---- BiggestTable ----

describe("BiggestTable", () => {
  it("lists the biggest payments with day, payee and amount", () => {
    render(<BiggestTable month="2026-11-01" biggest={summary("2026-11-01", NOT_ASKED, 1).biggest} />);
    expect(screen.getByRole("heading", { name: "Biggest payments in November" })).toBeInTheDocument();
    const rows = within(screen.getByRole("table")).getAllByRole("row");
    expect(rows.map((r) => r.textContent)).toEqual([
      "DatePaid toAmount",
      "1 NovRent₹22,000",
      "14 NovCroma₹3,890",
    ]);
  });
});

// ---- the page ----

describe("Insights page", () => {
  it("defaults to the newest complete month and shows every section in the mockup's order", async () => {
    await renderPage();
    expect(screen.getByRole("heading", { level: 1, name: "November 2026" })).toBeInTheDocument();
    expect(get).toHaveBeenCalledWith("/insights/summary/2026-11");
    expect(get).not.toHaveBeenCalledWith("/insights/summary/2026-11?paragraph=true");
    await screen.findByText("November was calmer than October.");
    const text = document.body.textContent!;
    const order = [
      "November 2026",
      "You spent ₹61,200 in November",
      "November was calmer than October.",
      "Spent each month",
      "Where November went",
      "Needs and wants",
      "Regular and one-off",
      "Food against usual",
      "Small buys add up",
      "Subscriptions · ₹788 a month",
      "Biggest payments in November",
    ].map((part) => text.indexOf(part));
    expect(order.every((at) => at >= 0)).toBe(true);
    expect([...order].sort((a, b) => a - b)).toEqual(order);
  });

  it("marks the chosen month in the bars and keeps the part month's rate off", async () => {
    await renderPage();
    expect(screen.getByRole("img", { name: /^Nov: ₹61,200 spent/ })).toBeInTheDocument();
    expect(screen.getByText("36% kept")).toBeInTheDocument();
    expect(screen.queryByText("48.2% kept")).not.toBeInTheDocument();
    expect(screen.getByRole("img", { name: /^Dec so far:/ })).toBeInTheDocument();
  });

  it("ranks only the counted lines", async () => {
    await renderPage();
    expect(screen.getByRole("img", { name: "Rent: ₹22,000" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Food: ₹7,500" })).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: /^Investment/ })).not.toBeInTheDocument();
  });

  it("names categories in plain words", async () => {
    await renderPage();
    expect(screen.getByRole("img", { name: "Loan EMI: ₹8,450" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Card bills paid: ₹20,091" })).toBeInTheDocument();
    expect(screen.queryByText(/^Emi$|^Card payment$/)).not.toBeInTheDocument();
  });

  it("splits needs and wants (teal, ochre), every month and one-off (blue, grey)", async () => {
    await renderPage();
    const tone = (name: string) => screen.getByRole("img", { name }).style.background;
    expect(tone("Needs: ₹45,260")).toBe("var(--bar)");
    expect(tone("Wants: ₹15,940")).toBe("var(--ochre)");
    expect(tone("Every month: ₹32,660")).toBe("var(--bar2)");
    expect(tone("One-off: ₹28,540")).toBe("var(--grey)");
    expect(screen.getByRole("img", { name: "Needs: ₹45,260" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Wants: ₹15,940" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Every month: ₹32,660" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "One-off: ₹28,540" })).toBeInTheDocument();
  });

  it("counts small buys against the month before", async () => {
    await renderPage();
    expect(get).toHaveBeenCalledWith("/insights/summary/2026-10");
    expect(screen.getByRole("img", { name: "November: 38 purchases" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "October: 31 purchases" })).toBeInTheDocument();
    const said = (pattern: RegExp) =>
      screen.getByText((_, el) => el?.tagName === "P" && pattern.test(el.textContent ?? ""));
    expect(said(/^38 small buys came to ₹6,840\. /)).toBeInTheDocument();
    expect(said(/^October for comparison: 31 small buys, ₹6,840\.$/)).toBeInTheDocument();
    expect(screen.getByText(/over your line of 10% of the month/)).toBeInTheDocument();
  });

  it("test price rise highlighted", async () => {
    await renderPage();
    const spotify = screen.getByRole("img", { name: "Spotify: ₹139" });
    const netflix = screen.getByRole("img", { name: "Netflix: ₹649" });
    expect(spotify.querySelector<HTMLElement>(".rankFill")!.style.background).toBe("var(--hi)");
    expect(netflix.querySelector<HTMLElement>(".rankFill")!.style.background).toBe("var(--bar)");
    // Kept in the API's order, biggest a month first.
    const ranked = screen.getAllByRole("img", { name: /^(Spotify|Netflix):/ });
    expect(ranked.map((el) => el.getAttribute("aria-label"))).toEqual([
      "Netflix: ₹649",
      "Spotify: ₹139",
    ]);
    expect(screen.getByText(/from ₹119 to ₹139 on 12 Nov\./)).toBeInTheDocument();
  });

  it("reads a month of the trend from the address", async () => {
    routes["/insights/summary/2026-12"] = ok(summary("2026-12-01", NOT_ASKED, 5));
    routes["/insights/summary/2026-12?paragraph=true"] = ok(summary("2026-12-01", NOT_ASKED, 5));
    await renderPage({ month: "2026-12" });
    expect(screen.getByRole("heading", { level: 1, name: "December 2026" })).toBeInTheDocument();
    expect(get).toHaveBeenCalledWith("/insights/summary/2026-12");
    await waitFor(() =>
      expect(read).toHaveBeenCalledWith("/insights/summary/2026-12?paragraph=true"),
    );
  });

  it("falls back to the default for a bad or unknown month", async () => {
    for (const month of ["2025-01", "nonsense", "2026-13"]) {
      const { unmount } = await renderPage({ month });
      expect(screen.getByRole("heading", { level: 1, name: "November 2026" })).toBeInTheDocument();
      unmount();
    }
  });

  it("says when no statement covers the month", async () => {
    delete routes["/insights/summary/2026-11"];
    await renderPage();
    expect(screen.getByText("No statements cover this month.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "November 2026" })).toBeInTheDocument();
  });

  it("shows the API's words when the summary fails", async () => {
    routes["/insights/summary/2026-11"] = { ok: false, status: 500, detail: SERVER_DOWN };
    await renderPage();
    expect(screen.getByRole("status")).toHaveTextContent(SERVER_DOWN);
  });

  it("test api error notice", async () => {
    routes = { "/meta": { ok: false, status: 0, detail: SERVER_DOWN } };
    await renderPage();
    expect(screen.getByRole("status")).toHaveTextContent(SERVER_DOWN);
  });

  it("shows a notice when the trend fails", async () => {
    routes["/insights/trend?months=6"] = { ok: false, status: 500, detail: SERVER_DOWN };
    await renderPage();
    expect(screen.getByRole("status")).toHaveTextContent(SERVER_DOWN);
  });

  it("test empty state", async () => {
    routes["/meta"] = ok({ ...META, has_data: false, data_up_to: null, days_old: null });
    await renderPage();
    expect(screen.getByText("Upload your first statement to see your insights.")).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "Go to Settings" });
    expect(link).toHaveAttribute("href", "/settings#upload");
  });

  it("still shows the month when subscriptions fail", async () => {
    routes["/insights/subscriptions"] = { ok: false, status: 500, detail: SERVER_DOWN };
    await renderPage();
    expect(screen.getByText("Biggest payments in November")).toBeInTheDocument();
    expect(screen.getByText(SERVER_DOWN)).toBeInTheDocument();
  });
});
