import { useState } from "react";
import { useApp } from "../core/app";
import { go, link, useRoute } from "../core/router";
import type { JobKind } from "../core/types";
import { Button, Dialog, PageHead } from "../ui/basic";
import { Composer } from "../ui/composer";
import { Form } from "../ui/fields";
import { newSetup, useSetup } from "./job-setup";

const home: Record<JobKind, string> = { download: "images", flash: "flashing", test: "testing" };

export function NewJob({ kind }: { kind: JobKind }) {
  const { config, api, t } = useApp();
  const { query } = useRoute();
  const [setup, setSetup] = useState(() => newSetup(config, kind, query.get("devices")?.split(",") ?? [], query.get("image") ?? undefined));
  const [name, setName] = useState("");
  const [checked, setChecked] = useState(false);
  const [asking, setAsking] = useState(false);
  const { sections, rows, suggested, good, wipes, ready } = useSetup(setup, setSetup, checked);
  const start = async () => {
    const id = await api.startJob({ ...ready, name: name.trim() || suggested });
    go(kind === "download" ? link("images") : link(home[kind], id));
  };
  const title = t(`new.${kind}`);
  return <>
    <PageHead title={title} crumbs={[{ label: t(`nav.${home[kind] as "images"}`), to: link(home[kind]) }]} about={t(`new.${kind}About`)} />
    <Composer sections={sections} summary={{ title: t("setup.summary"), rows }} problem={checked && !good ? t("form.fix") : undefined}
      onSubmit={() => { setChecked(true); if (good) kind === "flash" ? setAsking(true) : void start(); }}
      actions={<><Form prefix="job" fields={[{ id: "name", kind: "text", label: t("setup.name"), placeholder: suggested }]} values={{ name }} onChange={(values) => setName(String(values.name))} /><Button submit look="primary" size="large" icon={kind === "test" ? "run" : kind === "flash" ? "bolt" : "download"}>{t(`start.${kind}`)}</Button></>} />
    <Dialog open={asking} title={t("flash.ask", { n: ready.deviceIds.length })} onClose={() => setAsking(false)} actions={<><Button onClick={() => setAsking(false)}>{t("action.cancel")}</Button><Button look={wipes ? "danger-solid" : "primary"} icon="bolt" onClick={() => void start()}>{t("start.flash")}</Button></>}>
      <p>{t(wipes ? "flash.askWipe" : "flash.askKeep")}</p>
    </Dialog>
  </>;
}
