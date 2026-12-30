import type { Schedule } from "./types";

export const dayKey = (date: Date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
export const addDays = (date: Date, days: number) => new Date(date.getFullYear(), date.getMonth(), date.getDate() + days);
/** The Monday of the week that `date` is in. */
export const weekStart = (date: Date) => addDays(date, -((date.getDay() + 6) % 7));

type When = Pick<Schedule, "repeat" | "days" | "date" | "time">;

export function runsOn(when: When, day: Date): boolean {
  if (when.repeat === "once") return when.date === dayKey(day);
  return when.repeat === "daily" || when.days.includes(day.getDay());
}
export function atTime(day: Date, time: string): Date {
  const [hours, minutes] = time.split(":").map(Number);
  return new Date(day.getFullYear(), day.getMonth(), day.getDate(), hours, minutes);
}
/** The next time after `now`, or nothing when the schedule is over. */
export function nextRun(when: When, now: Date): Date | undefined {
  if (when.repeat === "once") {
    if (!when.date) return undefined;
    const [year, month, day] = when.date.split("-").map(Number);
    const at = atTime(new Date(year, month - 1, day), when.time);
    return at > now ? at : undefined;
  }
  for (let i = 0; i <= 7; i++) {
    const day = addDays(now, i);
    const at = atTime(day, when.time);
    if (runsOn(when, day) && at > now) return at;
  }
  return undefined;
}
