// Builds everything into release/: the server, the web page, and the proxies that members download from it.
// Usage: npm run release [-- linux/amd64 windows/amd64 linux/arm64]   (the systems of the server)
import { execFileSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";

const servers = process.argv.slice(2).length ? process.argv.slice(2) : ["linux/amd64", "windows/amd64"];
const run = (command, args, options = {}) => { console.log("$", command, ...args); execFileSync(command, args, { stdio: "inherit", shell: process.platform === "win32" && command.startsWith("np"), ...options }); };
const go = (system, name, out, flags = "") => {
  const [GOOS, GOARCH] = system.split("/");
  run("go", ["build", "-trimpath", "-ldflags", `-s -w ${flags}`.trim(), "-o", `../release/${out}${GOOS === "windows" ? ".exe" : ""}`, `./cmd/${name}`], { cwd: "hub", env: { ...process.env, GOOS, GOARCH, CGO_ENABLED: "0" } });
};
// A server can run right in release/, so its device list, its settings and an added scrcpy stay.
for (const old of ["web", "downloads/device-hub-proxy", "downloads/device-hub-proxy.exe"]) rmSync(join("release", old), { recursive: true, force: true });
// The server carries the page and the proxies inside, so one file is enough on the test machine.
const inside = "hub/internal/server/assets";
for (const old of ["web", "proxy", "server.json"]) rmSync(join(inside, old), { recursive: true, force: true });
mkdirSync(join(inside, "proxy"), { recursive: true });
mkdirSync("release", { recursive: true });
run("npx", ["tsc", "--noEmit"]);
run("npx", ["vite", "build", "--outDir", `${inside}/web`, "--emptyOutDir"]);
run("npx", ["vite", "build", "--mode", "proxy"]);
for (const [system, file, flags] of [["windows/amd64", "device-hub-proxy.exe", "-H=windowsgui"], ["linux/amd64", "device-hub-proxy", ""]]) {
  go(system, "device-hub-proxy", "device-hub-proxy", flags);
  writeFileSync(join(inside, "proxy", `${file}.gz`), gzipSync(readFileSync(join("release", file)), { level: 9 }));
  rmSync(join("release", file));
}
cpSync("hub/server.example.json", join(inside, "server.json"));
for (const system of servers) go(system, "device-hub-server", `device-hub-server${servers.filter((other) => other.split("/")[0] === system.split("/")[0]).length > 1 ? `-${system.split("/")[1]}` : ""}`);
if (!existsSync("release/server.json")) cpSync("hub/server.example.json", "release/server.json");
else if (!readFileSync("release/server.json").equals(readFileSync("hub/server.example.json"))) console.log("kept release/server.json, it differs from hub/server.example.json");

// The licences ask that their text goes along with the programs.
const packages = new Map(["react", "react-dom", "scheduler"].map((name) => [name, join("node_modules", name)]));
for (const GOOS of ["windows", "linux"]) for (const line of execFileSync("go", ["list", "-deps", "-f", "{{with .Module}}{{if not .Main}}{{.Path}} {{.Version}}|{{.Dir}}{{end}}{{end}}", "./cmd/..."], { cwd: "hub", env: { ...process.env, GOOS }, encoding: "utf8" }).split("\n").filter(Boolean)) packages.set(...line.split("|"));
packages.set("Go", execFileSync("go", ["env", "GOROOT"], { encoding: "utf8" }).trim());
packages.set("Fonts", "src/styles/fonts");
writeFileSync("release/LICENSES.txt", [...packages].map(([name, folder]) => readdirSync(folder).filter((file) => /(^|\.)licen[cs]e/i.test(file)).map((file) => `===== ${name}\n\n${readFileSync(join(folder, file), "utf8").trim()}\n`).join("\n") || (() => { throw new Error(`no licence text for ${name}`); })()).join("\n"));
console.log("\nready: release/");
