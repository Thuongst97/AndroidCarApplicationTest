import { useState } from "react";
import { useApp } from "../core/app";
import { configFiles } from "../core/config";
import { defaults } from "../core/form";
import type { Config, TypeDef, Values } from "../core/types";
import { Button, Dialog, Mono, Muted, Notice, PageHead, Panel, Stack, Tag } from "../ui/basic";
import { Collection, type Column } from "../ui/collection";
import { Form } from "../ui/fields";
import { Icon } from "../ui/icons";

const lists = ["testTypes", "deviceTypes", "imageSources", "flashMethods"] as const satisfies readonly (keyof Config)[];

/** Shows what the config files hold, with a preview of the form that each type gives. */
export function Settings() {
  const { config, t, text } = useApp();
  const [open, setOpen] = useState<TypeDef>();
  const [values, setValues] = useState<Values>({});
  const preview = (type: TypeDef) => { setValues(defaults(type.fields)); setOpen(type); };
  const columns: Column<TypeDef>[] = [
    { id: "label", label: t("settings.type"), show: (type) => <span className="row tight"><Icon name={type.icon} /><b>{text(type.label)}</b></span>, sort: (type) => text(type.label) },
    { id: "id", label: "Id", show: (type) => <Mono>{type.id}</Mono>, sort: (type) => type.id },
    { id: "about", label: t("settings.description"), show: (type) => <Muted>{text(type.description)}</Muted> },
    { id: "fields", label: t("settings.fields"), show: (type) => <span className="row tight">{type.fields.length ? type.fields.map((field) => <Tag key={field.id}>{field.id}</Tag>) : "–"}</span> },
    { id: "preview", label: "", right: true, show: (type) => <Button size="small" onClick={() => preview(type)}>{t("settings.preview")}</Button> },
  ];
  return <>
    <PageHead tab title={t("nav.settings")} about={t("settings.about")} />
    <Stack>
      <Notice tone="good">{t("settings.how")}</Notice>
      {lists.map((key) => <Panel key={key} title={t(`settings.${key}`)} count={config[key].length} about={<Mono>public/config/{configFiles[key]}</Mono>}><Collection name={`settings-${key}`} rows={config[key] as TypeDef[]} columns={columns} empty={{ icon: "settings", title: t("list.nothing") }} /></Panel>)}
    </Stack>
    <Dialog open={!!open} title={open ? text(open.label) : ""} onClose={() => setOpen(undefined)}>
      {open && (open.fields.length ? <Form prefix="preview" fields={open.fields} values={values} onChange={setValues} /> : <p>{t("setup.noFields")}</p>)}
    </Dialog>
  </>;
}
