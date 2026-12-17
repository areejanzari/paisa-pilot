import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import BillsPage from "@/app/bills/page";
import type { BillStatus, BillsReply, GmailStatus as Gmail } from "@/lib/types";
import { BillList } from "./BillList";
import { CardsList } from "./CardsList";
import { CheckEmail } from "./CheckEmail";
import { GmailStatus } from "./GmailStatus";
import { GoogleSignIn } from "./GoogleSignIn";
import { UnreadEmails } from "./UnreadEmails";

const router = vi.hoisted(() => ({ push: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({
  useRouter: () => router,
  usePathname: () => "/bills",
}));

const send = vi.hoisted(() => vi.fn());
vi.mock("@/lib/client", () => ({ apiSend: send, apiRead: vi.fn() }));

const get = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ apiGet: get }));

function gmail(status: Gmail["status"], over: Partial<Gmail> = {}): Gmail {
  return {
    status,
    connected_at: null,
    last_synced_at: null,
    reconnect_by: null,
    ...over,
  };
}

function bill(over: Partial<BillStatus>): BillStatus {
  return {
    bill_id: 1,
    card: "hdfc-millennia",
    issuer: "hdfc",
    last4: "4821",
    statement_date: "2026-11-12",
    due_date: "2026-12-02",
    total_rupees: "13252.00",
    minimum_rupees: "663.00",
    status: "due",
    paid_on: null,
    paid_rupees: null,
    days_left: 3,
    ...over,
  };
}

const BILLS: BillStatus[] = [
  bill({ bill_id: 1, status: "due", days_left: 3, card: "icici-amazon-pay" }),
  bill({ bill_id: 2, status: "past_due", days_left: -4, card: "hdfc-millennia" }),
  bill({
    bill_id: 3,
    status: "paid_seen",
    days_left: -20,
    paid_on: "2026-11-29",
    paid_rupees: "13252.00",
    card: "sbi-simply",
  }),
];

function reply(over: Partial<BillsReply> = {}): BillsReply {
  return {
    gmail: gmail("demo"),
    bills: BILLS,
    unread: [
      {
        id: 7,
        sender: "statements@hdfc-cards.example",
        received_on: "2026-12-10",
        reason: "no_bill_figures",
      },
    ],
    cards: [
      {
        id: 1,
        label: "hdfc-millennia",
        issuer: "hdfc",
        last4: "4821",
        senders: ["statements@hdfc-cards.example"],
        payee_match: "HDFC",
      },
    ],
    data_up_to: "2026-12-12",
    ...over,
  };
}

async function page(data: BillsReply) {
  get.mockResolvedValue({ ok: true, data });
  const { container } = render(await BillsPage());
  return container;
}

beforeEach(() => {
  send.mockReset();
  get.mockReset();
  router.refresh.mockReset();
});

describe("Bills page", () => {
  it("test google button shows coming soon and sends nothing", async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    render(<GoogleSignIn />);
    expect(screen.queryByText("Connecting Gmail from the browser is coming soon.")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /sign in with google/i }));
    expect(screen.getByText("Connecting Gmail from the browser is coming soon.")).toBeVisible();
    expect(send).not.toHaveBeenCalled();
    expect(fetchSpy).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });

  it("test google button draws the G inline and loads nothing remote", () => {
    const { container } = render(<GoogleSignIn />);
    expect(container.querySelector("button svg")).not.toBeNull();
    expect(container.querySelector("img, script, link")).toBeNull();
    expect(container.innerHTML).not.toMatch(/https?:\/\/(?!www\.w3\.org)/);
  });

  it("test no terminal wording", async () => {
    for (const status of ["demo", "connected", "needs_reconnect", "not_connected"] as const) {
      const container = await page(reply({ gmail: gmail(status, { last_synced_at: "2026-12-10T08:00:00+00:00" }) }));
      const text = container.textContent ?? "";
      expect(text).not.toMatch(/uv run/i);
      expect(text).not.toMatch(/terminal/i);
      expect(text).not.toMatch(/command/i);
      document.body.innerHTML = "";
    }
  });

  it("test gmail status words", () => {
    const { rerender } = render(<GmailStatus gmail={gmail("demo")} />);
    expect(screen.getByText("Demo: sample bills")).toBeVisible();
    rerender(
      <GmailStatus gmail={gmail("connected", { last_synced_at: "2026-12-10T08:00:00+00:00" })} />,
    );
    expect(screen.getByText("Connected · last checked 10 Dec")).toBeVisible();
    rerender(
      <GmailStatus gmail={gmail("connected", { last_synced_at: "2026-12-11T20:00:00+00:00" })} />,
    );
    expect(screen.getByText("Connected · last checked 12 Dec")).toBeVisible();
    rerender(<GmailStatus gmail={gmail("connected")} />);
    expect(screen.getByText("Connected · not checked yet")).toBeVisible();
    rerender(<GmailStatus gmail={gmail("needs_reconnect")} />);
    expect(screen.getByText("Gmail needs reconnecting")).toBeVisible();
    rerender(<GmailStatus gmail={gmail("not_connected")} />);
    expect(screen.getByText("Gmail not connected")).toBeVisible();
  });

  it("test google button and check-now by state", async () => {
    const shown = async (status: Gmail["status"]) => {
      await page(reply({ gmail: gmail(status) }));
      const out = {
        google: screen.queryByRole("button", { name: /sign in with google/i }) !== null,
        check: screen.queryByRole("button", { name: "Check email now" }) !== null,
      };
      document.body.innerHTML = "";
      return out;
    };
    expect(await shown("demo")).toEqual({ google: true, check: true });
    expect(await shown("connected")).toEqual({ google: false, check: true });
    expect(await shown("needs_reconnect")).toEqual({ google: true, check: false });
    expect(await shown("not_connected")).toEqual({ google: true, check: false });
  });

  it("test check email now posts a sync and refreshes", async () => {
    send.mockResolvedValue({
      ok: true,
      data: { status: "ok", new_bills: 2, unread: 1, already_seen: 4 },
    });
    render(<CheckEmail />);
    const button = screen.getByRole("button", { name: "Check email now" });
    fireEvent.click(button);
    fireEvent.click(button); // no double submit
    expect(button).toBeDisabled();
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledTimes(1);
    expect(send).toHaveBeenCalledWith("POST", "/bills/sync");
    expect(screen.getByText(/2 new bills/)).toBeVisible();
    expect(button).not.toBeDisabled();
  });

  it("test check email now shows the error", async () => {
    send.mockResolvedValue({ ok: false, status: 0, detail: "Can't reach Paisa Pilot's server right now." });
    render(<CheckEmail />);
    fireEvent.click(screen.getByRole("button", { name: "Check email now" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Can't reach Paisa Pilot's server");
    expect(router.refresh).not.toHaveBeenCalled();
  });

  it("test bill status chips", () => {
    render(<BillList bills={BILLS} />);
    const due = screen.getByText("Due in 3 days");
    const past = screen.getByText("4 days overdue");
    const paid = screen.getByText("Paid 29 Nov");
    expect(due).toHaveClass("chip", "due");
    expect(past).toHaveClass("chip", "due");
    expect(paid).toHaveClass("chip", "ok");
    expect(screen.getAllByText("₹13,252")).toHaveLength(3);
    expect(screen.getAllByText("₹663")).toHaveLength(3);
  });

  it("test bill with nothing due is muted", () => {
    render(<BillList bills={[bill({ status: "nothing_due", total_rupees: "0.00" })]} />);
    expect(screen.getByText("Nothing due")).toHaveClass("chip", "muted");
  });

  it("test empty bills", async () => {
    await page(reply({ bills: [], unread: [], cards: [] }));
    expect(screen.getByText("No card bills found yet.")).toBeVisible();
  });

  it("test api error notice", async () => {
    get.mockResolvedValue({ ok: false, status: 0, detail: "Can't reach Paisa Pilot's server right now." });
    render(await BillsPage());
    expect(screen.getByRole("status")).toHaveTextContent("Can't reach Paisa Pilot's server right now.");
  });

  it("test cards list", () => {
    render(<CardsList cards={reply().cards} />);
    expect(screen.getByText("hdfc-millennia")).toBeVisible();
    expect(screen.getByText(/4821/)).toBeVisible();
    expect(screen.getByText(/statements@hdfc-cards.example/)).toBeVisible();
  });

  it("test unread email dismiss", async () => {
    send.mockResolvedValue({ ok: true, data: null });
    render(<UnreadEmails unread={reply().unread} />);
    expect(screen.getByText(/couldn't find the bill figures/i)).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: /dismiss/i }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith("DELETE", "/bills/unread/7");
    expect(screen.queryByText("statements@hdfc-cards.example")).toBeNull();
  });

  it("test unread dismiss error", async () => {
    send.mockResolvedValue({ ok: false, status: 404, detail: "no such email" });
    render(<UnreadEmails unread={reply().unread} />);
    fireEvent.click(screen.getByRole("button", { name: /dismiss/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent("no such email");
    expect(screen.getByText("statements@hdfc-cards.example")).toBeVisible();
  });
});
