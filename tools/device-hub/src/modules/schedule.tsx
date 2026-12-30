import { useState } from "react";
import { useApp } from "../core/app";
import { check } from "../core/form";
import { useFormat } from "../core/format";
import { go, link } from "../core/router";
import { addDays, dayKey, nextRun, weekStart } from "../core/schedule";
import type { Field, JobKind, Repeat, Schedule, Values } from "../core/types";
import { Button, Dialog, Empty, Muted, PageHead, Panel, Row, Stack } from "../ui/basic";
import { Collection, type Column } from "../ui/collection";
import { Composer } from "../ui/composer";
import { Choices, fieldKinds, Form } from "../ui/fields";
import { Week } from "../ui/week";
import { complete, newSetup, typeOf, useSetup } from "./job-setup";
import { kindIcon } from "./overview";

const kinds: JobKind[] = ["test", "flash", "download"];

function useRepeat() {
  const { t } = useApp();
  const { weekday, day } = useFormat();
  const monday = weekStart(new Date());
  const dayNames = [1, 2, 3, 4, 5, 6, 0].map((value, i) => ({ value: String(value), label: weekday(addDays(monday, i)) }));
  const say = (schedule: Schedule) => schedule.repeat === "daily" ? t("repeat.daily") : schedule.repeat === "once" ? day(new Date(`${schedule.date}T00:00`)) : dayNames.filter((item) => schedule.days.includes(Number(item.value))).map((item) => item.label).join(", ");
  return { dayNames, say };
}

export function Schedules() {
  const { api, config, data, t, text } = useApp();
  const { when, dayMonth } = useFormat();
  const { say } = useRepeat();
  const [week, setWeek] = useState(0);
  const shown = addDays(new Date(), week * 7);
  const monday = weekStart(shown);
  const next = (schedule: Schedule) => schedule.enabled ? nextRun(schedule, new Date()) : undefined;
  const Switch = fieldKinds.toggle;
  const what = (schedule: Schedule) => schedule.parts.map((part) => text(typeOf(config, schedule.kind, part.typeId).label)).join(", ");
  const columns: Column<Schedule>[] = [
    { id: "name", label: t("job.name"), show: (schedule) => <b>{schedule.name}</b>, sort: (schedule) => schedule.name },
    { id: "kind", label: t("schedule.action"), show: (schedule) => t(`kind.${schedule.kind}`), sort: (schedule) => schedule.kind },
    { id: "what", label: t("job.type"), show: what },
    { id: "devices", label: t("nav.devices"), show: (schedule) => schedule.kind === "download" ? "–" : schedule.deviceIds.length, sort: (schedule) => schedule.deviceIds.length, right: true },
    { id: "repeat", label: t("schedule.repeat"), show: (schedule) => <>{say(schedule)}, <span className="num">{schedule.time}</span></> },
    { id: "next", label: t("schedule.next"), show: (schedule) => { const at = next(schedule); return at ? when(at) : <Muted>{t(schedule.enabled ? "schedule.over" : "schedule.off")}</Muted>; }, sort: (schedule) => next(schedule)?.getTime() ?? Infinity },
    { id: "enabled", label: t("schedule.on"), show: (schedule) => <Switch field={{ id: "on", kind: "toggle", label: t("schedule.on") }} id={`on-${schedule.id}`} value={schedule.enabled} invalid={false} onChange={(enabled) => void api.saveSchedule({ ...schedule, enabled: enabled === true })} />, sort: (schedule) => Number(!schedule.enabled) },
  ];
  const create = <Button look="primary" icon="plus" to={link("schedule", "new")}>{t("schedule.new")}</Button>;
  return <>
    <PageHead tab title={t("nav.schedule")} about={t("schedule.about")} actions={create} />
    <Stack>
      <Panel flush title={`${dayMonth(monday)} – ${dayMonth(addDays(monday, 6))}`} actions={<Row><Button size="small" icon="back" label={t("schedule.before")} onClick={() => setWeek(week - 1)} /><Button size="small" disabled={week === 0} onClick={() => setWeek(0)}>{t("schedule.thisWeek")}</Button><Button size="small" icon="right" label={t("schedule.after")} onClick={() => setWeek(week + 1)} /></Row>}>
        <Week schedules={data.schedules} day={shown} icon={(schedule) => kindIcon[schedule.kind]} to={(schedule) => link("schedule", schedule.id)} />
      </Panel>
      <Collection name="schedules" rows={data.schedules} columns={columns} to={(schedule) => link("schedule", schedule.id)} search={(schedule) => `${schedule.name} ${what(schedule)}`}
        filters={[{ id: "kind", label: t("schedule.action"), options: kinds.map((kind) => ({ value: kind, label: t(`kind.${kind}`) })), match: (schedule, value) => schedule.kind === value }]}
        actions={(rows, clear) => <><Button size="small" icon="run" onClick={() => { rows.forEach((row) => void api.startJob(row)); clear(); }}>{t("schedule.runNow")}</Button><Button size="small" look="danger" icon="trash" onClick={() => { void api.removeSchedules(rows.map((row) => row.id)); clear(); }}>{t("action.remove")}</Button></>}
        empty={{ icon: "schedule", title: t("schedule.none"), action: create }} />
    </Stack>
  </>;
}

/** Makes a new schedule, or changes the one with this id. */
export function EditSchedule({ id }: { id?: string }) {
  const { api, config, data, t } = useApp();
  const { when: format } = useFormat();
  const { dayNames } = useRepeat();
  const old = data.schedules.find((schedule) => schedule.id === id);
  const [setup, setSetup] = useState(() => old ? complete(config, { kind: old.kind, parts: old.parts, deviceIds: old.deviceIds, imageId: old.imageId }) : newSetup(config, "test"));
  const [when, setWhen] = useState<Values>(() => ({ name: old?.name ?? "", repeat: old?.repeat ?? "daily", days: (old?.days.length ? old.days : [1, 2, 3, 4, 5]).map(String), date: old?.date ?? dayKey(addDays(new Date(), 1)), time: old?.time ?? "22:00", whenBusy: old?.whenBusy ?? "wait" }));
  const [checked, setChecked] = useState(false);
  const [asking, setAsking] = useState(false);
  const { sections, rows, suggested, good, ready } = useSetup(setup, setSetup, checked);
  const back = { label: t("nav.schedule"), to: link("schedule") };
  if (id && !old) return <Panel><Empty icon="search" title={t("schedule.missing")}><Button to={back.to}>{back.label}</Button></Empty></Panel>;
  const fields: Field[] = [
    { id: "repeat", kind: "segments", label: t("schedule.repeat"), options: (["once", "daily", "weekly"] as const).map((value) => ({ value, label: t(`repeat.${value}`) })) },
    { id: "time", kind: "time", label: t("schedule.time"), required: true },
    { id: "date", kind: "date", label: t("schedule.date"), required: true, showIf: { field: "repeat", is: "once" } },
    { id: "days", kind: "multi", label: t("schedule.days"), required: true, width: "full", options: dayNames, showIf: { field: "repeat", is: "weekly" } },
    { id: "whenBusy", kind: "segments", label: t("schedule.whenBusy"), options: [{ value: "wait", label: t("schedule.wait") }, { value: "skip", label: t("schedule.skip") }] },
  ];
  const problems = check(fields, when);
  const plan = { repeat: when.repeat as Repeat, days: (when.days as string[]).map(Number), date: when.repeat === "once" ? String(when.date) : undefined, time: String(when.time), whenBusy: when.whenBusy as Schedule["whenBusy"] };
  const badTime = Object.keys(problems).length > 0;
  const next = badTime ? undefined : nextRun(plan, new Date());
  const save = async () => {
    setChecked(true);
    if (!good || badTime || !next) return;
    await api.saveSchedule({ ...ready, ...plan, id, name: String(when.name).trim() || suggested, enabled: old?.enabled ?? true });
    go(link("schedule"));
  };
  return <>
    <PageHead title={old?.name ?? t("schedule.new")} crumbs={[back]} about={t("schedule.newAbout")} actions={old && <Button look="danger" icon="trash" onClick={() => setAsking(true)}>{t("action.remove")}</Button>} />
    <Composer onSubmit={() => void save()} problem={!checked ? undefined : !good || badTime ? t("form.fix") : !next ? t("schedule.past") : undefined}
      summary={{ title: t("setup.summary"), rows: [[t("schedule.action"), t(`kind.${setup.kind}`)], ...rows, [t("schedule.next"), next ? format(next) : <Muted>{t("setup.nothing")}</Muted>]] }}
      actions={<><Form prefix="schedule" fields={[{ id: "name", kind: "text", label: t("setup.name"), placeholder: suggested }]} values={when} onChange={setWhen} /><Button submit look="primary" size="large" icon="schedule">{t("schedule.save")}</Button></>}
      sections={[
        { id: "action", title: t("schedule.action"), content: <Choices name="kind" label={t("schedule.action")} value={setup.kind} choices={kinds.map((kind) => ({ value: kind, icon: kindIcon[kind], label: t(`kind.${kind}`), about: t(`kind.${kind}About`) }))} onChange={(kind) => setSetup(newSetup(config, kind as JobKind, setup.deviceIds))} /> },
        ...sections,
        { id: "when", title: t("schedule.when"), bad: checked && (badTime || !next), content: <Form prefix="when" fields={fields} values={when} onChange={setWhen} problems={checked ? problems : {}} /> },
      ]} />
    <Dialog open={asking} title={t("schedule.askRemove")} onClose={() => setAsking(false)} actions={<><Button onClick={() => setAsking(false)}>{t("action.cancel")}</Button><Button look="danger-solid" icon="trash" onClick={() => { void api.removeSchedules([id!]); go(link("schedule")); }}>{t("action.remove")}</Button></>}><p>{old?.name}</p></Dialog>
  </>;
}
