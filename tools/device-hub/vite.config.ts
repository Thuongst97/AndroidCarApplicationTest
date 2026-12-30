import react from "@vitejs/plugin-react";
import { cpSync, renameSync, writeFileSync } from "node:fs";
import { defineConfig } from "vite";

// Relative paths, so that the built page works under any address of the test machine.
export default defineConfig(({ mode }) => mode !== "proxy" ? { base: "./", plugins: [react()] } : {
  // The window of the proxy: the same pieces and config files, built into the folder that the Go program embeds.
  base: "./",
  publicDir: false,
  build: { outDir: "hub/internal/proxy/web", emptyOutDir: true, rolldownOptions: { input: "proxy.html" } },
  plugins: [react(), {
    name: "proxy-files",
    closeBundle() {
      const web = "hub/internal/proxy/web";
      renameSync(`${web}/proxy.html`, `${web}/index.html`);
      cpSync("public/config", `${web}/config`, { recursive: true });
      cpSync("public/icon.svg", `${web}/icon.svg`);
      writeFileSync(`${web}/README.txt`, "Built page goes here: npm run build:proxy\n");
    },
  }],
});
