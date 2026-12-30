import { useEffect, useState } from "react";
import { useApp } from "../core/app";
import { useFormat } from "../core/format";
import type { Device, Lease } from "../core/types";
import { Two } from "./basic";
import { Icon } from "./icons";

const SOON = 60_000;

/** The clock of the server, so that every computer shows the same. Ticks each second. */
export function useRest(until: number) {
  const { data } = useApp();
  const [now, setNow] = useState(Date.now);
  useEffect(() => { const timer = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(timer); }, []);
  return until - now - data.clock;
}
export function Left({ until, big }: { until: number; big?: boolean }) {
  const { left } = useFormat();
  const rest = useRest(until);
  return <span className={["left", big && "big", rest < SOON && "soon"].filter(Boolean).join(" ")}>{left(rest)}</span>;
}
/** How much of the time is left, as a bar that gets shorter. */
export function LeftBar({ lease }: { lease: Lease }) {
  const { t } = useApp();
  const rest = useRest(lease.endsAt);
  const part = Math.max(0, Math.min(100, rest / (lease.endsAt - lease.startedAt) * 100));
  return <div className="bar" role="progressbar" aria-label={t("lease.left")} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(part)}><div style={{ width: `${part}%` }} /></div>;
}
export const Person = ({ name }: { name: string }) => <span className="person"><i aria-hidden="true">{[...name.trim()][0]?.toUpperCase()}</i><b>{name}</b></span>;
/** Who has a device, and for how long. In a table. */
export function LeaseLine({ lease }: { lease: Lease }) {
  const { t } = useApp();
  return <Two first={<Person name={lease.user} />} second={<>{t("lease.left")} <Left until={lease.endsAt} /></>} />;
}
/** The same on a card. */
export function LeaseMeter({ lease }: { lease: Lease }) {
  return <div className="meter"><div className="between"><Person name={lease.user} /><Left until={lease.endsAt} /></div><LeftBar lease={lease} /></div>;
}
/** Free, in use, or not there: the first thing that people look for. */
export function DeviceState({ device }: { device: Device }) {
  const { t } = useApp();
  if (device.asking) return <span className="verdict error"><Icon name="clock" />{t("borrow.waiting")} <Left until={device.borrow?.endsAt ?? 0} /></span>;
  if (device.lease) return <span className="verdict running"><Icon name="clock" />{t(device.local ? "proxy.yours" : "device.inUse")}</span>;
  if (device.online) return <span className="verdict done"><Icon name="check" />{t("device.idle")}</span>;
  return <span className="verdict error"><Icon name="warning" />{t(device.state === "unauthorized" ? "device.unauthorized" : device.state === "no-permissions" ? "device.noPermission" : "device.offline")}</span>;
}
