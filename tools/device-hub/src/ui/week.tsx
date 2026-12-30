import { useApp } from "../core/app";
import { useFormat } from "../core/format";
import { addDays, dayKey, runsOn, weekStart } from "../core/schedule";
import type { Schedule } from "../core/types";
import { Icon } from "./icons";

/** One week, Monday first. Turned off schedules stay visible but pale. */
export function Week({ schedules, day, icon, to }: { schedules: Schedule[]; day: Date; icon(schedule: Schedule): string; to(schedule: Schedule): string }) {
  const { t } = useApp();
  const { weekday, day: name } = useFormat();
  const first = weekStart(day);
  const today = dayKey(new Date());
  return <div className="scroll"><div className="week">{Array.from({ length: 7 }, (_, i) => addDays(first, i)).map((date) => {
    const list = schedules.filter((schedule) => runsOn(schedule, date)).sort((a, b) => a.time.localeCompare(b.time));
    return <section key={dayKey(date)} className={dayKey(date) === today ? "today" : undefined} aria-label={weekday(date)}><header><b>{weekday(date)}</b><span className="muted small">{name(date)}</span></header>
      {list.map((schedule) => <a key={schedule.id} href={to(schedule)} className={schedule.enabled ? "event" : "event off"}><span className="row tight"><Icon name={icon(schedule)} /><b className="num">{schedule.time}</b></span><span>{schedule.name}</span>{!schedule.enabled && <span className="muted small">{t("schedule.off")}</span>}</a>)}
    </section>;
  })}</div></div>;
}
