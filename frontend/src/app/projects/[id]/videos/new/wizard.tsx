"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ProductForm } from "../../knowledge/product-form";
import { productRoots } from "../../knowledge/product-roots";
import { optionLabel } from "../video-labels";
import { useTranslator } from "@/app/interface-language";
import { EditingMaterials } from "../editing-materials";
import { MaterialPicker, resolveMaterials } from "./material-picker";
import { useState, useTransition } from "react";
import {
  field,
  fieldLabel,
  pageLead,
  pageTitle,
  primaryButton,
  secondaryButton,
  workPanel,
} from "@/app/ui-styles";
import type { VideoOptions } from "@/lib/videos";
import {
  acceptedMedia,
  uploadMediaVersion,
} from "../../knowledge/upload-media";
import { CastPicker, type CastRow } from "./cast-picker";
import { MusicPanel, type ReelMusic } from "@/app/knowledge/music/music-panel";
import type { MusicWorkspace } from "@/lib/music";
import { Cover } from "../cover";
import { createVideo } from "../actions";


export function Wizard({
  projectCode, projectId,
  initialCreationId, initialMontage,
  data, library,
}: {
  initialCreationId: string;
  initialMontage?: string;
  projectCode: string;
  projectId: string;
  data: VideoOptions;
  library: MusicWorkspace;
}) {
  const t = useTranslator();
  const labels = {
    method: t("Формат подачи", "Presentation style"),
    platform: t("Площадка", "Platform"),
    duration: t("Длительность", "Duration"),
    language: t("Язык", "Language"),
  };
  const [montage, setMontage] = useState(data.montages.find(m => m.id === initialMontage)?.id ?? data.montages[0]?.id ?? "");
  const selectedStyle = data.montages.find(m => m.id === montage);
  const productAd = selectedStyle?.slug === "product-ugc";
  const [productIds, setProductIds] = useState<string[]>([]);
  const router = useRouter();
  const productRoot = productRoots(data.folders)[0];
  const [creatingProduct, setCreatingProduct] = useState(false);
  const products = data.knowledge_products.filter(item => productIds.includes(item.id));
  const styleName = selectedStyle
    ? t(selectedStyle.name, selectedStyle.english ?? selectedStyle.name)
    : t("Братья Мишлен (при запуске)", "Michelin brothers (on launch)");
  const [cast,setCast] = useState<CastRow[]>([]);
  const [uploadedSources, setUploadedSources] = useState<VideoOptions["sources"]>([]);
  const savedIds = new Set(data.sources.map(source => source.id));
  const sources = [...uploadedSources.filter(source => !savedIds.has(source.id)), ...data.sources];
  const [manualSelection, setManualSelection] = useState(() => [
    ...data.folders.filter(f => (!f.parent_id && f.name === "Промпты") ||
      (data.folders.some(parent => parent.id === f.parent_id && !parent.parent_id && parent.name === "Бренд") && !["Продукты", "Товары"].includes(f.name))).map(f => f.id),
    ...data.sources.filter(s => data.folders.some(f => f.id === s.parent_id && !f.parent_id && f.name === "Бренд")).map(s => s.id),
    ...data.sources.filter(source => source.selected).map(source => source.id),
  ]);
  const [excludedCastFolders, setExcludedCastFolders] = useState<string[]>([]);
  const avatarFolders = new Set(cast.map(row => row.character_id).filter(Boolean));
  const castFolders = new Set(cast.flatMap(row => [row.character_id, row.voice_id].filter((id): id is string => !!id)));
  const selection = [...new Set([...manualSelection, ...Array.from(castFolders).filter(id => !excludedCastFolders.includes(id))])];

  function changeSelection(next: string[]) {
    setManualSelection(next.filter(id => !castFolders.has(id) || manualSelection.includes(id)));
    setExcludedCastFolders(Array.from(castFolders).filter(id => !next.includes(id)));
  }

  function changeCast(next: CastRow[]) {
    const retained = new Set(next.flatMap(row => [row.character_id, row.voice_id]));
    setExcludedCastFolders(previous => previous.filter(id => retained.has(id)));
    setCast(next);
  }
  const [portraitId, setPortraitId] = useState("");
  const [productPhoto, setProductPhoto] = useState("");
  const [mediaUploading, setUploading] = useState(false);
  const [musicUploading, setMusicUploading] = useState(false);
  const uploading = mediaUploading || musicUploading;
  const [music, setMusic] = useState<ReelMusic | null>(null);
  const [step, setStep] = useState(0);
  const [title, setTitle] = useState("");
  const [selectedNarrator, setNarrator] = useState("");
  const narrator = selectedNarrator || cast.find(row => row.voice_id)?.voice_id || "";
  const [recordingId, setRecordingId] = useState("");
  const [duration, setDuration] = useState(data.defaults.duration);
  const [review, setReview] = useState<FormData>();
  const [creationId] = useState(initialCreationId);
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState("");
  const [pending, start] = useTransition();
  const saving = pending || opening;
  const selectedVersions = resolveMaterials(selection, data.folders, sources, avatarFolders);
  for (const product of products) for (const id of product.versions) selectedVersions.add(id);
  const attachments = sources.filter(source => selectedVersions.has(source.id));
  const materialCount = attachments.length + 1 + Number(!!music);
  const photos = attachments.filter(source => source.format?.startsWith("image/"));
  const selectedPhoto = productAd ? undefined : photos.find(photo => photo.id === productPhoto);
  const castFaces = photos.filter(photo => photo.character_id && avatarFolders.has(photo.character_id) && photo.path?.includes("/Лицо крупным планом/"));
  const portrait = photos.find(photo => photo.id === portraitId) ?? (castFaces.length === 1 ? castFaces[0] : undefined);
  const recordings = attachments.filter(source => source.format?.startsWith("video/"));
  const recording = recordings.find(source => source.id === recordingId);
  return (
    <>
      {creatingProduct && productRoot && <ProductForm project={projectId} parent={productRoot.id} onCancel={() => setCreatingProduct(false)}
        onSave={card => {
          setProductIds(previous => [...previous, card.folder.id]);
          setCreatingProduct(false);
          router.refresh();
        }} />}
      <h1 className={pageTitle}>{t("Создать ролик", "Create video")}</h1>
      <p className={pageLead}>
        {t("Ваши материалы, голос бренда и подходящий формат.", "Your materials, brand voice and preferred format.")}
      </p>
      <ol className="mb-5 flex flex-wrap gap-3">
        {[t("Материалы", "Materials"), t("Формат", "Format"), t("Запуск", "Launch")].map((s, i) => (
          <li
            key={s}
            aria-current={step === i ? "step" : undefined}
            className="rounded-full bg-control px-4 py-2 font-bold text-muted aria-current:bg-selected aria-current:text-selected-ink"
          >
            {i + 1}　{s}
          </li>
        ))}
      </ol>
      <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
        <form
          className={workPanel + " self-start"}
          onSubmit={(e) => {
            e.preventDefault();
            if (saving || uploading) return;
            if(cast.some(r=>!r.character_id)){setError(t("Выберите аватар в каждой строке.","Choose an avatar for each row."));setStep(0);return;}
            if (productAd && !products.length) {
              setError(t("Выберите хотя бы один товар из базы знаний.", "Select at least one product from the knowledge base."));
              setStep(0);
              return;
            }
            if (selectedVersions.size > 100) {
              setError(t("Выберите не более 100 файлов для ролика.", "Select up to 100 files for the video."));
              setStep(0);
              return;
            }
            if (step === 2 && !recording && !portrait) {
              setError(t("Выберите портрет ведущего или запись.", "Choose a presenter portrait or recording."));
              setStep(0);
              return;
            }
            if (step === 2 && !recording && !narrator) {
              setError(t("Выберите голос рассказчика из проекта.", "Choose a narrator voice from the project."));
              setStep(0);
              return;
            }
            setError("");
            const values = new FormData(e.currentTarget);
            if (music) values.set("music", JSON.stringify({ track_id: music.track.id, version_id: music.track.version_id, start_ms: music.start_ms, volume: music.volume }));
            const submit = (e.nativeEvent as SubmitEvent)
              .submitter as HTMLButtonElement;
            if (step < 2 && submit?.value !== "draft") {
              setReview(values);
              setStep(step + 1);
              return;
            }
            values.set("action", step === 2 ? "assemble" : "draft");
            if (step === 2) values.set("creation_id", creationId);
            start(async () => {
              let result;
              try {
                result = await createVideo(projectId, values);
              } catch {
                setError(t("Ответ сервера не получен. Проверьте список роликов проекта.", "No response from the server. Check the project’s video list."));
                return;
              }
              if ("error" in result) {
                setError(result.error);
                return;
              }
              setOpening(true);
              window.location.replace(`/projects/${projectCode}/videos/${encodeURIComponent(result.code)}`);
            });
          }}
        >
          <div hidden={step !== 0}>
            <div className="grid gap-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <label className={fieldLabel}>
                  {t("Проект", "Project")}
                  <input className={field} disabled value={data.project} />
                </label>
                {!productAd && !products.length && data.products.length > 0 && <label className={fieldLabel}>
                  {t("Товар или услуга", "Product or service")}
                  <select className={field} name="product">
                    <option value="">{t("Не выбран", "None selected")}</option>
                    {data.products.map((p) => (
                      <option key={p}>{p}</option>
                    ))}
                  </select>
                </label>}
                <fieldset className="grid gap-2">
                  <legend className={fieldLabel}>{t("Товары из базы знаний", "Knowledge base products")}</legend>
                  {data.knowledge_products.map(item => <label key={item.id} className="flex items-center gap-2">
                    <input type="checkbox" name="product_ids" value={item.id} checked={productIds.includes(item.id)}
                      onChange={event => setProductIds(previous => event.target.checked ? [...previous, item.id] : previous.filter(id => id !== item.id))} />
                    {item.name}
                  </label>)}
                  {productRoot && <button type="button" className={secondaryButton + " w-fit"} onClick={() => setCreatingProduct(true)}>
                    {t("+ Товар", "+ Product")}
                  </button>}
                  {!productRoot && !data.knowledge_products.length && <span className="text-sm text-muted">{t("Добавьте карточку или папку с описанием и фото в «Бренд → Товары».", "Add a product card or a folder with details and photos under Brand → Products.")}</span>}
                </fieldset>
              </div>
              <div className="grid gap-2">
                {data.montages.length > 0 && <label className={fieldLabel}>
                  {t("Шаблон монтажа", "Editing template")}
                  <select name="montage_folder_id" className={field} value={montage} onChange={event => setMontage(event.target.value)}>
                    {data.montages.map(m => <option key={m.id} value={m.id}>{t(m.name,m.english ?? m.name)}</option>)}
                  </select>
                </label>}
                {!data.montages.length && <p className="text-sm text-muted">{t("При первом заказе в проект добавится шаблон «Братья Мишлен».", "Your first order adds the Michelin brothers template to this project.")}</p>}
                <Link className="text-accent underline" href={`/montage?project=${projectCode}`}>{t("Добавить шаблон монтажа", "Add an editing template")}</Link>
              </div>
              <label className={fieldLabel}>
                {t("Название или идея ролика", "Video title or idea")}
                <input
                  required
                  className={field}
                  name="title"
                  maxLength={180}
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  pattern=".*\S.*"
                  placeholder={t("Как подготовить ролик за один день", "How to prepare a video in one day")}
                />
              </label>
              <label className={fieldLabel}>
                {t("Что показать и какую мысль донести", "What to show and what message to convey")}
                <textarea
                  className={field}
                  name="brief"
                  rows={4}
                  placeholder={t("Персонаж 1 — Анна. Анна стоит на сцене и говорит…", "Character 1 — Anna. Anna stands on stage and says…")}
                  maxLength={2000}
                />
              </label>
              <MusicPanel active={step === 0} library={library} reel={{ mix: music, change: setMusic }} onBusy={setMusicUploading} />
              {!recording && <CastPicker data={data} rows={cast} change={changeCast}/>}
              {!recording && <label className={fieldLabel}>
                {t("Голос рассказчика для всего ролика", "Narrator voice for the whole reel")}
                <select className={field} value={narrator} onChange={e => setNarrator(e.target.value)}>
                  <option value="">{t("Выбрать голос", "Choose a voice")}</option>
                  {data.cast_voices.map(voice => <option key={voice.id} value={voice.id}>{voice.name}</option>)}
                </select>
                {narrator && <input type="hidden" name="narrator_id" value={narrator}/>}
                {!data.cast_voices.length && <span>{t("Можно сохранить сценарий сейчас и добавить голос проекта перед сборкой.", "Save the script now and add a project voice before assembly.")}</span>}
              </label>}
              <label className="grid gap-2 rounded-xl border border-dashed border-line p-4">
                <strong>{t("Свои кадры и фото товара", "Your footage and product photos")}</strong>
                <span className="text-muted">
                  {t("Добавьте портрет ведущего, запись речи или фотографию для показа в ролике.", "Add a presenter portrait, a recording or a photograph for the reel.")}
                </span>
                <input
                  type="file"
                  multiple
                  accept={acceptedMedia}
                  disabled={saving || uploading}
                  onChange={async (e) => {
                    const files = Array.from(e.target.files || []);
                    e.target.value = "";
                    setUploading(true);
                    setError("");
                    try {
                      for (const file of files) {
                        const { node, version } = await uploadMediaVersion(
                          projectId,
                          null,
                          file,
                        );
                        setUploadedSources((previous) => [
                          ...previous,
                          {
                            id: version.id,
                            name: node.name,
                            version: version.version,
                            format: version.format,
                            node_id: node.id,
                            parent_id: node.parent_id,
                          },
                        ]);
                        setManualSelection(previous => [...previous, version.id]);
                      }
                    } catch (err) {
                      setError(
                        err instanceof Error
                          ? err.message
                          : t("Не удалось загрузить файл", "Could not upload file"),
                      );
                    } finally {
                      setUploading(false);
                    }
                  }}
                />
                {uploading && <span role="status">{t("Загрузка файлов…", "Uploading files…")}</span>}
              </label>
              <MaterialPicker styleName={styleName} trackName={music?.track.name} project={data.project} folders={data.folders} sources={sources}
                selection={selection} avatarFolders={avatarFolders} onChange={changeSelection} disabled={saving || uploading} />
              {recordings.length > 0 && <label className={fieldLabel}>
                {t("Готовая запись ведущего", "Full presenter recording")}
                <select className={field} value={recording?.id ?? ""} onChange={e => {setRecordingId(e.target.value); if (e.target.value) changeCast([]);}}>
                  <option value="">{t("Сгенерировать сцены по брифу", "Generate scenes from the brief")}</option>
                  {recordings.map(file => <option key={file.id} value={file.id}>{file.name} · v{file.version}</option>)}
                </select>
                {recording && <input type="hidden" name="speaker_source_id" value={recording.id}/>}
              </label>}
              {!recording && <label className={fieldLabel}>
                {t("Портрет ведущего", "Presenter portrait")}
                <select className={field} value={portrait?.id ?? ""} onChange={e => setPortraitId(e.target.value)}>
                  <option value="">{t("Выбрать фото из материалов", "Choose a photo from materials")}</option>
                  {photos.map(photo => <option key={photo.id} value={photo.id}>{photo.name} · v{photo.version}</option>)}
                </select>
                {portrait && <input type="hidden" name="presenter_photo_id" value={portrait.id} />}
              </label>}
              {!productAd && <label className={fieldLabel}>
                {t("Фото товара для показа в ролике", "Product photo to show in the video")}
                <select className={field} value={selectedPhoto?.id ?? ""} onChange={e => setProductPhoto(e.target.value)}>
                  <option value="">{t("Без фотовставки", "No photo cutaway")}</option>
                  {photos.map(photo => <option key={photo.id} value={photo.id}>{photo.name} · v{photo.version}</option>)}
                </select>
                <span className="text-sm font-normal text-muted">{t("Выбери изображение из материалов выше. В нужный момент зритель увидит оригинал на весь экран поверх звуковой дорожки.", "Choose an image from the materials above. The original appears full-screen at the relevant moment while the audio continues.")}</span>
              </label>}
              {selectedPhoto && <input type="hidden" name="product_photo_id" value={selectedPhoto.id} />}
              {Array.from(selectedVersions, id => <input key={id} type="hidden" name="sources" value={id} />)}
            </div>
          </div>
          <div hidden={step !== 1}>
            <div className="grid gap-4 sm:grid-cols-2">
              {(Object.keys(labels) as (keyof typeof labels)[]).map((k) => (
                <label className={fieldLabel} key={k}>
                  {labels[k]}
                  <select
                    className={field}
                    name={k}
                    defaultValue={k === "duration" ? data.defaults[k] : undefined}
                    onChange={e => {
                      if (k === "duration") setDuration(Number(e.target.value));
                    }}
                  >
                    {data.options[k].map((v) => (
                      <option key={v} value={v}>
                        {optionLabel(v, t)}
                        {k === "duration" ? t(" секунд", " seconds") : ""}
                      </option>
                    ))}
                  </select>
                </label>
              ))}

              <label className={fieldLabel}>
                {t("Соотношение сторон", "Aspect ratio")}
                <input
                  className={field}
                  disabled
                  value={t("9:16 · вертикальный ролик", "9:16 · vertical video")}
                />
              </label>
            </div>
          </div>
          {step === 2 && (
            <div className="grid gap-3">
              <h2 className="font-bold">{t("Проверка перед запуском", "Review before launch")}</h2>
              {[
                ...(montage ? [[t("Шаблон монтажа", "Editing template"), selectedStyle ? t(selectedStyle.name, selectedStyle.english ?? selectedStyle.name) : ""]] : []),
                [t("Идея", "Idea"), title],
                [t("Товар", "Product"), products.map(item => item.name).join(", ") || review?.get("product") || t("Не выбран", "None selected")],
                [
                  t("Формат", "Format"),
                  optionLabel(String(review?.get("method") ?? ""), t) + " · " + optionLabel(String(review?.get("platform") ?? ""), t),
                ],
                ...(!recording && narrator ? [[t("Рассказчик", "Narrator"), data.cast_voices.find(v => v.id === narrator)?.name ?? ""]] : []),
                ...(recording ? [[t("Запись спикера","Speaker recording"),recording.name]] : []),
                [t("Настройки", "Settings"), duration + t(" сек · ", " sec · ") + optionLabel(String(review?.get("language") ?? ""), t)],
                [
                  t("Персонажи и голоса", "Characters and voices"),
                  cast.map(r=>(data.avatars.find(a=>a.id===r.character_id)?.name??"")+" · "+(data.cast_voices.find(v=>v.id===r.voice_id)?.name??t("Без реплик","No dialogue"))).join(", ") || t("Не выбраны","None selected"),
                ],
                [t("Фоновая музыка", "Background music"), music ? `${music.track.name} · ${music.start_ms / 1000} ${t("с", "s")} · ${Math.round(music.volume * 100)}%` : t("Без музыки", "No music")],
                ...(selectedPhoto ? [[t("Фотовставка", "Photo cutaway"), selectedPhoto.name]] : []),
                [t("Материалы", "Materials"), materialCount],
              ].map(([k, v]) => (
                <p
                  key={String(k)}
                  className="flex justify-between gap-4 border-b border-line py-2"
                >
                  <span>{String(k)}</span>
                  <strong>{String(v)}</strong>
                </p>
              ))}
              {materialCount > 0 && <details><summary className="cursor-pointer font-bold">{t("Материалы для ролика","Materials for the reel")}</summary>
                <ul className="mt-2 grid max-h-52 gap-1 overflow-auto text-sm"><EditingMaterials styleName={styleName} trackName={music?.track.name} />{attachments.map(file=><li key={file.id}>{file.path??file.name} · v{file.version}</li>)}</ul>
              </details>}
              <p className="text-muted">
                {productAd ? t("Локацию для аватара можно задать в брифе или оставить на выбор модели. HeyGen Video 1 оживит утверждённые кадры.", "Set the avatar’s location in the brief or let the model choose. HeyGen Video 1 animates the approved frames.") : recording ? t("Используем всю запись ведущего. Склейки, титры и графика привязаны к словам.", "The full presenter recording sets the timing for cuts, captions and graphics.") : t("Одна озвучка задаёт таймкоды для титров и графики. После утверждения черновика HeyGen создаст четыре коротких фрагмента ведущего и отдельно синхронизирует губы.", "One narration track sets the timing for captions and graphics. After you approve the preview, HeyGen creates four short presenter clips and lip-syncs each one.")}
              </p>
            </div>
          )}
          {error && <p role="alert">{error}</p>}
          <div className="mt-6 flex flex-wrap justify-between gap-2">
            {step ? (
              <button
                type="button"
                disabled={saving || uploading}
                className={secondaryButton}
                onClick={(event) => {
                  event.preventDefault();
                  setStep(step - 1);
                }}
              >
                {t("← Назад", "← Back")}
              </button>
            ) : (
              <button
                disabled={saving || uploading}
                type="submit"
                value="draft"
                className={secondaryButton}
              >
                {t("Сохранить черновик", "Save draft")}
              </button>
            )}
            <button
              className={primaryButton}
              disabled={saving || uploading}
              type="submit"
            >
              {saving
                ? t("Сохранение…", "Saving…")
                : step === 2
                  ? t("Собрать видео · платная генерация", "Generate video · paid")
                  : t("Продолжить →", "Continue →")}
            </button>
          </div>
        </form>
        <aside className={workPanel + " text-center"}>
          <p className="mb-3 text-xs font-bold tracking-widest text-muted">
            {t("ПРЕВЬЮ КОМПОЗИЦИИ", "COMPOSITION PREVIEW")}
          </p>
          <Cover
            large
            project={data.project}
            duration={duration}
            title={title}
          />
          <p className="mt-2 text-xs text-muted">{t("Обложка-заготовка · 9:16", "Cover template · 9:16")}</p>
        </aside>
      </div>
    </>
  );
}
