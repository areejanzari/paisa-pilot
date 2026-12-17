import Link from "next/link";
import { Card } from "@/components/ui/Card";
import type { ApiResult } from "@/lib/result";
import { formatRupees, toNumber } from "@/lib/rupees";
import type {
  EmergencyCover,
  Forecast,
  IousReport,
  OddCharge,
  RecurringReport,
  SpendingMonth,
} from "@/lib/types";
import { MonthSoFar } from "./MonthSoFar";
import { OddCharges } from "./OddCharges";
import { UntilSalary } from "./UntilSalary";
import styles from "./SideCards.module.css";

// Home's cards, in three parts (as in night-home.html): in the side column, SideTop (until
// salary) under the day panel and SideCards at its foot; SummaryCards is the row of four
// under the calendar.

type SummaryProps = {
  spending: ApiResult<SpendingMonth>;
  cover: ApiResult<EmergencyCover>;
  subscriptions: ApiResult<RecurringReport>;
  ious: ApiResult<IousReport>;
};

/** A card whose figures could not be read: its title and the API's words. */
function Failed({ title, detail }: { title: string; detail: string }) {
  return (
    <Card className={styles.tile}>
      <span className={styles.label}>{title}</span>
      <span className={styles.text}>{detail}</span>
    </Card>
  );
}

function Cover({ cover }: { cover: EmergencyCover }) {
  const months = cover.cover_months;
  // For drawing only.
  const width =
    months === null || cover.target_months <= 0
      ? 0
      : Math.min(100, (toNumber(months) / cover.target_months) * 100);
  return (
    <Link href="/insights" className={`tile card ${styles.tile}`}>
      <span className={styles.label}>Emergency cover</span>
      {months === null ? (
        <>
          <span className={`n ${styles.big}`}>—</span>
          <span className={styles.text}>Not enough months of spending yet to work this out.</span>
        </>
      ) : (
        <>
          <span className={`n ${styles.big}`}>
            {months} <span className={styles.unit}>of {cover.target_months} months</span>
          </span>
          <span className="hb" aria-hidden="true">
            <span className="tr">
              <i style={{ width: `${width}%` }} />
            </span>
          </span>
          <span className={styles.text}>of essential spending, held in savings.</span>
        </>
      )}
      {cover.stale && <span className={styles.text}>The balance may be out of date.</span>}
    </Link>
  );
}

function Subscriptions({ report }: { report: RecurringReport }) {
  const subs = report.subscriptions;
  const rises = subs.active.flatMap((s) =>
    s.price_rise === null ? [] : [{ key: s.payee_key, name: s.name, rise: s.price_rise }],
  );
  return (
    <Link href="/insights" className={`tile card ${styles.tile}`}>
      <span className={styles.label}>{`Subscriptions · ${subs.active.length} active`}</span>
      <span className={`n ${styles.big}`}>
        {formatRupees(subs.monthly_total_rupees)} <span className={styles.unit}>a month</span>
      </span>
      {rises.length === 0 ? (
        <span className={styles.text}>No price rises.</span>
      ) : (
        rises.map(({ key, name, rise }) => (
          <span key={key} className={styles.text}>
            {`${name} went up from ${formatRupees(rise.previous_rupees)} ` +
              `to ${formatRupees(rise.latest_rupees)}.`}
          </span>
        ))
      )}
    </Link>
  );
}

function Owed({ report }: { report: IousReport }) {
  // Picking who still owes something; the amounts shown are the API's own text.
  const people = report.ious.filter((s) => toNumber(s.outstanding_rupees) > 0);
  return (
    <Link href="/who-owes-me" className={`tile card ${styles.tile}`}>
      <span className={styles.label}>Owed to you</span>
      <span className={`n ${styles.big}`}>{formatRupees(report.owed_rupees)}</span>
      <span className={styles.text}>
        {people.length === 0
          ? "Nobody owes you anything right now."
          : people
              .map((s) => `${s.iou.person} ${formatRupees(s.outstanding_rupees)}`)
              .join(" · ")}
      </span>
    </Link>
  );
}

/** The side column's top card, under the day panel: money left until salary. */
export function SideTop({ forecast }: { forecast: ApiResult<Forecast> }) {
  return forecast.ok ? (
    <UntilSalary forecast={forecast.data} />
  ) : (
    <Failed title="Until salary" detail={forecast.detail} />
  );
}

/** The foot of the side column: odd charges (nothing when there are none). */
export function SideCards({ odd }: { odd: ApiResult<OddCharge[]> }) {
  if (!odd.ok) return <Failed title="Worth a second look" detail={odd.detail} />;
  return odd.data.length > 0 ? <OddCharges charges={odd.data} /> : null;
}

/** The row of four under the calendar, in order. */
export function SummaryCards({ spending, cover, subscriptions, ious }: SummaryProps) {
  return (
    <>
      {spending.ok ? (
        <MonthSoFar spending={spending.data} />
      ) : (
        <Failed title="This month so far" detail={spending.detail} />
      )}
      {cover.ok ? (
        <Cover cover={cover.data} />
      ) : (
        <Failed title="Emergency cover" detail={cover.detail} />
      )}
      {subscriptions.ok ? (
        <Subscriptions report={subscriptions.data} />
      ) : (
        <Failed title="Subscriptions" detail={subscriptions.detail} />
      )}
      {ious.ok ? <Owed report={ious.data} /> : <Failed title="Owed to you" detail={ious.detail} />}
    </>
  );
}
