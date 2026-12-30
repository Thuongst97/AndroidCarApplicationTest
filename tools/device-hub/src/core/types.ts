/** Text that a config file gives: one string for all languages, or one string per language. */
export type Text = string | Record<string, string>;
export type Value = string | number | boolean | string[];
export type Values = Record<string, Value>;

/** One input of a form. A form is always a list of these, never hand-made inputs. */
export interface Field {
  id: string;
  /** Name of a renderer in `ui/fields.tsx`. */
  kind: string;
  label: Text;
  hint?: Text;
  placeholder?: string;
  /** What can be chosen. A text field only suggests them, any other text is fine too. */
  options?: { value: string; label: Text }[];
  default?: Value;
  required?: boolean;
  pattern?: string;
  min?: number;
  max?: number;
  step?: number;
  unit?: Text;
  mono?: boolean;
  danger?: boolean;
  width?: "full";
  /** Shows the field only while another field has this value. */
  showIf?: { field: string; is: Value };
}

/** What every "choose a type" list is made of. */
export interface TypeDef {
  id: string;
  label: Text;
  description: Text;
  icon: string;
  fields: Field[];
}
export interface DeviceType extends TypeDef {
  screen: { width: number; height: number };
  flashMethods: string[];
}
export interface ImageSource extends TypeDef {
  /** The field that holds one image per line. */
  multi: string;
}
export interface FlashMethod extends TypeDef { minutes: number; steps: Text[] }
export interface TestType extends TypeDef {
  group: string;
  minutes: number;
  steps: Text[];
  /** How a result is written: 12/12, 96.4%, 18.2 s, or exit code. */
  result: "cases" | "score" | "metric" | "exit";
  unit?: string;
  /** Leave out when the test runs on every device type. */
  deviceTypes?: string[];
}
export interface AppConfig {
  name: string;
  languages: Record<string, string>;
  defaultLanguage: string;
  nav: { module: string; aside?: boolean }[];
  /** Suggested while someone types the site of a device. Names that are in use are suggested by themselves. */
  sites: string[];
  limits: { parallelDownloads: number };
  /** Set by the server of `hub/`: use it instead of the demo data. */
  api?: "hub";
  /** Set by the server too: systems that it has a proxy for. */
  downloads?: string[];
}
export interface Config {
  app: AppConfig;
  deviceTypes: DeviceType[];
  imageSources: ImageSource[];
  flashMethods: FlashMethod[];
  testTypes: TestType[];
  testGroups: { id: string; label: Text }[];
}

/** Data that the backend holds. */
export type Status = "queued" | "running" | "paused" | "done" | "failed" | "error" | "cancelled";
export type JobKind = "download" | "flash" | "test";

export interface Device {
  id: string;
  name: string;
  typeId: string;
  site: string;
  tags: string[];
  online: boolean;
  /** Restarting or not reachable since this time. */
  lastSeen: number;
  build: string;
  android: string;
  serial: string;
  values: Values;
  picture?: string;
  model?: string;
  /** Why a plugged device is not online: unauthorized, no-permissions, offline. */
  state?: string;
  /** Who has the device now. Nobody else can connect to it until this ends. */
  lease?: Lease;
  /** Somebody who asks the user of the device to hand it over. Without an answer until `endsAt` it means no. */
  borrow?: { id: string; user: string; host: string; minutes: number; endsAt: number };
  /** Only in the proxy: this computer is the one who asks. */
  asking?: boolean;
  /** Only in the proxy, for a device that this computer has. */
  local?: { address: string; adb: "connected" | "waiting" | "failed" | "missing"; note: string; screen: "" | "starting" | "open" | "failed" | "missing"; screenNote: string };
}
/** All times are of the clock of the server. */
export interface Lease {
  user: string;
  host: string;
  startedAt: number;
  endsAt: number;
  idleMinutes: number;
  /** 0 while something is running, or when the idle time is switched off. */
  idleEndsAt?: number;
}
export interface LeaseLimits { defaultMinutes: number; maxMinutes: number; idleMinutes: number; maxIdleMinutes: number }
export interface Image {
  id: string;
  name: string;
  version: string;
  deviceTypes: string[];
  sizeMb: number;
  sourceId: string;
  addedAt: number;
  sha256: string;
}
/** One piece of work: one image, or one test on one device. */
export interface Task {
  id: string;
  jobId: string;
  kind: JobKind;
  /** Test type, flash method or image source. */
  typeId: string;
  /** Which test of the run this is. The same type can be there twice. */
  part: number;
  deviceId?: string;
  imageId?: string;
  name: string;
  status: Status;
  progress: number;
  step: number;
  startedAt?: number;
  endedAt?: number;
  result?: string;
  sizeMb?: number;
  log: { at: number; text: string; error?: boolean }[];
}
export interface TestPart { typeId: string; values: Values }
export interface Job {
  id: string;
  number: number;
  kind: JobKind;
  name: string;
  createdAt: number;
  by: string;
  parts: TestPart[];
  tasks: Task[];
}
export type Repeat = "once" | "daily" | "weekly";
export interface Schedule {
  id: string;
  name: string;
  kind: JobKind;
  parts: TestPart[];
  imageId?: string;
  deviceIds: string[];
  repeat: Repeat;
  /** 0 is Sunday. Only for weekly. */
  days: number[];
  /** Only for once: yyyy-mm-dd. */
  date?: string;
  time: string;
  whenBusy: "wait" | "skip";
  enabled: boolean;
}
export interface Snapshot {
  devices: Device[];
  images: Image[];
  jobs: Job[];
  schedules: Schedule[];
  /** False while the backend does not answer. The page then shows the last known state. */
  connected: boolean;
  /** Why devices on USB do not work: the test machine has no adb, or it does not answer. */
  adb?: "missing" | "silent";
  /** Other web pages on the machine of the server. */
  links?: { name: string; url: string }[];
  /** Clock of the server minus the clock of this computer, in milliseconds. */
  clock: number;
}
