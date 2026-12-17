"use client";

import { useRouter } from "next/navigation";
import { Chip } from "@/components/ui/Chip";
import { formatMonth } from "@/lib/dates";
import { formatRupees, toNumber } from "@/lib/rupees";
import type { CalendarDay, DayEvent, MonthCalendar } from "@/lib/types";
import { daysInMonth, mondayIndex, monthName, plural, shiftMonth } from "./words";
import styles from "./Calendar.module.css";

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const TONE = { card_bill: "due", salary: "ok", regular: "muted" } as const;

type Props = {
  calendar: MonthCalendar;
  /** The day whose list is open, as ISO text. */
  selected: string | null;
  /** ISO day -> what an odd charge on that day was ("Charged twice"). */
  flags: Record<string, string>;
};

type Cell = { out: number } | { day: CalendarDay };

function chipText(event: DayEvent): string {
  return event.amount_rupees === null
    ? event.label
    : `${event.label} ${formatRupees(event.amount_rupees)}`;
}

function eventWords(event: DayEvent): string {
  const amount = event.amount_rupees === null ? null : formatRupees(event.amount_rupees);
  if (event.kind === "card_bill") {
    return amount === null ? `${event.label} bill due` : `${event.label} bill ${amount} due`;
  }
  if (event.kind === "salary") return amount === null ? "salary expected" : `salary ${amount}`;
  const words = amount === null ? event.label : `${event.label} ${amount}`;
  return event.expected ? `${words} expected` : words;
}

/** Leading days of the month before, the month's own days, then days of the month after, in
 * weeks of seven starting on Monday. */
function weeks(calendar: MonthCalendar): Cell[][] {
  const cells: Cell[] = [];
  if (calendar.days.length > 0) {
    const lead = mondayIndex(calendar.days[0].day);
    const before = daysInMonth(shiftMonth(calendar.month.slice(0, 7), -1));
    for (let i = lead; i > 0; i--) cells.push({ out: before - i + 1 });
  }
  for (const day of calendar.days) cells.push({ day });
  for (let n = 1; cells.length % 7 !== 0; n++) cells.push({ out: n });
  const rows: Cell[][] = [];
  for (let i = 0; i < cells.length; i += 7) rows.push(cells.slice(i, i + 7));
  return rows;
}

/** The month as a table, Monday first. Each day is a button that opens that day's list. */
export function Calendar({ calendar, selected, flags }: Props) {
  const router = useRouter();
  const month = calendar.month.slice(0, 7);
  const name = monthName(calendar.month);
  // For sizing the bars only.
  const most = Math.max(
    0,
    ...calendar.days.map((d) => (d.spent_rupees === null ? 0 : toNumber(d.spent_rupees))),
  );

  function dayCell(d: CalendarDay) {
    const number = Number(d.day.slice(8));
    const isToday = d.day === calendar.today;
    const noData = d.spent_rupees === null && d.day > calendar.data_to && d.day < calendar.today;
    const flag = flags[d.day];
    const isSelected = d.day === selected;

    const words: string[] = [];
    if (d.spent_rupees !== null) {
      words.push(`${formatRupees(d.spent_rupees)} spent, ${plural(d.payments, "payment")}`);
    }
    if (isToday) words.push("today");
    if (noData || (isToday && d.spent_rupees === null)) words.push("no data yet");
    if (flag) words.push(flag);
    words.push(...d.events.map(eventWords));
    const head = `${number} ${name}`;

    const classes = [styles.c];
    if (noData) classes.push(styles.nd);
    if (isToday) classes.push(styles.today);
    if (flag) classes.push(styles.flag);
    if (isSelected) classes.push(styles.sel);

    const width = d.spent_rupees !== null && most > 0 ? (toNumber(d.spent_rupees) / most) * 100 : 0;

    return (
      <button
        type="button"
        className={classes.join(" ")}
        aria-label={words.length > 0 ? `${head}: ${words.join(", ")}` : head}
        aria-pressed={isSelected}
        aria-current={isToday ? "date" : undefined}
        onClick={() => router.push(`/?month=${month}&day=${d.day}`, { scroll: false })}
      >
        <b className={isToday ? styles.todayNum : undefined}>{number}</b>
        {isToday && <span className={styles.todayWord}>Today</span>}
        {d.spent_rupees !== null && (
          <>
            <span className={styles.amt}>{formatRupees(d.spent_rupees)}</span>
            <span className="bar" aria-hidden="true">
              <i style={{ width: `${width}%` }} />
            </span>
          </>
        )}
        {noData && <span className={styles.word}>No data yet</span>}
        {flag && <span className={`warn ${styles.word}`}>{flag}</span>}
        {d.events.length > 0 && (
          // On a phone the chips shrink to coloured markers; their words stay in aria-label.
          <span className={styles.marks}>
            {d.events.map((event, i) => (
              <Chip key={i} tone={TONE[event.kind]}>
                {chipText(event)}
              </Chip>
            ))}
          </span>
        )}
      </button>
    );
  }

  return (
    <div className={styles.scroll}>
      <table className={`n ${styles.cal}`}>
        <caption className="sr-only">{formatMonth(calendar.month)}</caption>
        <thead>
          <tr>
            {WEEKDAYS.map((day) => (
              <th key={day} scope="col" className={styles.wd}>
                {day}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {weeks(calendar).map((week, i) => (
            <tr key={i}>
              {week.map((cell, j) => (
                <td key={j}>
                  {"day" in cell ? (
                    dayCell(cell.day)
                  ) : (
                    <div className={styles.out} aria-hidden="true">
                      <b>{cell.out}</b>
                    </div>
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
