import type { Device, LeaseLimits, Snapshot } from "../core/types";
import type { Api, NewDevice } from "./api";

/** What the server of `hub/` sends after each change. The proxy sends the same, and adds what it knows. */
interface Message { now: number; limits: LeaseLimits; devices: Partial<Device>[]; proxy?: ProxyState; adb?: Snapshot["adb"]; links?: { name: string; port: number }[] }
export interface ProxyState {
  server: string;
  name: string;
  adb: string;
  /** The adb that the proxy uses. Empty when it found none. */
  adbFound: string;
  language: string;
  scrcpy: string;
  scrcpyFound: string;
  /** Opens the screen each time a device connects. */
  autoScreen: boolean;
  /** To the server of the hub. */
  connected: boolean;
  mine: Record<string, NonNullable<Device["local"]>>;
  /** Devices that this computer has asked for. */
  asked: Record<string, number>;
  last?: { at: number; device: string; user?: string; kind: "time" | "idle" | "soon-time" | "soon-idle" | "lost" | "back" | "ask" | "granted" | "refused" | "silent" };
}
export class HubProblem extends Error { constructor(public code: string, message: string) { super(message); } }

/** Another page on the machine of the server. The proxy knows its address, the page of the server came from there. */
const onServer = (server: string | undefined, port: number) => { const { protocol, hostname } = new URL(server || window.location.href); return `${protocol === "https:" ? "https" : "http"}://${hostname}:${port}/`; };
const notThere = async (): Promise<never> => { throw new HubProblem("not-built", "The backend of this part does not exist yet."); };

/** Talks to the server of `hub/`. Only the devices have a backend now, so the server shows only that tab. */
export class HubApi implements Api {
  readonly demo = false;
  readonly canRestart = false;
  limits: LeaseLimits = { defaultMinutes: 60, maxMinutes: 480, idleMinutes: 5, maxIdleMinutes: 60 };
  proxy?: ProxyState;
  private state: Snapshot = { devices: [], images: [], jobs: [], schedules: [], connected: false, clock: 0 };
  private listeners = new Set<() => void>();
  private wait = 1000;

  snapshot = () => this.state;
  subscribe = (listener: () => void) => { this.listeners.add(listener); return () => { this.listeners.delete(listener); }; };
  protected set(change: Partial<Snapshot>) { this.state = { ...this.state, ...change }; this.listeners.forEach((listener) => listener()); }

  /** Connects, and waits a moment for the first list, so that the page does not start empty. */
  async ready(): Promise<this> {
    this.connect();
    await Promise.race([new Promise((done) => setTimeout(done, 3000)), new Promise<void>((done) => { const stop = this.subscribe(() => { if (this.state.connected || this.proxy) { stop(); done(); } }); })]);
    return this;
  }
  private connect() {
    const address = new URL("./api/events", window.location.href);
    address.protocol = address.protocol.replace("http", "ws"); address.hash = "";
    const socket = new WebSocket(address);
    let quiet: ReturnType<typeof setTimeout>;
    // The server writes at least each 20 seconds. Silence means that the connection is gone.
    const heard = () => { clearTimeout(quiet); quiet = setTimeout(() => socket.close(), 45_000); };
    heard();
    socket.onmessage = (event: MessageEvent<string>) => {
      heard(); this.wait = 1000;
      const { now, limits, devices, proxy, adb, links } = JSON.parse(event.data) as Message;
      this.limits = limits.maxMinutes ? limits : this.limits; this.proxy = proxy;
      this.set({ adb, links: links?.map(({ name, port }) => ({ name, url: onServer(proxy?.server, port) })), connected: proxy?.connected ?? true, clock: now - Date.now(), devices: devices.map((device) => ({ build: "", android: "", serial: "", ...device, local: proxy?.mine[device.id!], asking: !!proxy?.asked[device.id!] }) as Device) });
    };
    socket.onclose = () => {
      clearTimeout(quiet);
      if (this.state.connected) this.set({ connected: false });
      setTimeout(() => this.connect(), this.wait);
      this.wait = Math.min(this.wait * 2, 15_000);
    };
  }
  protected async call<T>(method: string, path: string, body?: unknown): Promise<T> {
    let answer: Response;
    try { answer = await fetch(`./api/${path}`, { method, headers: { "Content-Type": "application/json", "X-Device-Hub": "page" }, body: body === undefined ? undefined : JSON.stringify(body) }); } catch { throw new HubProblem("server", "The server does not answer."); }
    const reply = await answer.json().catch(() => ({})) as T & { code?: string; message?: string };
    if (!answer.ok) throw new HubProblem(reply.code ?? "server", reply.message ?? `HTTP ${answer.status}`);
    return reply;
  }

  addDevice = async (device: NewDevice) => (await this.call<{ id: string }>("POST", "devices", device)).id;
  updateDevice = async (id: string, device: NewDevice) => { await this.call("PUT", `devices/${id}`, device); };
  removeDevices = async (ids: string[]) => { for (const id of ids) await this.call("DELETE", `devices/${id}`); };
  restartDevices = notThere;
  removeImages = notThere;
  startJob = notThere;
  cancelTasks = notThere;
  retryTasks = notThere;
  pauseTasks = notThere;
  resumeTasks = notThere;
  saveSchedule = notThere;
  removeSchedules = notThere;
}

/** The page of the proxy talks to the proxy on the same computer. Only the proxy can take a device. */
export class ProxyApi extends HubApi {
  take = (id: string, minutes: number, idleMinutes: number) => this.call("POST", `devices/${id}/lease`, { minutes, idleMinutes });
  borrow = (id: string, minutes: number, idleMinutes: number) => this.call("POST", `devices/${id}/borrow`, { minutes, idleMinutes });
  withdraw = (id: string) => this.call("DELETE", `devices/${id}/borrow`);
  answer = (id: string, borrow: string, yes: boolean) => this.call("POST", `devices/${id}/borrow/answer`, { id: borrow, yes });
  extend = (id: string, minutes: number) => this.call("POST", `devices/${id}/lease/extend`, { minutes });
  touch = (id: string) => this.call("POST", `devices/${id}/lease/touch`);
  release = (id: string) => this.call("DELETE", `devices/${id}/lease`);
  openScreen = (id: string) => this.call("POST", `devices/${id}/screen`);
  closeScreen = (id: string) => this.call("DELETE", `devices/${id}/screen`);
  connectAdb = (id: string) => this.call("POST", `devices/${id}/adb`);
  settings = (change: Partial<Pick<ProxyState, "server" | "name" | "adb" | "language" | "scrcpy" | "autoScreen">>) => {
    // The switch moves at once. The proxy sends the true state right after.
    if (this.proxy && change.autoScreen !== undefined) { this.proxy = { ...this.proxy, autoScreen: change.autoScreen }; this.set({}); }
    return this.call("POST", "settings", change);
  };
}
