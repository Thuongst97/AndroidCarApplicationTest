import { flashMethod, testType } from "../core/config";
import { addDays, dayKey } from "../core/schedule";
import type { Config, Device, Image, Job, JobKind, Schedule, Snapshot, Status, Task, Text } from "../core/types";

/** Made-up data for the demo. None of these devices, builds or results is real. */
const MIN = 60_000, HOUR = 60 * MIN, DAY = 24 * HOUR;
const plain = (text: Text) => typeof text === "string" ? text : text.en ?? Object.values(text)[0];

export function demoResult(config: Config, typeId: string, status: Status, salt: number): string {
  const type = testType(config, typeId);
  const good = status === "done";
  if (type.result === "score") return `${(good ? 95.4 + (salt % 40) / 10 : 81.2 + (salt % 90) / 10).toFixed(1)}%`;
  if (type.result === "metric") return `${(good ? 16.1 + (salt % 60) / 10 : 27.3 + (salt % 30) / 10).toFixed(1)} ${type.unit ?? ""}`.trim();
  if (type.result === "exit") return good ? "exit 0" : "exit 1";
  const total = typeId === "cts" ? 1284 : typeId === "robot" ? 24 : typeId === "monkey" ? 1 : 103;
  return `${good ? total : Math.max(0, total - 1 - (salt % 4))}/${total}`;
}

export function seed(config: Config, now: number): Snapshot {
  const device = (n: number, name: string, typeId: string, site: string, tags: string[], build: string, address: string, picture?: string, offlineFor = 0): Device => ({
    id: `d${n}`, name, typeId, site, tags, online: !offlineFor, lastSeen: now - offlineFor, build, android: typeId === "raspberry-pi" ? "16" : "14",
    serial: `DEMO-${String(1000 + n * 37)}`, values: typeId === "emulator" ? { address: `127.0.0.1:${5553 + n * 2}`, avd: address, headless: true } : { address }, picture,
  });
  const devices = [
    device(1, "AVN bench 01", "avn-wide", "Lab A", ["nightly"], "2.4.0-1838", "192.168.1.21:5555", "avn-home"),
    device(2, "AVN bench 02", "avn-wide", "Lab A", ["nightly"], "2.4.0-1838", "192.168.1.22:5555", "avn-climate"),
    device(3, "AVN bench 03", "avn-wide", "Lab A", ["nightly"], "2.4.0-1838", "192.168.1.23:5555", "avn-media"),
    device(4, "AVN bench 04", "avn-wide", "Lab A", [], "2.3.7-1790", "192.168.1.24:5555", "avn-seats"),
    device(5, "CDC ECU 01", "cdc-ecu", "Lab B", ["cluster"], "2.4.0-1838", "10.0.0.8:5555", "avn-climate_off"),
    device(6, "CDC ECU 02", "cdc-ecu", "Lab B", ["cluster"], "2.4.1-1842", "10.0.0.9:5555", "avn-home"),
    device(7, "CDC ECU 03", "cdc-ecu", "Remote bench", ["cluster", "long-run"], "2.3.7-1790", "10.8.0.4:5555", undefined, 3 * HOUR),
    { ...device(8, "Pi desk 01", "raspberry-pi", "Lab B", ["dev"], "lineage-23.0", "192.168.1.30:5555", "pi-manual"), lease: { user: "An", host: "demo-pc", startedAt: now - 18 * MIN, endsAt: now + 42 * MIN, idleMinutes: 5 } },
    device(9, "Pi desk 02", "raspberry-pi", "Lab B", ["dev"], "lineage-22.2", "192.168.1.31:5555", undefined, 26 * HOUR),
    device(10, "Emulator 1", "emulator", "Remote bench", ["smoke"], "2.4.1-1842", "avn_api34_a", "avn-phone"),
    device(11, "Emulator 2", "emulator", "Remote bench", ["smoke"], "2.4.1-1842", "avn_api34_b", "avn-home"),
    device(12, "Emulator 3", "emulator", "Remote bench", ["smoke"], "2.4.1-1842", "avn_api34_c", "avn-media"),
  ];
  const wide = ["avn-wide", "cdc-ecu"];
  const image = (n: number, name: string, version: string, deviceTypes: string[], sizeMb: number, sourceId: string, age: number): Image => ({
    id: `i${n}`, name, version, deviceTypes, sizeMb, sourceId, addedAt: now - age, sha256: Array.from({ length: 8 }, (_, i) => ((n * 7919 * (i + 3)) % 65536).toString(16).padStart(4, "0")).join(""),
  });
  const images = [
    image(1, "avn-main-1842-userdebug.zip", "2.4.1-1842", wide, 3920, "artifactory", 5 * HOUR),
    image(2, "avn-main-1838-userdebug.zip", "2.4.0-1838", wide, 3905, "artifactory", DAY + 3 * HOUR),
    image(3, "avn-release-2.3-1790-user.zip", "2.3.7-1790", wide, 3710, "artifactory", 9 * DAY),
    image(4, "sdk_gcar_x86_64-1842.zip", "2.4.1-1842", ["emulator"], 2140, "share", 6 * HOUR),
    image(5, "lineage-23.0-rpi4.img", "lineage-23.0", ["raspberry-pi"], 1480, "url", 4 * DAY),
  ];

  let taskId = 0;
  const jobs: Job[] = [];
  /** `states`: for each part a list with one status per device. A number means running with this progress. */
  const job = (number: number, kind: JobKind, name: string, by: string, age: number, typeIds: string[], deviceIds: string[], states: (Status | number)[][], extra: { imageId?: string; names?: string[] } = {}) => {
    const id = `j${number}`;
    const createdAt = now - age;
    const tasks: Task[] = states.flatMap((row, part) => row.map((state, column) => {
      const typeId = typeIds[kind === "download" ? 0 : part];
      const status: Status = typeof state === "number" ? "running" : state;
      const steps = kind === "test" ? testType(config, typeId).steps : kind === "flash" ? flashMethod(config, typeId).steps : ["Download"];
      const progress = typeof state === "number" ? state : status === "queued" ? 0 : status === "paused" ? 37 : 100;
      const step = Math.min(steps.length - 1, Math.floor(progress / 100 * steps.length));
      const minutes = kind === "test" ? testType(config, typeId).minutes : kind === "flash" ? flashMethod(config, typeId).minutes : 4;
      const startedAt = status === "queued" ? undefined : typeof state === "number" ? Math.max(createdAt, now - minutes * MIN * state / 100) : createdAt + part * 9 * MIN;
      const endedAt = ["done", "failed", "error", "cancelled"].includes(status) ? startedAt! + minutes * MIN * (0.85 + (column % 3) * 0.1) : undefined;
      const bad = status === "failed" || status === "error";
      return {
        id: `t${++taskId}`, jobId: id, kind, typeId, part, status, progress, step, startedAt, endedAt,
        deviceId: kind === "download" ? undefined : deviceIds[column], imageId: extra.imageId,
        name: extra.names?.[column] ?? plain(kind === "test" ? testType(config, typeId).label : kind === "flash" ? flashMethod(config, typeId).label : name),
        sizeMb: kind === "download" ? 3920 - column * 260 : undefined,
        result: kind === "test" && (status === "done" || status === "failed") ? demoResult(config, typeId, status, taskId) : undefined,
        log: startedAt ? [
          ...steps.slice(0, step + 1).map((text, i) => ({ at: startedAt + i * MIN, text: plain(text) })),
          ...(bad ? [{ at: endedAt!, error: true, text: status === "error" ? "Device went offline during this step" : "AssertionError: expected the element to be displayed" }] : []),
        ] : [],
      };
    }));
    jobs.push({ id, number, kind, name, createdAt, by, tasks, parts: typeIds.map((typeId) => ({ typeId, values: {} })) });
  };
  const q = "queued", ok = "done", no = "failed", err = "error";
  job(131, "test", "Release check 2.3.7", "Minh", 3 * DAY, ["cts"], ["d4"], [[no]]);
  job(133, "flash", "Lab A to 2.4.0", "Lan", DAY + 2 * HOUR, ["fastboot"], ["d1", "d2", "d3", "d5"], [[ok, ok, ok, ok]], { imageId: "i2" });
  job(134, "test", "Nightly", "Schedule", 10 * HOUR, ["compose-ui", "ui-match", "boot-time"], ["d1", "d2", "d3", "d5"], [[ok, ok, no, ok], [ok, no, ok, ok], [ok, ok, ok, err]]);
  job(136, "download", "Build 1842", "Lan", 6 * HOUR, ["artifactory"], [], [[ok]], { names: ["avn-main-1842-userdebug.zip"] });
  job(137, "flash", "CDC to 2.4.1", "Minh", 4 * HOUR, ["vendor"], ["d6", "d7"], [[ok, err]], { imageId: "i1" });
  job(138, "test", "Smoke on emulators", "Lan", 2 * HOUR, ["compose-ui", "robot"], ["d10", "d11", "d12"], [[ok, ok, ok], [ok, ok, ok]]);
  job(140, "download", "Builds 1843, 1844, 1845, 1846", "Lan", 3 * MIN, ["artifactory"], [], [[72, 41, 18, q]], { names: ["avn-main-1843-userdebug.zip", "avn-main-1844-userdebug.zip", "avn-main-1845-userdebug.zip", "avn-main-1846-userdebug.zip"] });
  job(141, "test", "Check 2.4.1 before release", "Minh", 11 * MIN, ["compose-ui", "ui-match", "monkey"], ["d6", "d10", "d11", "d12"], [[ok, ok, no, 63], [58, 34, 21, q], [q, q, q, q]]);
  job(142, "flash", "Lab A to 2.4.1", "Lan", 5 * MIN, ["fastboot"], ["d1", "d2", "d3"], [[71, 55, 38]], { imageId: "i1" });

  const today = new Date(now);
  const all = { imageId: undefined, whenBusy: "wait" as const, enabled: true, days: [] as number[] };
  const schedules: Schedule[] = [
    { ...all, id: "s1", name: "Nightly", kind: "test", parts: [{ typeId: "compose-ui", values: {} }, { typeId: "ui-match", values: {} }, { typeId: "boot-time", values: {} }], deviceIds: ["d1", "d2", "d3", "d5"], repeat: "daily", time: "22:00" },
    { ...all, id: "s2", name: "Newest build", kind: "download", parts: [{ typeId: "artifactory", values: { branch: "main", variant: "userdebug", builds: "latest", deviceTypes: wide } }], deviceIds: [], repeat: "weekly", days: [1, 2, 3, 4, 5], time: "06:00" },
    { ...all, id: "s3", name: "Emulator smoke", kind: "test", parts: [{ typeId: "compose-ui", values: {} }], deviceIds: ["d10", "d11", "d12"], repeat: "weekly", days: [1, 3, 5], time: "12:30", whenBusy: "skip" },
    { ...all, id: "s4", name: "CTS at the weekend", kind: "test", parts: [{ typeId: "cts", values: {} }], deviceIds: ["d5", "d6"], repeat: "weekly", days: [6], time: "20:00" },
    { ...all, id: "s5", name: "CDC to 2.4.1", kind: "flash", parts: [{ typeId: "ota", values: {} }], imageId: "i1", deviceIds: ["d5"], repeat: "once", date: dayKey(addDays(today, 1)), time: "18:00" },
    { ...all, id: "s6", name: "Monkey, long run", kind: "test", parts: [{ typeId: "monkey", values: {} }], deviceIds: ["d4"], repeat: "weekly", days: [0], time: "08:00", enabled: false },
  ];
  return { connected: true, clock: 0, devices, images, jobs: jobs.reverse(), schedules };
}
