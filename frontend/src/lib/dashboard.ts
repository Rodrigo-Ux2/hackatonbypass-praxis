import type { components } from "./api-types";

type Point = components["schemas"]["DashboardPoint"];

export type Granularity = "day" | "week" | "month" | "quarter";
export const GRANULARITIES: Record<Granularity, { name: string; short: string }> = {
  day: { name: "Diaria", short: "Día" },
  week: { name: "Semanal", short: "Semana" },
  month: { name: "Mensual", short: "Mes" },
  quarter: { name: "Trimestral", short: "Trimestre" },
};
export const isGranularity = (value: unknown): value is Granularity => typeof value === "string" && value in GRANULARITIES;

const DAY = 86_400_000;
const utc = (iso: string) => new Date(`${iso.slice(0, 10)}T00:00:00Z`);
const iso = (date: Date) => date.toISOString().slice(0, 10);

/** Grouping that keeps the charts readable: about 30 days, 13 to 26 weeks or 12 months. */
export function defaultGranularity(start: string, end: string): Granularity {
  const days = (utc(end).getTime() - utc(start).getTime()) / DAY + 1;
  return days <= 45 ? "day" : days <= 200 ? "week" : "month";
}

/** An interval cut by the edges of the range covers less than its calendar week (Monday to Sunday), month or quarter. */
export function isPartial(point: Point, group: Granularity) {
  if (group === "day") return false;
  const day = utc(point.start);
  let first: Date, last: Date;
  if (group === "week") {
    first = new Date(day.getTime() - ((day.getUTCDay() + 6) % 7) * DAY);
    last = new Date(first.getTime() + 6 * DAY);
  } else {
    const months = group === "month" ? 1 : 3;
    const month = day.getUTCMonth() - (day.getUTCMonth() % months);
    first = new Date(Date.UTC(day.getUTCFullYear(), month, 1));
    last = new Date(Date.UTC(day.getUTCFullYear(), month + months, 0));
  }
  return point.start !== iso(first) || point.end !== iso(last);
}

const month = new Intl.DateTimeFormat("es-CO", { month: "short", timeZone: "UTC" });
// Intl writes "22 de sept"; without the "de" the labels fit on axes and next to the figures.
const dayMonth = (day: Date) => `${day.getUTCDate()} ${month.format(day)}`;
const quarter = (day: Date) => `T${Math.floor(day.getUTCMonth() / 3) + 1}`;

/** Axis label of an interval: "22 sept", "sept 2026" or "T3 2026". */
export function intervalLabel(start: string, group: Granularity) {
  const day = utc(start);
  if (group === "quarter") return `${quarter(day)} ${day.getUTCFullYear()}`;
  if (group === "month") return `${month.format(day)} ${day.getUTCFullYear()}`;
  return dayMonth(day);
}

/** What a comparison covers, with the year implied: "sept vs. ago", "sem. 22 sept vs. anterior". */
export function comparisonLabel(after: string, before: string, group: Granularity, consecutive: boolean) {
  const [a, b] = [utc(after), utc(before)];
  if (group === "quarter") return `${quarter(a)} vs. ${quarter(b)}`;
  if (group === "month") return `${month.format(a)} vs. ${month.format(b)}`;
  const prefix = group === "week" ? "sem. " : "";
  return `${prefix}${dayMonth(a)} vs. ${consecutive ? (group === "week" ? "sem. anterior" : "día anterior") : `${prefix}${dayMonth(b)}`}`;
}
