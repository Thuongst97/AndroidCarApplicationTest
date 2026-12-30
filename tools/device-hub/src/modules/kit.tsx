import { useState } from "react";
import { useApp } from "../core/app";
import { defaults } from "../core/form";
import type { Field, Status } from "../core/types";
import { Button, Dialog, Empty, Facts, Items, Menu, MenuItem, Mono, Notice, Online, PageHead, Panel, Progress, Row, Segments, Stack, StatusPill, Steps, Swatch, Tag, Tiles } from "../ui/basic";
import { Choices, Form } from "../ui/fields";
import { Icon, icons } from "../ui/icons";
import { Log } from "../ui/log";

const colors = ["page", "surface", "sunken", "mat", "line-strong", "ink", "ink-2", "ink-3", "accent", "accent-soft", "good", "good-soft", "bad", "bad-soft", "warn", "warn-soft", "progress"];
const statuses: Status[] = ["queued", "running", "paused", "done", "failed", "error", "cancelled"];
const options = [{ value: "a", label: "A" }, { value: "b", label: "B" }, { value: "c", label: "C" }];
const fields: Field[] = ["text", "number", "select", "segments", "multi", "toggle", "date", "time", "textarea"].map((kind) => ({ id: kind, kind, label: kind, options, hint: kind === "text" ? "hint" : undefined, unit: kind === "number" ? "%" : undefined, required: kind === "text" }));

/** The living half of DESIGN_TEMPLATE.md: every shared piece, drawn by the same code that the pages use. */
export function Kit() {
  const { t } = useApp();
  const [values, setValues] = useState(() => ({ ...defaults(fields), date: "2027-01-04", time: "22:00", number: 95, multi: ["a"], toggle: true }) as ReturnType<typeof defaults>);
  const [choice, setChoice] = useState("a");
  const [open, setOpen] = useState(false);
  return <>
    <PageHead tab title={t("nav.kit")} about={t("kit.about")} />
    <Stack>
      <Panel title={t("kit.colors")} about={<Mono>src/styles/tokens.css</Mono>}><div className="choices">{colors.map((name) => <Swatch key={name} name={name} />)}</div></Panel>
      <Panel title={t("kit.text")}><Stack><h1>H1, 24px, 600: {t("kit.sample")}</h1><h2>H2, 16px, 600: {t("kit.sample")}</h2><h3>H3, 14px, 600: {t("kit.sample")}</h3><p>14px, 400: {t("kit.sample")}</p><p className="muted small">13px: {t("kit.sample")}</p><Mono>IBM Plex Mono: avn-main-1842-userdebug.zip</Mono></Stack></Panel>
      <Panel title={t("kit.buttons")} about={t("kit.buttonsAbout")}><Row><Button look="primary" icon="plus">Primary</Button><Button icon="refresh">Default</Button><Button look="quiet">Quiet</Button><Button look="danger" icon="trash">Danger</Button><Button look="danger-solid">Danger solid</Button><Button disabled>Disabled</Button><Button size="small">Small</Button><Button icon="settings" label={t("nav.settings")} /><Segments label="A, B, C" value={choice} options={options} onChange={setChoice} /><Menu label="Menu">{options.map((option) => <MenuItem key={option.value} current={option.value === choice} onClick={() => setChoice(option.value)}>{option.label}</MenuItem>)}</Menu><Button onClick={() => setOpen(true)}>Dialog</Button></Row></Panel>
      <Panel title={t("kit.status")} about={t("kit.statusAbout")}><Stack><Row>{statuses.map((status) => <StatusPill key={status} status={status} />)}<StatusPill status="done" kind="test" /><StatusPill status="failed" kind="test" /><Online online /><Online online={false} /><Tag>tag</Tag></Row><Progress value={64} label="64%" /><Steps steps={["Check", "Write", "Boot"]} now={1} finished={false} /></Stack></Panel>
      <Tiles items={[{ icon: "check", value: 12, label: "good", tone: "good" }, { icon: "close", value: 3, label: "bad", tone: "bad" }, { icon: "warning", value: 1, label: "warn", tone: "warn" }, { icon: "refresh", value: 4, label: "info", tone: "info" }, { icon: "clock", value: 0, label: "0" }]} />
      <Panel title={t("kit.forms")} about={<Mono>src/ui/fields.tsx</Mono>}><Form prefix="kit" fields={fields} values={values} onChange={setValues} problems={values.text ? {} : { text: { key: "form.required" } }} /></Panel>
      <Panel title="Choices"><Choices name="kit" label="Choices" value={choice} onChange={setChoice} choices={[{ value: "a", icon: "cases", label: "A", about: t("kit.sample") }, { value: "b", icon: "gauge", label: "B", about: t("kit.sample") }, { value: "c", icon: "shield", label: "C", disabled: t("kit.disabled") }]} /></Panel>
      <Panel flush title="Items" count={2}><Items empty="" items={[{ key: "1", icon: "bolt", first: "First line", second: "Second line", end: <StatusPill status="running" /> }, { key: "2", icon: "download", first: "First line", second: <Progress value={30} label="30%" />, end: <StatusPill status="queued" /> }]} /></Panel>
      <Panel title={t("kit.messages")}><Stack><Notice>Notice</Notice><Notice tone="good">Good</Notice><Notice tone="warn">Warn</Notice><Notice tone="bad">Bad</Notice><Facts items={[["Build", <Mono>2.4.1-1842</Mono>], ["Android", "14"]]} /><Empty icon="archive" title="Empty"><Button>Action</Button></Empty><Log lines={[{ at: 0, text: "Check image" }, { at: 60_000, text: "Error line", error: true }]} /></Stack></Panel>
      <Panel title={t("kit.icons")} about={<Mono>src/ui/icons.tsx</Mono>}><Row>{Object.keys(icons).map((name) => <Tag key={name}><span className="row tight"><Icon name={name} />{name}</span></Tag>)}</Row></Panel>
    </Stack>
    <Dialog open={open} title="Dialog" onClose={() => setOpen(false)} actions={<Button look="primary" onClick={() => setOpen(false)}>OK</Button>}><p>{t("kit.sample")}</p></Dialog>
  </>;
}
