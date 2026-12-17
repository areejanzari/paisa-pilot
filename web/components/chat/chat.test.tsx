import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useRef, useState, type ReactNode } from "react";
import { LoanList } from "@/components/loans/LoanList";
import { Header } from "@/components/shell/Header";
import { Ask } from "@/components/ui/Ask";
import type { ChatReply, LoanStatus, Meta } from "@/lib/types";
import { AskBox } from "./AskBox";
import { ChatPanel } from "./ChatPanel";
import { ChatProvider } from "./ChatProvider";

const router = vi.hoisted(() => ({ refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ usePathname: () => "/", useRouter: () => router }));

const META: Meta = {
  mode: "demo",
  has_data: true,
  data_up_to: "2026-12-10",
  days_old: 4,
  stale: false,
  accounts: ["priya-savings"],
  categories: ["food"],
  small_purchase_limit_rupees: "500.00",
};

const REPLY: ChatReply = {
  answer: "You spent ₹4,200 on food in November.",
  status: "checked",
  attempts: 1,
  conversation_id: "c-1",
  memory_suggestion: null,
};

const fetchMock = vi.fn();

function reply(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

/** The JSON body of the n-th fetch call. */
function sent(n: number): unknown {
  return JSON.parse(fetchMock.mock.calls[n][1].body as string);
}

function setup() {
  render(
    <ChatProvider>
      <AskBox />
      <ChatPanel />
    </ChatProvider>,
  );
}

function askBox(): HTMLElement {
  return screen.getByRole("textbox", { name: "Ask about your money" });
}

function askFromBox(question: string) {
  fireEvent.change(askBox(), { target: { value: question } });
  fireEvent.submit(askBox().closest("form")!);
}

function askFollowUp(question: string) {
  const box = screen.getByRole("textbox", { name: "Ask another question" });
  fireEvent.change(box, { target: { value: question } });
  fireEvent.submit(box.closest("form")!);
}

beforeEach(() => {
  fetchMock.mockReset();
  router.refresh.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

describe("chat panel", () => {
  it("test sends conversation id on follow up", async () => {
    fetchMock
      .mockResolvedValueOnce(reply(200, REPLY))
      .mockResolvedValueOnce(reply(200, { ...REPLY, answer: "₹3,900 in October." }));
    setup();
    askFromBox("How much did I spend on food?");
    expect(await screen.findByText(REPLY.answer)).toBeInTheDocument();
    expect(fetchMock.mock.calls[0][0]).toBe("/api/chat");
    expect(fetchMock.mock.calls[0][1].method).toBe("POST");
    expect(sent(0)).toEqual({ question: "How much did I spend on food?", conversation_id: null });

    askFollowUp("And the month before?");
    expect(await screen.findByText("₹3,900 in October.")).toBeInTheDocument();
    expect(sent(1)).toEqual({ question: "And the month before?", conversation_id: "c-1" });
  });

  it("does not show the tools the answer used", async () => {
    fetchMock.mockResolvedValueOnce(reply(200, { ...REPLY, trace: [{ tool: "spending_by_category" }] }));
    setup();
    askFromBox("How much did I spend on food?");
    await screen.findByText(REPLY.answer);
    expect(screen.queryByText(/Tools used/)).not.toBeInTheDocument();
    expect(screen.queryByText("spending_by_category")).not.toBeInTheDocument();
  });

  it("test limit reached notice", async () => {
    const limit = "Daily chat limit reached. Try again tomorrow.";
    fetchMock.mockResolvedValueOnce(
      reply(200, { ...REPLY, answer: limit, status: "limit_reached", attempts: 0 }),
    );
    setup();
    askFromBox("How much did I spend on food?");
    const notice = await screen.findByText(limit);
    expect(notice).toHaveClass("notice");
    expect(notice).toHaveAttribute("role", "status");
    expect(screen.queryByText(/Tools used/)).not.toBeInTheDocument();
  });

  it("test save fact posts and hides suggestion", async () => {
    const suggestion = { text: "Rent is paid on the fifth", subject: "rent", replaces: null };
    fetchMock
      .mockResolvedValueOnce(reply(200, { ...REPLY, memory_suggestion: suggestion }))
      .mockResolvedValueOnce(
        reply(201, { id: 9, subject: "rent", text: suggestion.text, last_used: "2026-12-14" }),
      );
    setup();
    askFromBox("When is my rent paid?");
    expect(await screen.findByText(suggestion.text)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save it" }));
    await waitFor(() => expect(screen.queryByText(suggestion.text)).not.toBeInTheDocument());
    expect(screen.queryByRole("button", { name: "Save it" })).not.toBeInTheDocument();
    expect(screen.getByText("Saved to what I remember.")).toBeInTheDocument();
    expect(fetchMock.mock.calls[1][0]).toBe("/api/memory/facts");
    expect(fetchMock.mock.calls[1][1].method).toBe("POST");
    expect(sent(1)).toEqual(suggestion);
    expect(router.refresh).toHaveBeenCalled(); // Settings lists what is remembered
  });

  it("test escape closes and returns focus", async () => {
    fetchMock.mockResolvedValueOnce(reply(200, REPLY));
    setup();
    askFromBox("How much did I spend on food?");
    const panel = screen.getByRole("dialog", { name: "Ask about your money" });
    expect(panel).toContainElement(document.activeElement as HTMLElement);
    await screen.findByText(REPLY.answer);
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(askBox()).toHaveFocus();
  });
});

describe("chat panel: more", () => {
  it("stops a question over 500 characters in the box", () => {
    setup();
    askFromBox("a".repeat(501));
    expect(screen.getByRole("alert")).toHaveTextContent("Keep it under 500 characters.");
    expect(askBox()).toHaveAttribute("aria-invalid", "true");
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("lets a question of exactly 500 characters through", async () => {
    fetchMock.mockResolvedValueOnce(reply(200, REPLY));
    setup();
    askFromBox("a".repeat(500));
    await screen.findByText(REPLY.answer);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("Keep it under 500 characters.")).not.toBeInTheDocument();
  });

  it("stops a long follow-up too", async () => {
    fetchMock.mockResolvedValueOnce(reply(200, REPLY));
    setup();
    askFromBox("How much did I spend on food?");
    await screen.findByText(REPLY.answer);
    askFollowUp("b".repeat(501));
    expect(screen.getByRole("alert")).toHaveTextContent("Keep it under 500 characters.");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it.each([502, 503])("says the chat isn't available on a %i", async (code) => {
    fetchMock.mockResolvedValueOnce(reply(code, { detail: "the chat model could not be reached" }));
    setup();
    askFromBox("How much did I spend on food?");
    expect(await screen.findByText("The chat isn't available right now.")).toBeInTheDocument();
    expect(screen.queryByText(/could not be reached/)).not.toBeInTheDocument();
  });

  it("shows the server-down line when the server can't be reached", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    setup();
    askFromBox("How much did I spend on food?");
    expect(
      await screen.findByText("Can't reach Paisa Pilot's server right now."),
    ).toBeInTheDocument();
  });

  it("shows the API's words on a 422", async () => {
    fetchMock.mockResolvedValueOnce(reply(422, { detail: "ask a question" }));
    setup();
    askFromBox("How much did I spend on food?");
    expect(await screen.findByText("ask a question")).toBeInTheDocument();
  });

  it("New chat clears the messages and the conversation id", async () => {
    fetchMock
      .mockResolvedValueOnce(reply(200, REPLY))
      .mockResolvedValueOnce(reply(200, { ...REPLY, answer: "Fresh start.", conversation_id: "c-2" }));
    setup();
    askFromBox("How much did I spend on food?");
    await screen.findByText(REPLY.answer);
    fireEvent.click(screen.getByRole("button", { name: "New chat" }));
    expect(screen.queryByText(REPLY.answer)).not.toBeInTheDocument();
    askFollowUp("What did I spend on rent?");
    await screen.findByText("Fresh start.");
    expect(sent(1)).toEqual({ question: "What did I spend on rent?", conversation_id: null });
  });

  it("keeps the conversation when the panel is closed and opened again", async () => {
    fetchMock
      .mockResolvedValueOnce(reply(200, REPLY))
      .mockResolvedValueOnce(reply(200, { ...REPLY, answer: "₹3,900 in October." }));
    setup();
    askFromBox("How much did I spend on food?");
    await screen.findByText(REPLY.answer);
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(askBox()).toHaveFocus();
    askFromBox("And the month before?");
    await screen.findByText("₹3,900 in October.");
    expect(screen.getByText(REPLY.answer)).toBeInTheDocument();
    expect(sent(1)).toEqual({ question: "And the month before?", conversation_id: "c-1" });
  });

  it("sends once on a second Enter and shows it is working", async () => {
    let answer: (r: Response) => void = () => {};
    fetchMock.mockReturnValueOnce(new Promise<Response>((done) => (answer = done)));
    setup();
    askFromBox("How much did I spend on food?");
    fireEvent.submit(screen.getByRole("textbox", { name: "Ask another question" }).closest("form")!);
    askFromBox("How much did I spend on food?");
    askFollowUp("And the month before?");
    askFollowUp("And the month before?");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const send = screen.getByRole("button", { name: "Working…" });
    expect(send).toBeDisabled();
    answer(reply(200, REPLY));
    await screen.findByText(REPLY.answer);
    expect(screen.getByRole("button", { name: "Ask" })).toBeEnabled();
  });

  it("keeps the follow-up text when a send is refused while busy", async () => {
    let answer: (r: Response) => void = () => {};
    fetchMock.mockReturnValueOnce(new Promise<Response>((done) => (answer = done)));
    setup();
    askFromBox("How much did I spend on food?");
    askFollowUp("And the month before?");
    expect(screen.getByRole("textbox", { name: "Ask another question" })).toHaveValue(
      "And the month before?",
    );
    answer(reply(200, REPLY));
    await screen.findByText(REPLY.answer);
  });

  it("shows the answer as plain text with its line breaks", async () => {
    const answer = "Food: ₹4,200\nRent: ₹18,000\n<b>not bold</b>";
    fetchMock.mockResolvedValueOnce(reply(200, { ...REPLY, answer }));
    setup();
    askFromBox("How much did I spend?");
    const shown = await screen.findByText(
      (_, el) => el?.tagName === "P" && el.textContent === answer,
    );
    expect(shown.querySelector("b")).toBeNull();
    expect(shown).toHaveClass("answer");
  });

  it("shows the privacy note under the question box in the open panel", async () => {
    fetchMock.mockResolvedValueOnce(reply(200, REPLY));
    setup();
    askFromBox("How much did I spend on food?");
    const panel = screen.getByRole("dialog", { name: "Ask about your money" });
    const note = within(panel).getByText(
      "Chats are logged to improve answers. Phone numbers, UPI ids and account numbers are hidden.",
    );
    expect(note).toBeVisible();
    expect(note).toHaveClass("privacy");
    const box = within(panel).getByRole("textbox", { name: "Ask another question" });
    expect(box.compareDocumentPosition(note) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(panel).getByRole("button", { name: "Working…" })).toBeVisible();
    await screen.findByText(REPLY.answer);
  });

  it("reads new answers out politely", async () => {
    fetchMock.mockResolvedValueOnce(reply(200, REPLY));
    setup();
    askFromBox("How much did I spend on food?");
    const answer = await screen.findByText(REPLY.answer);
    expect(answer.closest("[aria-live]")).toHaveAttribute("aria-live", "polite");
  });

  it("No thanks hides the suggestion without saving", async () => {
    const suggestion = { text: "Rent is paid on the fifth", subject: "rent", replaces: null };
    fetchMock.mockResolvedValueOnce(reply(200, { ...REPLY, memory_suggestion: suggestion }));
    setup();
    askFromBox("When is my rent paid?");
    await screen.findByText(suggestion.text);
    fireEvent.click(screen.getByRole("button", { name: "No thanks" }));
    expect(screen.queryByText(suggestion.text)).not.toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("shows why a fact wasn't saved and keeps the suggestion", async () => {
    const suggestion = { text: "Rent is paid on the fifth", subject: "rent", replaces: 4 };
    fetchMock
      .mockResolvedValueOnce(reply(200, { ...REPLY, memory_suggestion: suggestion }))
      .mockResolvedValueOnce(reply(422, { detail: "A fact can't contain numbers." }));
    setup();
    askFromBox("When is my rent paid?");
    await screen.findByText(suggestion.text);
    fireEvent.click(screen.getByRole("button", { name: "Save it" }));
    expect(await screen.findByText("A fact can't contain numbers.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save it" })).toHaveFocus();
    expect(screen.getByText(suggestion.text)).toBeInTheDocument();
    expect(sent(1)).toEqual(suggestion);
    expect(router.refresh).not.toHaveBeenCalled();
  });
});

describe("chat panel: focus and Escape (fix round 1)", () => {
  const suggestion = { text: "Rent is paid on the fifth", subject: "rent", replaces: null };

  function followUp(): HTMLElement {
    return screen.getByRole("textbox", { name: "Ask another question" });
  }

  it("No thanks puts the focus in the question box, and Escape still closes", async () => {
    fetchMock.mockResolvedValueOnce(reply(200, { ...REPLY, memory_suggestion: suggestion }));
    setup();
    askFromBox("When is my rent paid?");
    await screen.findByText(suggestion.text);
    const noThanks = screen.getByRole("button", { name: "No thanks" });
    noThanks.focus();
    fireEvent.click(noThanks);
    expect(followUp()).toHaveFocus();
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(askBox()).toHaveFocus();
  });

  it("Save it puts the focus in the question box once saved, and Escape still closes", async () => {
    fetchMock
      .mockResolvedValueOnce(reply(200, { ...REPLY, memory_suggestion: suggestion }))
      .mockResolvedValueOnce(
        reply(201, { id: 9, subject: "rent", text: suggestion.text, last_used: "2026-12-14" }),
      );
    setup();
    askFromBox("When is my rent paid?");
    await screen.findByText(suggestion.text);
    const save = screen.getByRole("button", { name: "Save it" });
    save.focus();
    fireEvent.click(save);
    await screen.findByText("Saved to what I remember.");
    expect(followUp()).toHaveFocus();
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(askBox()).toHaveFocus();
  });

  it("keeps the focus in the panel after the Ask button is pressed", async () => {
    fetchMock
      .mockResolvedValueOnce(reply(200, REPLY))
      .mockResolvedValueOnce(reply(200, { ...REPLY, answer: "₹3,900 in October." }));
    setup();
    askFromBox("How much did I spend on food?");
    await screen.findByText(REPLY.answer);
    fireEvent.change(followUp(), { target: { value: "And the month before?" } });
    const ask = screen.getByRole("button", { name: "Ask" });
    ask.focus();
    fireEvent.click(ask);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(followUp()).toHaveFocus();
    await screen.findByText("₹3,900 in October.");
  });

  it("closes on Escape even when the focus has fallen out of the panel", async () => {
    fetchMock.mockResolvedValueOnce(reply(200, REPLY));
    setup();
    askFromBox("How much did I spend on food?");
    await screen.findByText(REPLY.answer);
    (document.activeElement as HTMLElement).blur();
    expect(document.body).toHaveFocus();
    fireEvent.keyDown(document.body, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(askBox()).toHaveFocus();
  });

  it("does not react to Escape while the panel is closed", () => {
    setup();
    askBox().focus();
    fireEvent.change(askBox(), { target: { value: "draft" } });
    fireEvent.keyDown(document.body, { key: "Escape" });
    expect(askBox()).toHaveValue("draft");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("sends the new conversation id from the Ask box right after an answer lands", async () => {
    let answer: (r: Response) => void = () => {};
    fetchMock
      .mockReturnValueOnce(new Promise<Response>((done) => (answer = done)))
      .mockResolvedValueOnce(reply(200, { ...REPLY, answer: "₹3,900 in October." }));
    setup();
    askFromBox("How much did I spend on food?");
    fireEvent.change(askBox(), { target: { value: "And the month before?" } });
    // Inside one act, React has not re-rendered (or re-run its effects) when the Ask box is
    // submitted: the gap between the answer landing and the next commit.
    await act(async () => {
      answer(reply(200, REPLY));
      await new Promise((done) => setTimeout(done, 0));
      fireEvent.submit(askBox().closest("form")!);
    });
    await screen.findByText("₹3,900 in October.");
    expect(sent(1)).toEqual({ question: "And the month before?", conversation_id: "c-1" });
  });
});

/** A page part with the in-page Ask confirm, the way Settings → "What I remember" uses it. */
function ForgetAll() {
  const [asking, setAsking] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  return (
    <>
      <button type="button" ref={opener} onClick={() => setAsking(true)}>
        Forget everything
      </button>
      {asking && (
        <Ask
          label="Forget everything?"
          yes="Yes, forget everything"
          busy={false}
          onYes={() => {}}
          onCancel={() => {
            setAsking(false);
            opener.current?.focus();
          }}
        >
          Forget everything?
        </Ask>
      )}
    </>
  );
}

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

describe("chat panel: Escape on the page (fix round 2)", () => {
  async function openChatWith(page: ReactNode) {
    fetchMock.mockResolvedValueOnce(reply(200, REPLY));
    render(
      <ChatProvider>
        <AskBox />
        <main>{page}</main>
        <ChatPanel />
      </ChatProvider>,
    );
    askFromBox("How much did I spend on food?");
    await screen.findByText(REPLY.answer);
  }

  it("Escape in an open Ask confirm cancels it and leaves the chat open", async () => {
    await openChatWith(<ForgetAll />);
    fireEvent.click(screen.getByRole("button", { name: "Forget everything" }));
    const keep = screen.getByRole("button", { name: "Keep it" });
    expect(keep).toHaveFocus();
    fireEvent.keyDown(keep, { key: "Escape" });
    expect(screen.queryByRole("group", { name: "Forget everything?" })).not.toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Ask about your money" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Forget everything" })).toHaveFocus();
  });

  it("Escape in the Loans delete confirm cancels it and leaves the chat open", async () => {
    await openChatWith(<LoanList loans={[LOAN]} />);
    fireEvent.click(screen.getByRole("button", { name: /delete HDFC Home Loans/i }));
    const keep = screen.getByRole("button", { name: "Keep it" });
    expect(keep).toHaveFocus();
    fireEvent.keyDown(keep, { key: "Escape" });
    expect(screen.queryByRole("button", { name: "Keep it" })).not.toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Ask about your money" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /delete HDFC Home Loans/i })).toHaveFocus();
  });

  it("a plain Escape on the page still closes the chat", async () => {
    await openChatWith(<ForgetAll />);
    const opener = screen.getByRole("button", { name: "Forget everything" });
    opener.focus();
    fireEvent.keyDown(opener, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(askBox()).toHaveFocus();
  });
});

describe("the Ask box", () => {
  it("sits in the site header", () => {
    render(
      <ChatProvider>
        <Header meta={META} />
        <ChatPanel />
      </ChatProvider>,
    );
    const banner = screen.getByRole("banner");
    expect(within(banner).getByRole("textbox", { name: "Ask about your money" })).toBeVisible();
    expect(within(banner).getByText(/Data up to/)).toBeInTheDocument();
    expect(screen.getAllByRole("textbox", { name: "Ask about your money" })).toHaveLength(1);
  });

  it("is used only by the header, and the panel is mounted once in the layout", () => {
    const root = join(__dirname, "..", "..");
    const users: string[] = [];
    const walk = (dir: string) => {
      for (const name of readdirSync(dir)) {
        const path = join(dir, name);
        if (statSync(path).isDirectory()) walk(path);
        else if (/\.tsx?$/.test(name) && !/\.test\.tsx?$/.test(name)) {
          if (/<AskBox\b/.test(readFileSync(path, "utf8"))) users.push(path);
        }
      }
    };
    walk(join(root, "app"));
    walk(join(root, "components"));
    expect(users).toEqual([join(root, "components", "shell", "Header.tsx")]);
    const layout = readFileSync(join(root, "app", "layout.tsx"), "utf8");
    expect(layout.match(/<ChatPanel\b/g)).toHaveLength(1);
    expect(layout.match(/<ChatProvider\b/g)).toHaveLength(1);
  });
});
