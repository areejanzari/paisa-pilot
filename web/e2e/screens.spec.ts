import { expect, test, type Page } from "@playwright/test";

// Browser checks against the demo person (Priya). Reads from the demo API are real; anything
// that would write is answered here, so no POST, PUT or DELETE reaches the API and the paid
// chat model is never called.

const ROUTES = [
  { path: "/", name: "home" },
  { path: "/insights", name: "insights" },
  { path: "/transactions", name: "transactions" },
  { path: "/bills", name: "bills" },
  { path: "/loans", name: "loans" },
  { path: "/who-owes-me", name: "who-owes-me" },
  { path: "/settings", name: "settings" },
];

const SIZES = [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
];

const CHAT_REPLY = {
  answer: "You spent ₹4,200 on food this month.",
  status: "checked",
  attempts: 1,
  conversation_id: "e2e-conversation",
  memory_suggestion: null,
};

/** Lets reads through, answers the chat and memory writes with canned replies, and stops any
 * other write. Returns the writes that were stopped, so a test can check there were none. */
async function guardWrites(page: Page): Promise<string[]> {
  const stopped: string[] = [];
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    if (request.method() === "GET") return route.continue();
    const path = new URL(request.url()).pathname;
    if (path === "/api/chat") return route.fulfill({ json: CHAT_REPLY });
    if (path.startsWith("/api/memory/facts")) return route.fulfill({ json: null });
    stopped.push(`${request.method()} ${path}`);
    return route.abort();
  });
  return stopped;
}

/** Console errors and uncaught page errors. Nothing is ignored. */
function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  page.on("pageerror", (err) => errors.push(err.message));
  return errors;
}

for (const size of SIZES) {
  for (const route of ROUTES) {
    test(`${route.name} at ${size.width}`, async ({ page }) => {
      const stopped = await guardWrites(page);
      const errors = watchErrors(page);
      await page.setViewportSize(size);
      await page.goto(route.path, { waitUntil: "networkidle" });

      await expect(page.locator("h1")).toBeVisible();
      const sideways = await page.evaluate(() => ({
        scroll: document.documentElement.scrollWidth,
        inner: window.innerWidth,
      }));
      expect(sideways.scroll, "no sideways scroll").toBeLessThanOrEqual(sideways.inner);
      // Figure fields (class "n") show their figures in JetBrains Mono, like every figure.
      const plainFigureFields = await page.evaluate(() =>
        Array.from(document.querySelectorAll("input.n"))
          .filter((input) => !getComputedStyle(input).fontFamily.includes("JetBrains Mono"))
          .map((input) => input.id),
      );
      expect(plainFigureFields, "figure fields in the words font").toEqual([]);

      await page.screenshot({
        path: `e2e/shots/${route.name}-${size.width}.png`,
        fullPage: true,
      });
      expect(errors, "console errors").toEqual([]);
      expect(stopped, "writes to the API").toEqual([]);
    });
  }
}

/** The labels of the "Spent each month" bars as drawn: the month names and kept figures under
 * them, and the chosen month's figure above its bar. Each with its box and its font size in
 * screen pixels (plot units times the plot's scale). Also the bars, income lines and baseline,
 * and whether any label is cut off by the chart's box. */
async function monthLabels(page: Page) {
  return page.evaluate(() => {
    const figure = Array.from(document.querySelectorAll('[role="figure"]')).find((f) =>
      f.getAttribute("aria-label")?.startsWith("Spent each month"),
    ) as HTMLElement;
    const svg = figure.querySelector("svg")!;
    const scale = svg.getBoundingClientRect().width / svg.viewBox.baseVal.width;
    const box = (el: Element) => {
      const r = el.getBoundingClientRect();
      return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, height: r.height };
    };
    const rowOf = (y: string | null) => (y === "274" ? "month" : y === "294" ? "note" : "figure");
    const labels = Array.from(svg.querySelectorAll('g[role="img"] text'))
      .filter((t) => getComputedStyle(t).display !== "none")
      .map((t) => ({
        text: t.textContent ?? "",
        row: rowOf(t.getAttribute("y")),
        fontPx: parseFloat(getComputedStyle(t).fontSize) * scale,
        fontSize: getComputedStyle(t).fontSize,
        transform: getComputedStyle(t).transform,
        ...box(t),
      }));
    const shapes = (part: string) =>
      Array.from(svg.querySelectorAll(`[class*="${part}"]`)).map(box);
    const edge = figure.getBoundingClientRect();
    return {
      labels,
      bars: shapes("barFill"),
      ticks: shapes("incomeTick"),
      baseline: box(svg.querySelector(":scope > line")!),
      cutOff: labels.filter((l) => l.top < edge.top || l.bottom > edge.bottom).map((l) => l.text),
      scrollsDown: figure.scrollHeight > figure.clientHeight,
    };
  });
}

type Box = { left: number; right: number; top: number; bottom: number };
/** Overlapping or touching. */
const meet = (a: Box, b: Box) =>
  a.left <= b.right && b.left <= a.right && a.top <= b.bottom && b.top <= a.bottom;

// The labels grow by the chart's own width (a container query), so a phone and a mid width
// fall in different steps. At least 11 px for words and the chosen figure, 10 px for kept.
const LEAST = { month: 11, note: 10, figure: 11 };

for (const size of [
  { width: 390, height: 844 },
  { width: 700, height: 900 },
]) {
  test(`insights month labels are readable at ${size.width}`, async ({ page }) => {
    await guardWrites(page);
    await page.setViewportSize(size);
    await page.goto("/insights", { waitUntil: "networkidle" });
    const { labels, bars, ticks, baseline, cutOff, scrollsDown } = await monthLabels(page);
    for (const row of ["month", "note", "figure"] as const) {
      const shown = labels.filter((l) => l.row === row);
      expect(shown.length, `${row} labels`).toBeGreaterThan(0);
      for (const l of shown) {
        expect(l.height, `${l.text} height`).toBeGreaterThanOrEqual(LEAST[row]);
        expect(l.fontPx, `${l.text} font size`).toBeGreaterThanOrEqual(LEAST[row]);
      }
    }
    for (const [i, a] of labels.entries()) {
      for (const b of labels.slice(i + 1)) expect(meet(a, b), `${a.text} / ${b.text}`).toBe(false);
      for (const bar of bars) expect(meet(a, bar), `${a.text} / a bar`).toBe(false);
      for (const tick of ticks) expect(meet(a, tick), `${a.text} / an income line`).toBe(false);
      if (a.row !== "figure") {
        expect(a.top, `${a.text} below the baseline`).toBeGreaterThan(baseline.bottom);
      }
    }
    // Nothing is cut off, and the chart's box still only scrolls sideways.
    expect(cutOff).toEqual([]);
    expect(scrollsDown).toBe(false);
  });
}

test("insights month labels are unchanged on a wide screen", async ({ page }) => {
  await guardWrites(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/insights", { waitUntil: "networkidle" });
  const { labels } = await monthLabels(page);
  expect(labels.length).toBeGreaterThan(0);
  for (const l of labels) {
    expect(l.fontSize, l.text).toBe(l.row === "note" ? "12px" : "14px");
    expect(l.transform, l.text).toBe("none");
  }
  expect(labels.some((l) => l.row === "figure")).toBe(true);
  expect(labels.some((l) => l.text.endsWith("% kept"))).toBe(true);
});

/** What has the focus now, and whether a focus ring shows on it. The Ask box's ring is on the
 * field around the input (the input itself has none), so that one is read from its parent. */
async function focused(page: Page) {
  return page.evaluate(() => {
    const el = document.activeElement as HTMLElement | null;
    if (el === null || el === document.body) return null;
    const ringOn = el.id === "ask" && el.parentElement ? el.parentElement : el;
    const style = getComputedStyle(ringOn);
    const outline = style.outlineStyle !== "none" && parseFloat(style.outlineWidth) > 0;
    const shadow = style.boxShadow !== "none";
    // A tab's ring must not be cut off by the tab row, which scrolls sideways on a phone.
    const nav = el.closest('nav[aria-label="Main"]');
    let ringFits = true;
    if (nav !== null) {
      const box = nav.getBoundingClientRect();
      const r = el.getBoundingClientRect();
      const reach = parseFloat(style.outlineWidth) + parseFloat(style.outlineOffset);
      ringFits =
        r.top - reach >= box.top - 0.5 &&
        r.bottom + reach <= box.bottom + 0.5 &&
        r.left - reach >= box.left - 0.5 &&
        r.right + reach <= box.right + 0.5;
    }
    return {
      tag: el.tagName,
      id: el.id,
      text: (el.getAttribute("aria-label") ?? el.textContent ?? "").trim(),
      inNav: el.closest('nav[aria-label="Main"]') !== null,
      inCalendar: el.closest("table") !== null && el.tagName === "BUTTON",
      inPanel: el.closest('[role="dialog"]') !== null,
      ring: (outline || shadow) && ringFits,
      ringStyle: `${style.outlineStyle} ${style.outlineWidth} / ${style.boxShadow}`,
    };
  });
}

test("test keyboard reaches calendar and chat", async ({ page }) => {
  const stopped = await guardWrites(page);
  const errors = watchErrors(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/", { waitUntil: "networkidle" });
  const days = await page.locator("table button").count();
  expect(days).toBeGreaterThanOrEqual(28);

  // Tab from the top of the page until the last calendar day has had the focus.
  const tabs = new Set<string>();
  const dayLabels = new Set<string>();
  let reachedAsk = false;
  for (let i = 0; i < 120 && dayLabels.size < days; i++) {
    await page.keyboard.press("Tab");
    const now = await focused(page);
    if (now === null) continue;
    const where = `${now.tag}#${now.id} "${now.text}"`;
    if (now.inNav || now.id === "ask" || now.inCalendar) {
      expect(now.ring, `focus ring on ${where} (${now.ringStyle})`).toBe(true);
    }
    if (now.inNav) tabs.add(now.text);
    if (now.id === "ask") reachedAsk = true;
    if (now.inCalendar) dayLabels.add(now.text);
  }
  expect([...tabs]).toEqual([
    "Home",
    "Insights",
    "Transactions",
    "Bills",
    "Loans",
    "Who owes me",
    "Settings",
  ]);
  expect(reachedAsk).toBe(true);
  expect(dayLabels.size).toBe(days);

  // Ask a question: the panel opens with the focus inside it, showing the canned answer.
  const ask = page.getByRole("textbox", { name: "Ask about your money" });
  await ask.focus();
  await page.keyboard.type("How much did I spend on food?");
  await page.keyboard.press("Enter");
  const panel = page.getByRole("dialog", { name: "Ask about your money" });
  await expect(panel).toBeVisible();
  await expect(panel.getByText(CHAT_REPLY.answer)).toBeVisible();
  await expect(panel.getByRole("textbox", { name: "Ask another question" })).toBeFocused();
  expect((await focused(page))?.inPanel).toBe(true);

  // Escape closes it and puts the focus back in the Ask box.
  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
  await expect(ask).toBeFocused();

  expect(errors, "console errors").toEqual([]);
  expect(stopped, "writes to the API").toEqual([]);
});
