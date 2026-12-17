// Home: the month as a calendar, the chosen day, "until salary" and odd charges beside it,
// and a row of four summary cards under both. Page order is the order you see.
import Link from "next/link";
import { Calendar } from "@/components/home/Calendar";
import { CoverageWarning } from "@/components/home/CoverageWarning";
import { DayList } from "@/components/home/DayList";
import { SideCards, SideTop, SummaryCards } from "@/components/home/SideCards";
import { ODD_KIND, shiftMonth } from "@/components/home/words";
import { EmptyState } from "@/components/ui/EmptyState";
import { Notice } from "@/components/ui/Notice";
import { apiGet } from "@/lib/api";
import { formatDay, formatMonth } from "@/lib/dates";
import type {
  AccountCoverage,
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
import styles from "./page.module.css";

const MONTH = /^\d{4}-(0[1-9]|1[0-2])$/;
const DAY = /^\d{4}-\d{2}-\d{2}$/;

type Query = { [key: string]: string | string[] | undefined };

function one(value: string | string[] | undefined): string | null {
  return typeof value === "string" ? value : null;
}

/** ISO day -> the first odd charge's wording on that day, for flagging calendar cells. */
function flagsOf(charges: OddCharge[]): Record<string, string> {
  const flags: Record<string, string> = {};
  for (const charge of charges) flags[charge.txn_date] ??= ODD_KIND[charge.kind];
  return flags;
}

/** With no ?day=: the first card bill from today on, else today, else no day. */
function defaultDay(calendar: MonthCalendar): string | null {
  const bill = calendar.days.find(
    (d) => d.day >= calendar.today && d.events.some((e) => e.kind === "card_bill"),
  );
  if (bill !== undefined) return bill.day;
  return calendar.days.some((d) => d.day === calendar.today) ? calendar.today : null;
}

export default async function HomePage({ searchParams }: { searchParams: Promise<Query> }) {
  const query = await searchParams;
  const meta = await apiGet<Meta>("/meta");
  if (!meta.ok) return <Notice>{meta.detail}</Notice>;
  if (!meta.data.has_data || meta.data.data_up_to === null) {
    return (
      <EmptyState
        message="Upload your first statement to see your month."
        action={{ href: "/settings#upload", label: "Go to Settings" }}
      />
    );
  }

  // ?month=YYYY-MM, else the month the data reaches. ?day= only counts inside that month.
  const asked = one(query.month);
  const month = asked !== null && MONTH.test(asked) ? asked : meta.data.data_up_to.slice(0, 7);
  const askedDay = one(query.day);
  const asksDay =
    askedDay !== null && DAY.test(askedDay) && askedDay.startsWith(`${month}-`) ? askedDay : null;

  const [calendar, forecast, spending, cover, subscriptions, ious, odd, coverage] =
    await Promise.all([
      apiGet<MonthCalendar>(`/insights/calendar/${month}`),
      apiGet<Forecast>("/insights/forecast"),
      apiGet<SpendingMonth>("/insights/spending"),
      apiGet<EmergencyCover>("/insights/emergency-cover"),
      apiGet<RecurringReport>("/insights/subscriptions"),
      apiGet<IousReport>("/ious"),
      apiGet<OddCharge[]>("/insights/odd-charges"),
      apiGet<AccountCoverage[]>("/insights/coverage"),
    ]);

  const day = calendar.ok ? (asksDay ?? defaultDay(calendar.data)) : null;
  const chosen = calendar.ok ? calendar.data.days.find((d) => d.day === day) : undefined;
  // Only a day the data reaches has payments to list.
  const txns =
    chosen !== undefined && chosen.spent_rupees !== null
      ? await apiGet<TxnPage>(`/transactions?day=${chosen.day}&page_size=100`)
      : null;

  return (
    <div className={styles.page}>
      {coverage.ok && <CoverageWarning coverage={coverage.data} />}
      <div className={styles.grid}>
        <section className={styles.main} aria-labelledby="month-title">
          <div className={styles.head}>
            <div className={styles.nav}>
              <Link
                href={`/?month=${shiftMonth(month, -1)}`}
                className={`ib ${styles.arrow}`}
                aria-label="Previous month"
              >
                ‹
              </Link>
              <h1 id="month-title" className={`h ${styles.month}`}>
                {formatMonth(month)}
              </h1>
              <Link
                href={`/?month=${shiftMonth(month, 1)}`}
                className={`ib ${styles.arrow}`}
                aria-label="Next month"
              >
                ›
              </Link>
            </div>
            <p className={styles.legend}>
              <span className={styles.key}>
                <span className={styles.spentKey} aria-hidden="true" />
                Spent that day
              </span>
              <span className={styles.key}>
                <span className={styles.dueKey} aria-hidden="true" />
                Card bill due
              </span>
              <span className="n">Data up to {formatDay(meta.data.data_up_to)}</span>
            </p>
          </div>
          {calendar.ok ? (
            <Calendar
              calendar={calendar.data}
              selected={chosen?.day ?? null}
              flags={odd.ok ? flagsOf(odd.data) : {}}
            />
          ) : (
            <Notice>
              {calendar.status === 404 ? "No statements cover this month." : calendar.detail}
            </Notice>
          )}
        </section>

        {/* The side column: the picked day, until salary, then odd charges at its foot. */}
        <aside className={styles.side} aria-label="The chosen day, salary and alerts">
          {chosen !== undefined && calendar.ok && (
            <DayList
              day={chosen}
              today={calendar.data.today}
              dataTo={calendar.data.data_to}
              txns={txns}
            />
          )}
          <SideTop forecast={forecast} />
          <SideCards odd={odd} />
        </aside>

        <section className={styles.row} aria-label="This month in short">
          <SummaryCards
            spending={spending}
            cover={cover}
            subscriptions={subscriptions}
            ious={ious}
          />
        </section>
      </div>
    </div>
  );
}
