import type { Field, Values } from "./types";

export const defaults = (fields: Field[]): Values =>
  Object.fromEntries(fields.map((field) => [field.id, field.default ?? (field.kind === "toggle" ? false : field.kind === "multi" ? [] : field.kind === "select" || field.kind === "segments" ? field.options?.[0]?.value ?? "" : "")]));

export const isShown = (field: Field, values: Values) => !field.showIf || values[field.showIf.field] === field.showIf.is;

export type Problem = { key: "form.required" | "form.pattern" | "form.min" | "form.max" | "form.number"; limit?: number };

/** Problems by field id. A hidden field never blocks a form. */
export function check(fields: Field[], values: Values): Record<string, Problem> {
  const problems: Record<string, Problem> = {};
  for (const field of fields) {
    if (!isShown(field, values)) continue;
    const value = values[field.id];
    const empty = value === undefined || value === "" || (typeof value === "string" && !value.trim()) || (Array.isArray(value) && !value.length);
    if (empty) { if (field.required || field.kind === "number") problems[field.id] = { key: "form.required" }; continue; }
    if (field.kind === "number") {
      const number = Number(value);
      if (Number.isNaN(number)) problems[field.id] = { key: "form.number" };
      else if (field.min !== undefined && number < field.min) problems[field.id] = { key: "form.min", limit: field.min };
      else if (field.max !== undefined && number > field.max) problems[field.id] = { key: "form.max", limit: field.max };
    } else if (field.pattern && typeof value === "string" && !new RegExp(field.pattern).test(value.trim())) problems[field.id] = { key: "form.pattern" };
  }
  return problems;
}

/** True when the text has every word of the query, in any order. */
export const matches = (query: string, text: string) => query.toLowerCase().split(/\s+/).filter(Boolean).every((word) => text.toLowerCase().includes(word));

export const lines = (value: unknown) => String(value ?? "").split("\n").map((line) => line.trim()).filter(Boolean);
