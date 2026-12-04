"use client";
import { failureCode, videoFailureMessage } from "@/lib/video-failure";
import { optionLabel } from "../video-labels";
import { useTranslator, useInterfaceLanguage } from "@/app/interface-language";

import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";
import {
  field,
  fieldLabel,
  primaryButton,
  secondaryButton,
  workPanel,
} from "@/app/ui-styles";
import { SpeechPanel } from "@/app/knowledge/voices/speech-panel";
import type { ProjectVideo } from "@/lib/videos";
import { EditingMaterials } from "../editing-materials";
import { Cover } from "../cover";
import { badge } from "../video-labels";
import { ProductionFiles } from "./production-files";
import { saveVideo } from "../actions";

export function VideoEditor({
  item,
  project,
  projectId, projectCode, videoCode, fileCodes,
  voices, photos,
}: {
  photos: {id:string;name:string}[];
  voices: {id: string; name: string}[];
  item: ProjectVideo;
  project: string;
  projectId: string;
  projectCode: string; videoCode: string; fileCodes: Record<string,string>;
}) {
  const locale = useInterfaceLanguage();
  const t = useTranslator();
  const router = useRouter();
  const working = item.status === "generating";
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(() => router.refresh(), 1500);
    return () => clearInterval(timer);
  }, [working, router]);
  const recording = item.settings.speaker_source_id;
  const original = item.settings.sources.find(s => recording ? s.id === recording : s.format.startsWith("video/"));
  const originalUrl =
    original && fileCodes[original.node_id] &&
    `/files/${fileCodes[original.node_id]}/${original.version}`;
  const production = item.settings.production;
  const productModel = item.settings.product_video_model === "heygen-video-1" ? "HeyGen Video 1" : "Veo 3.1 Fast";
  const files = production?.files ?? {};
  const fileUrl = (node: string) => fileCodes[node] ? `/files/${fileCodes[node]}/1` : undefined;
  const final = files["final.mp4"];
  const editDraft = files["edit-draft.mp4"];
  const mediaUrl = final ? fileUrl(final.node) : editDraft ? fileUrl(editDraft.node) : originalUrl;
  const photoIssue = production?.stage === "reference_photo_replace" ? production.photo_issue : undefined;
  const approval = production?.stage === "reference_approve";
  const stages: Record<string, string> = {
    narration: t("Озвучка всего сценария", "Recording the full script"),
    collect_narration: t("Получение озвучки", "Retrieving narration"),
    narration_timing: t("Таймкоды озвучки · Codex", "Narration timestamps · Codex"),
    script: t("Подготовка сценария", "Script preparation"),
    reel_source: t("Распознавание исходной записи","Transcribing recording"),
    reel_select: t("Выбор отрывка · GPT","Selecting a short · GPT"),
    reel_captions: t("Субтитры · локальный Whisper","Captions · local Whisper"),
    reel_plan: t("План иллюстраций · GPT","Illustration plan · GPT"),
    reel_motion_score: t("Рисунок и ключевые кадры · GPT","Artwork and keyframes · GPT"),
    reel_motion_render: item.settings.short_shots ? t("Анимация на белом фоне", "Rendering white cutaway") : t("Рендер прозрачной анимации","Rendering transparent animation"),
    overlay_design: t("Подготовка иллюстрации · GPT","Preparing illustration · GPT"),
    collect_overlay_design: t("Проверка макета","Checking the design"),
    overlay_animate: t("Анимация иллюстрации · GPT","Animating illustration · GPT"),
    collect_overlay_animation: t("Подготовка прозрачного слоя","Preparing the transparent overlay"),
    reel_export: t("Сборка слоёв · OpenMotion","Assembling layers · OpenMotion"),
    reference_source: t("Разметка полной записи ведущего", "Timestamping the full presenter recording"),
    reference_photo_search: t("Подбор фотографий и проверка кадра с титрами", "Finding photos and checking their captioned framing"),
    reference_plan: t("Монтажный план по словам", "Planning cuts against the words"),
    reference_office: t("Фотография ведущего · Nano Banana", "Presenter photo · Nano Banana"),
    collect_office: t("Получение фотографии ведущего", "Retrieving the presenter photo"),
    reference_draft: t("Сборка черновика", "Rendering the draft"),
    precision: t("Синхронизация губ готового клипа", "Lip-syncing the generated clip"),
    collect_precision: t("Получение клипа с синхронизацией губ", "Retrieving the lip-synced clip"),
    reference_precision: t("Синхронизация губ ведущего · HeyGen Precision", "Presenter lip sync · HeyGen Precision"),
    ugc_plan: t("Раскадровка рекламы", "Planning the product ad"),
    ugc_frame: t("Стартовый кадр", "Creating the opening frame"),
    ugc_collect_frame: t("Получение стартового кадра", "Retrieving the opening frame"),
    ugc_video: t(`Сцена товара · ${productModel}`, `Product shot · ${productModel}`),
    ugc_collect_video: t(`Получение сцены · ${productModel}`, `Retrieving shot · ${productModel}`),
    ugc_sync: t("Синхронизация губ · HeyGen", "Lip sync · HeyGen"),
    ugc_collect_sync: t("Получение синхронизации губ", "Retrieving the lip-synced shot"),
    reference_presenter: t("Четыре появления ведущего", "Generating four presenter appearances"),
    reference_final: t("Финальный монтаж", "Rendering the final edit"),
    reference_analysis: t("Анализ визуальных референсов", "Analyzing visual references"),
    storyboard: t("Раскадровка и промпты", "Storyboard and prompts"),
    frame: t("Стартовый кадр · Nano Banana 2.1", "First frame · Nano Banana 2.1"),
    collect_frame: t("Получение кадра · Nano Banana", "Retrieving frame · Nano Banana"),
    submit: t("Запуск HeyGen Video 1", "Submitting to HeyGen Video 1"),
    collect: production?.clip_model === "heygen-video-1"
      ? t("Получение клипа · HeyGen Video 1", "Retrieving clip · HeyGen Video 1")
      : production?.clip_model === "kling/v2.6"
      ? t("Получение клипа · Kling 2.6", "Retrieving clip · Kling 2.6")
      : t("Получение клипа · Veo Fast", "Retrieving clip · Veo Fast"),
    speech: t("Озвучка реплики","Synthesizing dialogue"),
    collect_speech: t("Ожидание реплики","Waiting for speech"),
    mix_speech: t("Подготовка дорожки сцены","Preparing scene audio"),
    sync: t("Ведущий · HeyGen Avatar 6 Turbo","Presenter · HeyGen Avatar 6 Turbo"),
    collect_sync: t("Получение видео ведущего","Retrieving the presenter video"),
    dub: t("Сборка озвученной сцены","Assembling dubbed scene"),
    edit: t("Монтажный лист · Codex", "Edit decisions · Codex"),
    render: t("Рендер MP4", "Rendering MP4"),
    done: t("Готово", "Complete"),
  };
  const failure = production?.failure;
  const reason = failure?.reason ?? production?.error ?? "stage_failed";
  const stoppedStage = failure?.stage ?? production?.stage ?? "";
  const resumeStage = production?.stage ?? "";
  const referenceOrder = ["reference_presenter", "reference_precision"].includes(resumeStage);
  const polling = (resumeStage.startsWith("collect") || resumeStage.startsWith("ugc_collect_") || referenceOrder) && !!production?.operation;
  const newOrder = ["ugc_frame", "ugc_video", "ugc_sync", "reference_office", "narration", "frame", "submit", "sync", "precision", "speech"].includes(resumeStage);
  const sceneStage = ["frame", "collect_frame", "submit", "collect", "speech", "collect_speech", "sync", "collect_sync", "mix_speech", "dub"].includes(stoppedStage);
  const uncertainOrder = (referenceOrder && reason === "lipsync_failed") || ["ugc_frame", "ugc_video", "ugc_sync", "reference_presenter", "reference_precision", "reference_office", "precision", "narration", "frame", "submit", "sync"].includes(resumeStage) && !production?.operation && stoppedStage === resumeStage && ["order_unconfirmed", "network", "timeout"].includes(reason);
  const failed = item.status === "failed";
  const stopped = item.status === "stopped";
  const draft = item.status === "draft";
  const [tab, setTab] = useState("publication");
  const [confirm, setConfirm] = useState(false);
  const [notice, setNotice] = useState("");
  const needsVoice = draft && item.settings.narration_first && !item.settings.narrator;
  const needsPortrait = (item.settings.edit_profile === "edit" || !item.settings.production) && !recording && !item.settings.presenter_photo_id;
  const [portrait, setPortrait] = useState("");
  const [voice, setVoice] = useState("");
  const [script, setScript] = useState(item.script);
  const [caption, setCaption] = useState(item.caption);
  const [date, setDate] = useState("");
  const [pending, start] = useTransition();
  function act(action: string, value = "") {
    const data = new FormData();
    data.set("action", action);
    data.set("value", value);
    start(async () => {
      const message = await saveVideo(projectId, item.id, data);
      setNotice(message || t("Сохранено", "Saved"));
    });
  }
  return (
    <div className="grid gap-6 md:grid-cols-[minmax(200px,320px)_1fr]">
      <aside className="space-y-3">
        {mediaUrl ? (
          <video
            className="w-full rounded-xl"
            controls
            playsInline
            src={mediaUrl}
          />
        ) : (
          <Cover
            large
            title={item.title}
            duration={item.settings.duration}
            project={project}
          />
        )}
        <p className="text-center text-xs text-muted">
          {final ? t("Готовое видео", "Final video") : editDraft ? t("Монтажный черновик", "Edit preview") : originalUrl
            ? t("Ваши исходные кадры", "Your source footage")
            : t("Превью обложки · видео не сгенерировано", "Cover preview · video has yet to be generated")}
        </p>
        <div className="flex flex-wrap justify-center gap-2">
          <a
            className={secondaryButton}
            download={t("Сценарий.txt", "Script.txt")}
            href={
              "data:text/plain;charset=utf-8," + encodeURIComponent(item.script)
            }
          >
            {t("Скачать сценарий", "Download script")}
          </a>
          <a
            className={secondaryButton}
            href={files["scene-01.png"] ? fileUrl(files["scene-01.png"].node) : `/projects/${projectCode}/videos/${videoCode}/cover`}
            download
          >
            {t("Скачать обложку", "Download cover")}
          </a>
          {files["narration.wav"] && <a className={secondaryButton} href={fileUrl(files["narration.wav"].node)} download="narration.wav">{t("Скачать озвучку", "Download narration")}</a>}
          {(item.settings.narration_first || item.settings.edit_profile) && files["transcript.json"] && <a className={secondaryButton} href={fileUrl(files["transcript.json"].node)} download="transcript.json">{t("Скачать таймкоды", "Download timestamps")}</a>}
          {final && <a className={primaryButton} href={fileUrl(final.node)} download="final.mp4">{t("Открыть готовый MP4", "Open final MP4")}</a>}
          {originalUrl && (
            <a
              className={secondaryButton}
              href={originalUrl}
              download={original?.name}
            >
              {t("Исходное видео", "Source video")}
            </a>
          )}
          <button
            disabled={pending}
            className={secondaryButton}
            onClick={() => act("duplicate")}
          >
            {t("Другой вариант", "Another version")}
          </button>
          <button disabled={working} className={secondaryButton} onClick={() => setConfirm(true)}>
            {t("Удалить", "Delete")}
          </button>
        </div>
        {confirm && (
          <div className={workPanel}>
            <p>{t("Удалить ролик «", "Delete video «")}{item.title}»?</p>
            <button
              disabled={pending}
              className={secondaryButton}
              onClick={() => act("delete")}
            >
              {t("Удалить ролик", "Delete video")}
            </button>{" "}
            <button onClick={() => setConfirm(false)}>{t("Отмена", "Cancel")}</button>
          </div>
        )}
      </aside>
      <section className="min-w-0 space-y-4">
        <span className="inline-block rounded-full bg-selected px-3 py-1 font-bold text-selected-ink">
          {badge(t)[item.status]}
        </span>
        {!draft && !working && !failed && !stopped && (
          <div className="flex flex-wrap gap-2">
            {Object.entries({ publication: t("Публикация", "Publication"), script: t("Сценарий", "Script"), log: t("Журнал", "Log") }).map(([key, label]) => (
              <button
                aria-pressed={tab === key}
                key={key}
                className={
                  secondaryButton +
                  " aria-pressed:bg-selected aria-pressed:text-selected-ink"
                }
                onClick={() => {
                  setTab(key);
                  setNotice("");
                }}
              >
                {label}
              </button>
            ))}
          </div>
        )}
        {working || failed || stopped ? (
          <div className={workPanel}>
            <h2 className="text-xl font-bold">{production ? (stages[failed ? stoppedStage : production.stage] ?? badge(t)[item.status]) : badge(t)[item.status]}</h2>
            <progress
              aria-label={t("Сборка видео", "Video assembly")}
              className="my-3 w-full"
              value={item.progress}
              max={100}
            />
            <p>{item.progress}%</p>
            {working && <button type="button" className={secondaryButton + " my-3"} disabled={pending || production?.stop_requested}
              onClick={() => act("stop")}>{production?.stop_requested
                ? t("Останавливаем после текущей операции…", "Stopping after the current operation…")
                : t("Остановить генерацию видео", "Stop video generation")}</button>}
            {failed && <div role="alert" className="my-3 grid gap-2 border-l-2 border-current pl-3">
              {sceneStage && typeof production?.index === "number" && <p className="text-sm font-semibold">
                {t("Сцена", "Scene")} {production.index + 1} / {Math.ceil(item.settings.duration / (item.settings.short_shots ? 4 : 8))}
                {["speech", "collect_speech"].includes(stoppedStage) && typeof production.line === "number" && ` · ${t("Реплика", "Line")} ${production.line + 1}`}
              </p>}
              <p>{polling && ["submit", "frame"].includes(stoppedStage)
                ? t("Номер заказа восстановлен. Можно получить результат.", "The order ID has been recovered. You can retrieve the result.")
                : videoFailureMessage(t, uncertainOrder ? "order_unconfirmed" : reason)}</p>
              <p className="text-sm text-muted">{t("Код", "Code")} · {failure ? failureCode(failure) : reason}</p>
              <p className="text-sm">{polling
                ? t("Повтор проверит результат по сохранённому номеру заказа.", "Retry checks the existing order for its result.")
                : uncertainOrder && resumeStage === "sync" ? t("Проверьте заказ в кабинете HeyGen перед повторной отправкой.", "Check the order in your HeyGen account before resubmitting.")
                : uncertainOrder ? t("Сверьте заказ в истории провайдера перед повторной отправкой. Создание ещё одного заказа может привести к повторной оплате.", "Check your provider order history before resubmitting. Creating another order may incur a second charge.")
                : newOrder ? t("Повтор отправит новый заказ для этой сцены. Провайдер может списать средства.", "Retry submits a new order for this scene. The provider may charge for it.")
                : ["script", "edit", "storyboard", "reference_analysis"].includes(resumeStage) ? t("Повтор продолжит этап подготовки. Новый вызов модели расходует квоту.", "Retry resumes preparation. A new model call uses quota.")
                : t("Повтор возобновит обработку с сохранённого этапа.", "Retry resumes processing from the saved stage.")}</p>
            </div>}
            {(failed || stopped) && <button disabled={pending} className={secondaryButton + " my-3"}
              onClick={() => act("assemble", uncertainOrder ? "new_order" : "")}>{!stopped && uncertainOrder
                ? t("Создать новый платный заказ", "Create a new paid order")
                : !stopped && polling ? t("Получить результат заказа", "Retrieve order result") : t("Повторить этап", "Retry stage")}</button>}
            <ol className="list-inside list-decimal space-y-2">
              {item.journal.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ol>
          </div>
        ) : photoIssue ? (
          <form key={photoIssue.id} className={workPanel + " grid gap-3"} onSubmit={event => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            act("replace_photo", JSON.stringify({id:photoIssue.id,subject:form.get("subject"),query:form.get("query"),era:form.get("era") || null,place:form.get("place") || null,image_type:form.get("image_type")}));
          }}>
            <h2 className="text-xl font-bold">{t("Нужна замена фотографии", "Replace this photo request")} · {t("Сцена", "Scene")} {photoIssue.scene + 1}</h2>
            <p>«{photoIssue.brief.cue}» · {((photoIssue.end_frame-photoIssue.start_frame)/30).toFixed(2)} {t("с", "s")}</p>
            <p>{t("Подтверждённого подходящего кадра пока нет. Уточните объект или выберите иллюстрацию.", "No suitable verified image was found. Refine the subject or choose an illustration.")}</p>
            {photoIssue.reasons.map((reason,i)=><p key={i} className="text-sm text-muted">{reason}</p>)}
            {([["subject",t("Объект", "Subject")],["era",t("Эпоха", "Era")],["place",t("Место", "Place")],["query",t("Поисковый запрос", "Search query")]] as const).map(([key,label])=>
              <label key={key} className={fieldLabel}>{label}<input className={field} name={key} defaultValue={photoIssue.brief[key] ?? ""} required={key==="subject" || key==="query"} maxLength={110}/></label>)}
            <label className={fieldLabel}>{t("Тип изображения", "Image type")}
              <select className={field} name="image_type" defaultValue={photoIssue.brief.image_type}>
                <option value="documentary">{t("Документальное", "Documentary")}</option>
                <option value="illustrative">{t("Иллюстративное", "Illustrative")}</option>
              </select>
            </label>
            <button className={primaryButton} disabled={pending}>{t("Подобрать замену", "Find a replacement")}</button>
          </form>
        ) : approval ? (
          <div className={workPanel + " grid gap-4"}>
            <h2 className="text-xl font-bold">{t("Проверка монтажного черновика", "Review your edit preview")}</h2>
            {production?.location && <p><strong>{t("Место съёмки", "Filming location")}</strong> · {production.location}</p>}
            <p>{item.settings.montage_slug === "product-ugc" ? t(`Проверьте локацию, товары и титры. После утверждения ${productModel} создаст видеосцены, а HeyGen Precision синхронизирует губы в кадрах с речью.`, `Review the setting, products and captions. Approval starts ${productModel} generation and HeyGen Precision lip sync for visible speech.`) : t("Проверьте ритм, цифры и субтитры в плеере. Для каждого из четырёх фрагментов оплачиваются генерация ведущего и отдельная синхронизация губ по озвучке.", "Check the pacing, numbers and captions in the player. Each of the four clips has two billable steps: presenter generation and lip sync against the narration.")}</p>
            <button className={primaryButton} disabled={pending} onClick={() => act("assemble")}>
              {item.settings.montage_slug === "product-ugc" ? t("Утвердить и сгенерировать рекламу · платно", "Approve and generate ad · paid") : t("Утвердить и заказать ведущего · платно", "Approve and order presenter clips · paid")}
            </button>
          </div>
        ) : draft || tab === "script" ? (
          <div className={workPanel + " grid gap-4"}>
            <h2 className="text-xl font-bold">
              {draft ? t("Черновик готов к работе", "Draft ready") : t("Сценарий ролика", "Video script")}
            </h2>
            {draft && production?.narration_measurement && <p role="status">
              {t("Длительность озвучки", "Recorded narration")} · {(production.narration_measurement.recorded_ms / 1000).toLocaleString(locale)} {t("с", "s")} / {item.settings.duration} {t("с", "s")}.
              {" "}{t("Для выбранной длительности скорректируйте текст примерно до", "For the requested duration, adjust the script to about")} {production.narration_measurement.target_words} {t("слов.", "words.")}
            </p>}
            {draft && recording ? <p>{item.settings.edit_profile ? t("Монтаж будет построен по всей речи ведущего.", "The edit will follow the entire presenter recording.") : t("При сборке GPT выберет отрывок из записи. Здесь появится расшифровка выбранной речи.", "During assembly, GPT selects a short from the recording. Its transcript will appear here.")}</p> : <label className={fieldLabel}>
              {recording ? t("Расшифровка", "Transcript") : t("Сценарий", "Script")}
              <textarea
                className={field}
                rows={9}
                readOnly={!draft && !!production}
                value={draft ? script : item.script}
                maxLength={6000}
                onChange={(e) => setScript(e.target.value)}
              />
            </label>}
            {draft && needsPortrait && <label className={fieldLabel}>{t("Портрет ведущего", "Presenter portrait")}
              <select className={field} value={portrait} onChange={e => setPortrait(e.target.value)}><option value="">{t("Выберите фото", "Choose a photo")}</option>{photos.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
            </label>}
            {needsVoice && <label className={fieldLabel}>
              {t("Голос рассказчика", "Narrator voice")}
              <select className={field} value={voice} onChange={e => setVoice(e.target.value)}>
                <option value="">{t("Выбрать голос проекта", "Choose a project voice")}</option>
                {voices.map(v => <option key={v.id} value={v.id}>{v.name}</option>)}
              </select>
              {!voices.length && t("Добавьте голос в проект в личной библиотеке голосов.", "Add a voice to the project from your voice library.")}
            </label>}
            <div className="flex flex-wrap gap-2">
              {!recording && <button
                className={secondaryButton}
                disabled={pending || (!draft && !!production)}
                onClick={() => act("script", script)}
              >
                {t("Сохранить сценарий", "Save script")}
              </button>}
              {draft && (
                <button
                  className={primaryButton}
                  disabled={pending || script !== item.script || !!(needsVoice && !voice) || (needsPortrait && !portrait)}
                  onClick={() => act("assemble", needsPortrait ? JSON.stringify({portrait,voice}) : voice)}
                >
                  {t("Собрать видео · платная генерация", "Generate video · paid")}
                </button>
              )}
            </div>
            {item.settings.library_voice_id && (
              <details>
                <summary className="cursor-pointer font-semibold">
                  {t("Озвучить сценарий ·", "Narrate script ·")} {item.settings.voice}
                </summary>
                <SpeechPanel
                  voice={item.settings.library_voice_id}
                  initialText={item.script}
                />
              </details>
            )}
          </div>
        ) : tab === "log" ? (
          <div className={workPanel}>
            <h2 className="mb-3 text-xl font-bold">
              {t("Монтажный лист", "Edit plan")}
            </h2>
            <ol className="list-inside list-decimal space-y-2">
              {item.journal.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ol>
          </div>
        ) : (
          <div className={workPanel + " grid gap-4"}>
            <h2 className="text-xl font-bold">{t("Куда публикуем", "Publishing destination")}</h2>
            <label className={fieldLabel}>
              {t("Подпись к публикации", "Post caption")}
              <textarea
                className={field}
                rows={5}
                maxLength={3000}
                value={caption}
                onChange={(e) => setCaption(e.target.value)}
              />
            </label>
            <div>
              <button
                disabled={pending}
                className={secondaryButton}
                onClick={() => act("caption", caption)}
              >
                {t("Сохранить подпись", "Save caption")}
              </button>
            </div>
            <p className="text-muted">
              {t("Демо-публикация в", "Demo post for")} {optionLabel(item.settings.platform, t)} {t("сохраняется в проекте без отправки в соцсеть.", "is saved in the project without posting to social media.")}
            </p>
            {item.status !== "published" && (
              <div className="flex flex-wrap items-end gap-2">
                <button
                  disabled={pending}
                  className={primaryButton}
                  onClick={() => act("publish")}
                >
                  {t("Опубликовать сейчас", "Publish now")}
                </button>
                <label className={fieldLabel}>
                  {t("Дата и время", "Date and time")}
                  <input
                    className={field}
                    type="datetime-local"
                    value={date}
                    onChange={(e) => setDate(e.target.value)}
                  />
                </label>
                <button
                  disabled={pending || !date}
                  className={secondaryButton}
                  onClick={() => act("schedule", new Date(date).toISOString())}
                >
                  {t("Запланировать", "Schedule")}
                </button>
              </div>
            )}
            <h3 className="font-bold">{t("Публикации", "Posts")}</h3>
            <p>
              {item.settings.publication
                ? badge(t)[item.status] +
                  " · " +
                  new Date(item.settings.publication).toLocaleString(locale)
                : t("Здесь появятся запланированные и опубликованные записи.", "Scheduled and published posts will appear here.")}
            </p>
          </div>
        )}
        {Object.keys(files).length > 0 && <ProductionFiles codes={fileCodes} project={projectId} files={files} />}
        {(item.settings.montage_title || item.settings.music || item.settings.sources.length > 0) && (
          <div className={workPanel}>
            <h3 className="mb-2 font-bold">{t("Материалы базы знаний", "Knowledge base materials")}</h3>
            <ul className="grid gap-1">
              <EditingMaterials styleName={item.settings.montage_title && t(item.settings.montage_title, item.settings.montage_english_title ?? item.settings.montage_title)} trackName={item.settings.music?.name} />
              {item.settings.sources.map((s) => (
                <li key={s.id}>{s.name} · v{s.version}</li>
              ))}
            </ul>
          </div>
        )}
        <p role="status">{pending ? t("Сохранение…", "Saving…") : notice}</p>
      </section>
    </div>
  );
}
