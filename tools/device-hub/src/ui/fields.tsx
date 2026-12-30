import { useState, type ComponentType } from "react";
import { useApp } from "../core/app";
import { isShown, matches, type Problem } from "../core/form";
import type { Field, Text, Value, Values } from "../core/types";
import { SearchBox, Segments } from "./basic";
import { Icon } from "./icons";

export interface FieldProps { field: Field; id: string; value: Value; onChange(value: Value): void; invalid: boolean; describedBy?: string }

/**
 * One renderer for each `kind` that a config file can name. To add a kind of input, add it here: every form of the
 * app can use it at once. `check` in core/form.ts holds the rules for required, min, max and pattern.
 */
export const fieldKinds: Record<string, ComponentType<FieldProps>> = {
  text: ({ field, id, value, onChange, invalid, describedBy }) => <><input id={id} type="text" list={field.options && `${id}-list`} className={field.mono ? "mono" : undefined} value={String(value ?? "")} placeholder={field.placeholder} aria-invalid={invalid} aria-describedby={describedBy} onChange={(event) => onChange(event.target.value)} />{field.options && <datalist id={`${id}-list`}>{field.options.map((option) => <option key={option.value} value={option.value} />)}</datalist>}</>,
  number: ({ field, id, value, onChange, invalid, describedBy }) => <NumberField {...{ field, id, value, onChange, invalid, describedBy }} />,
  textarea: ({ field, id, value, onChange, invalid, describedBy }) => <textarea id={id} rows={4} className={field.mono ? "mono" : undefined} value={String(value ?? "")} placeholder={field.placeholder} aria-invalid={invalid} aria-describedby={describedBy} onChange={(event) => onChange(event.target.value)} />,
  select: ({ field, id, value, onChange, invalid }) => <SelectField {...{ field, id, value, onChange, invalid }} />,
  segments: ({ field, value, onChange }) => <SegmentsField {...{ field, value, onChange }} />,
  multi: ({ field, value, onChange }) => <MultiField {...{ field, value, onChange }} />,
  toggle: ({ id, value, onChange }) => <input id={id} type="checkbox" role="switch" className="switch" checked={value === true} onChange={(event) => onChange(event.target.checked)} />,
  date: ({ id, value, onChange, invalid }) => <input id={id} type="date" value={String(value ?? "")} aria-invalid={invalid} onChange={(event) => onChange(event.target.value)} />,
  time: ({ id, value, onChange, invalid }) => <input id={id} type="time" value={String(value ?? "")} aria-invalid={invalid} onChange={(event) => onChange(event.target.value)} />,
};
type Part = Pick<FieldProps, "field" | "value" | "onChange">;
function NumberField({ field, id, value, onChange, invalid, describedBy }: FieldProps) {
  const { text } = useApp();
  return <span className="with-unit"><input id={id} type="number" value={String(value ?? "")} min={field.min} max={field.max} step={field.step} aria-invalid={invalid} aria-describedby={describedBy} onChange={(event) => onChange(event.target.value === "" ? "" : Number(event.target.value))} />{field.unit && <span className="muted">{text(field.unit)}</span>}</span>;
}
function SelectField({ field, id, value, onChange, invalid }: Part & { id: string; invalid: boolean }) {
  const { text } = useApp();
  return <select id={id} value={String(value ?? "")} aria-invalid={invalid} onChange={(event) => onChange(event.target.value)}>{field.options?.map((option) => <option key={option.value} value={option.value}>{text(option.label)}</option>)}</select>;
}
function SegmentsField({ field, value, onChange }: Part) {
  const { text } = useApp();
  return <Segments label={text(field.label)} value={String(value)} options={(field.options ?? []).map((option) => ({ value: option.value, label: text(option.label) }))} onChange={onChange} />;
}
function MultiField({ field, value, onChange }: Part) {
  const { text } = useApp();
  const chosen = Array.isArray(value) ? value : [];
  return <div className="chips" role="group" aria-label={text(field.label)}>{field.options?.map((option) => {
    const on = chosen.includes(option.value);
    return <label key={option.value} className="chip"><input type="checkbox" checked={on} onChange={() => onChange(on ? chosen.filter((item) => item !== option.value) : [...chosen, option.value])} />{text(option.label)}</label>;
  })}</div>;
}

/** Draws any list of fields. Pages never place inputs by hand, so every form looks and behaves the same. */
export function Form({ fields, values, onChange, problems = {}, prefix }: { fields: Field[]; values: Values; onChange(values: Values): void; problems?: Record<string, Problem>; prefix: string }) {
  const { text, t } = useApp();
  return <div className="form">{fields.filter((field) => isShown(field, values)).map((field) => {
    const id = `${prefix}-${field.id}`;
    const Input = fieldKinds[field.kind];
    const problem = problems[field.id];
    const note = problem ? <span className="problem" id={`${id}-note`}>{t(problem.key, { limit: problem.limit ?? "" })}</span> : field.hint ? <span className="hint" id={`${id}-note`}>{text(field.hint)}</span> : null;
    const input = Input ? <Input field={field} id={id} value={values[field.id]} invalid={!!problem} describedBy={note ? `${id}-note` : undefined} onChange={(value) => onChange({ ...values, [field.id]: value })} /> : null;
    const grouped = field.kind === "segments" || field.kind === "multi";
    const label = <>{text(field.label)}{field.required && <span className="must" title={t("form.required")}> *</span>}</>;
    return <div key={field.id} className={`field kind-${field.kind} ${field.width ?? ""} ${field.danger && values[field.id] === true ? "danger" : ""}`}>
      {field.kind === "toggle" ? <label htmlFor={id} className="toggle-line">{input}<span>{label}</span></label> : <>{grouped ? <span className="label">{label}</span> : <label htmlFor={id} className="label">{label}</label>}{input}</>}
      {note}
    </div>;
  })}</div>;
}

export interface Choice { value: string; icon?: string; label: Text; about?: Text; disabled?: string }
/** From this many cards on, a search box shows above them. */
export const MANY = 9;
/** Large cards to choose one type. With `add`, a click adds the type and nothing stays chosen. */
export function Choices({ label, name, value, choices, onChange, add }: { label: string; name: string; value?: string; choices: Choice[]; onChange(value: string): void; add?: boolean }) {
  const { text } = useApp();
  const [query, setQuery] = useState("");
  const shown = choices.filter((choice) => choice.value === value || matches(query, `${text(choice.label)} ${text(choice.about)}`));
  return <div className="stack small-gap">{choices.length > MANY && <SearchBox value={query} onChange={setQuery} />}<div className="choices" role={add ? "group" : "radiogroup"} aria-label={label}>{shown.map((choice) => {
    const inside = <>{choice.icon && <span className="mark-icon"><Icon name={choice.icon} /></span>}<span className="two"><b>{text(choice.label)}</b>{(choice.disabled || choice.about) && <span className="muted small">{choice.disabled ?? text(choice.about)}</span>}</span></>;
    return add
      ? <button key={choice.value} type="button" className="choice" disabled={!!choice.disabled} onClick={() => onChange(choice.value)}>{inside}<Icon name="plus" /></button>
      : <label key={choice.value} className="choice">{inside}<input type="radio" name={name} checked={choice.value === value} disabled={!!choice.disabled} onChange={() => onChange(choice.value)} /></label>;
  })}</div></div>;
}
