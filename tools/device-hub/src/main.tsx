import { StrictMode, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { MockApi } from "./api/mock";
import { AppProvider, useApp } from "./core/app";
import { checkConfig, loadConfig } from "./core/config";
import { link, useRoute } from "./core/router";
import { modules } from "./modules";
import { Notice } from "./ui/basic";
import { fieldKinds } from "./ui/fields";
import { icons } from "./ui/icons";
import { Shell } from "./ui/shell";
import "./styles/fonts.css";
import "./styles/tokens.css";
import "./styles/app.css";

function App() {
  const { config, data, t } = useApp();
  const route = useRoute();
  const nav = config.app.nav.flatMap((entry) => { const found = modules.find((module) => module.id === entry.module); return found ? [{ ...found, aside: entry.aside }] : []; });
  const current = nav.find((module) => module.id === route.module) ?? nav[0];
  const place = window.location.hash;
  useEffect(() => { window.scrollTo(0, 0); }, [place]);
  return <Shell page={current.id} nav={nav.map((module) => ({ id: module.id, label: t(module.label), icon: module.icon, aside: module.aside, badge: module.badge?.(data) }))}>{current.page(current.id === route.module ? route.path : [])}</Shell>;
}

const root = createRoot(document.getElementById("root")!);
try {
  const config = await loadConfig();
  const problems = checkConfig(config, { modules: modules.map((module) => module.id), fieldKinds: Object.keys(fieldKinds), icons: Object.keys(icons) });
  if (problems.length) throw new Error(problems.join("\n"));
  // The one line to change when there is a real backend: another class that follows api/api.ts.
  const api = new MockApi(config);
  if (!window.location.hash) window.location.replace(link(config.app.nav[0].module));
  root.render(<StrictMode><AppProvider config={config} api={api}><App /></AppProvider></StrictMode>);
} catch (error) {
  root.render(<main className="main"><Notice tone="bad"><b>The config files need a correction</b><ul>{(error as Error).message.split("\n").map((line) => <li key={line}>{line}</li>)}</ul></Notice></main>);
}
