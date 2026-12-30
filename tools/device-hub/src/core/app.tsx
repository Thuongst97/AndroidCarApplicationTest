import { createContext, use, useCallback, useEffect, useMemo, useState, useSyncExternalStore, type ReactNode } from "react";
import type { Api } from "../api/api";
import { locales, type Key } from "../locales";
import type { Config, Snapshot, Text } from "./types";

type Vars = Record<string, string | number>;
interface App {
  config: Config;
  api: Api;
  data: Snapshot;
  lang: string;
  setLang(lang: string): void;
  /** Words of the interface. */
  t(key: Key, vars?: Vars): string;
  /** Words from a config file. */
  text(text: Text | undefined): string;
  /** Waits for a request to the backend and shows its problem on the page. True when it worked. */
  run(work: Promise<unknown>): Promise<boolean>;
  problem?: string;
  clearProblem(): void;
}
const Context = createContext<App | null>(null);

export function useApp(): App {
  const app = use(Context);
  if (!app) throw new Error("useApp needs <AppProvider>");
  return app;
}

/** A small choice that this browser remembers, such as the language or the shown columns. */
export function useSaved<T>(key: string, initial: T): [T, (value: T) => void] {
  const name = `device-hub.${key}`;
  const [value, setValue] = useState<T>(() => { try { return JSON.parse(localStorage.getItem(name) ?? "") as T; } catch { return initial; } });
  const save = useCallback((next: T) => { setValue(next); try { localStorage.setItem(name, JSON.stringify(next)); } catch { /* private window */ } }, [name]);
  return [value, save];
}

export function AppProvider({ config, api, children }: { config: Config; api: Api; children: ReactNode }) {
  const data = useSyncExternalStore(api.subscribe, api.snapshot);
  const [saved, setLang] = useSaved("language", config.app.defaultLanguage);
  const lang = saved in locales ? saved : "en";
  useEffect(() => { document.documentElement.lang = lang; }, [lang]);
  const [failed, setFailed] = useState<{ code?: string; message: string }>();
  const run = useCallback(async (work: Promise<unknown>) => {
    try { await work; setFailed(undefined); return true; } catch (error) { setFailed(error as Error); return false; }
  }, []);
  const known = failed && locales[lang][`problem.${failed.code}` as Key];
  const words = useMemo(() => ({
    t: (key: Key, vars: Vars = {}) => (locales[lang][key] ?? key).replace(/\{(\w+)\}/g, (_, name) => String(vars[name] ?? "")),
    text: (text: Text | undefined) => text === undefined ? "" : typeof text === "string" ? text : text[lang] ?? text.en ?? Object.values(text)[0] ?? "",
  }), [lang]);
  return <Context value={{ config, api, data, lang, setLang, run, problem: failed && (known ?? failed.message), clearProblem: () => setFailed(undefined), ...words }}>{children}</Context>;
}
