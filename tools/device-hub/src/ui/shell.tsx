import { useEffect, useRef, type ReactNode } from "react";
import { useApp } from "../core/app";
import { link } from "../core/router";
import { Button, Count, Menu, MenuItem, Notice, Row, Stack, Tag } from "./basic";
import { Icon } from "./icons";

export interface NavItem { id: string; label: string; icon: string; badge?: number; aside?: boolean }

/** Everything is on top, so that wide screens of cars get the whole width. */
export function Shell({ nav, page, status, children }: { nav: NavItem[]; page: string; status?: ReactNode; children: ReactNode }) {
  const { config, api, data, lang, setLang, t, problem, clearProblem } = useApp();
  const tabs = useRef<HTMLElement>(null);
  // On a phone the tabs scroll sideways, so the current one is brought into view.
  useEffect(() => { const tab = tabs.current?.querySelector<HTMLElement>("[aria-current]"); if (tab) tabs.current!.scrollLeft = tab.offsetLeft - 16; }, [page]);
  const main = nav.filter((item) => !item.aside), aside = nav.filter((item) => item.aside);
  const tab = (item: NavItem) => <a key={item.id} href={link(item.id)} className={item === aside[0] ? "aside" : undefined} aria-current={item.id === page ? "page" : undefined}><Icon name={item.icon} />{item.label}{!!item.badge && <Count n={item.badge} />}</a>;
  return <>
    <header className="top">
      <a className="brand" href={link(nav[0].id)}><img src="./icon.svg" alt="" />{config.app.name}</a>
      {api.demo && <Tag>{t("app.demo")}</Tag>}
      <nav ref={tabs} className="pages" aria-label={t("app.pages")}>{main.map(tab)}{data.links?.map((item) => <a key={item.url} href={item.url} target="_blank" rel="noreferrer">{item.name}<Icon name="outside" /></a>)}{aside.map(tab)}</nav>
      {status}
      <Menu end icon="globe" label={config.app.languages[lang] ?? lang}>{Object.entries(config.app.languages).map(([code, name]) => <MenuItem key={code} current={code === lang} onClick={() => setLang(code)}>{name}</MenuItem>)}</Menu>
    </header>
    <main className="main">{(problem || !data.connected) && <div className="alerts"><Stack>
      {!data.connected && <Notice tone="warn">{t("app.offline")}</Notice>}
      {problem && <Notice tone="bad"><Row><span>{problem}</span><span className="gap" /><Button size="small" look="quiet" icon="close" label={t("action.close")} onClick={clearProblem} /></Row></Notice>}
    </Stack></div>}{children}</main>
  </>;
}
