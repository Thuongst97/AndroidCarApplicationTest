import type { Job, Status, Task } from "./types";

export const isActive = (status: Status) => status === "queued" || status === "running" || status === "paused";

/** The status of a job is always worked out from its tasks and never stored. */
export function jobStatus(job: Job): Status {
  const has = (status: Status) => job.tasks.some((task) => task.status === status);
  if (has("running")) return "running";
  if (has("queued")) return job.tasks.some((task) => !isActive(task.status)) ? "running" : "queued";
  if (has("paused")) return "paused";
  for (const status of ["error", "failed", "cancelled"] as const) if (has(status)) return status;
  return "done";
}
export const jobProgress = (job: Job) => job.tasks.length ? job.tasks.reduce((sum, task) => sum + (isActive(task.status) ? task.progress : 100), 0) / job.tasks.length : 0;
export const count = (tasks: Task[], ...statuses: Status[]) => tasks.filter((task) => statuses.includes(task.status)).length;
/** What a device does now: its running task, or the first one that waits. */
export function deviceTask(jobs: Job[], deviceId: string): Task | undefined {
  const tasks = jobs.flatMap((job) => job.tasks).filter((task) => task.deviceId === deviceId);
  return tasks.find((task) => task.status === "running") ?? tasks.find((task) => task.status === "queued");
}
