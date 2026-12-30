import { useState, type ReactNode } from "react";
import { useApp } from "../core/app";
import { flashMethod, testType } from "../core/config";
import { useFormat } from "../core/format";
import { count, isActive, jobProgress, jobStatus } from "../core/jobs";
import { go, link } from "../core/router";
import type { Job, JobKind, Snapshot, Task } from "../core/types";
import { Button, Dialog, Empty, Facts, Items, Muted, PageHead, Panel, Progress, Stack, StatusPill, Steps, Tiles, Two } from "../ui/basic";
import { Collection, type Column } from "../ui/collection";
import { Log } from "../ui/log";
import { Matrix } from "../ui/matrix";

const home: Record<JobKind, string> = { download: "images", flash: "flashing", test: "testing" };
export const jobLink = (job: Job) => job.kind === "download" ? link("images") : link(home[job.kind], job.id);
export const deviceName = (data: Snapshot, id?: string) => data.devices.find((device) => device.id === id)?.name ?? id ?? "";
const statuses = ["running", "queued", "done", "failed", "error", "cancelled"] as const;

/** Stopping a flash halfway can leave a device that does not start, so that always asks first. */
function Stop({ tasks, look, size, children }: { tasks: Task[]; look?: "danger"; size?: "small"; children: ReactNode }) {
  const { api, t } = useApp();
  const [asking, setAsking] = useState(false);
  const active = tasks.filter((task) => isActive(task.status));
  const stop = () => { setAsking(false); void api.cancelTasks(active.map((task) => task.id)); };
  return <><Button look={look} size={size} icon="stop" disabled={!active.length} onClick={() => active.some((task) => task.kind === "flash" && task.status === "running") ? setAsking(true) : stop()}>{children}</Button>
    <Dialog open={asking} title={t("flash.askStop")} onClose={() => setAsking(false)} actions={<><Button onClick={() => setAsking(false)}>{t("flash.keepGoing")}</Button><Button look="danger-solid" icon="stop" onClick={stop}>{t("action.stop")}</Button></>}><p>{t("flash.askStopAbout")}</p></Dialog></>;
}

/** The list of flashes and the list of test runs. */
export function JobList({ kind }: { kind: "flash" | "test" }) {
  const { config, data, t, text } = useApp();
  const { when } = useFormat();
  const jobs = data.jobs.filter((job) => job.kind === kind);
  const what = (job: Job) => kind === "flash" ? data.images.find((image) => image.id === job.tasks[0]?.imageId)?.version ?? "" : job.parts.map((part) => text(testType(config, part.typeId).label)).join(", ");
  const devices = (job: Job) => new Set(job.tasks.map((task) => task.deviceId)).size;
  const columns: Column<Job>[] = [
    { id: "name", label: t("job.name"), show: (job) => <Two first={<b>{job.name}</b>} second={`#${job.number}`} />, sort: (job) => job.number },
    { id: "what", label: t(kind === "flash" ? "setup.image" : "setup.tests"), show: what, sort: what },
    { id: "devices", label: t("nav.devices"), show: devices, sort: devices, right: true },
    { id: "status", label: t("job.status"), show: (job) => <StatusPill status={jobStatus(job)} kind={kind} />, sort: (job) => statuses.indexOf(jobStatus(job) as "done") },
    { id: "result", label: t("job.progress"), show: (job) => isActive(jobStatus(job)) ? <Progress value={jobProgress(job)} label={`${Math.floor(jobProgress(job))}%`} /> : <span className="num">{count(job.tasks, "done")}/{job.tasks.length} {t(kind === "test" ? "job.passed" : "job.finished")}</span>, sort: jobProgress },
    { id: "by", label: t("job.by"), show: (job) => job.by, sort: (job) => job.by, hidden: true },
    { id: "time", label: t("job.started"), show: (job) => when(job.createdAt), sort: (job) => job.createdAt },
  ];
  const all = jobs.flatMap((job) => job.tasks);
  const create = <Button look="primary" icon="plus" to={link(home[kind], "new")}>{t(`new.${kind}`)}</Button>;
  return <>
    <PageHead tab title={t(kind === "flash" ? "nav.flashing" : "nav.testing")} about={t(kind === "flash" ? "flash.about" : "test.about")} actions={create} />
    <Stack>
      <Tiles items={[
        { icon: "refresh", value: count(all, "running"), label: t("job.runningNow"), tone: "info" }, { icon: "clock", value: count(all, "queued"), label: t("job.waiting") },
        { icon: "check", value: count(all, "done"), label: t(kind === "test" ? "job.passedLong" : "job.finishedLong"), tone: "good" }, { icon: "close", value: count(all, "failed", "error"), label: t("job.failedLong"), tone: "bad" },
      ]} />
      <Collection name={home[kind]} rows={jobs} columns={columns} to={jobLink} search={(job) => `${job.name} ${job.number} ${what(job)} ${job.tasks.map((task) => deviceName(data, task.deviceId)).join(" ")}`}
        filters={[
          { id: "status", label: t("job.status"), options: statuses.map((status) => ({ value: status, label: kind === "test" && status === "done" ? "PASS" : kind === "test" && status === "failed" ? "FAIL" : t(`status.${status}`) })), match: (job, value) => jobStatus(job) === value },
          { id: "type", label: t(kind === "flash" ? "setup.method" : "job.type"), options: (kind === "flash" ? config.flashMethods : config.testTypes).map((type) => ({ value: type.id, label: text(type.label) })), match: (job, value) => job.parts.some((part) => part.typeId === value) },
          { id: "device", label: t("nav.devices"), options: data.devices.map((device) => ({ value: device.id, label: device.name })), match: (job, value) => job.tasks.some((task) => task.deviceId === value) },
        ]}
        actions={(rows) => <Stop size="small" tasks={rows.flatMap((job) => job.tasks)}>{t("action.stop")}</Stop>}
        empty={{ icon: kind === "flash" ? "bolt" : "cases", title: t("job.none"), action: create }} />
    </Stack>
  </>;
}

/** One flash or one test run: the numbers, every task, and the log of the chosen task. */
export function JobPage({ kind, id }: { kind: "flash" | "test"; id: string }) {
  const { api, config, data, t, text } = useApp();
  const { when, duration } = useFormat();
  const [chosen, setChosen] = useState<string>();
  const job = data.jobs.find((item) => item.id === id);
  const back = { label: t(kind === "flash" ? "nav.flashing" : "nav.testing"), to: link(home[kind]) };
  if (!job) return <Panel><Empty icon="search" title={t("job.missing")}><Button to={back.to}>{back.label}</Button></Empty></Panel>;
  const active = job.tasks.filter((task) => isActive(task.status));
  const bad = job.tasks.filter((task) => task.status === "failed" || task.status === "error" || task.status === "cancelled");
  // Without a choice the page shows what the user most likely looks for: a failure, or what runs now.
  const task = job.tasks.find((item) => item.id === chosen) ?? bad[0] ?? job.tasks.find((item) => item.status === "running") ?? job.tasks[0];
  const image = data.images.find((item) => item.id === job.tasks[0]?.imageId);
  const ids = [...new Set(job.tasks.map((item) => item.deviceId!))];
  const again = async () => go(link(home[kind], await api.startJob({ kind, name: job.name, parts: job.parts, deviceIds: ids, imageId: image?.id })));
  return <>
    <PageHead title={job.name} crumbs={[back]} status={<StatusPill status={jobStatus(job)} kind={kind} />} about={`#${job.number}, ${when(job.createdAt)}, ${job.by}${image ? `, ${image.version}` : ""}`} actions={<>
      {bad.length > 0 && <Button icon="refresh" onClick={() => void api.retryTasks(bad.map((item) => item.id))}>{t("job.retry", { n: bad.length })}</Button>}
      {active.length > 0 ? <Stop look="danger" tasks={active}>{t("job.stopAll")}</Stop> : <Button look="primary" icon="run" disabled={kind === "flash" && !image} onClick={() => void again()}>{t("job.again")}</Button>}</>} />
    <Stack>
      <Tiles items={[
        { icon: "refresh", value: count(job.tasks, "running"), label: t("job.runningNow"), tone: "info" }, { icon: "clock", value: count(job.tasks, "queued"), label: t("job.waiting") },
        { icon: "check", value: count(job.tasks, "done"), label: t(kind === "test" ? "job.passedLong" : "job.finishedLong"), tone: "good" }, { icon: "close", value: count(job.tasks, "failed", "error"), label: t("job.failedLong"), tone: "bad" },
      ]} />
      {kind === "test"
        ? <Matrix rows={job.parts.map((part, i) => ({ part: i, label: text(testType(config, part.typeId).label), icon: testType(config, part.typeId).icon }))} columns={ids.map((device) => ({ id: device, label: deviceName(data, device), to: link("devices", device) }))} tasks={job.tasks} chosen={task?.id} onChoose={setChosen} />
        : <Panel flush><Items empty="" items={job.tasks.map((item) => ({ key: item.id, icon: "device", first: <b>{deviceName(data, item.deviceId)}</b>, second: <Steps steps={flashMethod(config, item.typeId).steps.map(text)} now={item.step} finished={item.status === "done"} />, end: <span className="row"><span className="num small">{item.status === "running" ? `${Math.floor(item.progress)}%` : ""}</span><StatusPill status={item.status} kind={kind} /><Button size="small" pressed={item.id === task?.id} onClick={() => setChosen(item.id)}>{t("job.log")}</Button></span> }))} /></Panel>}
      {task && <Panel title={`${task.name}, ${deviceName(data, task.deviceId)}`} actions={<><StatusPill status={task.status} kind={kind} />{isActive(task.status) ? <Stop size="small" tasks={[task]}>{t("action.stop")}</Stop> : <Button size="small" icon="refresh" onClick={() => void api.retryTasks([task.id])}>{t("action.retry")}</Button>}</>}>
        <Stack><Facts items={[[t("job.started"), task.startedAt ? when(task.startedAt) : "–"], [t("job.duration"), task.startedAt ? duration((task.endedAt ?? Date.now()) - task.startedAt) : "–"], ...(kind === "test" ? [[t("job.result"), task.result ?? <Muted>{t("job.notYet")}</Muted>] as [string, ReactNode]] : [])]} /><Log lines={task.log} /></Stack>
      </Panel>}
    </Stack>
  </>;
}
