import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { formatRupees } from "@/lib/rupees";
import { ChartFrame } from "./ChartFrame";
import { DotStrip } from "./DotStrip";
import { MonthBars } from "./MonthBars";
import { RankedBars } from "./RankedBars";
import { SplitBar } from "./SplitBar";
import { TrendLine } from "./TrendLine";

const MONTHS = [
  { label: "Oct", short: "Oct", spent: "30000.00", income: "95000.00", keptPct: "28", selected: false },
  { label: "Nov", short: "Nov", spent: "60000.00", income: "95000.00", keptPct: "36", selected: true },
  {
    label: "Dec so far",
    short: "Dec",
    spent: "42300.00",
    income: "95000.00",
    keptPct: null,
    selected: false,
  },
];

/** Thirteen months, more than the chart is ever sent: twelve whole ones, then the month so far. */
const CROWDED = [
  ..."Dec Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov".split(" ").map((name, i) => ({
    label: name,
    short: name,
    spent: "50000.00",
    income: "95000.00",
    keptPct: `${40 + i}.5`,
    selected: name === "Nov",
  })),
  MONTHS[2],
];

const POINTS = [
  { label: "Sep", amount: "7200.00" },
  { label: "Oct", amount: "7650.00" },
  { label: "Nov", amount: "7500.00" },
];

/** A bar, point or dot group: the focusable mark that carries a value. */
function mark(name: RegExp | string): HTMLElement {
  return screen.getByRole("img", { name });
}

/** The painted part of a mark (the bar, line point or segment), found by its CSS class. */
function paint(el: Element, cls: string): SVGElement | HTMLElement {
  const found = el.querySelector(`.${cls}`);
  if (found === null) throw new Error(`no .${cls} in ${el.outerHTML}`);
  return found as SVGElement | HTMLElement;
}

function num(el: Element, attr: string): number {
  return Number(el.getAttribute(attr));
}

describe("MonthBars", () => {
  it("test MonthBars heights follow amounts", () => {
    render(<MonthBars months={MONTHS} />);
    const nov = paint(mark(/^Nov:/), "barFill");
    const oct = paint(mark(/^Oct:/), "barFill");
    expect(num(nov, "height")).toBeGreaterThan(0);
    expect(num(nov, "height")).toBeCloseTo(2 * num(oct, "height"), 1);
    // Both bars stand on the same baseline.
    expect(num(nov, "y") + num(nov, "height")).toBeCloseTo(num(oct, "y") + num(oct, "height"), 1);
  });

  it("test selected month is teal, others grey", () => {
    render(<MonthBars months={MONTHS} />);
    expect(paint(mark(/^Nov:/), "barFill").style.fill).toBe("var(--bar)");
    expect(paint(mark(/^Oct:/), "barFill").style.fill).toBe("var(--grey)");
    expect(paint(mark(/^Dec so far:/), "barFill").style.fill).toBe("var(--grey)");
  });

  it("draws a short income tick on each column, above the bar when income is higher", () => {
    render(<MonthBars months={MONTHS} />);
    const nov = mark(/^Nov:/);
    const tick = paint(nov, "incomeTick");
    const bar = paint(nov, "barFill");
    expect(num(tick, "y1")).toBe(num(tick, "y2"));
    expect(num(tick, "y1")).toBeLessThan(num(bar, "y"));
  });

  it("writes how much was kept under each bar, and nothing when it is unknown", () => {
    render(<MonthBars months={MONTHS} />);
    expect(screen.getByText("28% kept")).toBeInTheDocument();
    expect(screen.getByText("36% kept")).toBeInTheDocument();
    expect(screen.getAllByText(/% kept$/)).toHaveLength(2);
    expect(screen.queryByText(/null/)).not.toBeInTheDocument();
  });

  it("adds short labels for a phone when more than six months are shown", () => {
    const { container } = render(<MonthBars months={CROWDED} />);
    expect(container.querySelector("svg")).toHaveClass("dense");
    const short = Array.from(container.querySelectorAll(".short")).map((t) => t.textContent);
    // The month alone, then its kept figure without the word, or "so far" for the part month.
    expect(short.slice(0, 2)).toEqual(["Dec", "40.5%"]);
    expect(short.slice(-2)).toEqual(["Dec", "so far"]);
    expect(short).toHaveLength(26);
    // The full words stay for wide screens, and in each bar's name for the tooltip.
    expect(screen.getAllByText(/% kept$/)).toHaveLength(12);
    expect(screen.getByText("Dec so far")).toBeInTheDocument();
    expect(mark("Dec: ₹50,000 spent, ₹95,000 came in, 40.5% kept")).toBeInTheDocument();
  });

  it("has no short labels with six months or fewer", () => {
    const { container } = render(<MonthBars months={MONTHS} />);
    expect(container.querySelector("svg")).not.toHaveClass("dense");
    expect(container.querySelector(".short")).toBeNull();
  });

  it("names each bar with its label and rupee amounts", () => {
    render(<MonthBars months={MONTHS} />);
    expect(mark("Nov: ₹60,000 spent, ₹95,000 came in, 36% kept")).toHaveAttribute("tabindex", "0");
    expect(mark("Dec so far: ₹42,300 spent, ₹95,000 came in")).toBeInTheDocument();
  });

  it("has a sentence made from the data", () => {
    render(<MonthBars months={MONTHS} />);
    expect(
      screen.getByRole("figure", {
        name: "Spent each month: Oct ₹30,000, Nov ₹60,000, Dec so far ₹42,300. Highest: Nov at ₹60,000.",
      }),
    ).toBeInTheDocument();
  });

  it("shows a tooltip on hover and on focus, and hides it after", () => {
    render(<MonthBars months={MONTHS} />);
    const nov = mark(/^Nov:/);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    fireEvent.mouseEnter(nov);
    expect(screen.getByRole("tooltip")).toHaveTextContent("₹60,000");
    expect(screen.getByRole("tooltip")).toHaveTextContent("Nov");
    fireEvent.mouseLeave(nov);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    fireEvent.focus(mark(/^Oct:/));
    expect(screen.getByRole("tooltip")).toHaveTextContent("₹30,000");
    fireEvent.blur(mark(/^Oct:/));
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("hides the open tooltip on Escape without moving the focus", () => {
    render(<MonthBars months={MONTHS} />);
    const oct = mark(/^Oct:/);
    act(() => oct.focus());
    expect(screen.getByRole("tooltip")).toHaveTextContent("₹30,000");
    const escape = new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true });
    act(() => {
      oct.dispatchEvent(escape);
    });
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    expect(oct).toHaveFocus();
    // Used up here, so the chat panel's own Escape (which skips used events) leaves it open.
    expect(escape.defaultPrevented).toBe(true);
  });

  it("lets Escape through when no tooltip is open", () => {
    render(<MonthBars months={MONTHS} />);
    const oct = mark(/^Oct:/);
    act(() => oct.focus());
    fireEvent.keyDown(oct, { key: "Escape" });
    const again = new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true });
    act(() => {
      oct.dispatchEvent(again);
    });
    expect(again.defaultPrevented).toBe(false);
  });

  it("needs at least 460 px, and scrolls sideways below that", () => {
    const { container } = render(<MonthBars months={MONTHS} />);
    expect(container.querySelector<HTMLElement>(".plot")!.style.minWidth).toBe("460px");
    expect(container.querySelector(".plot")!.parentElement).toHaveClass("scroll");
  });

  it("gives every bar a hit target of at least 24 px", () => {
    render(<MonthBars months={MONTHS} />);
    const hit = paint(mark(/^Oct:/), "hit");
    expect(num(hit, "width")).toBeGreaterThanOrEqual(24);
    expect(num(hit, "height")).toBeGreaterThanOrEqual(24);
  });
});

describe("ChartFrame", () => {
  const table = {
    head: ["Month", "Spent", "Came in"],
    rows: MONTHS.map((m) => [m.label, formatRupees(m.spent), formatRupees(m.income)]),
  };

  it("test table view", () => {
    render(
      <ChartFrame title="Spent each month" table={table}>
        <MonthBars months={MONTHS} />
      </ChartFrame>,
    );
    const toggle = screen.getByRole("button", { name: "Show as table" });
    expect(toggle).toHaveAttribute("aria-pressed", "false");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.getByRole("figure", { name: /^Spent each month:/ })).toBeInTheDocument();

    fireEvent.click(toggle);

    expect(toggle).toHaveAttribute("aria-pressed", "true");
    const grid = screen.getByRole("table");
    const heads = within(grid).getAllByRole("columnheader");
    expect(heads.map((h) => h.textContent)).toEqual(["Month", "Spent", "Came in"]);
    heads.forEach((h) => expect(h).toHaveAttribute("scope", "col"));
    expect(within(grid).getByText("₹60,000")).toBeInTheDocument();
    expect(within(grid).getByText("₹30,000")).toBeInTheDocument();
    expect(within(grid).getAllByText("₹95,000")).toHaveLength(3);
    // The chart is replaced by the table, not shown next to it.
    expect(screen.queryByRole("figure", { name: /^Spent each month:/ })).not.toBeInTheDocument();

    fireEvent.click(toggle);
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("shows the title and a legend, with dashed keys for dashed series", () => {
    render(
      <ChartFrame
        title="Food delivery against usual"
        table={{ head: ["Month", "Spent"], rows: [] }}
        legend={[
          { label: "Spent", color: "var(--bar)" },
          { label: "On pace for", color: "var(--hi)", dashed: true },
        ]}
      >
        <p>chart</p>
      </ChartFrame>,
    );
    expect(screen.getByText("Food delivery against usual")).toBeInTheDocument();
    const legend = screen.getByRole("list", { name: "Legend" });
    const items = within(legend).getAllByRole("listitem");
    expect(items.map((i) => i.textContent)).toEqual(["Spent", "On pace for"]);
    expect(items[1].querySelector("[stroke-dasharray]")).not.toBeNull();
    expect(items[0].querySelector("[stroke-dasharray]")).toBeNull();
  });

  it("has no legend when none is given", () => {
    render(
      <ChartFrame title="Where it went" table={{ head: ["Category"], rows: [] }}>
        <p>chart</p>
      </ChartFrame>,
    );
    expect(screen.queryByRole("list", { name: "Legend" })).not.toBeInTheDocument();
  });
});

describe("RankedBars", () => {
  const ITEMS = [
    { label: "Rent", amount: "22000.00" },
    { label: "Groceries", amount: "11000.00" },
    { label: "Spotify", amount: "139.00", highlight: true },
  ];

  it("draws teal bars sized by amount, coral for the highlighted one", () => {
    render(<RankedBars items={ITEMS} />);
    const rent = paint(mark("Rent: ₹22,000"), "rankFill");
    const groceries = paint(mark("Groceries: ₹11,000"), "rankFill");
    const spotify = paint(mark("Spotify: ₹139"), "rankFill");
    expect(rent.style.width).toBe("100%");
    expect(groceries.style.width).toBe("50%");
    expect(rent.style.background).toBe("var(--bar)");
    expect(spotify.style.background).toBe("var(--hi)");
  });

  it("puts the amount beside each bar", () => {
    render(<RankedBars items={ITEMS} />);
    expect(within(mark("Rent: ₹22,000")).getByText("₹22,000")).toHaveClass("rankAmount");
  });

  it("has a sentence and a tooltip on focus", () => {
    render(<RankedBars items={ITEMS} />);
    expect(
      screen.getByRole("figure", {
        name: "Rent ₹22,000, Groceries ₹11,000, Spotify ₹139. Largest: Rent at ₹22,000.",
      }),
    ).toBeInTheDocument();
    fireEvent.focus(mark("Groceries: ₹11,000"));
    expect(screen.getByRole("tooltip")).toHaveTextContent("₹11,000");
    expect(screen.getByRole("tooltip")).toHaveTextContent("Groceries");
  });
});

describe("SplitBar", () => {
  const props = {
    left: { label: "Needs", amount: "45260.00" },
    right: { label: "Wants", amount: "15940.00" },
  };

  it("test SplitBar never puts coral next to ochre", () => {
    const { container } = render(<SplitBar {...props} />);
    const needs = mark("Needs: ₹45,260");
    const wants = mark("Wants: ₹15,940");
    expect(needs).toHaveClass("segLeft");
    expect(wants).toHaveClass("segRight");
    expect(needs.style.background).toBe("var(--bar)");
    expect(wants.style.background).toBe("var(--ochre)");
    expect(container.innerHTML).not.toContain("var(--hi)");
  });

  it("sizes the two parts by their amounts", () => {
    render(<SplitBar {...props} />);
    expect(mark("Needs: ₹45,260").style.flexGrow).toBe("45260");
    expect(mark("Wants: ₹15,940").style.flexGrow).toBe("15940");
  });

  it("test SplitBar tones: blue and grey when asked, never coral", () => {
    const { container } = render(<SplitBar {...props} tones={{ left: "blue", right: "grey" }} />);
    expect(mark("Needs: ₹45,260").style.background).toBe("var(--bar2)");
    expect(mark("Wants: ₹15,940").style.background).toBe("var(--grey)");
    // The key under the bar wears the same colours as the parts.
    const keys = container.querySelectorAll<HTMLElement>(".splitKey .swatch");
    expect([...keys].map((k) => k.style.background)).toEqual(["var(--bar2)", "var(--grey)"]);
    expect(container.innerHTML).not.toContain("var(--hi)");
  });

  it("has a sentence and a tooltip on hover", () => {
    render(<SplitBar {...props} />);
    expect(screen.getByRole("figure", { name: "Needs ₹45,260, Wants ₹15,940." })).toBeInTheDocument();
    fireEvent.mouseEnter(mark("Wants: ₹15,940"));
    expect(screen.getByRole("tooltip")).toHaveTextContent("₹15,940");
  });
});

describe("TrendLine", () => {
  const projection = { label: "Dec pace", amount: "10230.00" };

  it("needs at least 460 px, and scrolls sideways below that", () => {
    const { container } = render(<TrendLine points={POINTS} usual={null} projection={null} />);
    expect(container.querySelector<HTMLElement>(".plot")!.style.minWidth).toBe("460px");
    expect(container.querySelector(".plot")!.parentElement).toHaveClass("scroll");
  });

  it("test TrendLine projection is dashed", () => {
    const { container } = render(
      <TrendLine points={POINTS} usual="7500.00" projection={projection} />,
    );
    const dashed = container.querySelector("path.projection");
    expect(dashed).not.toBeNull();
    expect(dashed).toHaveAttribute("stroke-dasharray");
    const line = container.querySelector("path.line");
    expect(line).not.toBeNull();
    expect(line).not.toHaveAttribute("stroke-dasharray");
    expect((line as SVGElement).style.stroke).toBe("var(--bar)");
    expect(num(line!, "stroke-width")).toBe(2);
  });

  it("joins the last point to the projected one", () => {
    const { container } = render(
      <TrendLine points={POINTS} usual="7500.00" projection={projection} />,
    );
    const last = paint(mark("Nov: ₹7,500"), "dot");
    const proj = paint(mark("Dec pace: ₹10,230 (projected)"), "dot");
    const d = container.querySelector("path.projection")!.getAttribute("d");
    expect(d).toBe(
      `M${last.getAttribute("cx")},${last.getAttribute("cy")} L${proj.getAttribute("cx")},${proj.getAttribute("cy")}`,
    );
  });

  it("draws the usual level as a flat muted line, and leaves it out when unknown", () => {
    const { container, rerender } = render(
      <TrendLine points={POINTS} usual="7500.00" projection={null} />,
    );
    const usual = container.querySelector("line.usual") as SVGLineElement;
    expect(usual.getAttribute("y1")).toBe(usual.getAttribute("y2"));
    expect(usual.style.stroke).toBe("var(--muted)");
    // The usual level equals November, so the line sits at November's height.
    expect(usual.getAttribute("y1")).toBe(paint(mark("Nov: ₹7,500"), "dot").getAttribute("cy"));
    expect(container.querySelector("path.projection")).toBeNull();
    rerender(<TrendLine points={POINTS} usual={null} projection={null} />);
    expect(container.querySelector("line.usual")).toBeNull();
  });

  it("has a sentence, focusable points with 24 px hit targets, and tooltips", () => {
    render(<TrendLine points={POINTS} usual="7500.00" projection={projection} />);
    expect(
      screen.getByRole("figure", {
        name: "Sep ₹7,200, Oct ₹7,650, Nov ₹7,500. Dec pace ₹10,230, projected. Usual ₹7,500.",
      }),
    ).toBeInTheDocument();
    const oct = mark("Oct: ₹7,650");
    expect(oct).toHaveAttribute("tabindex", "0");
    expect(num(paint(oct, "hit"), "r")).toBeGreaterThanOrEqual(12);
    fireEvent.focus(oct);
    expect(screen.getByRole("tooltip")).toHaveTextContent("₹7,650");
    expect(screen.getByRole("tooltip")).toHaveTextContent("Oct");
  });
});

describe("DotStrip", () => {
  it("test DotStrip draws count dots", () => {
    render(<DotStrip count={38} compareCount={31} label="November" compareLabel="October" />);
    const now = mark("November: 38 purchases");
    const then = mark("October: 31 purchases");
    const nowDots = now.querySelectorAll<HTMLElement>(".dot");
    const thenDots = then.querySelectorAll<HTMLElement>(".dot");
    expect(nowDots).toHaveLength(38);
    expect(thenDots).toHaveLength(31);
    expect(nowDots[0].style.background).toBe("var(--ochre)");
    expect(thenDots[0].style.background).toBe("var(--grey)");
  });

  it("draws one row when there is nothing to compare", () => {
    render(<DotStrip count={1} compareCount={null} label="November" compareLabel="October" />);
    expect(mark("November: 1 purchase")).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: /^October/ })).not.toBeInTheDocument();
    expect(screen.getByRole("figure", { name: "November: 1 purchase." })).toBeInTheDocument();
  });

  it("has one sentence for the strip and a tooltip per group", () => {
    render(<DotStrip count={38} compareCount={31} label="November" compareLabel="October" />);
    expect(
      screen.getByRole("figure", { name: "November: 38 purchases. October: 31 purchases." }),
    ).toBeInTheDocument();
    fireEvent.mouseEnter(mark("October: 31 purchases"));
    expect(screen.getByRole("tooltip")).toHaveTextContent("31 purchases");
    expect(screen.getByRole("tooltip")).toHaveTextContent("October");
  });
});
