import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { checkConfig, configFiles } from "../src/core/config";
import type { Config } from "../src/core/types";
import { fieldKinds } from "../src/ui/fields";
import { icons } from "../src/ui/icons";
import { modules } from "../src/modules";

const load = () => Object.fromEntries(Object.entries(configFiles).map(([key, file]) => [key, JSON.parse(readFileSync(`public/config/${file}`, "utf8"))])) as unknown as Config;
const known = { modules: modules.map((module) => module.id), fieldKinds: Object.keys(fieldKinds), icons: Object.keys(icons) };

describe("config files", () => {
  it("have no mistakes", () => expect(checkConfig(load(), known)).toEqual([]));
  it("accept a new test type without code", () => {
    const config = load();
    config.testTypes.push({ id: "audio", group: "functional", label: "Audio", description: "", icon: "run", minutes: 3, result: "cases", steps: ["Play"], fields: [{ id: "volume", kind: "number", label: "Volume" }] });
    expect(checkConfig(config, known)).toEqual([]);
  });
  it("name the file and the entry of a mistake", () => {
    const config = load();
    config.testTypes[0].icon = "nope";
    config.testTypes[1].fields[0].kind = "color";
    config.testTypes[2].id = config.testTypes[3].id;
    config.deviceTypes[0].flashMethods = ["magic"];
    config.app.nav[0].module = "home";
    const problems = checkConfig(config, known).join("\n");
    for (const words of ["test-types.json, \"compose-ui\": unknown icon", "field \"screens\": unknown kind \"color\"", "this id is used twice", "device-types.json, \"avn-wide\": unknown flash method \"magic\"", "app.json, nav: unknown module \"home\""]) expect(problems).toContain(words);
  });
});
