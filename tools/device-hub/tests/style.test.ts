import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { en } from "../src/locales/en";

/** These tests keep every tab in one style. When one fails, use or extend a shared piece in src/ui instead of the page. */
const files = (folder: string): string[] => readdirSync(folder, { withFileTypes: true }).flatMap((entry) => entry.isDirectory() ? files(join(folder, entry.name)) : [join(folder, entry.name)]);
const read = (file: string) => readFileSync(file, "utf8");
const find = (list: string[], pattern: RegExp) => list.flatMap((file) => [...read(file).matchAll(pattern)].map((match) => `${file}: ${match[0]}`));
const source = files("src");
const pages = source.filter((file) => file.startsWith(join("src", "modules")) || file.startsWith(join("src", "proxy")));
const css = join("src", "styles", "app.css");

describe("one style for every page", () => {
  it("pages have no style of their own", () => expect(find(pages, /style=\{|from "[^"]+\.css"/g)).toEqual([]));
  it("pages use the shared controls, not raw ones", () => expect(find(pages, /<(button|input|select|textarea|table|dialog|details|svg|img)\b/g)).toEqual([]));
  it("pages use only layout classes", () => {
    const allowed = new Set(["row", "tight", "stack", "small-gap", "cards", "small-cards", "card", "choices", "part", "gap", "num", "muted", "small", "mine", "clock"]);
    const used = pages.flatMap((file) => [...read(file).matchAll(/className="([^"]*)"/g)].flatMap((match) => match[1].split(" ").filter((name) => !allowed.has(name)).map((name) => `${file}: ${name}`)));
    expect(used).toEqual([]);
  });
  it("colours are only in tokens.css", () => expect(find(source.filter((file) => !file.endsWith("tokens.css")), /#[0-9a-f]{6}\b|#[0-9a-f]{3}\b(?=[;"' ])|\brgba?\(/gi)).toEqual([]));
  it("fonts and text sizes are only in tokens.css", () => {
    const rules = [...read(css).matchAll(/(font-size|font-family|font):\s*([^;}]+)/g)].map((match) => match[2].trim());
    expect(rules.filter((value) => value !== "inherit" && value !== ".93em" && !value.includes("var(--"))).toEqual([]);
  });
  it("every token that is used exists", () => {
    const all = [join("src", "styles", "tokens.css"), css, ...source.filter((file) => file.endsWith(".tsx"))].map(read).join("\n");
    const known = new Set([...all.matchAll(/(--[\w-]+)"?:/g)].map((match) => match[1]));
    expect([...read(css).matchAll(/var\((--[\w-]+)/g)].map((match) => match[1]).filter((name) => !known.has(name))).toEqual([]);
  });
});

it("every word of the interface is used", () => {
  const code = source.filter((file) => !file.includes("locales")).map(read).join("\n");
  const built = /^(status|kind|new|start|repeat|settings|nav|adb|problem)\./;
  expect(Object.keys(en).filter((key) => !built.test(key) && !code.includes(`"${key}"`))).toEqual([]);
});
