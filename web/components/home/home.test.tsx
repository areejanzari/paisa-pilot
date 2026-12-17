import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import HomePage from "@/app/page";
import type { ApiResult } from "@/lib/api";
import { SERVER_DOWN } from "@/lib/result";
import type {
  AccountCoverage,
  CalendarDay,
  CategoryLine,
  DayEvent,
  EmergencyCover,
  Forecast,
  IousReport,
  Meta,
  MonthCalendar,
  OddCharge,
  RecurringReport,
  SpendingMonth,
  TxnPage,
} from "@/lib/types";
import { Calendar } from "./Calendar";
import { CoverageWarning } from "./CoverageWarning";
import { DayList } from "./DayList";
import { MonthSoFar } from "./MonthSoFar";
import { OddCharges } from "./OddCharges";
import { UntilSalary } from "./UntilSalary";

const router = vi.hoisted(() => ({ push: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router, usePathname: () => "/" }));

const send = vi.hoisted(() => vi.fn());
vi.mock("@/lib/client", () => ({ apiSend: send }));

const get = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ apiGet: get }));

// ---- fixtures, Priya-like ----

function dec(day: number): string {
  return `2026-12-${String(day).padStart(2, "0")}`;
}

function event(kind: DayEvent["kind"], label: string, amount: string, expected: boolean): DayEvent {
  return { kind, label, amount_rupees: amount, expected };
}

function days(): CalendarDay[] {
  return Array.from({ length: 31 }, (_, i) => {
    const day = i + 1;
    const covered = day <= 10;
    const result: CalendarDay = {
      day: dec(day),
      spent_rupees: covered ? (day === 3 ? "1240.00" : "500.00") : null,
      payments: covered ? (day === 3 ? 2 : 1) : 0,
      events: [],
    };
    if (day === 1) result.events.push(event("salary", "Salary", "85000.00", false));
    if (day === 15) result.events.push(event("regular", "Cult.fit", "799.00", true));
    if (day === 18) result.events.push(event("card_bill", "HDFC ••1234", "18450.00", true));
    return result;
  });
}

const CALENDAR: MonthCalendar = {
  month: "2026-12-01",
  data_to: "2026-12-10",
  today: "2026-12-14",
  complete: false,
  spent_rupees: "5740.00",
  days: days(),
};

const META: Meta = {
  mode: "demo",
  has_data: true,
  data_up_to: "2026-12-10",
  days_old: 4,
  stale: false,
  accounts: ["priya-savings"],
  categories: ["food", "salary"],
  small_purchase_limit_rupees: "500.00",
};

function expected(name: string, category: string, due: string, amount: string) {
  const account = "priya-savings";
  return { name, account, category, due_date: due, amount_rupees: amount, overdue: false };
}

const FORECAST: Forecast = {
  as_of: "2026-12-10",
  salary_date: "2027-01-01",
  salary_day_source: "history",
  balance_rupees: "126400.00",
  balances: [{ account: "priya-savings", as_of: "2026-12-10", balance_rupees: "126400.00" }],
  no_balance: [],
  expected: [
    expected("Cult.fit", "health", "2026-12-15", "799.00"),
    expected("Airtel", "bills", "2026-12-20", "1178.00"),
  ],
  expected_rupees: "1977.00",
  card_bills: [
    { card: "hdfc-regalia", due_date: "2026-12-18", total_rupees: "18450.00", paid_seen: false },
    { card: "icici-amazon-pay", due_date: "2026-12-26", total_rupees: "6210.00", paid_seen: false },
  ],
  card_bills_rupees: "24660.00",
  card_bills_tracked: true,
  forecast_rupees: "99763.00",
  stale: false,
  days_old: 4,
};

function categoryLine(category: string, pace: string, usual: string, above: boolean): CategoryLine {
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
  data_to: "2026-12-10",
  complete: false,
  fresh: true,
  accounts: ["priya-savings"],
  behind: [],
  spent_rupees: "42300.00",
  card_bills_paid_rupees: "0.00",
  has_usual: true,
  lines: [
    categoryLine("shopping", "5500.00", "5000.00", true), // 1.10
    categoryLine("food", "10200.00", "7500.00", true), // 1.36
  ],
  gaps: [],
};

const COVER: EmergencyCover = {
  liquid_rupees: "126400.00",
  balances: [],
  no_balance: [],
  months_used: ["2026-11-01"],
  essential_monthly_rupees: "30000.00",
  cover_months: "4.2",
  target_months: 6,
  below_target: true,
  as_of: "2026-12-10",
  stale: false,
};

const SUBSCRIPTIONS: RecurringReport = {
  subscriptions: {
    active: [
      {
        payee_key: "debit:SPOTIFY",
        name: "Spotify",
        account: "priya-savings",
        category: "entertainment",
        cadence: "monthly",
        charges: 12,
        first_date: "2026-01-12",
        last_date: "2026-12-12",
        median_rupees: "119.00",
        latest_rupees: "139.00",
        monthly_rupees: "139.00",
        usual_day: 12,
        next_date: "2027-01-12",
        active: true,
        price_rise: { previous_rupees: "119.00", latest_rupees: "139.00", since: "2026-12-12" },
      },
    ],
    monthly_total_rupees: "2140.00",
    price_rises: 1,
  },
  recurring: [],
};

const IOUS: IousReport = {
  ious: [
    {
      iou: { id: 1, txn_id: 10, kind: "lent", owed_rupees: "2000.00", person: "Rahul", note: null },
      lent_on: "2026-11-02",
      account: "priya-savings",
      counterparty: "RAHUL",
      repaid_rupees: "0.00",
      outstanding_rupees: "2000.00",
      repayments: [],
      suggestions: [],
    },
  ],
  owed_rupees: "2000.00",
};

const ODD: OddCharge[] = [
  {
    key: "k1",
    kind: "duplicate",
    account: "priya-savings",
    txn_date: "2026-12-06",
    name: "Swiggy",
    amount_rupees: "1486.00",
    reference_rupees: "1486.00",
    txn_id: 7,
  },
];

const COVERAGE: AccountCoverage[] = [
  {
    account: "priya-savings",
    first_day: "2026-01-01",
    last_day: "2026-12-10",
    gaps: [],
    days_old: 4,
    stale: false,
  },
];

const TXNS: TxnPage = {
  rows: [
    {
      id: 1,
      txn_date: "2026-12-03",
      account: "priya-savings",
      direction: "debit",
      amount_rupees: "940.00",
      narration: "UPI/DR/1/ZOMATO",
      payee_name: "Zomato",
      category: "food",
      category_source: "llm",
    },
    {
      id: 2,
      txn_date: "2026-12-03",
      account: "priya-savings",
      direction: "debit",
      amount_rupees: "300.00",
      narration: "UPI/DR/2/UBER",
      payee_name: null,
      category: "travel",
      category_source: "llm",
    },
  ],
  total: 2,
  page: 1,
  page_size: 100,
};

function ok<T>(data: T): ApiResult<T> {
  return { ok: true, data };
}

/** apiGet answers from this table; anything not listed is a 404. */
let routes: Record<string, ApiResult<unknown>>;

function allRoutes(): Record<string, ApiResult<unknown>> {
  return {
    "/meta": ok(META),
    "/insights/calendar/2026-12": ok(CALENDAR),
    "/insights/forecast": ok(FORECAST),
    "/insights/spending": ok(SPENDING),
    "/insights/emergency-cover": ok(COVER),
    "/insights/subscriptions": ok(SUBSCRIPTIONS),
    "/ious": ok(IOUS),
    "/insights/odd-charges": ok(ODD),
    "/insights/coverage": ok(COVERAGE),
    "/transactions?day=2026-12-03&page_size=100": ok(TXNS),
  };
}

async function renderPage(query: Record<string, string> = {}) {
  render(await HomePage({ searchParams: Promise.resolve(query) }));
}

function dayCell(name: RegExp): HTMLElement {
  return screen.getByRole("button", { name });
}

beforeEach(() => {
  router.push.mockReset();
  router.refresh.mockReset();
  send.mockReset();
  routes = allRoutes();
  get.mockReset();
  get.mockImplementation(
    async (path: string) => routes[path] ?? { ok: false, status: 404, detail: "not found" },
  );
});

// ---- Calendar ----

describe("Calendar", () => {
  it("test blank after data_to", () => {
    render(<Calendar calendar={CALENDAR} selected={null} flags={{}} />);
    expect(dayCell(/^3 December/)).toHaveTextContent("₹1,240");
    expect(dayCell(/^3 December/)).toHaveAccessibleName("3 December: ₹1,240 spent, 2 payments");
    expect(dayCell(/^11 December/).textContent).not.toMatch(/₹/);
    expect(dayCell(/^20 December/).textContent).not.toMatch(/₹/);
  });

  it("test chips on their days", () => {
    render(<Calendar calendar={CALENDAR} selected={null} flags={{}} />);
    expect(within(dayCell(/^18 December/)).getByText(/HDFC ••1234/)).toHaveClass("due");
    expect(within(dayCell(/^1 December/)).getByText(/Salary/)).toHaveClass("ok");
    expect(within(dayCell(/^15 December/)).getByText(/Cult\.fit/)).toHaveClass("muted");
    expect(dayCell(/^18 December/)).toHaveAccessibleName(
      "18 December: HDFC ••1234 bill ₹18,450 due",
    );
  });

  it("keeps chip words in the day's label, with the chips grouped for the phone markers", () => {
    const flags = { "2026-12-06": "Charged twice" };
    render(<Calendar calendar={CALENDAR} selected={null} flags={flags} />);
    const cell = dayCell(/^15 December/);
    expect(cell).toHaveAccessibleName("15 December: Cult.fit ₹799 expected");
    expect(within(cell).getByText(/Cult\.fit/).parentElement).toHaveClass("marks");
    // The phone hides the amount and the words; the button's label still says everything.
    expect(within(dayCell(/^3 December/)).getByText("₹1,240")).toHaveClass("amt");
    expect(within(dayCell(/^6 December/)).getByText("Charged twice")).toHaveClass("word");
    expect(within(dayCell(/^11 December/)).getByText("No data yet")).toHaveClass("word");
  });

  it("starts the week on Monday and puts 1 December 2026 on a Tuesday", () => {
    render(<Calendar calendar={CALENDAR} selected={null} flags={{}} />);
    const heads = screen.getAllByRole("columnheader").map((th) => th.textContent);
    expect(heads).toEqual(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]);
    const firstRow = screen.getAllByRole("row")[1];
    const cells = within(firstRow).getAllByRole("cell");
    expect(within(cells[1]).getByRole("button")).toHaveAccessibleName(/^1 December/);
  });

  it("rings today and marks the chosen day", () => {
    render(<Calendar calendar={CALENDAR} selected="2026-12-03" flags={{}} />);
    expect(dayCell(/^14 December/).className).toMatch(/today/);
    expect(dayCell(/^14 December/)).toHaveAttribute("aria-current", "date");
    expect(dayCell(/^3 December/)).toHaveAttribute("aria-pressed", "true");
  });

  it("writes Today in today's cell even when today has spending", () => {
    const days = CALENDAR.days.map((d) =>
      d.day === "2026-12-14" ? { ...d, spent_rupees: "640.00", payments: 1 } : d,
    );
    const calendar = { ...CALENDAR, data_to: "2026-12-14", days };
    render(<Calendar calendar={calendar} selected="2026-12-14" flags={{}} />);
    const cell = dayCell(/^14 December/);
    expect(cell).toHaveTextContent("₹640");
    expect(within(cell).getByText("Today")).toHaveClass("todayWord");
    // The day number carries the mark the phone shows (an underline), not colour alone.
    expect(within(cell).getByText("14")).toHaveClass("todayNum");
    // Picked and today at once: both marks stay.
    expect(cell.className).toMatch(/\btoday\b/);
    expect(cell.className).toMatch(/\bsel\b/);
  });

  it("flags a day with an odd charge", () => {
    const flags = { "2026-12-06": "Charged twice" };
    render(<Calendar calendar={CALENDAR} selected={null} flags={flags} />);
    expect(dayCell(/^6 December/)).toHaveTextContent("Charged twice");
    expect(dayCell(/^6 December/).className).toMatch(/flag/);
  });

  it("opens a day's list when the day is clicked", () => {
    render(<Calendar calendar={CALENDAR} selected={null} flags={{}} />);
    fireEvent.click(dayCell(/^3 December/));
    expect(router.push).toHaveBeenCalledWith("/?month=2026-12&day=2026-12-03", { scroll: false });
  });
});

// ---- the day list ----

describe("DayList", () => {
  it("lists the day's payments", () => {
    const day = CALENDAR.days[2];
    render(<DayList day={day} today="2026-12-14" dataTo="2026-12-10" txns={ok(TXNS)} />);
    expect(screen.getByText("Thursday, 3 Dec")).toBeInTheDocument();
    expect(screen.getByText("Zomato")).toBeInTheDocument();
    expect(screen.getByText("₹940")).toBeInTheDocument();
    expect(screen.getByText("UPI/DR/2/UBER")).toBeInTheDocument();
  });

  it("names each payment's category in plain words", () => {
    const [first, second] = TXNS.rows;
    const rows = [
      { ...first, category: "emi" },
      { ...second, category: "card_payment" },
      { ...second, id: 3, category: null },
    ];
    const day = CALENDAR.days[2];
    render(
      <DayList day={day} today="2026-12-14" dataTo="2026-12-10" txns={ok({ ...TXNS, rows })} />,
    );
    expect(screen.getByText("Loan EMI")).toBeInTheDocument();
    expect(screen.getByText("Card bills paid")).toBeInTheDocument();
    expect(screen.getByText("Not sorted yet")).toBeInTheDocument();
    expect(screen.queryByText(/^Emi$|^Card payment$/)).not.toBeInTheDocument();
  });

  it("shows a bill due on a later day", () => {
    render(<DayList day={CALENDAR.days[17]} today="2026-12-14" dataTo="2026-12-10" txns={null} />);
    expect(screen.getByText("Friday, 18 Dec · in 4 days")).toBeInTheDocument();
    expect(screen.getByText(/HDFC ••1234/)).toBeInTheDocument();
    expect(screen.getByText("₹18,450")).toBeInTheDocument();
  });
});

// ---- side cards ----

describe("UntilSalary", () => {
  it("lists every part of the forecast", () => {
    render(<UntilSalary forecast={FORECAST} />);
    expect(screen.getByRole("heading", { name: "Until salary on 1 Jan" })).toBeInTheDocument();
    expect(screen.getByRole("rowheader", { name: "Savings on 10 Dec" })).toBeInTheDocument();
    expect(screen.getByText("₹1,26,400")).toBeInTheDocument();
    expect(screen.getByRole("rowheader", { name: "Two card bills" })).toBeInTheDocument();
    expect(screen.getByText("−₹24,660")).toBeInTheDocument();
    expect(screen.getByRole("rowheader", { name: "Two regular payments" })).toBeInTheDocument();
    expect(screen.getByText("−₹1,977")).toBeInTheDocument();
    expect(screen.getByRole("rowheader", { name: "Left on 31 Dec" })).toBeInTheDocument();
    expect(screen.getByText("₹99,763")).toBeInTheDocument();
    expect(screen.queryByText(/days old/)).not.toBeInTheDocument();
  });

  it("says when the balance is old", () => {
    render(<UntilSalary forecast={{ ...FORECAST, stale: true, days_old: 30 }} />);
    expect(screen.getByText(/30 days old/)).toBeInTheDocument();
  });
});

describe("MonthSoFar", () => {
  it("test fastest category", () => {
    render(<MonthSoFar spending={SPENDING} />);
    expect(screen.getByText("December so far")).toBeInTheDocument();
    expect(screen.getByText("₹42,300")).toBeInTheDocument();
    expect(screen.getByText(/Food on pace for/)).toHaveTextContent(
      "Food on pace for ₹10,200, above your usual ₹7,500.",
    );
    expect(screen.queryByText(/Shopping/)).not.toBeInTheDocument();
  });

  it("names the fastest category in plain words", () => {
    const lines = [categoryLine("person_transfer", "9000.00", "3000.00", true)];
    render(<MonthSoFar spending={{ ...SPENDING, lines }} />);
    expect(screen.getByText(/on pace for/)).toHaveTextContent(/^Sent to people on pace for/);
  });
});

describe("OddCharges", () => {
  it("test dismiss posts and refreshes", async () => {
    send.mockResolvedValue({ ok: true, data: null });
    render(<OddCharges charges={ODD} />);
    expect(screen.getByText("Charged twice")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Dismiss/ }));
    expect(send).toHaveBeenCalledWith("POST", "/insights/odd-charges/k1/dismiss");
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
  });

  it("keeps a dismiss from being sent twice", async () => {
    let answer: (value: ApiResult<null>) => void = () => {};
    send.mockReturnValue(new Promise((resolve) => (answer = resolve)));
    const second = { ...ODD[0], key: "k2", name: "Zomato", kind: "large" as const };
    render(<OddCharges charges={[ODD[0], second]} />);
    const button = screen.getByRole("button", { name: /^Dismiss Swiggy/ });
    fireEvent.click(button);
    // While the request is out, no button can send another.
    expect(button).toBeDisabled();
    expect(screen.getByRole("button", { name: /^Dismiss Zomato/ })).toBeDisabled();
    fireEvent.click(button);
    expect(send).toHaveBeenCalledTimes(1);
    answer({ ok: true, data: null });
    // Once it worked, the row is gone for good, even before the refresh lands.
    await waitFor(() =>
      expect(screen.queryByRole("button", { name: /^Dismiss Swiggy/ })).not.toBeInTheDocument(),
    );
    expect(screen.getByRole("button", { name: /^Dismiss Zomato/ })).toBeEnabled();
    expect(router.refresh).toHaveBeenCalledTimes(1);
  });

  it("shows why a dismiss failed and does not refresh", async () => {
    send.mockResolvedValue({ ok: false, status: 0, detail: SERVER_DOWN });
    render(<OddCharges charges={ODD} />);
    fireEvent.click(screen.getByRole("button", { name: /^Dismiss/ }));
    expect(await screen.findByText(SERVER_DOWN)).toBeInTheDocument();
    expect(router.refresh).not.toHaveBeenCalled();
  });
});

describe("CoverageWarning", () => {
  it("shows nothing when no account has gaps", () => {
    const { container } = render(<CoverageWarning coverage={COVERAGE} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("names the missing stretch", () => {
    const gap = { account: "priya-savings", start: "2026-11-03", end: "2026-11-09" };
    render(<CoverageWarning coverage={[{ ...COVERAGE[0], gaps: [gap] }]} />);
    expect(screen.getByText(/priya-savings: 3 Nov to 9 Nov/)).toBeInTheDocument();
  });

  it("names an account whose statements stop too long ago", () => {
    const old: AccountCoverage = {
      account: "priya-card",
      first_day: "2026-01-01",
      last_day: "2026-11-08",
      gaps: [],
      days_old: 36,
      stale: true,
    };
    render(<CoverageWarning coverage={[COVERAGE[0], old]} />);
    expect(screen.getByRole("note")).toHaveTextContent("Some accounts have no recent statement.");
    expect(
      screen.getByText("priya-card: statements end 8 Nov, 36 days ago"),
    ).toBeInTheDocument();
    expect(screen.queryByText(/priya-savings/)).not.toBeInTheDocument();
    expect(screen.queryByText(/have no statement, so/)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Upload the missing statements" })).toHaveAttribute(
      "href",
      "/settings#upload",
    );
  });
});

// ---- the page ----

describe("Home page", () => {
  it("shows the calendar, the side column and the row of four in the mockup's order", async () => {
    await renderPage();
    expect(screen.getByRole("heading", { level: 1, name: "December 2026" })).toBeInTheDocument();
    expect(dayCell(/^3 December/)).toHaveTextContent("₹1,240");
    // Page order is what you see, at every width: calendar, then the side column (day panel,
    // until salary, odd charges), then the four cards.
    const text = document.body.textContent!;
    const order = [
      "December 2026",
      "Friday, 18 Dec · in 4 days",
      "Until salary on 1 Jan",
      "Worth a second look",
      "December so far",
      "Emergency cover",
      "Subscriptions · 1 active",
      "Owed to you",
    ].map((part) => text.indexOf(part));
    expect(order.every((at) => at >= 0)).toBe(true);
    expect([...order].sort((a, b) => a - b)).toEqual(order);

    const row = screen.getByRole("region", { name: "This month in short" });
    expect(within(row).getByText("December so far")).toBeInTheDocument();
    expect(within(row).getByText(/4\.2/)).toHaveTextContent("4.2 of 6 months");
    expect(within(row).getByText("Spotify went up from ₹119 to ₹139.")).toBeInTheDocument();
    expect(within(row).getByText("Rahul ₹2,000")).toBeInTheDocument();
    expect(within(row).queryByText(/Until salary/)).not.toBeInTheDocument();
    expect(within(row).queryByText("Worth a second look")).not.toBeInTheDocument();
  });

  it("picks the next card bill on or after today when no day is asked for", async () => {
    await renderPage();
    expect(dayCell(/^18 December/)).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("Friday, 18 Dec · in 4 days")).toBeInTheDocument();
    // A day the data does not reach has no payments to fetch.
    expect(get).not.toHaveBeenCalledWith(expect.stringMatching(/^\/transactions/));
  });

  it("picks today when no card bill is still to come this month", async () => {
    const days = CALENDAR.days.map((d) => (d.day === "2026-12-18" ? { ...d, events: [] } : d));
    routes["/insights/calendar/2026-12"] = ok({ ...CALENDAR, days });
    await renderPage();
    expect(dayCell(/^14 December/)).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("Monday, 14 Dec")).toBeInTheDocument();
  });

  it("picks no day in a month without today or a bill to come", async () => {
    const days = Array.from({ length: 30 }, (_, i) => ({
      day: `2026-11-${String(i + 1).padStart(2, "0")}`,
      spent_rupees: "100.00",
      payments: 1,
      events: [],
    }));
    routes["/insights/calendar/2026-11"] = ok({ ...CALENDAR, month: "2026-11-01", days });
    await renderPage({ month: "2026-11" });
    expect(screen.queryAllByRole("button", { pressed: true })).toHaveLength(0);
    expect(screen.queryByText(/^\w+day, \d+ Nov/)).not.toBeInTheDocument();
  });

  it("links the arrows to the months either side", async () => {
    await renderPage();
    const link = (name: string) => screen.getByRole("link", { name });
    expect(link("Previous month")).toHaveAttribute("href", "/?month=2026-11");
    expect(link("Next month")).toHaveAttribute("href", "/?month=2027-01");
  });

  it("reads the month from the address", async () => {
    routes["/insights/calendar/2026-11"] = ok({ ...CALENDAR, month: "2026-11-01", days: [] });
    await renderPage({ month: "2026-11" });
    expect(get).toHaveBeenCalledWith("/insights/calendar/2026-11");
    expect(screen.getByRole("heading", { level: 1, name: "November 2026" })).toBeInTheDocument();
  });

  it("lists the chosen day beside the calendar", async () => {
    await renderPage({ month: "2026-12", day: "2026-12-03" });
    expect(screen.getByText("Zomato")).toBeInTheDocument();
    expect(dayCell(/^3 December/)).toHaveAttribute("aria-pressed", "true");
    expect(dayCell(/^18 December/)).toHaveAttribute("aria-pressed", "false");
  });

  it("test empty state", async () => {
    routes["/meta"] = ok({ ...META, has_data: false, data_up_to: null, days_old: null });
    await renderPage();
    expect(screen.getByText("Upload your first statement to see your month.")).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "Go to Settings" });
    expect(link).toHaveAttribute("href", "/settings#upload");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("test api error notice", async () => {
    routes = { "/meta": { ok: false, status: 0, detail: SERVER_DOWN } };
    await renderPage();
    expect(screen.getByRole("status")).toHaveTextContent(SERVER_DOWN);
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("shows the API's words when the calendar fails", async () => {
    routes["/insights/calendar/2026-12"] = { ok: false, status: 500, detail: SERVER_DOWN };
    await renderPage();
    expect(screen.getByText(SERVER_DOWN)).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "December 2026" })).not.toBeInTheDocument();
  });

  it("says when no statement covers the month", async () => {
    await renderPage({ month: "2025-01" });
    expect(screen.getByText("No statements cover this month.")).toBeInTheDocument();
    const next = screen.getByRole("link", { name: "Next month" });
    expect(next).toHaveAttribute("href", "/?month=2025-02");
  });

  it("shows the coverage warning above the calendar when an account has gaps", async () => {
    const gap = { account: "priya-savings", start: "2026-11-03", end: "2026-11-09" };
    routes["/insights/coverage"] = ok([{ ...COVERAGE[0], gaps: [gap] }]);
    await renderPage();
    expect(screen.getByText(/priya-savings: 3 Nov to 9 Nov/)).toBeInTheDocument();
  });

  it("names an account whose statements stop too long ago", () => {
    const old: AccountCoverage = {
      account: "priya-card",
      first_day: "2026-01-01",
      last_day: "2026-11-08",
      gaps: [],
      days_old: 36,
      stale: true,
    };
    render(<CoverageWarning coverage={[COVERAGE[0], old]} />);
    expect(screen.getByRole("note")).toHaveTextContent("Some accounts have no recent statement.");
    expect(
      screen.getByText("priya-card: statements end 8 Nov, 36 days ago"),
    ).toBeInTheDocument();
    expect(screen.queryByText(/priya-savings/)).not.toBeInTheDocument();
    expect(screen.queryByText(/have no statement, so/)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Upload the missing statements" })).toHaveAttribute(
      "href",
      "/settings#upload",
    );
  });
});
