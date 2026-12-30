import type { AppConfig, Config, DeviceType, Field, FlashMethod, ImageSource, TestType, TypeDef } from "./types";

const files = {
  app: "app.json", deviceTypes: "device-types.json", imageSources: "image-sources.json",
  flashMethods: "flash-methods.json", testTypes: "test-types.json", testGroups: "test-groups.json",
} as const;

export const configFiles: Record<keyof Config, string> = files;

/** Reads `config/*.json` at start, so a new type needs no build, only a reload of the page. */
export async function loadConfig(): Promise<Config> {
  // A host that blocks fetch can put the same data in the page, in one <script type="application/json">.
  const inline = document.getElementById("device-hub-config")?.textContent;
  if (inline) return JSON.parse(inline) as Config;
  const entries = await Promise.all(Object.entries(files).map(async ([key, file]) => {
    const response = await fetch(`./config/${file}`, { cache: "no-cache" });
    if (!response.ok) throw new Error(`config/${file}: HTTP ${response.status}`);
    try { return [key, await response.json()]; } catch (error) { throw new Error(`config/${file}: ${(error as Error).message}`); }
  }));
  return Object.fromEntries(entries) as Config;
}

interface Known { modules: string[]; fieldKinds: string[]; icons: string[] }

/** Every mistake in the config files, in words that say which file and which entry to fix. */
export function checkConfig(config: Config, known: Known): string[] {
  const problems: string[] = [];
  const say = (file: keyof Config, where: string, what: string) => problems.push(`config/${files[file]}, ${where}: ${what}`);
  const ids = (list: { id: string }[]) => list.map((item) => item.id);

  const checkFields = (file: keyof Config, owner: string, fields: Field[]) => {
    const names = ids(fields);
    for (const field of fields) {
      const where = `"${owner}", field "${field.id}"`;
      if (!known.fieldKinds.includes(field.kind)) say(file, where, `unknown kind "${field.kind}". Known: ${known.fieldKinds.join(", ")}`);
      if (["select", "segments", "multi"].includes(field.kind) && !field.options?.length) say(file, where, `kind "${field.kind}" needs options`);
      if (field.showIf && !names.includes(field.showIf.field)) say(file, where, `showIf names the unknown field "${field.showIf.field}"`);
      if (names.indexOf(field.id) !== names.lastIndexOf(field.id)) say(file, where, "this id is used twice");
      if (field.pattern) try { new RegExp(field.pattern); } catch { say(file, where, "pattern is not a valid regular expression"); }
    }
  };
  const checkTypes = (file: keyof Config, list: TypeDef[]) => {
    for (const type of list) {
      if (!type.id || !type.label) { say(file, JSON.stringify(type).slice(0, 60), "id and label are required"); continue; }
      if (ids(list).filter((id) => id === type.id).length > 1) say(file, `"${type.id}"`, "this id is used twice");
      if (!known.icons.includes(type.icon)) say(file, `"${type.id}"`, `unknown icon "${type.icon}". Add it in src/ui/icons.tsx`);
      if (Array.isArray(type.fields)) checkFields(file, type.id, type.fields); else say(file, `"${type.id}"`, "fields must be a list, it can be empty");
    }
  };
  checkTypes("deviceTypes", config.deviceTypes);
  checkTypes("imageSources", config.imageSources);
  checkTypes("flashMethods", config.flashMethods);
  checkTypes("testTypes", config.testTypes);

  for (const entry of config.app.nav) if (!known.modules.includes(entry.module)) say("app", "nav", `unknown module "${entry.module}". Known: ${known.modules.join(", ")}`);
  for (const type of config.deviceTypes) for (const id of type.flashMethods ?? []) if (!ids(config.flashMethods).includes(id)) say("deviceTypes", `"${type.id}"`, `unknown flash method "${id}"`);
  for (const source of config.imageSources) if (!ids(source.fields ?? []).includes(source.multi)) say("imageSources", `"${source.id}"`, `multi names the unknown field "${source.multi}"`);
  for (const step of [...config.flashMethods, ...config.testTypes]) if (!step.steps?.length) say(config.testTypes.includes(step as TestType) ? "testTypes" : "flashMethods", `"${step.id}"`, "steps must have at least one entry");
  for (const type of config.testTypes) {
    if (!ids(config.testGroups).includes(type.group)) say("testTypes", `"${type.id}"`, `unknown group "${type.group}"`);
    for (const id of type.deviceTypes ?? []) if (!ids(config.deviceTypes).includes(id)) say("testTypes", `"${type.id}"`, `unknown device type "${id}"`);
  }
  return problems;
}

/** A type that was removed from the config can still be in old jobs, so a lookup never fails. */
function find<T extends TypeDef>(list: T[], id: string, rest: Omit<T, keyof TypeDef>): T {
  return list.find((item) => item.id === id) ?? ({ id, label: id, description: "", icon: "question", fields: [], ...rest } as unknown as T);
}
export const deviceType = (c: Config, id: string) => find<DeviceType>(c.deviceTypes, id, { screen: { width: 16, height: 9 }, flashMethods: [] });
export const testType = (c: Config, id: string) => find<TestType>(c.testTypes, id, { group: "", minutes: 0, steps: [id], result: "exit" });
export const flashMethod = (c: Config, id: string) => find<FlashMethod>(c.flashMethods, id, { minutes: 0, steps: [id] });
export const imageSource = (c: Config, id: string) => find<ImageSource>(c.imageSources, id, { multi: "" });
export type { AppConfig };
