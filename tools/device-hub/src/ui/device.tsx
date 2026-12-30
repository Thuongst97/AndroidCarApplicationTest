import { useState, type CSSProperties } from "react";
import { useApp } from "../core/app";
import { deviceType } from "../core/config";
import { matches } from "../core/form";
import { deviceTask } from "../core/jobs";
import { link } from "../core/router";
import type { Device, Task } from "../core/types";
import { Button, Muted, Online, Progress, SearchBox, StatusPill, Tag, Two } from "./basic";
import { MANY } from "./fields";
import { Icon } from "./icons";
import { LeaseLine } from "./lease";

/** The screen of a device is the only colourful thing on a page. It stays whole and on a dark mat. */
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
  return <>{(api.demo || device.picture) && <Screen device={device} />}<div className="body">
    <div className="between"><h3><a className="plain cover" href={link("devices", device.id)}>{device.name}</a></h3><Online online={device.online} /></div>
    <Muted>{text(deviceType(config, device.typeId).label)}, {device.site}</Muted>
    <span className="row tight">{(device.build || device.model) && <span className="mono small">{device.build || device.model}</span>}{device.tags.map((tag) => <Tag key={tag}>{tag}</Tag>)}</span>
    <TaskLine device={device} task={deviceTask(data.jobs, device.id)} />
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
