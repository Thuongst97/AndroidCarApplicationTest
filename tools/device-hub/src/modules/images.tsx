import { useState } from "react";
import { useApp } from "../core/app";
import { deviceType, imageSource } from "../core/config";
import { size, useFormat } from "../core/format";
import { isActive } from "../core/jobs";
import { link } from "../core/router";
import type { Image, Task } from "../core/types";
import { Button, Dialog, Items, Mono, PageHead, Panel, Progress, Stack, StatusPill, Tag, Two } from "../ui/basic";
import { Collection, type Column } from "../ui/collection";

function Download({ task }: { task: Task }) {
  const { api, t } = useApp();
  return <span className="row tight"><StatusPill status={task.status} />
    {(task.status === "running" || task.status === "queued") && <Button size="small" look="quiet" icon="pause" label={t("action.pause")} onClick={() => void api.pauseTasks([task.id])} />}
    {task.status === "paused" && <Button size="small" look="quiet" icon="run" label={t("action.resume")} onClick={() => void api.resumeTasks([task.id])} />}
    {isActive(task.status) ? <Button size="small" look="quiet" icon="close" label={t("action.stop")} onClick={() => void api.cancelTasks([task.id])} /> : <Button size="small" look="quiet" icon="refresh" label={t("action.retry")} onClick={() => void api.retryTasks([task.id])} />}</span>;
}

export function Images() {
  const { api, config, data, t, text } = useApp();
  const { when } = useFormat();
  const [asking, setAsking] = useState<Image[]>([]);
  const downloads = data.jobs.filter((job) => job.kind === "download").flatMap((job) => job.tasks).filter((task) => task.status !== "done");
  const moving = downloads.filter((task) => task.status === "running" || task.status === "queued");
  const columns: Column<Image>[] = [
    { id: "version", label: t("image.version"), show: (image) => <b>{image.version}</b>, sort: (image) => image.version },
    { id: "name", label: "File", show: (image) => <Mono>{image.name}</Mono>, sort: (image) => image.name },
    { id: "types", label: t("image.for"), show: (image) => <span className="row tight">{image.deviceTypes.map((id) => <Tag key={id}>{text(deviceType(config, id).label)}</Tag>)}</span> },
    { id: "size", label: t("image.size"), show: (image) => <span className="num">{size(image.sizeMb)}</span>, sort: (image) => image.sizeMb, right: true },
    { id: "used", label: t("image.used"), show: (image) => data.devices.filter((device) => device.build === image.version).length, sort: (image) => data.devices.filter((device) => device.build === image.version).length, right: true },
    { id: "source", label: t("setup.source"), show: (image) => text(imageSource(config, image.sourceId).label), sort: (image) => image.sourceId },
    { id: "added", label: t("image.added"), show: (image) => when(image.addedAt), sort: (image) => image.addedAt },
    { id: "sha", label: "SHA-256", show: (image) => <Mono>{image.sha256.slice(0, 12)}</Mono>, hidden: true },
  ];
  const create = <Button look="primary" icon="plus" to={link("images", "new")}>{t("new.download")}</Button>;
  return <>
    <PageHead tab title={t("nav.images")} about={t("image.about")} actions={create} />
    <Stack>
      <Panel flush title={t("image.downloads")} count={downloads.length} about={t("image.parallel", { n: config.app.limits.parallelDownloads })} actions={moving.length > 0 && <Button size="small" icon="pause" onClick={() => void api.pauseTasks(moving.map((task) => task.id))}>{t("image.pauseAll")}</Button>}>
        <Items empty={t("image.noDownloads")} items={downloads.map((task) => ({ key: task.id, icon: "download", first: <Mono>{task.name}</Mono>, second: isActive(task.status) ? <Progress value={task.progress} label={`${Math.floor(task.progress)}%`} /> : undefined, end: <span className="row"><span className="muted small num">{task.sizeMb ? `${size(task.sizeMb * task.progress / 100)} / ${size(task.sizeMb)}` : ""}</span><Download task={task} /></span> }))} />
      </Panel>
      <Collection name="images" rows={data.images} columns={columns} search={(image) => `${image.version} ${image.name}`}
        filters={[
          { id: "type", label: t("image.for"), options: config.deviceTypes.map((type) => ({ value: type.id, label: text(type.label) })), match: (image, value) => image.deviceTypes.includes(value) },
          { id: "source", label: t("setup.source"), options: config.imageSources.map((source) => ({ value: source.id, label: text(source.label) })), match: (image, value) => image.sourceId === value },
        ]}
        actions={(images) => <><Button size="small" icon="bolt" disabled={images.length !== 1} to={`${link("flashing", "new")}?image=${images[0].id}`}>{t("image.flash")}</Button><Button size="small" look="danger" icon="trash" onClick={() => setAsking(images)}>{t("action.remove")}</Button></>}
        empty={{ icon: "archive", title: t("image.none"), action: create }} />
    </Stack>
    <Dialog open={asking.length > 0} title={t("image.askRemove", { n: asking.length })} onClose={() => setAsking([])} actions={<><Button onClick={() => setAsking([])}>{t("action.cancel")}</Button><Button look="danger-solid" icon="trash" onClick={() => { void api.removeImages(asking.map((image) => image.id)); setAsking([]); }}>{t("action.remove")}</Button></>}>
      <Stack>{asking.map((image) => <Two key={image.id} first={image.version} second={image.name} />)}</Stack>
    </Dialog>
  </>;
}
