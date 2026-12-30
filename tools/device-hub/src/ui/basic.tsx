import { useEffect, useRef, useState, type ReactNode } from "react";
import { useApp } from "../core/app";
import type { JobKind, Status } from "../core/types";
import { Icon } from "./icons";

interface ButtonProps {
  children?: ReactNode;
  icon?: string;
  /** One primary button on a page at most. */
  look?: "primary" | "danger" | "danger-solid" | "quiet";
  size?: "small" | "large";
  /** A button without words needs a label. */
  label?: string;
  to?: string;
  submit?: boolean;
  disabled?: boolean;
  pressed?: boolean;
  onClick?: () => void;
}
export function Button({ children, icon, look, size, label, to, submit, disabled, pressed, onClick }: ButtonProps) {
  const className = ["button", look, size, !children && "square"].filter(Boolean).join(" ");
  const inside = <>{icon && <Icon name={icon} />}{children}</>;
  if (to && !disabled) return <a className={className} href={to} aria-label={label} title={label}>{inside}</a>;
  return <button type={submit ? "submit" : "button"} className={className} aria-label={label} title={label} disabled={disabled} aria-pressed={pressed} onClick={onClick}>{inside}</button>;
}

export function Segments<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: { value: T; label: string; icon?: string; count?: number }[]; onChange(value: T): void }) {
  return <div className="segments" role="group" aria-label={label}>
    {options.map((option) => <button key={option.value} type="button" aria-pressed={option.value === value} onClick={() => onChange(option.value)}>{option.icon && <Icon name={option.icon} />}{option.label}{option.count !== undefined && <span className="num">{option.count}</span>}</button>)}
  </div>;
}

const statusIcon: Record<Status, string> = { queued: "clock", running: "refresh", paused: "pause", done: "check", failed: "close", error: "warning", cancelled: "stop" };
/** A status is always an icon and a word, never only a colour. A test that is done says PASS. */
export function StatusPill({ status, kind }: { status: Status; kind?: JobKind }) {
  const { t } = useApp();
  return <span className={`verdict ${status}`}><Icon name={statusIcon[status]} />{kind === "test" && status === "done" ? "PASS" : kind === "test" && status === "failed" ? "FAIL" : t(`status.${status}`)}</span>;
}
export function Online({ online, label }: { online: boolean; label?: string }) {
  const { t } = useApp();
  return <span className={`online ${online ? "yes" : "no"}`}><i /><span>{label ?? t(online ? "device.online" : "device.offline")}</span></span>;
}
/** Text to paste into a terminal. */
export function CopyLine({ text }: { text: string }) {
  const { t } = useApp();
  const [copied, setCopied] = useState(false);
  const copy = async () => { try { await navigator.clipboard.writeText(text); setCopied(true); setTimeout(() => setCopied(false), 1500); } catch { /* The page may not use the clipboard. The text can still be selected. */ } };
  return <div className="copy-line"><Mono>{text}</Mono><Button size="small" look="quiet" icon={copied ? "check" : "copy"} label={t(copied ? "action.copied" : "action.copy")} onClick={() => void copy()} /></div>;
}
export const Tag = ({ children }: { children: ReactNode }) => <span className="tag">{children}</span>;
export const Count = ({ n }: { n: number }) => <span className="count">{n}</span>;
export function SearchBox({ value, onChange }: { value: string; onChange(value: string): void }) {
  const { t } = useApp();
  return <label className="search"><Icon name="search" /><input type="text" value={value} placeholder={t("list.search")} aria-label={t("list.search")} onChange={(event) => onChange(event.target.value)} /></label>;
}
export const Swatch = ({ name }: { name: string }) => <span className="swatch"><i style={{ background: `var(--${name})` }} /><Mono>--{name}</Mono></span>;
export const Muted = ({ children }: { children: ReactNode }) => <span className="muted small">{children}</span>;
export const Mono = ({ children }: { children: ReactNode }) => <span className="mono">{children}</span>;
/** Two lines in one cell: what it is, and a quiet line below. */
export const Two = ({ first, second }: { first: ReactNode; second?: ReactNode }) => <span className="two"><span>{first}</span>{second && <span className="muted small">{second}</span>}</span>;

export function Progress({ value, label }: { value: number; label?: ReactNode }) {
  const rounded = Math.round(value);
  return <div className="progress"><div className="bar" role="progressbar" aria-valuenow={rounded} aria-valuemin={0} aria-valuemax={100}><div style={{ width: `${rounded}%` }} /></div>{label !== undefined && <span className="small num">{label}</span>}</div>;
}
export function Steps({ steps, now, finished }: { steps: string[]; now: number; finished: boolean }) {
  return <span className="two"><ol className="steps" aria-hidden="true">{steps.map((_, i) => <li key={i} className={finished || i < now ? "done" : i === now ? "now" : ""} />)}</ol><span className="muted small">{finished ? steps[steps.length - 1] : `${now + 1}/${steps.length} ${steps[now]}`}</span></span>;
}

export const Stack = ({ children }: { children: ReactNode }) => <div className="stack">{children}</div>;
export const Row = ({ children, end }: { children: ReactNode; end?: boolean }) => <div className={end ? "row end" : "row"}>{children}</div>;
/** Main content on the left, side content on the right. One column on a small screen. */
export const Split = ({ children, side }: { children: ReactNode; side: ReactNode }) => <div className="split"><div className="stack">{children}</div><aside className="stack">{side}</aside></div>;

/** `tab` is for the first page of a tab: the tab already shows its name, so the title is only for screen readers. */
export function PageHead({ title, tab, about, crumbs, status, actions }: { title: string; tab?: boolean; about?: ReactNode; crumbs?: { label: string; to: string }[]; status?: ReactNode; actions?: ReactNode }) {
  const { config } = useApp();
  useEffect(() => { document.title = `${title} · ${config.app.name}`; }, [title, config]);
  if (tab) return <header className="page-head tab"><h1 className="hide">{title}</h1>{(about || actions) && <div className="head"><p>{about}</p>{actions && <div className="row">{actions}</div>}</div>}</header>;
  return <header className="page-head">
    {crumbs && <nav className="crumbs">{crumbs.map((crumb) => <span key={crumb.to}><a href={crumb.to}>{crumb.label}</a> / </span>)}{title}</nav>}
    <div className="head"><div><div className="row"><h1>{title}</h1>{status}</div>{about && <p>{about}</p>}</div>{actions && <div className="row">{actions}</div>}</div>
  </header>;
}
export function Panel({ title, icon, about, count, actions, flush, slim, children }: { title?: ReactNode; icon?: string; slim?: boolean; about?: ReactNode; count?: number; actions?: ReactNode; flush?: boolean; children: ReactNode }) {
  return <section className={["panel", flush && "flush", slim && "slim"].filter(Boolean).join(" ")}>
    {title && <div className="panel-head"><div className={icon && "who"}>{icon && <span className="mark-icon"><Icon name={icon} /></span>}<div><h2>{title}{count !== undefined && <Count n={count} />}</h2>{about && <p className="muted small">{about}</p>}</div></div>{actions && <div className="row">{actions}</div>}</div>}
    {children}
  </section>;
}
/** Facts side by side with lines between them, for the panel of one thing that is running. */
export const Cells = ({ items }: { items: { label: string; value: ReactNode }[] }) => <dl className="cells">{items.map((item) => <div key={item.label}><dt>{item.label}</dt><dd>{item.value}</dd></div>)}</dl>;
export const PanelFoot = ({ children }: { children: ReactNode }) => <div className="panel-foot">{children}</div>;
/** The numbers of a page. A zero stays grey, so that the eye goes to what happened. */
export function Tiles({ items }: { items: { icon: string; value: ReactNode; label: string; tone?: "good" | "bad" | "warn" | "info"; to?: string }[] }) {
  return <div className="tiles">{items.map((item) => {
    const inside = <><i><Icon name={item.icon} /></i><span><strong className="num">{item.value}</strong><span>{item.label}</span></span></>;
    const className = `tile ${item.value === 0 ? "" : item.tone ?? ""}`;
    return item.to ? <a key={item.label} className={className} href={item.to}>{inside}</a> : <div key={item.label} className={className}>{inside}</div>;
  })}</div>;
}
export const Facts = ({ items }: { items: [label: string, value: ReactNode][] }) => <dl className="facts">{items.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>;
export const Notice = ({ tone, children }: { tone?: "warn" | "bad" | "good"; children: ReactNode }) => <div className={`notice ${tone ?? ""}`} role={tone === "bad" ? "alert" : undefined}>{children}</div>;
export const Empty = ({ icon, title, children }: { icon: string; title: string; children?: ReactNode }) => <div className="empty"><Icon name={icon} /><b>{title}</b>{children}</div>;
/** Rows that are not a table: an icon, two lines, and something at the end. */
export function Items({ items, empty }: { items: { key: string; icon?: string; first: ReactNode; second?: ReactNode; end?: ReactNode; to?: string }[]; empty: string }) {
  if (!items.length) return <p className="muted pad">{empty}</p>;
  return <ul className="items">{items.map((item) => <li key={item.key}>{item.icon && <span className="mark-icon"><Icon name={item.icon} /></span>}<Two first={item.to ? <a className="plain cover" href={item.to}>{item.first}</a> : item.first} second={item.second} />{item.end && <span className="end">{item.end}</span>}</li>)}</ul>;
}

export function Dialog({ open, title, onClose, children, actions }: { open: boolean; title: string; onClose(): void; children: ReactNode; actions?: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const { t } = useApp();
  useEffect(() => { if (open && !ref.current?.open) ref.current?.showModal(); if (!open) ref.current?.close(); }, [open]);
  return <dialog ref={ref} className="dialog" aria-label={title} onClose={onClose} onClick={(event) => { if (event.target === ref.current) onClose(); }}>
    {open && <div><div className="dialog-head"><h2>{title}</h2><Button icon="close" look="quiet" label={t("action.close")} onClick={onClose} /></div>{children}{actions && <div className="row end">{actions}</div>}</div>}
  </dialog>;
}
export function Menu({ label, icon, children, end }: { label: ReactNode; icon?: string; children: ReactNode; end?: boolean }) {
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const close = (event: Event) => { if (event instanceof KeyboardEvent ? event.key === "Escape" : !ref.current?.contains(event.target as Node)) ref.current?.removeAttribute("open"); };
    document.addEventListener("click", close); document.addEventListener("keydown", close);
    return () => { document.removeEventListener("click", close); document.removeEventListener("keydown", close); };
  }, []);
  return <details ref={ref} className={end ? "menu end" : "menu"}><summary>{icon && <Icon name={icon} />}<span>{label}</span><Icon name="down" /></summary><div className="sheet">{children}</div></details>;
}
export const MenuItem = ({ children, current, onClick }: { children: ReactNode; current?: boolean; onClick(): void }) => <button type="button" className="menu-item" aria-current={current} onClick={onClick}>{children}{current && <Icon name="check" />}</button>;
