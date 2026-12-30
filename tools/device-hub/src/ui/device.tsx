import { useState, type CSSProperties, type ReactNode } from "react";
import { useApp } from "../core/app";
import { deviceType } from "../core/config";
import { matches } from "../core/form";
import { deviceTask } from "../core/jobs";
import { link } from "../core/router";
import type { Device, Task } from "../core/types";
import { Button, Muted, Online, Progress, SearchBox, StatusPill, Tag, Two } from "./basic";
import { MANY } from "./fields";
import { Icon } from "./icons";
import { DeviceState, LeaseLine, LeaseMeter } from "./lease";

/** The screen of a device is the only colourful thing on a page. It stays whole and on a quiet mat. */
export function Screen({ device, large }: { device: Device; large?: boolean }) {
  const { config, t, text } = useApp();
  const { screen, label } = deviceType(config, device.typeId);
  return <div className={large ? "mat large" : "mat"}><div className="screen" style={{ "--ratio": screen.width / screen.height } as CSSProperties}>
    {device.online && device.picture ? <img src={`./screens/${device.picture}.webp`} alt={t("device.screenOf", { name: device.name })} /> : <span><Icon name={device.online ? "device" : "warning"} />{device.online ? text(label) : t("device.offline")}</span>}
  </div></div>;
}
export function TaskLine({ device, task }: { device: Device; task?: Task }) {
  const { t } = useApp();
  if (!task && device.lease) return <LeaseLine lease={device.lease} />;
  if (!task) return <Muted>{t(device.online ? "device.idle" : "device.notReady")}</Muted>;
  return <Two first={<span className="row tight">{task.name}{task.status !== "running" && <StatusPill status={task.status} kind={task.kind} />}</span>} second={task.status === "running" ? <Progress value={task.progress} label={`${Math.floor(task.progress)}%`} /> : undefined} />;
}
export function DeviceCard({ device }: { device: Device }) {
  const { config, api, data, text } = useApp();
  if (!api.demo && !device.picture) return <DeviceUnit device={device} to={link("devices", device.id)} />;
  return <><Screen device={device} /><div className="body">
    <div className="between"><h3><a className="plain cover" href={link("devices", device.id)}>{device.name}</a></h3><Online online={device.online} /></div>
    <Muted>{text(deviceType(config, device.typeId).label)}, {device.site || device.serial}</Muted>
    <span className="row tight">{(device.build || device.model) && <span className="mono small">{device.build || device.model}</span>}{device.tags.map((tag) => <Tag key={tag}>{tag}</Tag>)}</span>
    <TaskLine device={device} task={deviceTask(data.jobs, device.id)} />
  </div></>;
}

/** The shape of its screen, and in its colour whether the device is free. */
export function Sketch({ device, size }: { device: Device; size?: boolean }) {
  const { config } = useApp();
  const { screen, icon } = deviceType(config, device.typeId);
  return <div className={["sketch", !device.online ? "away" : device.lease && !device.local && "busy"].filter(Boolean).join(" ")} aria-hidden="true"><i style={{ "--ratio": screen.width / screen.height } as CSSProperties}><Icon name={icon} />{size && <span className="small num">{screen.width} × {screen.height}</span>}</i></div>;
}
/** The device that this person has now: its screen on the left, time and address on the right. */
export function MyDevice({ device, screen, actions, foot, children }: { device: Device; screen: ReactNode; actions: ReactNode; foot: ReactNode; children: ReactNode }) {
  const { config, text } = useApp();
  return <section className="mine"><div className="stage"><Sketch size device={device} /><div className="do">{screen}</div></div>
    <div className="about"><div className="panel-head"><div><div className="row"><h2>{device.name}</h2><DeviceState device={device} /></div><p className="muted small">{[device.model || text(deviceType(config, device.typeId).label), device.android && `Android ${device.android}`, device.site].filter(Boolean).join(" · ")}</p></div><div className="row">{actions}</div></div>{children}<div className="panel-foot">{foot}</div></div>
  </section>;
}
/** The first cell of a table of devices. */
export function DeviceName({ device }: { device: Device }) {
  const { config, text } = useApp();
  const type = deviceType(config, device.typeId);
  return <div className="who"><span className="mark-icon"><Icon name={type.icon} /></span><Two first={<b>{device.name}</b>} second={[device.model || text(type.label), device.android && `Android ${device.android}`].filter(Boolean).join(" · ")} /></div>;
}
/** A card for a device without a live screen: what it is, if it is free, who has it, and what to do with it. */
export function DeviceUnit({ device, to, action }: { device: Device; to?: string; action?: ReactNode }) {
  const { config, text } = useApp();
  const type = deviceType(config, device.typeId);
  return <><Sketch device={device} /><div className="unit">
    <div className="who"><Two first={<h3>{to ? <a className="plain cover" href={to}>{device.name}</a> : device.name}</h3>} second={[device.model || text(type.label), device.android && `Android ${device.android}`, device.site].filter(Boolean).join(" · ")} /></div>
    <span className="row tight"><DeviceState device={device} />{device.tags.map((tag) => <Tag key={tag}>{tag}</Tag>)}</span>
    {device.lease && <LeaseMeter lease={device.lease} />}
    {action && <div className="do">{action}</div>}
  </div></>;
}

/** Choose one or many devices. `blocked` says why a device cannot take part, and the reason is shown on it. */
export function DevicePicker({ value, onChange, blocked }: { value: string[]; onChange(ids: string[]): void; blocked?(device: Device): string | undefined }) {
  const { config, data, t, text } = useApp();
  const free = data.devices.filter((device) => !blocked?.(device));
  const tags = [...new Set(free.flatMap((device) => device.tags))];
  const [query, setQuery] = useState("");
  const shown = data.devices.filter((device) => matches(query, `${device.name} ${device.site} ${device.tags.join(" ")} ${text(deviceType(config, device.typeId).label)}`));
  const groups: { label: string; ids: string[] }[] = [
    { label: t("pick.all"), ids: free.map((device) => device.id) },
    ...tags.map((tag) => ({ label: tag, ids: free.filter((device) => device.tags.includes(tag)).map((device) => device.id) })),
  ];
  const has = (ids: string[]) => ids.length > 0 && ids.every((id) => value.includes(id));
  const switchAll = (ids: string[]) => onChange(has(ids) ? value.filter((id) => !ids.includes(id)) : [...new Set([...value, ...ids])]);
  return <div className="stack small-gap">
    {data.devices.length >= MANY && <SearchBox value={query} onChange={setQuery} />}
    <div className="row tight">{groups.map((group) => <Button key={group.label} size="small" pressed={has(group.ids)} disabled={!group.ids.length} onClick={() => switchAll(group.ids)}>{group.label}<span className="muted num">{group.ids.length}</span></Button>)}</div>
    <div className="choices">{shown.map((device) => {
      const reason = blocked?.(device);
      const task = deviceTask(data.jobs, device.id);
      return <label key={device.id} className="choice"><input type="checkbox" checked={value.includes(device.id)} disabled={!!reason} onChange={() => switchAll([device.id])} />
        <span className="two"><span className="between"><b>{device.name}</b><Online online={device.online} /></span><span className="muted small">{reason ?? `${text(deviceType(config, device.typeId).label)}, ${task ? t("device.busy", { task: task.name }) : device.lease ? t("lease.with", { user: device.lease.user }) : t(device.online ? "device.idle" : "device.notReady").toLowerCase()}`}</span></span></label>;
    })}</div>
  </div>;
}
