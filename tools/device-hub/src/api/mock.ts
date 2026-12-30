import { flashMethod, imageSource, testType } from "../core/config";
import { lines } from "../core/form";
import { isActive } from "../core/jobs";
import { nextRun } from "../core/schedule";
import type { Config, Schedule, Snapshot, Task, Text } from "../core/types";
import type { Api, NewDevice, NewJob } from "./api";
import { demoResult, seed } from "./seed";

const plain = (text: Text) => typeof text === "string" ? text : text.en ?? Object.values(text)[0];
const RESTART = 8000;

/** Plays the backend in the browser: tasks move forward each second, one at a time on each device. */
export class MockApi implements Api {
  readonly demo = true;
  readonly canRestart = true;
  private state: Snapshot;
  private listeners = new Set<() => void>();
  private nextId = 1000;
  private lastTick = Date.now();
  private restarting = new Map<string, number>();

  constructor(private config: Config) {
    this.state = seed(config, Date.now());
    setInterval(() => this.tick(), 1000);
  }
  snapshot = () => this.state;
  subscribe = (listener: () => void) => { this.listeners.add(listener); return () => { this.listeners.delete(listener); }; };
  private set(change: Partial<Snapshot>) { this.state = { ...this.state, ...change }; this.listeners.forEach((listener) => listener()); }
  private id(letter: string) { return `${letter}${this.nextId++}`; }

  private steps(task: Task): Text[] {
    return task.kind === "test" ? testType(this.config, task.typeId).steps : task.kind === "flash" ? flashMethod(this.config, task.typeId).steps : ["Download"];
  }
  private editTasks(ids: string[], change: (task: Task) => Partial<Task>) {
    const wanted = new Set(ids);
    this.set({ jobs: this.state.jobs.map((job) => job.tasks.some((task) => wanted.has(task.id)) ? { ...job, tasks: job.tasks.map((task) => wanted.has(task.id) ? { ...task, ...change(task) } : task) } : job) });
  }

  async addDevice(device: NewDevice) {
    const id = this.id("d");
    this.set({ devices: [...this.state.devices, { ...device, id, online: true, lastSeen: Date.now(), build: "2.4.1-1842", android: "14", serial: `DEMO-${id.slice(1)}` }] });
    return id;
  }
  async updateDevice(id: string, change: NewDevice) { this.set({ devices: this.state.devices.map((device) => device.id === id ? { ...device, ...change } : device) }); }
  async removeDevices(ids: string[]) {
    await this.cancelTasks(this.state.jobs.flatMap((job) => job.tasks).filter((task) => task.deviceId && ids.includes(task.deviceId)).map((task) => task.id));
    this.set({
      devices: this.state.devices.filter((device) => !ids.includes(device.id)),
      schedules: this.state.schedules.map((schedule) => ({ ...schedule, deviceIds: schedule.deviceIds.filter((id) => !ids.includes(id)) })),
    });
  }
  async restartDevices(ids: string[]) {
    for (const id of ids) this.restarting.set(id, Date.now() + RESTART);
    this.set({ devices: this.state.devices.map((device) => ids.includes(device.id) ? { ...device, online: false, lastSeen: Date.now() } : device) });
  }
  async removeImages(ids: string[]) { this.set({ images: this.state.images.filter((image) => !ids.includes(image.id)) }); }

  async startJob({ kind, name, parts, deviceIds, imageId }: NewJob) {
    const id = this.id("j");
    const base = { jobId: id, kind, imageId, status: "queued" as const, progress: 0, step: 0, log: [] };
    const tasks: Task[] = parts.flatMap(({ typeId, values }, part): Task[] => {
      if (kind !== "download") return deviceIds.map((deviceId) => ({ ...base, id: this.id("t"), typeId, part, deviceId, name: plain(kind === "test" ? testType(this.config, typeId).label : flashMethod(this.config, typeId).label) }));
      return lines(values[imageSource(this.config, typeId).multi]).map((line, i) => ({
        ...base, id: this.id("t"), typeId, part, sizeMb: 3400 + (i * 170) % 800,
        name: line.match(/[^/\\]+\.\w+$/)?.[0] ?? `avn-${values.branch}-${line}-${values.variant}.zip`,
      }));
    });
    const number = Math.max(0, ...this.state.jobs.map((job) => job.number)) + 1;
    this.set({ jobs: [{ id, number, kind, name, createdAt: Date.now(), by: "Demo", parts, tasks }, ...this.state.jobs] });
    return id;
  }
  async cancelTasks(ids: string[]) { this.editTasks(ids, (task) => isActive(task.status) ? { status: "cancelled", endedAt: Date.now() } : {}); }
  async retryTasks(ids: string[]) { this.editTasks(ids, () => ({ status: "queued", progress: 0, step: 0, startedAt: undefined, endedAt: undefined, result: undefined, log: [] })); }
  async pauseTasks(ids: string[]) { this.editTasks(ids, (task) => isActive(task.status) ? { status: "paused" } : {}); }
  async resumeTasks(ids: string[]) { this.editTasks(ids, (task) => task.status === "paused" ? { status: "queued" } : {}); }

  async saveSchedule(schedule: Omit<Schedule, "id"> & { id?: string }) {
    const id = schedule.id ?? this.id("s");
    const saved = { ...schedule, id };
    const known = this.state.schedules.some((item) => item.id === id);
    this.set({ schedules: known ? this.state.schedules.map((item) => item.id === id ? saved : item) : [...this.state.schedules, saved] });
    return id;
  }
  async removeSchedules(ids: string[]) { this.set({ schedules: this.state.schedules.filter((schedule) => !ids.includes(schedule.id)) }); }

  private tick() {
    const now = Date.now();
    this.startSchedules(this.lastTick, now);
    this.lastTick = now;

    if (this.state.devices.some((device) => device.lease && device.lease.endsAt <= now)) this.set({ devices: this.state.devices.map((device) => device.lease && device.lease.endsAt <= now ? { ...device, lease: undefined } : device) });
    for (const [id, until] of this.restarting) if (now >= until) {
      this.restarting.delete(id);
      this.set({ devices: this.state.devices.map((device) => device.id === id ? { ...device, online: true, lastSeen: now } : device) });
    }
    // The oldest job goes first. A device does one task at a time, and downloads share a few places.
    const all = [...this.state.jobs].reverse().flatMap((job) => job.tasks);
    const running = all.filter((task) => task.status === "running");
    const busy = new Set(running.map((task) => task.deviceId));
    let places = this.config.app.limits.parallelDownloads - running.filter((task) => task.kind === "download").length;
    const start = new Set<string>();
    for (const task of all) {
      if (task.status !== "queued") continue;
      if (task.kind === "download") { if (places-- > 0) start.add(task.id); }
      else if (!busy.has(task.deviceId) && this.state.devices.find((device) => device.id === task.deviceId)?.online) { busy.add(task.deviceId); start.add(task.id); }
    }
    if (!start.size && !running.length) return;

    const finished: Task[] = [];
    this.editTasks([...start, ...running.map((task) => task.id)], (task) => {
      const steps = this.steps(task);
      if (task.status === "queued") return { status: "running", startedAt: task.startedAt ?? now, log: task.log.length ? task.log : [{ at: now, text: plain(steps[0]) }] };
      const salt = Number(task.id.slice(1));
      const progress = Math.min(100, task.progress + 1 + (salt % 5) * 0.35);
      const step = Math.min(steps.length - 1, Math.floor(progress / 100 * steps.length));
      const log = step > task.step ? [...task.log, { at: now, text: plain(steps[step]) }] : task.log;
      if (progress < 100) return { progress, step, log };
      const failed = task.kind === "test" && salt % 6 === 0;
      const status = failed ? "failed" as const : "done" as const;
      const end = { progress, step, status, endedAt: now, result: task.kind === "test" ? demoResult(this.config, task.typeId, status, salt) : undefined, log: [...log, failed ? { at: now, text: "AssertionError: expected the element to be displayed", error: true } : { at: now, text: "Finished" }] };
      finished.push({ ...task, ...end });
      return end;
    });
    for (const task of finished) this.applyResult(task);
  }

  /** A finished download is a new image, a finished flash is a new build on the device. */
  private applyResult(task: Task) {
    if (task.kind === "download") {
      const values = this.state.jobs.find((job) => job.id === task.jobId)?.parts[task.part]?.values;
      const types = Array.isArray(values?.deviceTypes) ? values.deviceTypes : ["avn-wide", "cdc-ecu"];
      const build = task.name.match(/\d{3,}/)?.[0];
      this.set({ images: [{ id: this.id("i"), name: task.name, version: build ? `2.4.1-${build}` : task.name.replace(/\.\w+$/, ""), deviceTypes: types, sizeMb: task.sizeMb ?? 0, sourceId: task.typeId, addedAt: Date.now(), sha256: task.id.padEnd(16, "0").repeat(2) }, ...this.state.images] });
    }
    const image = task.kind === "flash" && this.state.images.find((item) => item.id === task.imageId);
    if (image) this.set({ devices: this.state.devices.map((device) => device.id === task.deviceId ? { ...device, build: image.version } : device) });
  }
  private startSchedules(from: number, to: number) {
    for (const schedule of this.state.schedules) {
      const at = schedule.enabled && nextRun(schedule, new Date(from));
      if (!at || at.getTime() > to) continue;
      const busy = new Set(this.state.jobs.flatMap((job) => job.tasks).filter((task) => isActive(task.status)).map((task) => task.deviceId));
      const deviceIds = schedule.whenBusy === "skip" ? schedule.deviceIds.filter((id) => !busy.has(id)) : schedule.deviceIds;
      if (deviceIds.length || schedule.kind === "download") void this.startJob({ ...schedule, deviceIds });
    }
  }
}
