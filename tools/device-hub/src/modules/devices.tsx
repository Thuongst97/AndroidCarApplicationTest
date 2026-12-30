import { useState, type ReactNode } from "react";
import { useApp } from "../core/app";
import { deviceType } from "../core/config";
import { check, defaults } from "../core/form";
import { useFormat } from "../core/format";
import { deviceTask } from "../core/jobs";
import { go, link } from "../core/router";
import type { Device, Field, Task, Values } from "../core/types";
import { Button, Dialog, Empty, Facts, Mono, Muted, Online, Notice, PageHead, Panel, Row, Split, Stack, StatusPill, Tag, Two } from "../ui/basic";
import { Collection, type Column } from "../ui/collection";
import { Composer } from "../ui/composer";
import { DeviceCard, DeviceName, Screen, TaskLine } from "../ui/device";
import { Choices, Form } from "../ui/fields";
import { DeviceState, LeftBar, Left } from "../ui/lease";
import { jobLink } from "./job";

function DeviceActions({ devices, size, done }: { devices: Device[]; size?: "small"; done(): void }) {
  const { api, config, t, run } = useApp();
  const has = (tab: string) => config.app.nav.some((entry) => entry.module === tab);
  const [asking, setAsking] = useState(false);
  const ids = devices.map((device) => device.id);
  const query = `?devices=${ids.join(",")}`;
  return <>
    {has("testing") && <Button size={size} icon="run" to={link("testing", "new") + query}>{t("start.test")}</Button>}
    {has("flashing") && <Button size={size} icon="bolt" to={link("flashing", "new") + query}>{t("start.flash")}</Button>}
    {api.canRestart && <Button size={size} icon="refresh" disabled={!devices.some((device) => device.online)} onClick={() => { void run(api.restartDevices(ids)); done(); }}>{t("device.restart")}</Button>}
    <Button size={size} look="danger" icon="trash" onClick={() => setAsking(true)}>{t("action.remove")}</Button>
    <Dialog open={asking} title={t("device.askRemove", { n: devices.length })} onClose={() => setAsking(false)} actions={<><Button onClick={() => setAsking(false)}>{t("action.cancel")}</Button><Button look="danger-solid" icon="trash" onClick={() => { void run(api.removeDevices(ids)); setAsking(false); done(); }}>{t("action.remove")}</Button></>}>
      <p>{devices.map((device) => device.name).join(", ")}</p><p>{t("device.askRemoveAbout")}</p>
    </Dialog>
  </>;
}

export function Devices() {
  const { config, api, data, t, text } = useApp();
  const { when } = useFormat();
  const typeName = (device: Device) => text(deviceType(config, device.typeId).label);
  const tags = [...new Set(data.devices.flatMap((device) => device.tags))];
  const sites = [...new Set(data.devices.map((device) => device.site).filter(Boolean))].sort();
  const columns: Column<Device>[] = [
    { id: "name", label: t("device.name"), show: (device) => <DeviceName device={device} />, sort: (device) => device.name },
    { id: "online", label: t("device.connection"), show: (device) => api.demo ? <Online online={device.online} /> : <DeviceState device={device} />, sort: (device) => Number(!device.online) },
    { id: "type", label: t("device.type"), show: typeName, sort: typeName },
    { id: "build", label: "Build", show: (device) => <Mono>{device.build || device.model}</Mono>, sort: (device) => device.build },
    { id: "task", label: t("device.now"), show: (device) => <TaskLine device={device} task={deviceTask(data.jobs, device.id)} /> },
    { id: "site", label: t("device.site"), show: (device) => device.site, sort: (device) => device.site },
    { id: "tags", label: t("device.tags"), show: (device) => <span className="row tight">{device.tags.map((tag) => <Tag key={tag}>{tag}</Tag>)}</span> },
    { id: "serial", label: "Serial", show: (device) => <Mono>{device.serial}</Mono>, sort: (device) => device.serial, hidden: true },
    { id: "android", label: "Android", show: (device) => device.android, sort: (device) => device.android, hidden: true },
    { id: "seen", label: t("device.lastSeen"), show: (device) => device.online ? t("device.online") : when(device.lastSeen), sort: (device) => device.lastSeen, hidden: true },
  ];
  const add = <Button look="primary" icon="plus" to={link("devices", "new")}>{t("device.add")}</Button>;
  return <>
    <PageHead tab title={t("nav.devices")} about={t(api.demo ? "device.about" : "device.hubAbout", { n: data.devices.length })} actions={<>{config.app.downloads?.map((system) => <Button key={system} icon="download" to={`./download/${system}`}>{t("device.getProxy", { system: system === "windows" ? "Windows" : "Linux" })}</Button>)}{add}</>} />
    {data.adb && <Notice tone="warn"><Two first={<b>{t("hub.adbOff")}</b>} second={t(data.adb === "missing" ? "hub.adbMissing" : "hub.adbSilent")} /></Notice>}
    <Collection name="devices" start={api.demo ? "cards" : "table"} rows={data.devices} columns={columns} card={(device) => <DeviceCard device={device} />} to={(device) => link("devices", device.id)}
      search={(device) => `${device.name} ${device.serial} ${device.build} ${device.site} ${device.tags.join(" ")} ${typeName(device)}`}
      filters={[
        { id: "type", label: t("device.type"), options: config.deviceTypes.map((type) => ({ value: type.id, label: text(type.label) })), match: (device, value) => device.typeId === value },
        { id: "state", quick: true, label: t("device.now"), options: [{ value: "idle", label: t("device.idle") }, { value: "busy", label: t("device.working") }, { value: "offline", label: t("device.offline") }], match: (device, value) => value === "offline" ? !device.online : device.online && (value === "busy") === !!(deviceTask(data.jobs, device.id) ?? device.lease) },
        { id: "site", label: t("device.site"), options: sites.map((site) => ({ value: site, label: site })), match: (device, value) => device.site === value },
        { id: "tag", label: t("device.tags"), options: tags.map((tag) => ({ value: tag, label: tag })), match: (device, value) => device.tags.includes(value) },
      ]}
      actions={(devices, clear) => <DeviceActions size="small" devices={devices} done={clear} />} empty={{ icon: "device", title: t(api.demo ? "device.none" : "device.plug"), action: add }} />
  </>;
}

/** One form to add a device and to change it. */
export function EditDevice({ id }: { id?: string }) {
  const { api, config, data, t, text, run } = useApp();
  const old = data.devices.find((device) => device.id === id);
  const common: Field[] = [
    { id: "name", kind: "text", label: t("device.name"), required: true, placeholder: "AVN bench 05" },
    { id: "site", kind: "text", label: t("device.site"), placeholder: "Lab A", hint: t("device.siteHint"), options: [...new Set([...data.devices.map((device) => device.site), ...config.app.sites])].filter(Boolean).sort().map((site) => ({ value: site, label: site })) },
    { id: "tags", kind: "text", label: t("device.tags"), placeholder: "nightly, smoke", hint: t("device.tagsHint") },
  ];
  const [typeId, setTypeId] = useState(old?.typeId ?? config.deviceTypes[0].id);
  const type = deviceType(config, typeId);
  const [about, setAbout] = useState<Values>(() => old ? { name: old.name, site: old.site, tags: old.tags.join(", ") } : defaults(common));
  const [values, setValues] = useState<Values>(() => ({ ...defaults(type.fields), ...old?.values }));
  const [checked, setChecked] = useState(false);
  const problems = check(common, about), typeProblems = check(type.fields, values);
  const bad = Object.keys(problems).length > 0, badType = Object.keys(typeProblems).length > 0;
  const save = async () => {
    setChecked(true);
    if (bad || badType) return;
    let at = id;
    const device = { name: String(about.name).trim(), site: String(about.site).trim(), tags: String(about.tags).split(",").map((tag) => tag.trim()).filter(Boolean), typeId, values };
    if (await run(old ? api.updateDevice(old.id, device) : api.addDevice(device).then((added) => { at = added; }))) go(link("devices", at!));
  };
  const title = t(old ? "device.edit" : "device.add");
  return <>
    <PageHead title={title} crumbs={[{ label: t("nav.devices"), to: link("devices") }]} about={t("device.addAbout")} />
    <Composer onSubmit={() => void save()} problem={checked && (bad || badType) ? t("form.fix") : undefined} actions={<Button submit look="primary" size="large" icon={old ? "check" : "plus"}>{old ? t("action.save") : title}</Button>}
      summary={{ title: t("setup.summary"), rows: [[t("device.name"), String(about.name) || <Muted>{t("setup.nothing")}</Muted>], [t("device.type"), text(type.label)], [t("device.screen"), `${type.screen.width} x ${type.screen.height}`], [t("setup.method"), type.flashMethods.map((id) => text(config.flashMethods.find((method) => method.id === id)?.label)).join(", ")]] }}
      sections={[
        { id: "type", title: t("device.type"), content: <Choices name="type" label={t("device.type")} value={typeId} choices={config.deviceTypes.map((item) => ({ value: item.id, icon: item.icon, label: item.label, about: item.description }))} onChange={(id) => { setTypeId(id); setValues({ ...defaults(deviceType(config, id).fields), ...(values.address ? { address: values.address } : {}) }); }} /> },
        { id: "about", title: t("device.general"), bad: checked && bad, content: <Form prefix="about" fields={common} values={about} onChange={setAbout} problems={checked ? problems : {}} /> },
        { id: "connection", title: t("device.connection"), bad: checked && badType, content: <Form prefix="connection" fields={type.fields} values={values} onChange={setValues} problems={checked ? typeProblems : {}} /> },
      ]} />
  </>;
}

export function DevicePage({ id }: { id: string }) {
  const { config, api, data, t, text } = useApp();
  const { when, duration } = useFormat();
  const device = data.devices.find((item) => item.id === id);
  const back = { label: t("nav.devices"), to: link("devices") };
  if (!device) return <Panel><Empty icon="search" title={t("device.missing")}><Button to={back.to}>{back.label}</Button></Empty></Panel>;
  const type = deviceType(config, device.typeId);
  const tasks = data.jobs.flatMap((job) => job.tasks).filter((task) => task.deviceId === id);
  const jobOf = (task: Task) => data.jobs.find((job) => job.id === task.jobId)!;
  const columns: Column<Task>[] = [
    { id: "name", label: t("job.task"), show: (task) => <Two first={<b>{task.name}</b>} second={jobOf(task).name} />, sort: (task) => task.name },
    { id: "status", label: t("job.status"), show: (task) => <StatusPill status={task.status} kind={task.kind} />, sort: (task) => task.status },
    { id: "result", label: t("job.result"), show: (task) => task.status === "running" ? `${Math.floor(task.progress)}%` : task.result ?? "" },
    { id: "time", label: t("job.started"), show: (task) => task.startedAt ? when(task.startedAt) : "", sort: (task) => task.startedAt ?? Infinity },
    { id: "duration", label: t("job.duration"), show: (task) => task.startedAt && task.endedAt ? duration(task.endedAt - task.startedAt) : "", sort: (task) => (task.endedAt ?? 0) - (task.startedAt ?? 0), hidden: true },
  ];
  const side = <>
      {!(device.lease && !deviceTask(data.jobs, id)) && <Panel title={t("device.now")}><TaskLine device={device} task={deviceTask(data.jobs, id)} /></Panel>}
      {device.lease && <Panel title={t("lease.title")} about={t("lease.about")}><Stack><LeftBar lease={device.lease} /><Facts items={[[t("lease.left"), <Left until={device.lease.endsAt} />], [t("lease.user"), device.lease.user], [t("lease.host"), device.lease.host], [t("lease.since"), when(device.lease.startedAt - data.clock)], [t("lease.ends"), when(device.lease.endsAt - data.clock)], [t("lease.idle"), device.lease.idleEndsAt ? <Left until={device.lease.idleEndsAt} /> : t("lease.active")]]} /></Stack></Panel>}
      <Panel title={t("device.details")}><Facts items={[...([["Build", device.build], ["Android", device.android], ["Serial", device.serial], ["Model", device.model]] as const).filter(([, value]) => value).map(([label, value]): [string, ReactNode] => [label, <Mono>{value}</Mono>]), [t("device.screen"), `${type.screen.width} x ${type.screen.height}`], ...type.fields.filter((field) => device.values[field.id] !== undefined && device.values[field.id] !== "").map((field): [string, ReactNode] => [text(field.label), typeof device.values[field.id] === "boolean" ? t(device.values[field.id] ? "yes" : "no") : <Mono>{String(device.values[field.id])}</Mono>])]} /></Panel>
      {device.tags.length > 0 && <Panel title={t("device.tags")}><Row>{device.tags.map((tag) => <Tag key={tag}>{tag}</Tag>)}</Row></Panel>}
  </>;
  return <>
    <PageHead title={device.name} crumbs={[back]} status={api.demo ? <Online online={device.online} /> : <DeviceState device={device} />} about={[text(type.label), device.site].filter(Boolean).join(", ")} actions={<><Button icon="edit" to={link("devices", id, "edit")}>{t("action.edit")}</Button><DeviceActions devices={[device]} done={() => undefined} /></>} />
    {api.demo || device.picture ? <Split side={side}>
      <Stack><Screen device={device} large />{device.picture && device.online && <Muted>{t("device.demoPicture")}</Muted>}</Stack>
      {data.jobs.length > 0 && <Collection name="device-tasks" rows={tasks} columns={columns} to={(task) => jobLink(jobOf(task))} search={(task) => `${task.name} ${jobOf(task).name}`} empty={{ icon: "clock", title: t("device.noTasks") }} />}
    </Split> : <Stack>{side}</Stack>}
  </>;
}
