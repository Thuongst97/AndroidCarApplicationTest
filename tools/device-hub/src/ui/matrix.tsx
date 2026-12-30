import { useApp } from "../core/app";
import { useFormat } from "../core/format";
import type { Task } from "../core/types";
import { Icon } from "./icons";
import { StatusPill } from "./basic";

/** Many tests on many devices: one row for each test, one column for each device, one cell for each task. */
export function Matrix({ rows, columns, tasks, chosen, onChoose }: { rows: { part: number; label: string; icon: string }[]; columns: { id: string; label: string; to?: string }[]; tasks: Task[]; chosen?: string; onChoose(id: string): void }) {
  const { t } = useApp();
  const { duration } = useFormat();
  const time = (task: Task) => task.endedAt && task.startedAt ? duration(task.endedAt - task.startedAt) : "";
  return <div className="panel flush scroll"><table className="matrix"><thead><tr><th>{t("job.test")}</th>{columns.map((column) => <th key={column.id}>{column.to ? <a className="plain" href={column.to}>{column.label}</a> : column.label}</th>)}</tr></thead>
    <tbody>{rows.map((row) => <tr key={row.part}><th scope="row"><span className="row tight nowrap"><Icon name={row.icon} />{row.label}</span></th>{columns.map((column) => {
      const task = tasks.find((item) => item.part === row.part && item.deviceId === column.id);
      return <td key={column.id}>{task && <button type="button" className="cell" aria-pressed={task.id === chosen} aria-label={`${row.label}, ${column.label}`} onClick={() => onChoose(task.id)}>
        <StatusPill status={task.status} kind={task.kind} /><span className="small num">{task.status === "running" ? `${Math.floor(task.progress)}%` : task.result ? <><b>{task.result}</b> <span className="muted">{time(task)}</span></> : <span className="muted">{time(task)}</span>}</span>
        {task.status === "running" && <span className="bar"><span style={{ width: `${task.progress}%` }} /></span>}
      </button>}</td>;
    })}</tr>)}</tbody></table></div>;
}
