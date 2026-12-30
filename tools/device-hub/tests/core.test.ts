import { describe, expect, it } from "vitest";
import { check, defaults } from "../src/core/form";
import { jobStatus } from "../src/core/jobs";
import { parse } from "../src/core/router";
import { nextRun, weekStart } from "../src/core/schedule";
import type { Field, Job, Status } from "../src/core/types";

const at = (text: string) => new Date(text);
describe("schedule", () => {
  // 2026-12-30 is a Wednesday.
  const now = at("2026-12-30T12:00:00");
  const daily = { repeat: "daily" as const, days: [], time: "22:00" };
  it("runs today when the time is still to come, else tomorrow", () => {
    expect(nextRun(daily, now)).toEqual(at("2026-12-30T22:00:00"));
    expect(nextRun({ ...daily, time: "06:00" }, now)).toEqual(at("2026-12-31T06:00:00"));
  });
  it("goes round the week and the year", () => {
    expect(nextRun({ repeat: "weekly", days: [3], time: "06:00" }, now)).toEqual(at("2027-01-06T06:00:00"));
    expect(nextRun({ repeat: "weekly", days: [0], time: "08:00" }, now)).toEqual(at("2027-01-03T08:00:00"));
  });
  it("ends after a single run", () => {
    expect(nextRun({ ...daily, repeat: "once", date: "2026-12-31" }, now)).toEqual(at("2026-12-31T22:00:00"));
    expect(nextRun({ ...daily, repeat: "once", date: "2026-12-29" }, now)).toBeUndefined();
  });
  it("starts the week on Monday, also on a Sunday", () => expect(weekStart(at("2027-01-03T10:00:00"))).toEqual(at("2026-12-28T00:00:00")));
});
describe("form", () => {
  const fields: Field[] = [
    { id: "mode", kind: "segments", label: "", options: [{ value: "all", label: "" }, { value: "filter", label: "" }] },
    { id: "filter", kind: "text", label: "", required: true, showIf: { field: "mode", is: "filter" } },
    { id: "n", kind: "number", label: "", default: 5, min: 1, max: 10 },
  ];
  it("starts with a valid value for each kind", () => expect(defaults(fields)).toEqual({ mode: "all", filter: "", n: 5 }));
  it("ignores a required field that is hidden", () => {
    expect(check(fields, { mode: "all", filter: "", n: 5 })).toEqual({});
    expect(check(fields, { mode: "filter", filter: " ", n: 5 })).toEqual({ filter: { key: "form.required" } });
  });
  it("keeps numbers in their limits", () => {
    expect(check(fields, { mode: "all", n: 11 }).n).toEqual({ key: "form.max", limit: 10 });
    expect(check(fields, { mode: "all", n: "" }).n).toEqual({ key: "form.required" });
  });
});
it("a job takes its status from its tasks", () => {
  const job = (...statuses: Status[]) => jobStatus({ tasks: statuses.map((status) => ({ status })) } as Job);
  expect([job("queued", "queued"), job("done", "queued"), job("done", "failed"), job("failed", "error"), job("done", "done"), job("paused", "done")]).toEqual(["queued", "running", "failed", "error", "done", "paused"]);
});
it("reads the address of a page", () => {
  const route = parse("#/testing/new?devices=d1,d2");
  expect([route.module, route.path, route.query.get("devices")]).toEqual(["testing", ["new"], "d1,d2"]);
});
