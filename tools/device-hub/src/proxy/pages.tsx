import { useEffect, useRef, useState } from "react";
import type { ProxyApi } from "../api/hub";
import { useApp } from "../core/app";
import { deviceType } from "../core/config";
import { check } from "../core/form";
import { useFormat } from "../core/format";
import { go, link } from "../core/router";
import type { Device, Field, Values } from "../core/types";
import type { Module } from "../modules";
import { Button, Cells, CopyLine, Dialog, Mono, Muted, Notice, Online, PageHead, Panel, Row, Stack, Two } from "../ui/basic";
import { Collection, type Column } from "../ui/collection";
import { Form } from "../ui/fields";
import { DeviceName, DeviceUnit, MyDevice } from "../ui/device";
import { DeviceState, LeaseMeter, Left, LeftBar, Person, useRest } from "../ui/lease";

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
    void run((device!.lease ? api.borrow : api.take)(device!.id, Number(values.time === "other" ? values.minutes : values.time), Number(values.idle)));
    onClose();
  };
  const lease = device?.lease;
  return <Dialog open={!!device} title={t(lease ? "borrow.title" : "proxy.takeTitle", { name: device?.name ?? "" })} onClose={onClose} actions={<><Button onClick={onClose}>{t("action.cancel")}</Button><Button look="primary" icon="link" onClick={take}>{t(lease ? "borrow.send" : "proxy.take")}</Button></>}>
    {lease && <Notice>{t("borrow.about", { user: lease.user })}</Notice>}
    <Form prefix="take" fields={fields} values={values} onChange={setValues} problems={checked ? problems : {}} />
  </Dialog>;
}

/** Yes or no to somebody who needs the device. */
function AskButtons({ device }: { device: Device }) {
  const { api, t, run } = useProxy();
  const answer = (yes: boolean) => void run(api.answer(device.id, device.borrow!.id, yes));
  return <><Button icon="close" onClick={() => answer(false)}>{t("borrow.no")}</Button><Button look="primary" icon="check" onClick={() => answer(true)}>{t("borrow.yes")}</Button></>;
}
function AskDialog({ device }: { device: Device }) {
  const { t } = useProxy();
  const { duration } = useFormat();
  const [closed, setClosed] = useState("");
  const borrow = device.borrow;
  return <Dialog open={!!borrow && closed !== borrow.id} title={t("borrow.asks", { user: borrow?.user ?? "", name: device.name })} onClose={() => setClosed(borrow?.id ?? "")} actions={borrow && <AskButtons device={device} />}>
    {borrow && <><p>{t("borrow.asksAbout", { user: borrow.user, time: duration(borrow.minutes * 60_000) })}</p><Row><Left until={borrow.endsAt} /><Muted>{t("borrow.wait")}</Muted></Row></>}
  </Dialog>;
}

const LAST = 60_000;
/** In the last minute it asks if the person still needs the device. Closed once, it stays away until there is a new end. */
function Ending({ device }: { device: Device }) {
  const { api, t, run } = useProxy();
  const [closed, setClosed] = useState(0);
  const lease = device.lease;
  const time = useRest(lease?.endsAt ?? 0), idle = useRest(lease?.idleEndsAt ?? 0);
  // Someone who takes a device for a minute should not be asked at once.
  const near = (rest: number, whole: number) => rest > 0 && rest < Math.min(LAST, whole / 2);
  const over = !!lease && near(time, lease.endsAt - lease.startedAt);
  const end = !lease ? 0 : over ? lease.endsAt : lease.idleEndsAt && near(idle, lease.idleMinutes * 60_000) ? lease.idleEndsAt : 0;
  const act = (action: Promise<unknown>) => { setClosed(end); void run(action); };
  return <Dialog open={!!end && closed !== end && !device.borrow} title={t(over ? "proxy.endingTime" : "proxy.endingIdle", { name: device.name })} onClose={() => setClosed(end)} actions={<>
    <Button icon="stop" onClick={() => act(api.release(device.id))}>{t("proxy.release")}</Button>
    {over ? <><Button icon="plus" onClick={() => act(api.extend(device.id, 60))}>{t("proxy.extendHour")}</Button><Button look="primary" icon="plus" onClick={() => act(api.extend(device.id, 30))}>{t("proxy.extend")}</Button></>
      : <Button look="primary" icon="refresh" onClick={() => act(api.touch(device.id))}>{t("proxy.touch")}</Button>}
  </>}><Row><Left big until={end} /><span>{t("proxy.endingAbout")}</span></Row></Dialog>;
}

function Mine({ device }: { device: Device }) {
  const { api, proxy, t, run } = useProxy();
  // The name that this computer uses, without its folder.
  const tool = proxy?.adbFound.split(/[\\/]/).pop()?.replace(/\.exe$/i, "") ?? "adb";
  const { address, adb, note, screen, screenNote } = device.local!;
  const lease = device.lease;
  const open = () => void run(api.openScreen(device.id));
  return <MyDevice device={device} actions={<><Online online={adb === "connected"} label={t(adb === "connected" ? "proxy.connected" : "proxy.notConnected")} /><Button icon="stop" onClick={() => void run(api.release(device.id))}>{t("proxy.release")}</Button></>}
    screen={screen === "open" ? <><Button icon="refresh" onClick={open}>{t("proxy.screenAgain")}</Button><Button icon="close" onClick={() => void run(api.closeScreen(device.id))}>{t("proxy.screenClose")}</Button></>
      : <Button icon="window" look="primary" size="large" disabled={adb !== "connected" || screen === "starting"} onClick={open}>{t(screen === "starting" ? "proxy.screenStarting" : "proxy.screen")}</Button>}
    foot={<Stack>
      {device.borrow && <Notice tone="warn"><Row><Two first={<b>{t("borrow.asks", { user: device.borrow.user, name: device.name })}</b>} second={<><Left until={device.borrow.endsAt} /> {t("borrow.wait")}</>} /><AskButtons device={device} /></Row></Notice>}
      {(screen === "failed" || screen === "missing") && <Notice tone="warn"><Two first={t(screen === "failed" ? "proxy.screenFailed" : "problem.scrcpy")} second={screenNote} /></Notice>}
      <Form prefix={`auto-${device.id}`} fields={[{ id: "on", kind: "toggle", label: t("proxy.autoScreen"), hint: t("proxy.autoScreenHint") }]} values={{ on: proxy?.autoScreen ?? false }} onChange={(values) => void run(api.settings({ autoScreen: values.on === true }))} />
    </Stack>}>
    {lease && <Cells items={[
      { label: t("lease.left"), value: <><Row><Left big until={lease.endsAt} /><Button size="small" icon="plus" onClick={() => void run(api.extend(device.id, 30))}>{t("proxy.extend")}</Button></Row><LeftBar lease={lease} /></> },
      { label: t("lease.idle"), value: lease.idleEndsAt ? <Row><Left big until={lease.idleEndsAt} /><Button size="small" icon="refresh" onClick={() => void run(api.touch(device.id))}>{t("proxy.touch")}</Button></Row> : <b>{t("lease.active")}</b> },
      { label: t("proxy.use"), value: adb === "connected" ? <CopyLine text={`${tool} -s ${address} shell`} />
        : adb === "waiting" ? <Notice tone={device.online ? undefined : "warn"}>{t(device.online ? "adb.waiting" : "proxy.lost")}</Notice>
        : <Notice tone="warn"><Row><Two first={t(adb === "failed" ? "proxy.adbFailed" : "proxy.adbMissing")} second={note === "unauthorized" ? t("proxy.allow") : note} />{adb === "failed" ? <Button size="small" icon="refresh" onClick={() => void run(api.connectAdb(device.id))}>{t("action.retry")}</Button> : <Button size="small" to={link("settings")}>{t("nav.settings")}</Button>}</Row></Notice> },
    ]} />}
  </MyDevice>;
}

function Devices() {
  const { api, config, data, proxy, t, text, run } = useProxy();
  const { when } = useFormat();
  const [taking, setTaking] = useState<Device>();
  if (!proxy?.server || !proxy.name) return <Settings first />;
  const typeName = (device: Device) => text(deviceType(config, device.typeId).label);
  const mine = data.devices.filter((device) => device.local);
  const rank = (device: Device) => device.local ? 0 : device.lease ? 2 : device.online ? 1 : 3;
  const others = data.devices.filter((device) => !device.local).sort((a, b) => rank(a) - rank(b));
  const take = (device: Device, size?: "small") => <Button size={size} icon="link" disabled={!!device.lease || !device.online || !data.connected} onClick={() => setTaking(device)}>{t("proxy.take")}</Button>;
  // What this person can do with a device of somebody else.
  const action = (device: Device, size?: "small") => {
    if (canTake(device)) return take(device, size);
    if (!device.lease || !device.online) return undefined;
    if (device.asking) return <Button size={size} icon="close" onClick={() => void run(api.withdraw(device.id))}>{t("borrow.withdraw")}</Button>;
    return <Button size={size} icon="person" disabled={!!device.borrow || !data.connected} onClick={() => setTaking(device)}>{t(device.borrow ? "borrow.other" : "borrow.ask")}</Button>;
  };
  const canTake = (device: Device) => device.online && !device.lease;
  const columns: Column<Device>[] = [
    { id: "name", label: "Device", show: (device) => <DeviceName device={device} />, sort: (device) => device.name },
    { id: "state", label: t("proxy.state"), show: (device) => <DeviceState device={device} />, sort: rank },
    { id: "user", label: t("proxy.user"), show: (device) => device.lease && <LeaseMeter lease={device.lease} />, sort: (device) => device.lease?.user ?? "" },
    { id: "type", label: t("device.type"), show: typeName, sort: typeName },
    { id: "site", label: t("device.site"), show: (device) => device.site, sort: (device) => device.site },
    { id: "serial", label: "Serial", show: (device) => <Mono>{device.serial}</Mono>, sort: (device) => device.serial, hidden: true },
    { id: "take", label: t("proxy.connect"), right: true, show: (device) => action(device, "small") },
  ];
  const words = { time: "proxy.endedTime", idle: "proxy.endedIdle", refused: "borrow.refused", silent: "borrow.silent", granted: "borrow.granted" } as const;
  const kind = proxy.last && proxy.last.kind in words ? words[proxy.last.kind as keyof typeof words] : undefined;
  const last = proxy.last && kind && Date.now() + data.clock - proxy.last.at < 600_000 ? proxy.last : undefined;
  return <>
    <PageHead tab title={t("nav.devices")} />
    <Stack>
      {last && <Notice tone={last.kind === "granted" ? "good" : "warn"}>{t(kind!, { name: last.device, user: last.user ?? "", at: when(last.at - data.clock) })}</Notice>}
      {mine.map((device) => <Mine key={device.id} device={device} />)}
      {(others.length > 0 || !mine.length) && <Collection name="proxy-list" rows={others} columns={columns} card={(device) => <DeviceUnit device={device} action={action(device)} />} empty={{ icon: "device", title: t("device.none") }}
        search={(device) => `${device.name} ${device.site} ${device.tags.join(" ")} ${device.lease?.user ?? ""} ${typeName(device)}`}
        filters={[
          { id: "state", quick: true, label: t("proxy.state"), options: [{ value: "1", label: t("device.idle") }, { value: "2", label: t("proxy.inUse") }, { value: "3", label: t("device.offline") }], match: (device, value) => value === "2" ? !!device.lease : String(rank(device)) === value },
          { id: "type", label: t("device.type"), options: config.deviceTypes.map((type) => ({ value: type.id, label: text(type.label) })), match: (device, value) => device.typeId === value },
        ]} />}
    </Stack>
    {mine.map((device) => <Ending key={device.id} device={device} />)}
    {mine.map((device) => <AskDialog key={device.id} device={device} />)}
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
    { id: "adb", kind: "text", label: t("proxy.adb"), placeholder: t("proxy.finds"), mono: true, hint: proxy?.adbFound ? t("proxy.adbFound", { path: proxy.adbFound }) : t("proxy.adbMissing") },
    { id: "scrcpy", kind: "text", label: t("proxy.scrcpy"), placeholder: t("proxy.finds"), mono: true, hint: proxy?.scrcpyFound ? t("proxy.scrcpyFound", { path: proxy.scrcpyFound }) : t("proxy.scrcpyMissing") },
    { id: "autoScreen", kind: "toggle", label: t("proxy.autoScreen"), hint: t("proxy.autoScreenHint") },
  ];
  // The first start asks only for what the proxy could not find out by itself.
  const known: Record<string, unknown> = { server: proxy?.server, adb: proxy?.adbFound, scrcpy: true, autoScreen: true };
  const shown = first ? fields.filter((field) => !known[field.id]) : fields;
  const problems = check(shown, values);
  const save = async () => {
    setChecked(true);
    if (!Object.keys(problems).length && await run(api.settings({ name: String(values.name), server: String(values.server), adb: String(values.adb), scrcpy: String(values.scrcpy), autoScreen: values.autoScreen === true }))) go(link("devices"));
  };
  return <>
    <PageHead tab={!first} title={t(first ? "proxy.welcome" : "nav.settings")} about={first ? t(proxy?.server ? "proxy.welcomeName" : "proxy.welcomeAbout", { server: proxy?.server ?? "" }) : t("proxy.settingsAbout")} />
    <Panel slim><Stack><Form prefix="settings" fields={shown} values={values} onChange={setValues} problems={checked ? problems : {}} /><Row end><Button look="primary" icon="check" onClick={() => void save()}>{t("action.save")}</Button></Row></Stack></Panel>
  </>;
}

/** In the top row: is the server there, and as whom this computer takes devices. */
export function Status() {
  const { proxy, data, t } = useProxy();
  if (!proxy?.name) return null;
  return <><Online online={data.connected} label={t(data.connected ? "proxy.serverOn" : "proxy.serverOff")} /><Person name={proxy.name} /></>;
}

export const modules: Module[] = [
  { id: "devices", label: "nav.devices", icon: "device", page: () => <Devices /> },
  { id: "settings", label: "nav.settings", icon: "settings", page: () => <Settings /> },
];
