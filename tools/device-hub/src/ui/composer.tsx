import type { ReactNode } from "react";
import { Panel } from "./basic";

/** The page of every "New ...": numbered sections on the left, and what will happen on the right with the one primary button. */
export function Composer({ sections, summary, actions, problem, onSubmit }: { sections: { id: string; title: string; about?: string; content: ReactNode; bad?: boolean }[]; summary: { title: string; rows: [string, ReactNode][] }; actions: ReactNode; problem?: string; onSubmit(): void }) {
  return <form className="composer" noValidate onSubmit={(event) => { event.preventDefault(); onSubmit(); }}>
    <div className="stack">{sections.map((section, i) => <section key={section.id} className={section.bad ? "panel section bad" : "panel section"} id={`section-${section.id}`}>
      <div className="panel-head"><div><h2><span className="number">{i + 1}</span>{section.title}</h2>{section.about && <p className="muted small">{section.about}</p>}</div></div>{section.content}
    </section>)}</div>
    <aside><Panel title={summary.title}><dl className="summary">{summary.rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>{problem && <p className="problem" role="alert">{problem}</p>}<div className="stack small-gap">{actions}</div></Panel></aside>
  </form>;
}
