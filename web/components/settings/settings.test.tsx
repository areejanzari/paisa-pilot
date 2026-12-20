import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import SettingsPage from "@/app/settings/page";
import type { Fact, UserSettings } from "@/lib/types";
import { Budgets } from "./Budgets";
import { Remembered } from "./Remembered";
import { SettingsForm } from "./SettingsForm";
import { Upload } from "./Upload";

const router = vi.hoisted(() => ({ push: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({
  useRouter: () => router,
  usePathname: () => "/settings",
}));

const send = vi.hoisted(() => vi.fn());
const read = vi.hoisted(() => vi.fn());
vi.mock("@/lib/client", () => ({ apiSend: send, apiRead: read }));

const get = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ apiGet: get }));

const SETTINGS: UserSettings = {
  liquid_accounts: ["priya-savings"],
  essential_categories: ["groceries", "rent"],
  nudge_categories: ["food"],
  nudge_threshold_pct: 25,
  salary_day: 1,
  emergency_target_months: 6,
  small_purchase_limit_paise: 50000,
  small_leak_share_pct: 10,
  stale_data_days: 10,
  count_card_payments: true,
};
const ACCOUNTS = ["priya-savings", "priya-card"];
const CATEGORIES = ["food", "groceries", "rent", "shopping", "salary"];

const FACTS: Fact[] = [
  {
    id: 3,
    subject: "rent",
    text: "Rent is paid on the 5th",
    told_on: "2026-12-01",
    last_used: "2026-12-10",
  },
  {
    id: 7,
    subject: "salary",
    text: "Salary comes on the 1st",
    told_on: "2026-12-02",
    last_used: "2026-12-12",
  },
];

beforeEach(() => {
  vi.clearAllMocks();
});

function setupForm() {
  render(<SettingsForm settings={SETTINGS} accounts={ACCOUNTS} categories={CATEGORIES} />);
}

describe("SettingsForm", () => {
  it("test small purchase limit round trip", async () => {
    send.mockResolvedValue({ ok: true, data: SETTINGS });
    setupForm();
    const limit = screen.getByLabelText("Small purchase limit (₹)");
    expect(limit).toHaveValue("500"); // 50000 paise, shown in rupees
    fireEvent.change(limit, { target: { value: "750" } });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith("PUT", "/settings", {
      ...SETTINGS,
      small_purchase_limit_paise: 75000,
    });
  });

  it("does not offer categories that are never spending, unless already saved", () => {
    const all = ["salary", "interest", "refund", "card_payment", "self_transfer", "investment",
      "person_transfer", "unknown", "food"];
    render(
      <SettingsForm
        settings={{ ...SETTINGS, essential_categories: ["investment"], nudge_categories: [] }}
        accounts={ACCOUNTS}
        categories={all}
      />,
    );
    const nudge = within(screen.getByRole("group", { name: "Nudge me about" }));
    expect(nudge.getAllByRole("checkbox")).toHaveLength(3); // food, sent to people, not sorted
    expect(nudge.queryByLabelText("Salary")).not.toBeInTheDocument();
    const essentials = within(screen.getByRole("group", { name: "Essentials" }));
    expect(essentials.getByLabelText("Investment")).toBeChecked();
    expect(essentials.queryByLabelText("Own accounts")).not.toBeInTheDocument();
  });

  it("shows a whole-rupee limit without .00 and keeps paise", async () => {
    send.mockResolvedValue({ ok: true, data: SETTINGS });
    setupForm();
    expect(screen.getByLabelText("Small purchase limit (₹)")).toHaveValue("500");
    cleanup();
    render(
      <SettingsForm
        settings={{ ...SETTINGS, small_purchase_limit_paise: 50050 }}
        accounts={ACCOUNTS}
        categories={CATEGORIES}
      />,
    );
    expect(screen.getByLabelText("Small purchase limit (₹)")).toHaveValue("500.50");
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    await waitFor(() => expect(send).toHaveBeenCalled());
    expect(send.mock.calls[0][2].small_purchase_limit_paise).toBe(50050);
  });

  it("sends the whole object with the other edits", async () => {
    send.mockResolvedValue({ ok: true, data: SETTINGS });
    setupForm();
    fireEvent.change(screen.getByLabelText("Salary day"), { target: { value: "" } });
    fireEvent.click(screen.getByLabelText("priya-card"));
    fireEvent.click(screen.getByLabelText("Count card bill payments as spending"));
    fireEvent.change(screen.getByLabelText("Stale after (days)"), { target: { value: "14" } });
    fireEvent.click(within(screen.getByRole("group", { name: "Nudge me about" })).getByLabelText("Shopping"));
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    await waitFor(() => expect(send).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith("PUT", "/settings", {
      ...SETTINGS,
      salary_day: null,
      liquid_accounts: ["priya-savings", "priya-card"],
      count_card_payments: false,
      stale_data_days: 14,
      nudge_categories: ["food", "shopping"],
    });
  });

  it("blocks a bad limit or a bad number before sending", () => {
    setupForm();
    fireEvent.change(screen.getByLabelText("Small purchase limit (₹)"), { target: { value: "abc" } });
    fireEvent.change(screen.getByLabelText("Salary day"), { target: { value: "2.5" } });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(screen.getByText("Use rupees like 500 or 500.50.")).toBeInTheDocument();
    expect(screen.getByText("Use a whole number.")).toBeInTheDocument();
    expect(send).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Small purchase limit (₹)"), { target: { value: "0" } });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(screen.getByText("The limit must be above 0.")).toBeInTheDocument();
  });

  it("shows a 422 under the field it names, keeping the text", async () => {
    send.mockResolvedValue({
      ok: false,
      status: 422,
      detail: "Input should be less than or equal to 31",
      fields: { salary_day: "Input should be less than or equal to 31" },
    });
    setupForm();
    fireEvent.change(screen.getByLabelText("Salary day"), { target: { value: "40" } });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    const message = await screen.findByText("Input should be less than or equal to 31");
    expect(screen.getByLabelText("Salary day")).toHaveAccessibleDescription(
      "Input should be less than or equal to 31",
    );
    expect(message).toBeInTheDocument();
    expect(router.refresh).not.toHaveBeenCalled();
  });

  it("shows a plain API error as an alert, and a save as saved", async () => {
    send.mockResolvedValueOnce({ ok: false, status: 0, detail: "Can't reach Paisa Pilot's server right now." });
    setupForm();
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Can't reach");
    send.mockResolvedValueOnce({ ok: true, data: SETTINGS });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByText("Saved")).toBeInTheDocument();
  });

  it("does not send twice", async () => {
    let finish: (v: unknown) => void = () => {};
    send.mockReturnValue(new Promise((resolve) => (finish = resolve)));
    setupForm();
    const save = screen.getByRole("button", { name: "Save settings" });
    fireEvent.click(save);
    fireEvent.click(save);
    expect(save).toBeDisabled();
    finish({ ok: true, data: SETTINGS });
    await waitFor(() => expect(router.refresh).toHaveBeenCalledTimes(1));
    expect(send).toHaveBeenCalledTimes(1);
  });
});

describe("Budgets", () => {
  it("lists budgets and removes one", async () => {
    send.mockResolvedValue({ ok: true, data: null });
    render(<Budgets budgets={{ food: "8000.00" }} categories={CATEGORIES} />);
    expect(screen.getByText("Food")).toBeInTheDocument();
    expect(screen.getByText("₹8,000")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Remove Food budget" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith("DELETE", "/budgets/food");
  });

  it("sets a budget with the rupee text as typed", async () => {
    send.mockResolvedValue({ ok: true, data: { shopping: "3000.50" } });
    render(<Budgets budgets={{ food: "8000.00" }} categories={CATEGORIES} />);
    const pick = screen.getByLabelText("Category");
    // A category that already has a budget is not offered again.
    expect(within(pick).queryByRole("option", { name: "Food" })).not.toBeInTheDocument();
    fireEvent.change(pick, { target: { value: "shopping" } });
    fireEvent.change(screen.getByLabelText("Monthly limit (₹)"), { target: { value: " 3000.50 " } });
    fireEvent.click(screen.getByRole("button", { name: "Set budget" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith("PUT", "/budgets/shopping", {
      monthly_limit_rupees: "3000.50",
    });
  });

  it("checks the amount before sending", () => {
    render(<Budgets budgets={{}} categories={CATEGORIES} />);
    fireEvent.click(screen.getByRole("button", { name: "Set budget" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Choose a category.");
    fireEvent.change(screen.getByLabelText("Category"), { target: { value: "food" } });
    fireEvent.change(screen.getByLabelText("Monthly limit (₹)"), { target: { value: "x" } });
    fireEvent.click(screen.getByRole("button", { name: "Set budget" }));
    expect(screen.getByRole("alert")).toHaveTextContent("use rupees like 8000 or 8000.50");
    fireEvent.change(screen.getByLabelText("Monthly limit (₹)"), { target: { value: "0" } });
    fireEvent.click(screen.getByRole("button", { name: "Set budget" }));
    expect(screen.getByRole("alert")).toHaveTextContent("a budget must be more than zero");
    expect(send).not.toHaveBeenCalled();
  });

  it("clears an old check message when Remove is pressed, so the API's words show", async () => {
    send.mockResolvedValue({ ok: false, status: 404, detail: "no budget for food" });
    render(<Budgets budgets={{ food: "8000.00" }} categories={CATEGORIES} />);
    fireEvent.click(screen.getByRole("button", { name: "Set budget" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Choose a category.");
    fireEvent.click(screen.getByRole("button", { name: "Remove Food budget" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("no budget for food"));
  });

  it("does not offer categories that are never spending, but lists existing budgets", () => {
    const all = ["salary", "interest", "refund", "card_payment", "self_transfer", "investment",
      "food", "unknown"];
    render(<Budgets budgets={{ investment: "100.00" }} categories={all} />);
    const options = within(screen.getByLabelText("Category")).getAllByRole("option");
    expect(options.map((o) => o.getAttribute("value"))).toEqual(["", "food", "unknown"]);
    expect(screen.getByText("Investment")).toBeInTheDocument();
  });

  it("says when there are none", () => {
    render(<Budgets budgets={{}} categories={CATEGORIES} />);
    expect(screen.getByText("No budgets set.")).toBeInTheDocument();
  });
});

describe("Upload", () => {
  const pdf = () => new File(["%PDF-1.4"], "statement.pdf", { type: "application/pdf" });

  function fill(password: string) {
    fireEvent.change(screen.getByLabelText("Statement PDF"), { target: { files: [pdf()] } });
    fireEvent.change(screen.getByLabelText("Account name"), { target: { value: "priya-savings" } });
    fireEvent.change(screen.getByLabelText("PDF password (if it has one)"), {
      target: { value: password },
    });
  }

  it("test upload clears password after send", async () => {
    send.mockResolvedValue({
      ok: true,
      data: { status: "ok", already_imported: false, inserted: 12, skipped: 0, categorised: true },
    });
    render(<Upload />);
    const password = screen.getByLabelText("PDF password (if it has one)");
    expect(password).toHaveAttribute("type", "password");
    expect(password).toHaveAttribute("autocomplete", "off");
    fill("s3cret");
    fireEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(await screen.findByText("Added 12 payments")).toBeInTheDocument();
    const [method, path, form] = send.mock.calls[0] as [string, string, FormData];
    expect([method, path]).toEqual(["POST", "/statements"]);
    expect(form.get("account")).toBe("priya-savings");
    expect(form.get("password")).toBe("s3cret");
    expect((form.get("file") as File).name).toBe("statement.pdf");
    expect(password).toHaveValue("");
    expect(router.refresh).toHaveBeenCalled();
  });

  it("test upload shows api detail on 422, and clears the password then too", async () => {
    send.mockResolvedValue({ ok: false, status: 422, detail: "password needed or wrong" });
    render(<Upload />);
    fill("wrong");
    fireEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("password needed or wrong");
    expect(screen.getByLabelText("PDF password (if it has one)")).toHaveValue("");
    expect(router.refresh).not.toHaveBeenCalled();
  });

  it("says payment, not payments, for one", async () => {
    send.mockResolvedValue({
      ok: true,
      data: { status: "ok", already_imported: false, inserted: 1, skipped: 0, categorised: true },
    });
    render(<Upload />);
    fill("");
    fireEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(await screen.findByText("Added 1 payment")).toBeInTheDocument();
  });

  it("leaves the password out when none was typed, and says already imported", async () => {
    send.mockResolvedValue({
      ok: true,
      data: { status: "ok", already_imported: true, inserted: 0, skipped: 12, categorised: true },
    });
    render(<Upload />);
    fill("");
    fireEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(await screen.findByText("This statement was already imported.")).toBeInTheDocument();
    const form = send.mock.calls[0][2] as FormData;
    expect(form.has("password")).toBe(false);
  });

  it("asks for a file and an account before sending", () => {
    render(<Upload />);
    fireEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Choose a PDF statement first.");
    fireEvent.change(screen.getByLabelText("Statement PDF"), { target: { files: [pdf()] } });
    fireEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Give the account a name");
    expect(send).not.toHaveBeenCalled();
  });

  it("disables the button while sending", async () => {
    let finish: (v: unknown) => void = () => {};
    send.mockReturnValue(new Promise((resolve) => (finish = resolve)));
    render(<Upload />);
    fill("");
    const button = screen.getByRole("button", { name: "Upload" });
    fireEvent.click(button);
    fireEvent.click(button);
    expect(button).toBeDisabled();
    finish({ ok: false, status: 0, detail: "Can't reach Paisa Pilot's server right now." });
    await screen.findByRole("alert");
    expect(send).toHaveBeenCalledTimes(1);
  });
});

describe("Remembered", () => {
  it("lists what is remembered with a day for each", () => {
    render(<Remembered facts={FACTS} />);
    expect(screen.getByText("Rent is paid on the 5th")).toBeInTheDocument();
    expect(screen.getByText(/10 Dec/)).toBeInTheDocument();
  });

  it("shows the day each fact was told", () => {
    render(<Remembered facts={FACTS} />);
    expect(screen.getByText(/Told 01-12-2026/)).toBeInTheDocument();
  });

  it("forgets one fact", async () => {
    send.mockResolvedValue({ ok: true, data: null });
    render(<Remembered facts={FACTS} />);
    fireEvent.click(screen.getByRole("button", { name: "Forget: Rent is paid on the 5th" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith("DELETE", "/memory/facts/3");
  });

  it("test forget everything asks first", async () => {
    send.mockResolvedValue({ ok: true, data: null });
    render(<Remembered facts={FACTS} />);
    const all = screen.getByRole("button", { name: "Forget everything" });
    fireEvent.click(all);
    expect(send).not.toHaveBeenCalled();
    const keep = screen.getByRole("button", { name: "Keep it" });
    expect(keep).toHaveFocus();
    fireEvent.keyDown(keep, { key: "Escape" });
    expect(screen.queryByRole("button", { name: "Keep it" })).not.toBeInTheDocument();
    expect(all).toHaveFocus();
    expect(send).not.toHaveBeenCalled();

    fireEvent.click(all);
    fireEvent.click(screen.getByRole("button", { name: "Yes, forget everything" }));
    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(send).toHaveBeenCalledWith("DELETE", "/memory/facts");
  });

  it("shows an API error and says so when nothing is remembered", async () => {
    send.mockResolvedValue({ ok: false, status: 404, detail: "no such fact" });
    const { rerender } = render(<Remembered facts={FACTS} />);
    fireEvent.click(screen.getByRole("button", { name: "Forget: Salary comes on the 1st" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("no such fact");
    rerender(<Remembered facts={[]} />);
    expect(screen.getByText("Nothing remembered yet.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Forget everything" })).not.toBeInTheDocument();
  });
});

describe("SettingsPage", () => {
  const META = {
    mode: "demo",
    has_data: true,
    data_up_to: "2026-12-10",
    days_old: 4,
    stale: false,
    accounts: ACCOUNTS,
    categories: CATEGORIES,
    small_purchase_limit_rupees: "500.00",
  };

  it("shows the five sections, with the upload one reachable as #upload", async () => {
    get.mockImplementation(async (path: string) => {
      const data: Record<string, unknown> = {
        "/settings": SETTINGS,
        "/budgets": { food: "8000.00" },
        "/memory/facts": FACTS,
        "/meta": META,
      };
      return { ok: true, data: data[path] };
    });
    const { container } = render(await SettingsPage());
    for (const name of [
      "Your accounts and salary",
      "Spending alerts",
      "Budgets",
      "Upload a statement",
      "What I remember",
    ]) {
      expect(screen.getByRole("heading", { name })).toBeInTheDocument();
    }
    expect(container.querySelector("#upload")).toContainElement(
      screen.getByRole("heading", { name: "Upload a statement" }),
    );
  });

  it("keeps the settings form and Upload when budgets and memory can't be read", async () => {
    get.mockImplementation(async (path: string) => {
      if (path === "/budgets") return { ok: false, status: 500, detail: "Budgets are down." };
      if (path === "/memory/facts") return { ok: false, status: 500, detail: "Memory is down." };
      const data: Record<string, unknown> = { "/settings": SETTINGS, "/meta": META };
      return { ok: true, data: data[path] };
    });
    render(await SettingsPage());
    for (const name of ["Your accounts and salary", "Upload a statement", "Budgets", "What I remember"]) {
      expect(screen.getByRole("heading", { name })).toBeInTheDocument();
    }
    expect(screen.getByRole("button", { name: "Save settings" })).toBeInTheDocument();
    const notices = screen.getAllByRole("status").map((n) => n.textContent);
    expect(notices).toEqual(["Budgets are down.", "Memory is down."]);
  });

  it("shows a notice when the API is down", async () => {
    get.mockResolvedValue({ ok: false, status: 0, detail: "Can't reach Paisa Pilot's server right now." });
    render(await SettingsPage());
    expect(screen.getByRole("status")).toHaveTextContent("Can't reach");
  });
});
