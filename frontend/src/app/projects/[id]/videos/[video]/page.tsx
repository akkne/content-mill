import { openPublicRoute, publicLinks } from "@/lib/public-links";
import { amounts, timestamp } from "@/app/expenses/format";
import { optionLabel } from "../video-labels";
import { getTranslator } from "@/lib/server-language";
import Link from "next/link";
import { loadVideos, type VideoOptions, type ProjectVideo } from "@/lib/videos";
import { loadProject } from "@/lib/projects";
import { pageLead, pageTitle, secondaryButton } from "@/app/ui-styles";
import { VideoEditor } from "./video-editor";

export default async function VideoPage({
  params, searchParams,
}: {
  searchParams: Promise<Record<string,string | string[]>>;
  params: Promise<{ id: string; video: string }>;
}) {
  const t = await getTranslator();
  const { id: projectCode, video: videoCode } = await params;
  const { project: id, video } = await openPublicRoute("/projects/[project]/videos/[video]", { project: projectCode, video: videoCode }, await searchParams);
  const [item, project] = await Promise.all([
    loadVideos<ProjectVideo>(id, "/" + encodeURIComponent(video)),
    loadProject(id),
  ]);
  const { node: fileLinks } = await publicLinks({ node: [
    ...Object.values(item.settings.production?.files ?? {}).map(file => file.node),
    ...item.settings.sources.map(source => source.node_id).filter(Boolean),
  ] });
  const fileCodes = Object.fromEntries(Object.values(fileLinks).map(file => [file.id, file.code]));
  const needsInputs = item.status === "draft" && !item.settings.speaker_source_id && (!item.settings.narrator || ((item.settings.edit_profile === "edit" || !item.settings.production) && !item.settings.presenter_photo_id));
  const options = needsInputs ? await loadVideos<VideoOptions>(id, "/options") : undefined;
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className={pageTitle}>{item.title}</h1>
        <Link className={secondaryButton} href={`/projects/${projectCode}/videos`}>
          {t("← Все ролики", "← All videos")}
        </Link>
      </div>
      <p className={pageLead}>
        {project.name} · {optionLabel(item.settings.method, t)} · {item.settings.production?.reel_ms ? item.settings.production.reel_ms / 1000 : item.settings.duration} {t("сек ·", "sec ·")}{" "}
        {optionLabel(item.settings.platform, t)} · {item.motion_title ? t(item.motion_title.ru,item.motion_title.en) : item.settings.montage_title ? t(item.settings.montage_title,item.settings.montage_english_title ?? item.settings.montage_title) : optionLabel(item.settings.editing_style ?? "По сценарию", t)}
      </p>
      <section className="mb-5 flex flex-wrap items-center gap-x-8 gap-y-3 rounded-2xl border border-line bg-surface px-5 py-4">
        <div><h2 className="text-sm text-muted">{t("Стоимость ролика","Video cost")}</h2>
          <strong className="text-lg tabular-nums">{amounts(item.expenses,t)}</strong>
          {item.expenses.length === 0 && <span className="ml-2 text-sm text-muted">{t("Записей пока нет","No entries yet")}</span>}
          {item.expenses.some(r => !r.currency) && <p className="text-sm text-muted">{t("Операции без цены","Unpriced operations")} · {item.expenses.find(r => !r.currency)?.count}</p>}
        </div>
        {item.generation_started_at && <div><p className="text-sm text-muted">{t("Начало генерации · МСК","Generation started · MSK")}</p><time dateTime={item.generation_started_at}>{timestamp(item.generation_started_at,t)}</time></div>}
        {item.generation_finished_at && <div><p className="text-sm text-muted">{t("Конец генерации · МСК","Generation ended · MSK")}</p><time dateTime={item.generation_finished_at}>{timestamp(item.generation_finished_at,t)}</time></div>}
        <Link className="ml-auto font-bold text-accent" href={`/expenses?project=${projectCode}&video=${videoCode}`}>{t("Детализация расходов","Expense details")}</Link>
      </section>
      {item.settings.production?.motion_export && (
        <a className={secondaryButton+" mb-4"} target="_blank" rel="noreferrer"
          href={`${process.env.OPENMOTION_PUBLIC_URL ?? "http://127.0.0.1:4173"}/#project/${encodeURIComponent(item.settings.production.motion_export.project)}`}>
          {t("Открыть монтаж в Studio","Open edit in Studio")} ↗
        </a>
      )}
      <VideoEditor fileCodes={fileCodes} projectCode={projectCode} videoCode={videoCode} key={item.id + (item.status === "draft" ? "-draft" : item.settings.production?.stage === "script" ? "-pending-script" : "")} voices={options?.cast_voices ?? []} photos={(options?.sources ?? []).filter(s => s.format?.startsWith("image/"))} item={item} project={project.name} projectId={id} />
    </>
  );
}
