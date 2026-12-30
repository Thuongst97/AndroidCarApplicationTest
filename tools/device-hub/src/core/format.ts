import { useApp } from "./app";
import { addDays, dayKey } from "./schedule";

export const size = (mb: number) => mb >= 1000 ? `${(mb / 1000).toFixed(2)} GB` : `${Math.round(mb)} MB`;

/** Dates and times are written the same way on every page. */
export function useFormat() {
  const { lang, t } = useApp();
  const locale = lang === "vi" ? "vi-VN" : "en-GB";
  const time = (at: number | Date) => new Intl.DateTimeFormat(locale, { hour: "2-digit", minute: "2-digit", hour12: false }).format(at);
  const dayMonth = (at: number | Date) => new Intl.DateTimeFormat(locale, { day: "2-digit", month: "2-digit" }).format(at);
  const day = (at: number | Date) => {
    const date = new Date(at), today = new Date();
    if (dayKey(date) === dayKey(today)) return t("time.today");
    if (dayKey(date) === dayKey(addDays(today, 1))) return t("time.tomorrow");
    if (dayKey(date) === dayKey(addDays(today, -1))) return t("time.yesterday");
    return dayMonth(date);
  };
  const weekday = (date: Date) => new Intl.DateTimeFormat(locale, { weekday: "short" }).format(date);
  const clock = (at: number | Date) => new Intl.DateTimeFormat(locale, { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false }).format(at);
  const duration = (ms: number) => {
    const minutes = Math.floor(ms / 60_000);
    if (minutes < 1) return t("time.seconds", { n: Math.max(0, Math.floor(ms / 1000)) });
    return minutes < 60 ? t("time.minutes", { n: minutes }) : minutes % 60 === 0 ? t("time.hour", { h: minutes / 60 }) : t("time.hours", { h: Math.floor(minutes / 60), m: minutes % 60 });
  };
  /** Time that is left. Rounded up, and with seconds in the last minutes. */
  const left = (ms: number) => {
    const seconds = Math.max(0, Math.ceil(ms / 1000));
    return seconds < 600 ? `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}` : duration(Math.ceil(seconds / 60) * 60_000);
  };
  return { left, time, dayMonth, clock, day, weekday, duration, when: (at: number | Date) => `${day(at)} ${time(at)}` };
}
