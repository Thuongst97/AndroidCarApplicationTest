import type { ReactNode } from "react";
import { count } from "../core/jobs";
import type { Snapshot, Task } from "../core/types";
import type { Key } from "../locales";
import { DevicePage, Devices, EditDevice } from "./devices";
import { Images } from "./images";
import { JobList, JobPage } from "./job";
import { Kit } from "./kit";
import { NewJob } from "./new-job";
import { Overview } from "./overview";
import { EditSchedule, Schedules } from "./schedule";
import { Settings } from "./settings";

export interface Module {
  id: string;
  label: Key;
  icon: string;
  /** A number next to the name of the tab. */
  badge?(data: Snapshot): number;
  /** `path` is what follows the module in the address: [], ["new"] or an id. */
  page(path: string[]): ReactNode;
}
const running = (kind: Task["kind"]) => (data: Snapshot) => count(data.jobs.filter((job) => job.kind === kind).flatMap((job) => job.tasks), "running");

/** Every tab of the app. `nav` in config/app.json chooses which ones show, and in which order. */
export const modules: Module[] = [
  { id: "overview", label: "nav.overview", icon: "overview", page: () => <Overview /> },
  { id: "devices", label: "nav.devices", icon: "device", page: ([id, action]) => id === "new" ? <EditDevice key="new" /> : action === "edit" ? <EditDevice key={`edit-${id}`} id={id} /> : id ? <DevicePage key={id} id={id} /> : <Devices /> },
  { id: "images", label: "nav.images", icon: "download", badge: running("download"), page: ([id]) => id === "new" ? <NewJob key="download" kind="download" /> : <Images /> },
  { id: "flashing", label: "nav.flashing", icon: "bolt", badge: running("flash"), page: ([id]) => id === "new" ? <NewJob key="flash" kind="flash" /> : id ? <JobPage key={id} kind="flash" id={id} /> : <JobList key="flash" kind="flash" /> },
  { id: "testing", label: "nav.testing", icon: "cases", badge: running("test"), page: ([id]) => id === "new" ? <NewJob key="test" kind="test" /> : id ? <JobPage key={id} kind="test" id={id} /> : <JobList key="test" kind="test" /> },
  { id: "schedule", label: "nav.schedule", icon: "schedule", page: ([id]) => id ? <EditSchedule key={id} id={id === "new" ? undefined : id} /> : <Schedules /> },
  { id: "settings", label: "nav.settings", icon: "settings", page: () => <Settings /> },
  { id: "kit", label: "nav.kit", icon: "kit", page: () => <Kit /> },
];
