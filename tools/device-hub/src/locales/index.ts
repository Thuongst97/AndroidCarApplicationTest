import { en } from "./en";
import { vi } from "./vi";

export type Key = keyof typeof en;
/** To add a language: one file here, one line below, and its name in config/app.json. A missing word does not compile. */
export const locales: Record<string, Record<Key, string>> = { en, vi };
