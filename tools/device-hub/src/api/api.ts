import type { Device, JobKind, Schedule, Snapshot, TestPart } from "../core/types";

export type NewDevice = Pick<Device, "name" | "typeId" | "site" | "tags" | "values">;
export interface NewJob { kind: JobKind; name: string; parts: TestPart[]; deviceIds: string[]; imageId?: string }

/**
 * The only door between the pages and the backend. `mock.ts` is a stand-in with made-up data that lives in the
 * browser. To connect a real backend, write one more class with these methods and choose it in `main.tsx`.
 */
export interface Api {
  /** The pages show a "demo data" note while this is true. */
  readonly demo: boolean;
  /** False hides the button, for a backend that cannot restart a device. */
  readonly canRestart: boolean;
  /** Must return the same object until something changes. */
  snapshot(): Snapshot;
  subscribe(listener: () => void): () => void;

  addDevice(device: NewDevice): Promise<string>;
  updateDevice(id: string, device: NewDevice): Promise<void>;
  removeDevices(ids: string[]): Promise<void>;
  restartDevices(ids: string[]): Promise<void>;
  removeImages(ids: string[]): Promise<void>;

  /** Downloads, flashes and test runs are all jobs. Returns the id of the job. */
  startJob(job: NewJob): Promise<string>;
  cancelTasks(ids: string[]): Promise<void>;
  retryTasks(ids: string[]): Promise<void>;
  pauseTasks(ids: string[]): Promise<void>;
  resumeTasks(ids: string[]): Promise<void>;

  saveSchedule(schedule: Omit<Schedule, "id"> & { id?: string }): Promise<string>;
  removeSchedules(ids: string[]): Promise<void>;
}
