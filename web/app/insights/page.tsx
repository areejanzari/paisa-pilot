import type { ReactNode } from "react";
import { ChartFrame } from "@/components/charts/ChartFrame";
import { DotStrip } from "@/components/charts/DotStrip";
import { MonthBars } from "@/components/charts/MonthBars";
import { RankedBars } from "@/components/charts/RankedBars";
import { SplitBar } from "@/components/charts/SplitBar";
import { monthName, shiftMonth } from "@/components/home/words";
import { BiggestTable } from "@/components/insights/BiggestTable";
import { CategoryVsUsual } from "@/components/insights/CategoryVsUsual";
import { Headline } from "@/components/insights/Headline";
import { MonthParagraph } from "@/components/insights/MonthParagraph";
import { MonthPicker } from "@/components/insights/MonthPicker";
import styles from "@/components/insights/insights.module.css";
import { EmptyState } from "@/components/ui/EmptyState";
import { Notice } from "@/components/ui/Notice";
import { apiGet, type ApiResult } from "@/lib/api";
import { formatDay } from "@/lib/dates";
import { categoryLabel } from "@/lib/labels";
import { formatRupees } from "@/lib/rupees";
import type {
  Meta,
  MonthlySummary,
  RecurringReport,
  SpendingMonth,
  Trend,
  TrendMonth,
} from "@/lib/types";

const MONTH = /^\d{4}-(0[1-9]|1[0-2])$/;

type Query = { [key: string]: string | string[] | undefined };

const short = (month: string) => monthName(month).slice(0, 3);

/** ?month=YYYY-MM when it is one of the trend's months, else the newest complete month (or
 * the newest month when none is complete yet). */
function pickMonth(months: TrendMonth[], asked: string | string[] | undefined): TrendMonth {
  if (typeof asked === "string" && MONTH.test(asked)) {
    const found = months.find((m) => m.month.startsWith(`${asked}-`));
    if (found !== undefined) return found;
  }
  return months.findLast((m) => m.complete) ?? months[months.length - 1];
}

function Empty() {
  return (
    <EmptyState
      message="Upload your first statement to see your insights."
      action={{ href: "/settings#upload", label: "Go to Settings" }}
    />
  );
}

/** A card whose figures could not be read: its title and the API's words. */
function Failed({ title, detail }: { title: string; detail: string }) {
  return (
    <section className={`card ${styles.card}`} aria-label={title}>
      <h2 className={`h ${styles.title}`}>{title}</h2>
      <Notice>{detail}</Notice>
    </section>
  );
}

function SpentEachMonth({ months, chosen }: { months: TrendMonth[]; chosen: TrendMonth }) {
  const bars = months.map((m) => ({
    label: m.complete ? short(m.month) : `${short(m.month)} so far`,
    short: short(m.month),
    spent: m.spending_rupees,
    income: m.income_rupees,
    // A part month's rate would change by the end of it, so it is left off.
    keptPct: m.complete ? m.savings_rate_pct : null,
    selected: m === chosen,
  }));
  const rows = bars.map((b) => [
    b.label,
    formatRupees(b.spent),
    formatRupees(b.income),
    b.keptPct === null ? "—" : `${b.keptPct}%`,
  ]);
  return (
    <ChartFrame
      title="Spent each month"
      table={{ head: ["Month", "Spent", "Came in", "Kept"], rows }}
      legend={[
        { label: "Spent", color: "var(--bar)" },
        { label: "Came in", color: "var(--ink)" },
      ]}
    >
      <p className={styles.note}>
        The short line on each month is what came in. Under each month: how much of it you kept.
      </p>
      <MonthBars months={bars} />
    </ChartFrame>
  );
}

function WhereItWent({ summary }: { summary: MonthlySummary }) {
  const items = summary.lines
    .filter((l) => l.counted)
    .map((l) => ({ label: categoryLabel(l.category), amount: l.total_rupees }));
  return (
    <ChartFrame
      title={`Where ${monthName(summary.month)} went`}
      table={{
        head: ["Category", "Spent"],
        rows: items.map((it) => [it.label, formatRupees(it.amount)]),
      }}
    >
      <RankedBars items={items} />
    </ChartFrame>
  );
}

function Splits({ summary }: { summary: MonthlySummary }) {
  const needs = { label: "Needs", amount: summary.needs_rupees };
  const wants = { label: "Wants", amount: summary.wants_rupees };
  const regular = { label: "Every month", amount: summary.recurring_rupees };
  const oneOff = { label: "One-off", amount: summary.one_off_rupees };
  return (
    <ChartFrame
      title="Needs and wants"
      table={{
        head: ["Part", "Amount"],
        rows: [needs, wants, regular, oneOff].map((p) => [p.label, formatRupees(p.amount)]),
      }}
    >
      <SplitBar left={needs} right={wants} />
      <h3 className={`h ${styles.sub}`}>Regular and one-off</h3>
      <SplitBar left={regular} right={oneOff} tones={{ left: "blue", right: "grey" }} />
    </ChartFrame>
  );
}

type SmallBuysProps = { summary: MonthlySummary; before: MonthlySummary | null };

function SmallBuys({ summary, before }: SmallBuysProps) {
  const leaks = summary.small_leaks;
  const name = monthName(summary.month);
  const beforeName = before === null ? "" : monthName(before.month);
  const rows = [[name, String(leaks.transactions), formatRupees(leaks.total_rupees)]];
  if (before !== null) {
    const then = before.small_leaks;
    rows.push([beforeName, String(then.transactions), formatRupees(then.total_rupees)]);
  }
  const line = `your line of ${leaks.share_pct}% of the month`;
  return (
    <ChartFrame
      title="Small buys add up"
      table={{ head: ["Month", "Small buys", "Total"], rows }}
      legend={
        before === null
          ? undefined
          : [
              { label: name, color: "var(--ochre)" },
              { label: beforeName, color: "var(--grey)" },
            ]
      }
    >
      <p className={styles.note}>
        Each dot is one purchase under {formatRupees(leaks.limit_rupees)} in {name}.
      </p>
      <DotStrip
        count={leaks.transactions}
        compareCount={before === null ? null : before.small_leaks.transactions}
        label={name}
        compareLabel={beforeName}
      />
      <p className={styles.body}>
        <b className="n">{leaks.transactions}</b> small buys came to{" "}
        <b className="n">{formatRupees(leaks.total_rupees)}</b>.{" "}
        {leaks.flagged ? (
          <b className="warn">That&apos;s over {line}.</b>
        ) : (
          `That's within ${line}.`
        )}
      </p>
      {before !== null && (
        <p className={styles.note}>
          {beforeName} for comparison: {before.small_leaks.transactions} small buys,{" "}
          <span className="n">{formatRupees(before.small_leaks.total_rupees)}</span>.
        </p>
      )}
    </ChartFrame>
  );
}

function Subscriptions({ report }: { report: RecurringReport }) {
  const subs = report.subscriptions;
  // The API already sends them biggest a month first.
  const items = subs.active.map((s) => ({
    label: s.name,
    amount: s.monthly_rupees,
    highlight: s.price_rise !== null,
  }));
  return (
    <ChartFrame
      title={`Subscriptions · ${formatRupees(subs.monthly_total_rupees)} a month`}
      table={{
        head: ["Subscription", "A month"],
        rows: items.map((it) => [it.label, formatRupees(it.amount)]),
      }}
    >
      {items.length === 0 ? (
        <p className={styles.note}>No subscriptions found.</p>
      ) : (
        <RankedBars items={items} />
      )}
      {subs.active.map((s) =>
        s.price_rise === null ? null : (
          <p key={s.payee_key} className={styles.small}>
            <b className="warn">{s.name} went up</b> from{" "}
            {formatRupees(s.price_rise.previous_rupees)} to{" "}
            {formatRupees(s.price_rise.latest_rupees)} on {formatDay(s.price_rise.since)}.
          </p>
        ),
      )}
    </ChartFrame>
  );
}

function Sections({
  summary,
  before,
  trend,
  spending,
  subscriptions,
}: {
  summary: MonthlySummary;
  before: MonthlySummary | null;
  trend: TrendMonth[];
  spending: ApiResult<SpendingMonth>;
  subscriptions: ApiResult<RecurringReport>;
}): ReactNode {
  return (
    <>
      <WhereItWent summary={summary} />
      <Splits summary={summary} />
      {spending.ok ? (
        <CategoryVsUsual trend={trend} spending={spending.data} />
      ) : (
        <Failed title="Against usual" detail={spending.detail} />
      )}
      <SmallBuys summary={summary} before={before} />
      {subscriptions.ok ? (
        <Subscriptions report={subscriptions.data} />
      ) : (
        <Failed title="Subscriptions" detail={subscriptions.detail} />
      )}
      <BiggestTable month={summary.month} biggest={summary.biggest} />
    </>
  );
}

export default async function InsightsPage({ searchParams }: { searchParams: Promise<Query> }) {
  const query = await searchParams;
  const meta = await apiGet<Meta>("/meta");
  if (!meta.ok) return <Notice>{meta.detail}</Notice>;
  if (!meta.data.has_data) return <Empty />;

  const trend = await apiGet<Trend>("/insights/trend?months=6");
  if (!trend.ok) return <Notice>{trend.detail}</Notice>;
  const months = trend.data.months;
  if (months.length === 0) return <Empty />;

  const chosen = pickMonth(months, query.month);
  const at = months.indexOf(chosen);
  const key = chosen.month.slice(0, 7);
  const [summary, before, spending, subscriptions] = await Promise.all([
    apiGet<MonthlySummary>(`/insights/summary/${key}`),
    apiGet<MonthlySummary>(`/insights/summary/${shiftMonth(key, -1)}`),
    apiGet<SpendingMonth>("/insights/spending"),
    apiGet<RecurringReport>("/insights/subscriptions"),
  ]);

  const picker = (
    <MonthPicker
      months={months.map((m) => m.month)}
      current={key}
      complete={chosen.complete}
      dataTo={chosen.data_to}
    />
  );
  if (!summary.ok) {
    return (
      <div className={styles.page}>
        {picker}
        <Notice>
          {summary.status === 404 ? "No statements cover this month." : summary.detail}
        </Notice>
      </div>
    );
  }

  return (
    <div className={styles.page}>
      {picker}
      <Headline month={chosen} previous={at > 0 ? months[at - 1] : null}>
        <MonthParagraph key={key} month={key} />
      </Headline>
      <div className={styles.grid}>
        <div className={styles.wide}>
          <SpentEachMonth months={months} chosen={chosen} />
        </div>
        <Sections
          summary={summary.data}
          before={before.ok ? before.data : null}
          trend={months}
          spending={spending}
          subscriptions={subscriptions}
        />
      </div>
    </div>
  );
}
