import { useEffect, useState } from "react";
import { useApp } from "../core/app";
import { useFormat } from "../core/format";
import type { Lease } from "../core/types";
import { Two } from "./basic";

const SOON = 60_000;

/** Counts down each second, by the clock of the server, so that every computer shows the same. */
export function Left({ until, big }: { until: number; big?: boolean }) {
  const { data } = useApp();
  const { left } = useFormat();
  const [now, setNow] = useState(Date.now);
  useEffect(() => { const timer = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(timer); }, []);
  const rest = until - now - data.clock;
  return <span className={["left", big && "big", rest < SOON && "soon"].filter(Boolean).join(" ")}>{left(rest)}</span>;
}
/** Who has a device, and for how long. */
export function LeaseLine({ lease }: { lease: Lease }) {
  const { t } = useApp();
  return <Two first={t("lease.with", { user: lease.user })} second={<>{t("lease.left")} <Left until={lease.endsAt} /></>} />;
}
