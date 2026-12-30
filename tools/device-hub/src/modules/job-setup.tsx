import { useState, type ReactNode } from "react";
import { useApp } from "../core/app";
import { deviceType, flashMethod, imageSource, testType } from "../core/config";
import { check, defaults, lines } from "../core/form";
import { size } from "../core/format";
import type { Config, Device, Field, JobKind, Snapshot, TestPart, TypeDef, Values } from "../core/types";
import { Button, Muted, Notice, Segments, Tag } from "../ui/basic";
import { DevicePicker } from "../ui/device";
import { Choices, Form } from "../ui/fields";
import { Icon } from "../ui/icons";

/**
 * What a job does, without when it does it. "New download", "New flash", "New test" and "New schedule" all use this
 * one piece, so they always offer the same choices.
 */
export interface Setup { kind: JobKind; parts: TestPart[]; deviceIds: string[]; imageId?: string }

export const typeOf = (config: Config, kind: JobKind, id: string): TypeDef => ({ download: imageSource, flash: flashMethod, test: testType })[kind](config, id);
/** A download also says which devices the image is for. That list comes from the device types, not from the source. */
export const fieldsOf = (config: Config, kind: JobKind, typeId: string): Field[] => {
  const fields = typeOf(config, kind, typeId).fields;
  return kind !== "download" ? fields : [...fields, { id: "deviceTypes", kind: "multi", required: true, width: "full", label: { vi: "Image dùng cho loại device", en: "Image is for these device types" }, options: config.deviceTypes.map((type) => ({ value: type.id, label: type.label })) }];
};
export const newPart = (config: Config, kind: JobKind, typeId: string): TestPart => ({ typeId, values: defaults(fieldsOf(config, kind, typeId)) });
export const newSetup = (config: Config, kind: JobKind, deviceIds: string[] = [], imageId?: string): Setup => ({ kind, deviceIds, imageId, parts: kind === "download" ? [newPart(config, kind, config.imageSources[0].id)] : [] });
/** Old or hand-written data can miss fields that were added later. */
export const complete = (config: Config, setup: Setup): Setup => ({ ...setup, parts: setup.parts.map((part) => ({ ...part, values: { ...defaults(fieldsOf(config, setup.kind, part.typeId)), ...part.values } })) });

/** Flash methods that every chosen device supports. */
function methodsFor(config: Config, data: Snapshot, deviceIds: string[]) {
  const devices = data.devices.filter((device) => deviceIds.includes(device.id));
  return config.flashMethods.filter((method) => devices.every((device) => deviceType(config, device.typeId).flashMethods.includes(method.id)));
}
export function useSetup(setup: Setup, onChange: (setup: Setup) => void, checked: boolean) {
  const { config, data, t, text } = useApp();
  const [adding, setAdding] = useState(false);
  const [group, setGroup] = useState("");
  const { kind, parts, deviceIds, imageId } = setup;
  const image = data.images.find((item) => item.id === imageId);
  const setPart = (index: number, values: Values) => onChange({ ...setup, parts: parts.map((part, i) => i === index ? { ...part, values } : part) });
  const partProblems = parts.map((part) => check(fieldsOf(config, kind, part.typeId), part.values));
  const badParts = partProblems.some((problems) => Object.keys(problems).length > 0);

  const blocked = (device: Device) => {
    if (kind === "flash" && image && !image.deviceTypes.includes(device.typeId)) return t("pick.wrongImage");
    const test = kind === "test" && parts.map((part) => testType(config, part.typeId)).find((type) => type.deviceTypes && !type.deviceTypes.includes(device.typeId));
    if (test) return t("pick.wrongTest", { test: text(test.label) });
    return device.lease ? t("lease.with", { user: device.lease.user }) : undefined;
  };
  // A later choice, such as another image, can block a device that is already chosen.
  const usable = deviceIds.filter((id) => { const device = data.devices.find((item) => item.id === id); return device && !blocked(device); });
  const methods = kind === "flash" ? methodsFor(config, data, usable) : [];
  const badMethod = kind === "flash" && !methods.some((method) => method.id === parts[0]?.typeId);
  const form = (index: number) => {
    const fields = fieldsOf(config, kind, parts[index].typeId);
    return fields.length ? <Form prefix={`part-${index}`} fields={fields} values={parts[index].values} problems={checked ? partProblems[index] : {}} onChange={(values) => setPart(index, values)} /> : <p className="muted">{t("setup.noFields")}</p>;
  };
  const deviceSection = { id: "devices", title: t("setup.devices"), about: t("setup.devicesAbout"), bad: checked && !usable.length, content: <DevicePicker value={usable} blocked={blocked} onChange={(ids) => onChange({ ...setup, deviceIds: ids })} /> };
  const sections: { id: string; title: string; about?: string; content: ReactNode; bad?: boolean }[] = [];

  if (kind === "download") {
    sections.push(
      { id: "source", title: t("setup.source"), content: <Choices name="source" label={t("setup.source")} value={parts[0].typeId} choices={config.imageSources.map((source) => ({ value: source.id, icon: source.icon, label: source.label, about: source.description }))} onChange={(id) => onChange({ ...setup, parts: [newPart(config, kind, id)] })} /> },
      { id: "options", title: t("setup.images"), about: t("setup.imagesAbout"), bad: checked && badParts, content: form(0) },
    );
  } else if (kind === "flash") {
    sections.push(
      { id: "image", title: t("setup.image"), bad: checked && !image, content: data.images.length ? <Choices name="image" label={t("setup.image")} value={imageId} choices={data.images.map((item) => ({ value: item.id, icon: "archive", label: item.version, about: `${item.name}, ${size(item.sizeMb)}` }))} onChange={(id) => onChange({ ...setup, imageId: id })} /> : <Notice tone="warn">{t("image.none")}</Notice> },
      deviceSection,
      { id: "method", title: t("setup.method"), about: t("setup.methodAbout"), bad: checked && (badMethod || badParts), content: !methods.length ? <Notice tone="warn">{t("setup.noMethod")}</Notice> : <>
        <Choices name="method" label={t("setup.method")} value={parts[0]?.typeId} choices={methods.map((method) => ({ value: method.id, icon: method.icon, label: method.label, about: method.description }))} onChange={(id) => onChange({ ...setup, parts: [newPart(config, kind, id)] })} />
        {!badMethod && fieldsOf(config, kind, parts[0].typeId).length > 0 && form(0)}</> },
    );
  } else {
    const types = config.testTypes.filter((type) => !group || type.group === group);
    const gallery = <>
      <Segments label={t("setup.group")} value={group} options={[{ value: "", label: t("list.all") }, ...config.testGroups.map((item) => ({ value: item.id, label: text(item.label) }))]} onChange={setGroup} />
      <Choices add name="type" label={t("setup.tests")} choices={types.map((type) => ({ value: type.id, icon: type.icon, label: type.label, about: type.description }))} onChange={(id) => { onChange({ ...setup, parts: [...parts, newPart(config, kind, id)] }); setAdding(false); }} />
    </>;
    sections.push(
      { id: "tests", title: t("setup.tests"), about: t("setup.testsAbout"), bad: checked && (!parts.length || badParts), content: <div className="stack">
        {parts.map((part, i) => { const type = testType(config, part.typeId); return <article key={i} className="part"><header><Icon name={type.icon} /><b>{text(type.label)}</b><Tag>{t("setup.minutes", { n: type.minutes })}</Tag><span className="gap" />
          <Button look="quiet" size="small" icon="copy" label={t("setup.duplicate")} onClick={() => onChange({ ...setup, parts: parts.toSpliced(i + 1, 0, { ...part, values: { ...part.values } }) })} />
          <Button look="quiet" size="small" icon="trash" label={t("action.remove")} onClick={() => onChange({ ...setup, parts: parts.toSpliced(i, 1) })} /></header>{form(i)}</article>; })}
        {!parts.length || adding ? gallery : <div><Button icon="plus" onClick={() => setAdding(true)}>{t("setup.addTest")}</Button></div>}
      </div> },
      deviceSection,
    );
  }

  // Devices work side by side and each one does its tests in order, so the longest line is the time of the job.
  const minutes = kind === "test" ? parts.reduce((sum, part) => sum + testType(config, part.typeId).minutes, 0) : kind === "flash" && !badMethod ? flashMethod(config, parts[0].typeId).minutes : 0;
  const names = parts.map((part) => text(typeOf(config, kind, part.typeId).label));
  const files = kind === "download" ? lines(parts[0].values[imageSource(config, parts[0].typeId).multi]).length : 0;
  const nothing = <Muted>{t("setup.nothing")}</Muted>;
  const rows: [string, ReactNode][] = kind === "download"
    ? [[t("setup.source"), names[0]], [t("setup.images"), files || nothing]]
    : [
      kind === "flash" ? [t("setup.image"), image?.version ?? nothing] : [t("setup.tests"), names.length ? names.join(", ") : nothing],
      [t("setup.devices"), usable.length ? data.devices.filter((device) => usable.includes(device.id)).map((device) => device.name).join(", ") : nothing],
      ...(kind === "flash" ? [[t("setup.method"), badMethod ? nothing : names[0]] as [string, ReactNode]] : [[t("setup.tasks"), parts.length * usable.length] as [string, ReactNode]]),
      [t("setup.time"), minutes ? t("setup.about", { n: minutes }) : nothing],
    ];
  const suggested = kind === "download" ? `${names[0]}, ${files}` : kind === "flash" ? image?.version ?? "" : names.join(", ");
  const good = !badParts && (kind === "download" || usable.length > 0) && (kind !== "test" || parts.length > 0) && (kind !== "flash" || (!!image && !badMethod));
  return { sections, rows, suggested, good, wipes: kind === "flash" && !badMethod && fieldsOf(config, kind, parts[0].typeId).some((field) => field.danger && parts[0].values[field.id] === true), ready: { ...setup, deviceIds: usable } };
}
