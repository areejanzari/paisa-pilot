import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import LoansPage from "@/app/loans/page";
import type { LoanStatus, LoansReport, PrepayComparison, Recurring } from "@/lib/types";
import { LoanForm } from "./LoanForm";
import { LoanList } from "./LoanList";
import { Prepay } from "./Prepay";
import { Proposals } from "./Proposals";

const router = vi.hoisted(() => ({ push: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({
  useRouter: () => router,
  usePathname: () => "/loans",
}));

const send = vi.hoisted(() => vi.fn());
const read = vi.hoisted(() => vi.fn());
vi.mock("@/lib/client", () => ({ apiSend: send, apiRead: read }));

const get = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ apiGet: get }));

const PROPOSAL: Recurring = {
  payee_key: "debit:ACH DR BAJAJ FINANCE",
  name: "BAJAJ FINANCE",
  account: "priya-savings",
  category: "emi",
  cadence: "monthly",
  charges: 12,
  first_date: "2026-01-10",
  last_date: "2026-12-10",
  median_rupees: "8450.00",
  latest_rupees: "8450.00",
  monthly_rupees: "8450.00",
  usual_day: 10,
  next_date: "2027-01-10",
  active: true,
  price_rise: null,
};

const LOAN: LoanStatus = {
  terms: {
    id: 3,
    payee_key: "debit:ACH DR HDFC HOME",
    lender: "HDFC Home Loans",
    kind: "home",
    purpose: "Flat",
    rate_pct: "8.5",
    outstanding_rupees: "2500000.00",
    remaining_months: 180,
    emi_rupees: "25000.00",
    as_of: "2026-12-01",
  },
  months_left: 150,
  payoff_month: "2039-06-01",
  interest_left_rupees: "1200000.00",
  check_figures: false,
};

const PREPAY: PrepayComparison = {
  prepay_rupees: "100000.00",
  loan_rate_pct: "8.5",
  interest_saved_rupees: "210000.50",
  months_saved: 14,
  loan_closed: false,
  return_rate_pct: "12",
  invest_months: 150,
  invest_value_rupees: "450000.00",
  invest_growth_rupees: "350000.00",
};

function report(over: Partial<LoansReport> = {}): LoansReport {
  return { loans: [LOAN], proposals: [PROPOSAL], ...over };
}

async function page(data: LoansReport) {
  get.mockResolvedValue({ ok: true, data });
  return render(await LoansPage());
}

function fill(label: RegExp, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

beforeEach(() => {
  send.mockReset();
  read.mockReset();
  get.mockReset();
  router.refresh.mockReset();
});

describe("Loans page", () => {
  it("test prepay shows both outcomes, no recommendation", async () => {
    read.mockResolvedValue({ ok: true, data: PREPAY });
    const { container } = render(<Prepay loan={LOAN} />);
    fill(/amount/i, "100000");
    fill(/return/i, "12");
    fireEvent.click(screen.getByRole("button", { name: "Compare" }));
    await waitFor(() => expect(screen.getByText("₹2,10,000.50")).toBeInTheDocument());
    expect(read).toHaveBeenCalledWith(
      "/loans/3/prepay?amount_rupees=100000&return_rate_pct=12",
    );
    expect(screen.getByText("₹3,50,000")).toBeInTheDocument();
    const text = container.textContent ?? "";
    expect(text).toContain("8.5%");
    expect(text).toContain("12%");
    expect(text).toContain("150 months");
    expect(text).toContain("added monthly");
    expect(text).toContain("months left on the loan");
    expect(text).not.toContain("the same every year");
    expect(text).not.toMatch(/should|better|recommend/i);
  });

  it("test prepay checks the typed numbers before asking", () => {
    render(<Prepay loan={LOAN} />);
    fill(/amount/i, "ten thousand");
    fill(/return/i, "12");
    fireEvent.click(screen.getByRole("button", { name: "Compare" }));
    expect(screen.getByRole("alert")).toHaveTextContent("use rupees like 8000 or 8000.50");
    fill(/amount/i, "5000");
    fill(/return/i, "60");
    fireEvent.click(screen.getByRole("button", { name: "Compare" }));
    expect(screen.getByRole("alert")).toHaveTextContent("use a yearly rate like 10.5, up to 50");
    expect(read).not.toHaveBeenCalled();
  });

  it("test prepay shows the API's error", async () => {
    read.mockResolvedValue({ ok: false, status: 422, detail: "that is more than you owe" });
    render(<Prepay loan={LOAN} />);
    fill(/amount/i, "99999999");
    fill(/return/i, "12");
    fireEvent.click(screen.getByRole("button", { name: "Compare" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("that is more than you owe");
  });

  it("test proposals open the loan form and save", async () => {
    send.mockResolvedValue({ ok: true, data: LOAN });
    render(<Proposals proposals={[PROPOSAL]} />);
    expect(screen.getByText("BAJAJ FINANCE")).toBeVisible();
    expect(screen.getByText(/₹8,450/)).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: /this is a loan/i }));
    fill(/lender/i, "Bajaj Finance");
    fill(/yearly interest rate/i, "10.5");
    fill(/still owed/i, "180000.50");
    fill(/months left/i, "24");
    fill(/as of/i, "2026-12-14");
    fireEvent.change(screen.getByLabelText(/kind/i), { target: { value: "personal" } });
    fireEvent.click(screen.getByRole("button", { name: "Save loan" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledTimes(1);
    expect(send).toHaveBeenCalledWith("POST", "/loans", {
      payee_key: "debit:ACH DR BAJAJ FINANCE",
      lender: "Bajaj Finance",
      kind: "personal",
      purpose: null,
      rate_pct: "10.5",
      outstanding_rupees: "180000.50",
      remaining_months: 24,
      as_of: "2026-12-14",
      emi_rupees: "8450.00",
    });
  });

  it("test loan form refuses bad numbers and sends nothing", () => {
    render(<LoanForm proposal={PROPOSAL} onClose={() => {}} />);
    fill(/yearly interest rate/i, "abc");
    fill(/still owed/i, "100");
    fill(/months left/i, "12");
    fireEvent.click(screen.getByRole("button", { name: "Save loan" }));
    expect(screen.getByRole("alert")).toHaveTextContent("use a yearly rate like 10.5, up to 50");
    fill(/yearly interest rate/i, "10");
    fill(/still owed/i, "1,00,000");
    fireEvent.click(screen.getByRole("button", { name: "Save loan" }));
    expect(screen.getByRole("alert")).toHaveTextContent("use rupees like 8000 or 8000.50");
    fill(/still owed/i, "100");
    fill(/months left/i, "0");
    fireEvent.click(screen.getByRole("button", { name: "Save loan" }));
    expect(screen.getByRole("alert")).toHaveTextContent(/months/i);
    expect(send).not.toHaveBeenCalled();
  });

  it("test loan form shows the API's error and keeps the form open", async () => {
    send.mockResolvedValue({ ok: false, status: 409, detail: "this payee already has a loan" });
    const onClose = vi.fn();
    render(<LoanForm proposal={PROPOSAL} onClose={onClose} />);
    fill(/lender/i, "Bajaj");
    fill(/yearly interest rate/i, "10");
    fill(/still owed/i, "100000");
    fill(/months left/i, "12");
    fireEvent.click(screen.getByRole("button", { name: "Save loan" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("this payee already has a loan");
    expect(onClose).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Save loan" })).not.toBeDisabled();
  });

  it("test loan form does not double submit", async () => {
    let finish: (value: unknown) => void = () => {};
    send.mockReturnValue(new Promise((resolve) => (finish = resolve)));
    render(<LoanForm proposal={PROPOSAL} onClose={() => {}} />);
    fill(/lender/i, "Bajaj");
    fill(/yearly interest rate/i, "10");
    fill(/still owed/i, "100000");
    fill(/months left/i, "12");
    const save = screen.getByRole("button", { name: "Save loan" });
    fireEvent.click(save);
    fireEvent.click(save);
    expect(save).toBeDisabled();
    expect(send).toHaveBeenCalledTimes(1);
    finish({ ok: true, data: LOAN });
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
  });

  it("test loan list shows each loan with its figures", () => {
    render(<LoanList loans={[LOAN]} />);
    expect(screen.getByText("HDFC Home Loans")).toBeVisible();
    expect(screen.getByText("₹25,00,000")).toBeVisible();
    expect(screen.getByText("₹25,000")).toBeVisible();
    expect(screen.getByText("₹12,00,000")).toBeVisible();
    expect(screen.getByText(/8\.5%/)).toBeVisible();
    expect(screen.getByText(/June 2039/)).toBeVisible();
  });

  it("test edit sends PUT with the loan's own EMI", async () => {
    send.mockResolvedValue({ ok: true, data: LOAN });
    render(<LoanList loans={[LOAN]} />);
    fireEvent.click(screen.getByRole("button", { name: /edit HDFC Home Loans/i }));
    fill(/still owed/i, "2400000");
    fireEvent.click(screen.getByRole("button", { name: "Save loan" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith(
      "PUT",
      "/loans/3",
      expect.objectContaining({
        payee_key: "debit:ACH DR HDFC HOME",
        outstanding_rupees: "2400000",
        rate_pct: "8.5",
        remaining_months: 180,
        emi_rupees: "25000.00",
      }),
    );
  });

  it("test delete asks first, inside the page", async () => {
    const confirmSpy = vi.fn();
    vi.stubGlobal("confirm", confirmSpy);
    send.mockResolvedValue({ ok: true, data: null });
    render(<LoanList loans={[LOAN]} />);
    fireEvent.click(screen.getByRole("button", { name: /delete HDFC Home Loans/i }));
    expect(send).not.toHaveBeenCalled();
    const ask = screen.getByRole("group", { name: /delete this loan/i });
    fireEvent.click(within(ask).getByRole("button", { name: "Keep it" }));
    expect(send).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: /delete HDFC Home Loans/i }));
    fireEvent.click(screen.getByRole("button", { name: "Yes, delete" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith("DELETE", "/loans/3");
    expect(confirmSpy).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });

  it("test delete error is shown", async () => {
    send.mockResolvedValue({ ok: false, status: 404, detail: "no such loan" });
    render(<LoanList loans={[LOAN]} />);
    fireEvent.click(screen.getByRole("button", { name: /delete HDFC Home Loans/i }));
    fireEvent.click(screen.getByRole("button", { name: "Yes, delete" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("no such loan");
  });

  it("test check figures warning", () => {
    render(<LoanList loans={[{ ...LOAN, check_figures: true }]} />);
    expect(screen.getByText(/check the figures/i)).toBeVisible();
  });

  it("test empty loans", async () => {
    await page(report({ loans: [], proposals: [] }));
    expect(screen.getByText("No loans yet.")).toBeVisible();
  });

  it("test proposals only still show", async () => {
    await page(report({ loans: [] }));
    expect(screen.queryByText("No loans yet.")).toBeNull();
    expect(screen.getByText("BAJAJ FINANCE")).toBeVisible();
  });

  it("test api error notice", async () => {
    get.mockResolvedValue({ ok: false, status: 0, detail: "Can't reach Paisa Pilot's server right now." });
    render(await LoansPage());
    expect(screen.getByRole("status")).toHaveTextContent("Can't reach Paisa Pilot's server right now.");
  });

  it("test editing the amount or rate clears the old result", async () => {
    read.mockResolvedValue({ ok: true, data: PREPAY });
    render(<Prepay loan={LOAN} />);
    fill(/amount/i, "100000");
    fill(/return/i, "12");
    fireEvent.click(screen.getByRole("button", { name: "Compare" }));
    await screen.findByText("₹2,10,000.50");
    fill(/amount/i, "90000");
    expect(screen.queryByText("₹2,10,000.50")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Compare" }));
    await screen.findByText("₹2,10,000.50");
    fill(/return/i, "11");
    expect(screen.queryByText("₹2,10,000.50")).toBeNull();
    expect(document.querySelector("[aria-live='polite']")).not.toBeNull();
  });

  it("test delete ask moves focus to Keep it, Escape cancels back to Delete", () => {
    render(<LoanList loans={[LOAN]} />);
    const del = screen.getByRole("button", { name: /delete HDFC Home Loans/i });
    fireEvent.click(del);
    const keep = screen.getByRole("button", { name: "Keep it" });
    expect(keep).toHaveFocus();
    // false: the Escape is marked as handled, so the open chat panel leaves it alone.
    expect(fireEvent.keyDown(keep, { key: "Escape" })).toBe(false);
    expect(screen.queryByRole("button", { name: "Keep it" })).toBeNull();
    expect(screen.getByRole("button", { name: /delete HDFC Home Loans/i })).toHaveFocus();
  });
});
