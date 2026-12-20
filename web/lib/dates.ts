// Dates arrive as ISO text ("2026-12-14"). They are read as text, so the reader's time
// zone can never move a day.

const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

function parts(iso: string): { year: string; month: string; day: number | null } {
  const [year, month, day] = iso.split("-");
  const name = MONTHS[Number(month) - 1];
  const badDay = day !== undefined && !/^\d{1,2}$/.test(day);
  if (!year || name === undefined || badDay) throw new Error(`not an ISO date: ${iso}`);
  return { year, month: name, day: day === undefined ? null : Number(day) };
}

/** "2026-12-14" -> "14 Dec". */
export function formatDay(iso: string): string {
  const { month, day } = parts(iso);
  if (day === null) throw new Error(`not an ISO date: ${iso}`);
  return `${day} ${month.slice(0, 3)}`;
}

/** "2026-12-01" or "2026-12" -> "December 2026". */
export function formatMonth(iso: string): string {
  const { year, month } = parts(iso);
  return `${month} ${year}`;
}

const INDIA_DAY = new Intl.DateTimeFormat("en-CA", {
  timeZone: "Asia/Kolkata",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

/** A moment from the API ("2026-12-11T20:00:00+00:00") -> its day in India, "12 Dec". */
export function formatInstantDay(iso: string): string {
  const when = new Date(iso);
  if (Number.isNaN(when.getTime())) throw new Error(`not an ISO time: ${iso}`);
  const p = Object.fromEntries(INDIA_DAY.formatToParts(when).map((x) => [x.type, x.value]));
  return formatDay(`${p.year}-${p.month}-${p.day}`);
}

/** "19-12-2026" from "2026-12-19": the day a remembered fact was told. */
export function toldDay(iso: string): string {
  return iso.split("-").reverse().join("-");
}
