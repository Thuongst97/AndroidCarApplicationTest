import { useEffect, useRef, useState } from "react";
import type { ProxyApi } from "../api/hub";
import { useApp } from "../core/app";
import { deviceType } from "../core/config";
import { check } from "../core/form";
import { useFormat } from "../core/format";
import { go, link } from "../core/router";
import type { Device, Field, Values } from "../core/types";
import type { Module } from "../modules";
import { Button, CopyLine, Dialog, Muted, Notice, PageHead, Panel, Row, Stack, Tiles, Two } from "../ui/basic";
import { Collection, type Column } from "../ui/collection";
import { Form } from "../ui/fields";
import { DeviceUnit } from "../ui/device";
import { DeviceState, Left, LeaseLine, LeftBar } from "../ui/lease";

function useProxy() {
  const app = useApp();
  const api = app.api as ProxyApi;
  const proxy = api.proxy;
  // The menu of the tray speaks the language of the page.
  const sent = useRef<string>(undefined);
  useEffect(() => { if (proxy && proxy.language !== app.lang && sent.current !== app.lang) { sent.current = app.lang; void api.settings({ language: app.lang }); } }, [api, app.lang, proxy]);
  return { ...app, api, proxy };
}

const CHOICES = [30, 60, 120, 240, 480];
function TakeDialog({ device, onClose }: { device?: Device; onClose(): void }) {
  const { api, t, run } = useProxy();
  const { duration } = useFormat();
  const { defaultMinutes, maxMinutes, idleMinutes, maxIdleMinutes } = api.limits;
  const [values, setValues] = useState<Values>({ time: CHOICES.includes(defaultMinutes) ? String(defaultMinutes) : "other", minutes: defaultMinutes, idle: idleMinutes });
  const [checked, setChecked] = useState(false);
  const fields: Field[] = [
    { id: "time", kind: "segments", label: t("proxy.howLong"), width: "full", options: [...CHOICES.filter((minutes) => minutes <= maxMinutes).map((minutes) => ({ value: String(minutes), label: duration(minutes * 60_000) })), { value: "other", label: t("proxy.other") }] },
    { id: "minutes", kind: "number", label: t("proxy.minutes"), unit: t("unit.minutes"), min: 1, max: maxMinutes, showIf: { field: "time", is: "other" } },
    { id: "idle", kind: "number", label: t("proxy.idle"), hint: t("proxy.idleHint"), unit: t("unit.minutes"), min: maxIdleMinutes ? 1 : 0, max: maxIdleMinutes || undefined },
  ];
  const problems = check(fields, values);
  const take = () => {
    setChecked(true);
    if (Object.keys(problems).length) return;
    void run(api.take(device!.id, Number(values.time === "other" ? values.minutes : values.time), Number(values.idle)));
    onClose();
  };
  return <Dialog open={!!device} title={t("proxy.takeTitle", { name: device?.name ?? "" })} onClose={onClose} actions={<><Button onClick={onClose}>{t("action.cancel")}</Button><Button look="primary" icon="link" onClick={take}>{t("proxy.take")}</Button></>}>
    <Form prefix="take" fields={fields} values={values} onChange={setValues} problems={checked ? problems : {}} />
  </Dialog>;
}

function Mine({ device }: { device: Device }) {
  const { api, proxy, t, run } = useProxy();
  // The name that this computer uses, without its folder.
  const tool = proxy?.adbFound.split(/[\\/]/).pop()?.replace(/\.exe$/i, "") ?? "adb";
  const { address, adb, note, screen, screenNote } = device.local!;
  const lease = device.lease;
  return <Panel title={device.name} about={[device.model, device.site].filter(Boolean).join(", ")} actions={<>
    <Button icon="window" disabled={adb !== "connected" || screen === "open" || screen === "starting"} onClick={() => void run(api.openScreen(device.id))}>{t(screen === "open" ? "proxy.screenOpen" : screen === "starting" ? "proxy.screenStarting" : "proxy.screen")}</Button>
    <Button icon="plus" onClick={() => void run(api.extend(device.id, 30))}>{t("proxy.extend")}</Button>
    <Button icon="stop" look="primary" onClick={() => void run(api.release(device.id))}>{t("proxy.release")}</Button>
  </>}>
    <Stack>
      {lease && <div className="mine">
        <div className="clock"><Muted>{t("lease.left")}</Muted><Left big until={lease.endsAt} /><LeftBar lease={lease} /><Row>{lease.idleEndsAt ? <><Muted>{t("lease.idle")} <Left until={lease.idleEndsAt} /></Muted><Button size="small" look="quiet" icon="refresh" onClick={() => void run(api.touch(device.id))}>{t("proxy.touch")}</Button></> : <Muted>{t("lease.active")}</Muted>}</Row></div>
        <div className="clock">{adb === "connected"
          ? <><Muted>{t("proxy.use")}</Muted><CopyLine text={`${tool} -s ${address} shell`} /></>
          : adb === "waiting" ? <Notice tone={device.online ? undefined : "warn"}>{t(device.online ? "adb.waiting" : "proxy.lost")}</Notice>
          : <Notice tone="warn"><Row><Two first={t(adb === "failed" ? "proxy.adbFailed" : "proxy.adbMissing")} second={note === "unauthorized" ? t("proxy.allow") : note} />{adb === "failed" ? <Button size="small" icon="refresh" onClick={() => void run(api.connectAdb(device.id))}>{t("action.retry")}</Button> : <Button size="small" to={link("settings")}>{t("nav.settings")}</Button>}</Row></Notice>}
          {(screen === "failed" || screen === "missing") && <Notice tone="warn"><Two first={t(screen === "failed" ? "proxy.screenFailed" : "problem.scrcpy")} second={screenNote} /></Notice>}
          <Form prefix={`auto-${device.id}`} fields={[{ id: "on", kind: "toggle", label: t("proxy.autoScreen") }]} values={{ on: proxy?.autoScreen ?? false }} onChange={(values) => void run(api.settings({ autoScreen: values.on === true }))} /></div>
      </div>}
    </Stack>
  </Panel>;
}

function Devices() {
  const { config, data, proxy, t, text } = useProxy();
  const { when } = useFormat();
  const [taking, setTaking] = useState<Device>();
  if (!proxy?.server || !proxy.name) return <Settings first />;
  const typeName = (device: Device) => text(deviceType(config, device.typeId).label);
  const mine = data.devices.filter((device) => device.local);
  const free = data.devices.filter((device) => device.online && !device.lease);
  const used = data.devices.filter((device) => device.lease);
  const rank = (device: Device) => device.local ? 0 : device.lease ? 2 : device.online ? 1 : 3;
  const take = (device: Device, size?: "small") => <Button size={size} icon="link" disabled={!!device.lease || !device.online || !data.connected} onClick={() => setTaking(device)}>{t("proxy.take")}</Button>;
  const columns: Column<Device>[] = [
    { id: "name", label: t("device.name"), show: (device) => <Two first={<b>{device.name}</b>} second={device.model} />, sort: (device) => device.name },
    { id: "state", label: t("proxy.state"), show: (device) => device.lease ? <LeaseLine lease={device.lease} /> : <DeviceState device={device} />, sort: rank },
    { id: "type", label: t("device.type"), show: typeName, sort: typeName },
    { id: "site", label: t("device.site"), show: (device) => device.site, sort: (device) => device.site },
    { id: "take", label: t("proxy.connect"), right: true, show: (device) => device.local ? <Muted>{t("proxy.yours")}</Muted> : take(device, "small") },
  ];
  const last = proxy.last && (proxy.last.kind === "time" || proxy.last.kind === "idle") && Date.now() + data.clock - proxy.last.at < 600_000 ? proxy.last : undefined;
  return <>
    <PageHead title={t("nav.devices")} about={t("proxy.about", { name: proxy.name })} />
    <Stack>
      {last && <Notice tone="warn">{t(last.kind === "time" ? "proxy.endedTime" : "proxy.endedIdle", { name: last.device, at: when(last.at - data.clock) })}</Notice>}
      <Tiles items={[
        { icon: "check", value: free.length, label: t("device.idle"), tone: "good" },
        { icon: "clock", value: used.length, label: t("proxy.inUse"), tone: "info" },
        { icon: "link", value: mine.length, label: t("proxy.yours") },
      ]} />
      {mine.map((device) => <Mine key={device.id} device={device} />)}
      <Collection name="proxy-devices" rows={data.devices.filter((device) => !device.local).sort((a, b) => rank(a) - rank(b))} columns={columns} card={(device) => <DeviceUnit device={device} action={take(device)} />} empty={{ icon: "device", title: t("device.none") }}
        search={(device) => `${device.name} ${device.site} ${device.tags.join(" ")} ${device.lease?.user ?? ""} ${typeName(device)}`}
        filters={[
          { id: "state", label: t("proxy.state"), options: [{ value: "1", label: t("device.idle") }, { value: "2", label: t("proxy.inUse") }, { value: "3", label: t("device.offline") }], match: (device, value) => value === "2" ? !!device.lease : String(rank(device)) === value },
          { id: "type", label: t("device.type"), options: config.deviceTypes.map((type) => ({ value: type.id, label: text(type.label) })), match: (device, value) => device.typeId === value },
        ]} />
    </Stack>
    <TakeDialog key={taking?.id} device={taking} onClose={() => setTaking(undefined)} />
  </>;
}

function Settings({ first }: { first?: boolean }) {
  const { api, proxy, t, run } = useProxy();
  const [values, setValues] = useState<Values>({ name: proxy?.name ?? "", server: proxy?.server ?? "", adb: proxy?.adb ?? "", scrcpy: proxy?.scrcpy ?? "", autoScreen: proxy?.autoScreen ?? false });
  const [checked, setChecked] = useState(false);
  const fields: Field[] = [
    { id: "name", kind: "text", label: t("proxy.name"), hint: t("proxy.nameHint"), required: true },
    { id: "server", kind: "text", label: t("proxy.server"), placeholder: "http://10.0.0.5:8888", mono: true, required: true },
    { id: "adb", kind: "text", label: t("proxy.adb"), placeholder: "adb1", mono: true, hint: proxy?.adbFound ? t("proxy.adbFound", { path: proxy.adbFound }) : t("proxy.adbMissing") },
    { id: "scrcpy", kind: "text", label: t("proxy.scrcpy"), placeholder: "scrcpy", mono: true, hint: proxy?.scrcpyFound ? t("proxy.scrcpyFound", { path: proxy.scrcpyFound }) : t("proxy.scrcpyMissing") },
    { id: "autoScreen", kind: "toggle", label: t("proxy.autoScreen"), hint: t("proxy.autoScreenHint") },
  ];
  const problems = check(fields, values);
  const save = async () => {
    setChecked(true);
    if (!Object.keys(problems).length && await run(api.settings({ name: String(values.name), server: String(values.server), adb: String(values.adb), scrcpy: String(values.scrcpy), autoScreen: values.autoScreen === true }))) go(link("devices"));
  };
  return <>
    <PageHead title={t(first ? "proxy.welcome" : "nav.settings")} about={t(first ? "proxy.welcomeAbout" : "proxy.settingsAbout")} />
    <Panel><Stack><Form prefix="settings" fields={fields} values={values} onChange={setValues} problems={checked ? problems : {}} /><Row end><Button look="primary" icon="check" onClick={() => void save()}>{t("action.save")}</Button></Row></Stack></Panel>
  </>;
}

export const modules: Module[] = [
  { id: "devices", label: "nav.devices", icon: "device", page: () => <Devices /> },
  { id: "settings", label: "nav.settings", icon: "settings", page: () => <Settings /> },
];
