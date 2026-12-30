import { useEffect, useRef } from "react";
import { useApp } from "../core/app";
import { useFormat } from "../core/format";
import type { Task } from "../core/types";

export function Log({ lines }: { lines: Task["log"] }) {
  const { t } = useApp();
  const { clock } = useFormat();
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { ref.current?.scrollTo(0, ref.current.scrollHeight); }, [lines.length]);
  return <div className="log" ref={ref} tabIndex={0} aria-label={t("job.log")}>{lines.length ? lines.map((line, i) => <div key={i} className={line.error ? "error" : undefined}><time>{clock(line.at)}</time> {line.text}</div>) : t("job.noLog")}</div>;
}
