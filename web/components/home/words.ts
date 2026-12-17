// Small wording and date helpers shared by the Home pieces (server and browser alike).
// Dates are read as UTC calendar days, so the reader's time zone can never move a day.
import { formatMonth } from "@/lib/dates";
import type { OddCharge } from "@/lib/types";

const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const COUNTS = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"];
const DAY_MS = 86_400_000;

/** "duplicate" -> "Charged twice", and so on. */
export const ODD_KIND: Record<OddCharge["kind"], string> = {
  duplicate: "Charged twice",
  new_fee: "New fee",
  charges_above_usual: "Fees above usual",
  large: "Bigger than usual",
};

/** 2 -> "Two", 12 -> "12". */
export function countWord(count: number): string {
  return COUNTS[count] ?? String(count);
}

/** "1 payment", "3 payments". */
export function plural(count: number, word: string): string {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

function utc(iso: string): number {
  const [year, month, day] = iso.split("-").map(Number);
  return Date.UTC(year, month - 1, day ?? 1);
}

function iso(time: number): string {
  return new Date(time).toISOString().slice(0, 10);
}

/** "2026-12-18" -> "Friday". */
export function weekday(day: string): string {
  return WEEKDAYS[new Date(utc(day)).getUTCDay()];
}

/** Monday = 0 ... Sunday = 6. */
export function mondayIndex(day: string): number {
  return (new Date(utc(day)).getUTCDay() + 6) % 7;
}

/** "2027-01-01" -> "2026-12-31". */
export function dayBefore(day: string): string {
  return iso(utc(day) - DAY_MS);
}

/** Whole days from `from` to `to` (negative when `to` is earlier). */
export function daysBetween(from: string, to: string): number {
  return Math.round((utc(to) - utc(from)) / DAY_MS);
}

/** "2026-12" -> "2026-11" (step -1) or "2027-01" (step 1). */
export function shiftMonth(month: string, step: number): string {
  return iso(Date.UTC(Number(month.slice(0, 4)), Number(month.slice(5, 7)) - 1 + step, 1)).slice(
    0,
    7,
  );
}

/** Days in the month of an ISO date or "YYYY-MM". */
export function daysInMonth(month: string): number {
  return new Date(Date.UTC(Number(month.slice(0, 4)), Number(month.slice(5, 7)), 0)).getUTCDate();
}

/** "2026-12-03" -> "December". */
export function monthName(day: string): string {
  return formatMonth(day).split(" ")[0];
}
