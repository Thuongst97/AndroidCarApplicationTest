import { useSyncExternalStore } from "react";

/** Addresses look like `#/testing/new?devices=d1,d2`. A hash needs no rules on the server. */
export interface Route { module: string; path: string[]; query: URLSearchParams }

export function parse(hash: string): Route {
  const [path, query] = hash.replace(/^#\/?/, "").split("?");
  const [module = "", ...rest] = path.split("/").filter(Boolean).map(decodeURIComponent);
  return { module, path: rest, query: new URLSearchParams(query) };
}
const subscribe = (listener: () => void) => { window.addEventListener("hashchange", listener); return () => window.removeEventListener("hashchange", listener); };
export const useRoute = () => parse(useSyncExternalStore(subscribe, () => window.location.hash));
export const go = (to: string) => { window.location.hash = to; };
export const link = (module: string, ...path: string[]) => `#/${[module, ...path].map(encodeURIComponent).join("/")}`;
