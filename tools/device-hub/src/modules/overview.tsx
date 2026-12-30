import { useApp } from "../core/app";
import { useFormat } from "../core/format";
import { count, deviceTask, isActive, jobProgress, jobStatus } from "../core/jobs";
import { link } from "../core/router";
import { nextRun } from "../core/schedule";
import type { JobKind } from "../core/types";
import { Button, Items, PageHead, Panel, Progress, Split, Stack, StatusPill, Tiles } from "../ui/basic";
import { DeviceCard } from "../ui/device";
import { deviceName, jobLink } from "./job";

export const kindIcon: Record<JobKind, string> = { download: "download", flash: "bolt", test: "cases" };

export function Overview() {
  const { data, t } = useApp();
  const { when, duration } = useFormat();
  const now = Date.now();
  const tasks = data.jobs.flatMap((job) => job.tasks);
  const offline = data.devices.filter((device) => !device.online);
  const running = data.jobs.filter((job) => isActive(jobStatus(job)));
  const recentBad = tasks.filter((task) => (task.status === "failed" || task.status === "error") && (task.endedAt ?? 0) > now - 24 * 3600_000).sort((a, b) => b.endedAt! - a.endedAt!);
  const coming = data.schedules.filter((schedule) => schedule.enabled).flatMap((schedule) => { const at = nextRun(schedule, new Date(now)); return at ? [{ schedule, at }] : []; }).sort((a, b) => a.at.getTime() - b.at.getTime());
  // Devices that do something come first.
  const devices = [...data.devices].sort((a, b) => Number(!deviceTask(data.jobs, a.id)) - Number(!deviceTask(data.jobs, b.id))).slice(0, 6);
  const attention = [
    ...offline.map((device) => ({ key: device.id, icon: "device", first: device.name, second: t("overview.offlineFor", { time: duration(now - device.lastSeen) }), to: link("devices", device.id) })),
    ...recentBad.slice(0, 5).map((task) => { const job = data.jobs.find((item) => item.id === task.jobId)!; return { key: task.id, icon: kindIcon[task.kind], first: task.name, second: `${deviceName(data, task.deviceId)}, ${job.name}`, end: <StatusPill status={task.status} kind={task.kind} />, to: jobLink(job) }; }),
  ];
  return <>
    <PageHead tab title={t("nav.overview")} about={t("overview.about")} actions={<><Button icon="download" to={link("images", "new")}>{t("new.download")}</Button><Button icon="bolt" to={link("flashing", "new")}>{t("new.flash")}</Button><Button look="primary" icon="plus" to={link("testing", "new")}>{t("new.test")}</Button></>} />
    <Stack>
      <Tiles items={[
        { icon: "device", value: `${data.devices.length - offline.length}/${data.devices.length}`, label: t("overview.online"), tone: "good", to: link("devices") },
        { icon: "refresh", value: count(tasks, "running"), label: t("job.runningNow"), tone: "info" },
        { icon: "clock", value: count(tasks, "queued"), label: t("job.waiting") },
        { icon: "close", value: recentBad.length, label: t("overview.failed"), tone: "bad", to: link("testing") },
      ]} />
      <Split side={<>
        <Panel flush title={t("overview.attention")} count={attention.length}><Items items={attention} empty={t("overview.allGood")} /></Panel>
        <Panel flush title={t("overview.coming")}><Items empty={t("schedule.none")} items={coming.slice(0, 4).map(({ schedule, at }) => ({ key: schedule.id, icon: kindIcon[schedule.kind], first: schedule.name, second: t(`kind.${schedule.kind}`), end: when(at), to: link("schedule", schedule.id) }))} /></Panel>
      </>}>
        <Panel flush title={t("overview.running")} count={running.length}><Items empty={t("overview.quiet")} items={running.map((job) => ({ key: job.id, icon: kindIcon[job.kind], first: <b>{job.name}</b>, second: <Progress value={jobProgress(job)} label={`${Math.floor(jobProgress(job))}%`} />, end: <span className="row"><span className="muted small">{t("overview.tasks", { done: job.tasks.length - job.tasks.filter((task) => isActive(task.status)).length, all: job.tasks.length })}</span><StatusPill status={jobStatus(job)} kind={job.kind} /></span>, to: jobLink(job) }))} /></Panel>
        <Panel title={t("nav.devices")} count={data.devices.length} actions={<Button size="small" to={link("devices")}>{t("overview.allDevices")}</Button>}><div className="cards small-cards">{devices.map((device) => <article key={device.id} className="card"><DeviceCard device={device} /></article>)}</div></Panel>
      </Split>
    </Stack>
  </>;
}
