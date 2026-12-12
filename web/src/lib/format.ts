// Short, human times, durations and sizes for tables, in the viewer's language; the exact timestamp goes in a title attribute.
// Alias-free on purpose: node --test imports it directly.

const rtf = (locale: string) => new Intl.RelativeTimeFormat(locale, { numeric: "auto", style: "short" });
const unit = (locale: string, u: string, n: number, digits = 0) =>
  new Intl.NumberFormat(locale, { style: "unit", unit: u, unitDisplay: u === "byte" ? "narrow" : "short", minimumFractionDigits: digits, maximumFractionDigits: digits }).format(n);

export function ago(iso: string, locale: string, now = new Date()): string {
  const then = new Date(iso);
  const s = (now.getTime() - then.getTime()) / 1000;
  const r = rtf(locale);
  if (s < 60) return r.format(0, "second");
  if (s < 3600) return r.format(-Math.round(s / 60), "minute");
  if (s < 86400) return r.format(-Math.round(s / 3600), "hour");
  if (s < 7 * 86400) return r.format(-Math.round(s / 86400), "day");
  const sameYear = then.getUTCFullYear() === now.getUTCFullYear();
  return new Intl.DateTimeFormat(locale, { day: "numeric", month: "short", ...(sameYear ? {} : { year: "numeric" }), timeZone: "UTC" }).format(then);
}

export function duration(seconds: number, locale: string): string {
  if (seconds < 60) return unit(locale, "second", Math.round(seconds));
  const min = Math.round(seconds / 60);
  return min < 60 ? unit(locale, "minute", min) : `${unit(locale, "hour", Math.floor(min / 60))} ${unit(locale, "minute", min % 60)}`;
}

export function size(bytes: number, locale: string): string {
  if (bytes < 1024) return unit(locale, "byte", bytes);
  const kb = bytes / 1024;
  return kb < 1024 ? unit(locale, "kilobyte", kb, 1) : unit(locale, "megabyte", kb / 1024, 1);
}

/** Month and day of an ISO date (2026-10-29), for chart axes. */
export const monthDay = (isoDate: string, locale: string) =>
  new Intl.DateTimeFormat(locale, { day: "numeric", month: "short", timeZone: "UTC" }).format(new Date(`${isoDate}T00:00:00Z`));

export const number = (n: number, locale: string) => new Intl.NumberFormat(locale).format(n);
