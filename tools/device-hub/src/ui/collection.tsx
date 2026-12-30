import { useState, type ReactNode } from "react";
import { useApp, useSaved } from "../core/app";
import { matches } from "../core/form";
import { Button, Empty, Menu, SearchBox, Segments } from "./basic";
import { Icon } from "./icons";

export interface Column<T> {
  id: string;
  label: string;
  show(row: T): ReactNode;
  /** Makes the column sortable. */
  sort?(row: T): string | number;
  /** Not shown until the user turns it on. */
  hidden?: boolean;
  right?: boolean;
}
export interface Filter<T> { id: string; label: string; options: { value: string; label: string }[]; match(row: T, value: string): boolean;
  /** Shown as buttons with numbers instead of a menu. For the one filter that people use most. */
  quick?: boolean }
interface Props<T extends { id: string }> {
  /** The browser remembers columns and view under this name. */
  name: string;
  rows: T[];
  columns: Column<T>[];
  filters?: Filter<T>[];
  search?(row: T): string;
  /** Draws a row as a card. Gives the choice between cards and table. */
  card?(row: T): ReactNode;
  to?(row: T): string;
  /** Buttons for the chosen rows. Without it there are no checkboxes. */
  actions?(rows: T[], clear: () => void): ReactNode;
  /** The view until the user chooses one. Small screens start with cards. */
  start?: "cards" | "table";
  empty: { icon: string; title: string; action?: ReactNode };
}

/** The list of every page: search, filters, cards or table, choice of columns, sorting, and actions on many rows. */
export function Collection<T extends { id: string }>({ name, rows, columns, filters = [], search, card, to, actions, start = "cards", empty }: Props<T>) {
  const { t } = useApp();
  const [view, setView] = useSaved<"cards" | "table">(`${name}.view`, card && (start === "cards" || window.innerWidth < 800) ? "cards" : "table");
  const [hidden, setHidden] = useSaved<string[]>(`${name}.hidden`, columns.filter((column) => column.hidden).map((column) => column.id));
  const [sort, setSort] = useSaved<{ id: string; down: boolean } | null>(`${name}.sort`, null);
  const [query, setQuery] = useState("");
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [chosen, setChosen] = useState<ReadonlySet<string>>(new Set());

  const shown = rows.filter((row) => filters.every((filter) => !picked[filter.id] || filter.match(row, picked[filter.id])) && (!search || matches(query, search(row))));
  const by = sort && columns.find((column) => column.id === sort.id)?.sort;
  if (by) shown.sort((a, b) => {
    const x = by(a), y = by(b);
    return (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true })) * (sort.down ? -1 : 1);
  });
  // Rows that a filter hides are not part of an action, so nothing happens to what the user cannot see.
  const selected = shown.filter((row) => chosen.has(row.id));
  const clear = () => setChosen(new Set());
  const toggle = (id: string) => { const next = new Set(chosen); if (!next.delete(id)) next.add(id); setChosen(next); };
  const all = selected.length === shown.length && shown.length > 0;
  const toggleAll = () => setChosen(all ? new Set() : new Set(shown.map((row) => row.id)));
  const visible = columns.filter((column) => !hidden.includes(column.id));
  const asCards = card && view === "cards";

  if (!rows.length) return <section className="panel"><Empty icon={empty.icon} title={empty.title}>{empty.action}</Empty></section>;
  const boxForAll = <input type="checkbox" checked={all} aria-label={t("list.chooseAll", { n: shown.length })} ref={(input) => { if (input) input.indeterminate = selected.length > 0 && !all; }} onChange={toggleAll} />;
  const box = (row: T) => <input type="checkbox" checked={chosen.has(row.id)} aria-label={t("list.choose")} onChange={() => toggle(row.id)} />;
  return <section className="collection">
    {(search || filters.length > 0 || card) && <div className="tools">
      {filters.filter((filter) => filter.quick).map((filter) => <Segments key={filter.id} label={filter.label} value={picked[filter.id] ?? ""} options={[{ value: "", label: t("list.all"), count: rows.length }, ...filter.options.map((option) => ({ ...option, count: rows.filter((row) => filter.match(row, option.value)).length }))]} onChange={(value) => setPicked({ ...picked, [filter.id]: value })} />)}
      {search && <SearchBox value={query} onChange={setQuery} />}
      {filters.filter((filter) => !filter.quick).map((filter) => <select key={filter.id} aria-label={filter.label} value={picked[filter.id] ?? ""} onChange={(event) => setPicked({ ...picked, [filter.id]: event.target.value })}><option value="">{filter.label}: {t("list.all")}</option>{filter.options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select>)}
      <span className="gap" />
      {card && <Segments label={t("list.view")} value={view} options={[{ value: "cards", label: t("list.cards"), icon: "overview" }, { value: "table", label: t("list.table"), icon: "list" }]} onChange={setView} />}
      {!asCards && <Menu end icon="columns" label={t("list.columns")}>{columns.map((column) => <label key={column.id} className="menu-item"><span className="row"><input type="checkbox" checked={!hidden.includes(column.id)} disabled={visible.length === 1 && visible[0].id === column.id} onChange={() => setHidden(hidden.includes(column.id) ? hidden.filter((id) => id !== column.id) : [...hidden, column.id])} />{column.label}</span></label>)}</Menu>}
    </div>}
    {/* A table has the checkbox for all rows in its head. */}
    {actions && (asCards || selected.length > 0) && <div className={selected.length ? "chosen on" : "chosen"}>
      <label className="check">{boxForAll}{selected.length ? t("list.chosen", { n: selected.length }) : t("list.chooseAll", { n: shown.length })}</label>
      {selected.length > 0 && <>{actions(selected, clear)}<span className="gap" /><Button look="quiet" size="small" onClick={clear}>{t("list.clear")}</Button></>}
    </div>}
    {!shown.length ? <div className="panel"><Empty icon="search" title={t("list.nothing")}><Button onClick={() => { setQuery(""); setPicked({}); }}>{t("list.reset")}</Button></Empty></div>
      : asCards ? <div className="cards">{shown.map((row) => <article key={row.id} className={chosen.has(row.id) ? "card on" : "card"}>{card(row)}{actions && <span className="card-check">{box(row)}</span>}</article>)}</div>
      : <div className="panel flush scroll"><table className={to ? "links" : undefined}><thead><tr>{actions && <th className="narrow">{boxForAll}</th>}{visible.map((column) => <th key={column.id} className={column.right ? "right" : undefined} aria-sort={sort?.id === column.id ? sort.down ? "descending" : "ascending" : undefined}>{column.sort ? <button type="button" className="sort" onClick={() => setSort(sort?.id !== column.id ? { id: column.id, down: false } : sort.down ? null : { id: column.id, down: true })}>{column.label}<Icon name="down" /></button> : column.label}</th>)}</tr></thead>
        <tbody>{shown.map((row) => <tr key={row.id} className={chosen.has(row.id) ? "on" : undefined}>{actions && <td className="narrow">{box(row)}</td>}{visible.map((column, i) => <td key={column.id} className={column.right ? "right" : undefined}>{i === 0 && to ? <a className="plain cover" href={to(row)}>{column.show(row)}</a> : column.show(row)}</td>)}</tr>)}</tbody></table></div>}
  </section>;
}
