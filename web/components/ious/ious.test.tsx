import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import WhoOwesMePage from "@/app/who-owes-me/page";
import type { IouCandidate, IousReport, IouStatus } from "@/lib/types";
import { Candidates } from "./Candidates";
import { IouList } from "./IouList";

const router = vi.hoisted(() => ({ push: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({
  useRouter: () => router,
  usePathname: () => "/who-owes-me",
}));

const send = vi.hoisted(() => vi.fn());
const read = vi.hoisted(() => vi.fn());
vi.mock("@/lib/client", () => ({ apiSend: send, apiRead: read }));

const get = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ apiGet: get }));

const ROHAN: IouStatus = {
  iou: { id: 4, txn_id: 90, kind: "lent", owed_rupees: "5000.00", person: "Rohan", note: null },
  lent_on: "2026-11-20",
  account: "priya-savings",
  counterparty: "ROHAN M",
  repaid_rupees: "1000.00",
  outstanding_rupees: "4000.00",
  repayments: [{ txn_id: 95, txn_date: "2026-12-01", amount_rupees: "1000.00" }],
  suggestions: [
    {
      txn_id: 99,
      txn_date: "2026-12-10",
      account: "priya-savings",
      credit_rupees: "2500.50",
      unused_rupees: "2500.50",
      key: "iou:4:99",
    },
  ],
};

const CANDIDATE: IouCandidate = {
  txn_id: 120,
  txn_date: "2026-12-05",
  account: "priya-savings",
  counterparty: "Meera",
  amount_rupees: "1200.00",
};

beforeEach(() => {
  vi.clearAllMocks();
});

describe("IouList", () => {
  it("shows the person, what they owe, repayments and what is outstanding", () => {
    render(<IouList ious={[ROHAN]} />);
    const item = screen.getByRole("listitem", { name: "Rohan" });
    expect(within(item).getByText("Rohan")).toBeInTheDocument();
    expect(within(item).getByText("₹5,000")).toBeInTheDocument();
    expect(within(item).getAllByText("₹1,000").length).toBeGreaterThan(0);
    expect(within(item).getByText("₹4,000")).toBeInTheDocument();
    expect(within(item).getByText(/1 Dec/)).toBeInTheDocument();
  });

  it("test confirm repayment posts", async () => {
    send.mockResolvedValue({ ok: true, data: {} });
    render(<IouList ious={[ROHAN]} />);
    expect(screen.getByText("₹2,500.50")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith("POST", "/ious/4/repayments", { txn_id: 99 });
  });

  it("does not send twice while one is on its way", async () => {
    let finish: (v: unknown) => void = () => {};
    send.mockReturnValue(new Promise((resolve) => (finish = resolve)));
    render(<IouList ious={[ROHAN]} />);
    const confirm = screen.getByRole("button", { name: "Confirm" });
    fireEvent.click(confirm);
    fireEvent.click(confirm);
    expect(confirm).toBeDisabled();
    expect(screen.getByRole("button", { name: "Not this one" })).toBeDisabled();
    finish({ ok: true, data: {} });
    await waitFor(() => expect(router.refresh).toHaveBeenCalledTimes(1));
    expect(send).toHaveBeenCalledTimes(1);
  });

  it("Not this one dismisses the suggestion", async () => {
    send.mockResolvedValue({ ok: true, data: null });
    render(<IouList ious={[ROHAN]} />);
    fireEvent.click(screen.getByRole("button", { name: "Not this one" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith("POST", "/ious/4/suggestions/99/dismiss");
  });

  it("shows the API's words when it says no, and does not refresh", async () => {
    send.mockResolvedValue({ ok: false, status: 409, detail: "already confirmed for this IOU" });
    render(<IouList ious={[ROHAN]} />);
    fireEvent.click(screen.getByRole("button", { name: "Confirm" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already confirmed");
    expect(router.refresh).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Confirm" })).toBeEnabled();
  });

  it("takes back a confirmed repayment", async () => {
    send.mockResolvedValue({ ok: true, data: null });
    render(<IouList ious={[ROHAN]} />);
    fireEvent.click(screen.getByRole("button", { name: "Undo repayment of ₹1,000" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith("DELETE", "/ious/4/repayments/95");
  });

  it("asks inside the page before it stops tracking, and Esc cancels", async () => {
    send.mockResolvedValue({ ok: true, data: null });
    render(<IouList ious={[ROHAN]} />);
    const stop = screen.getByRole("button", { name: "Stop tracking Rohan" });
    fireEvent.click(stop);
    const keep = screen.getByRole("button", { name: "Keep it" });
    expect(keep).toHaveFocus();
    fireEvent.keyDown(keep, { key: "Escape" });
    expect(screen.queryByRole("button", { name: "Keep it" })).not.toBeInTheDocument();
    expect(stop).toHaveFocus();
    expect(send).not.toHaveBeenCalled();

    fireEvent.click(stop);
    fireEvent.click(screen.getByRole("button", { name: "Yes, stop" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith("DELETE", "/ious/4");
  });
});

describe("Candidates", () => {
  it("lists transfers to people with Lent and Split, named by the counterparty", async () => {
    send.mockResolvedValue({ ok: true, data: {} });
    render(<Candidates candidates={[CANDIDATE]} />);
    expect(screen.getByText("₹1,200")).toBeInTheDocument();
    expect(screen.getByLabelText("Who?")).toHaveValue("Meera");
    expect(screen.getByRole("button", { name: "Split" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Lent" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith("POST", "/ious", {
      txn_id: 120,
      kind: "lent",
      person: "Meera",
    });
  });

  it("shows nothing when there are no candidates", () => {
    const { container } = render(<Candidates candidates={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("WhoOwesMePage", () => {
  const report: IousReport = { ious: [ROHAN], owed_rupees: "4000.00" };

  it("shows the total owed, the IOUs and the candidates", async () => {
    get.mockImplementation(async (path: string) =>
      path === "/ious" ? { ok: true, data: report } : { ok: true, data: [CANDIDATE] },
    );
    render(await WhoOwesMePage());
    expect(screen.getByRole("heading", { name: "Who owes me" })).toBeInTheDocument();
    expect(screen.getByRole("listitem", { name: "Rohan" })).toBeInTheDocument();
    expect(screen.getByLabelText("Who?")).toHaveValue("Meera");
    expect(screen.getByText("₹4,000", { selector: "[data-total]" })).toBeInTheDocument();
  });

  it("says so when nobody owes anything", async () => {
    get.mockImplementation(async (path: string) =>
      path === "/ious"
        ? { ok: true, data: { ious: [], owed_rupees: "0.00" } }
        : { ok: true, data: [] },
    );
    render(await WhoOwesMePage());
    expect(screen.getByText("Nobody owes you anything right now.")).toBeInTheDocument();
  });

  it("shows a notice when the API is down", async () => {
    get.mockResolvedValue({
      ok: false,
      status: 0,
      detail: "Can't reach Paisa Pilot's server right now.",
    });
    render(await WhoOwesMePage());
    expect(screen.getByRole("status")).toHaveTextContent("Can't reach");
  });
});
