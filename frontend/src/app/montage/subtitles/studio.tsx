"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { useInterfaceLanguage, useTranslator } from "@/app/interface-language";
import { field, fieldLabel, primaryButton, workPanel } from "@/app/ui-styles";
import type { Project } from "@/lib/projects";
import { ColorPicker } from "./color-picker";
import { LivePreview } from "./live-preview";
import { saveSubtitles } from "./actions";
import { Appearance } from "./appearance";
import { presetStyle, type SubtitlePreset, type SubtitleStyle } from "./style";
export type { SubtitlePreset, SubtitleStyle } from "./style";

export type StyleFolder = { id: string; name: string; english: string; style: SubtitleStyle; version: number };

function StyleEditor({ presets, folder, project }: { presets: SubtitlePreset[]; folder?: StyleFolder; project: string }) {
  const t = useTranslator();
  const language = useInterfaceLanguage();
  const router = useRouter();
  const [style, setStyle] = useState<SubtitleStyle>(folder?.style ?? presetStyle(presets[0]));
  const [showFonts, setShowFonts] = useState(false);
  const [frame, setFrame] = useState(false);
  const [version, setVersion] = useState(folder?.version ?? 1);
  const [status, setStatus] = useState("");
  const [pending, start] = useTransition();
  function change(next: SubtitleStyle) {
    setStatus("");
    setStyle(next);
  }
  return <section className={workPanel + " grid items-start gap-6 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]"}>
    <div className="grid min-w-0 gap-4 lg:sticky lg:top-4">
      <label className={fieldLabel}>{t("Шрифт", "Font")}
        <select aria-label={t("Шрифт", "Font")} className={field} disabled={pending} value={style.preset}
          onChange={e => change({ ...style, preset: e.target.value })}>
          {presets.map(p => <option key={p.preset} value={p.preset}>{p.family}</option>)}
        </select>
      </label>
      <div className="flex gap-2" role="group" aria-label={t("Вид предпросмотра", "Preview view")}>
        {[false,true].map(full => <button type="button" key={String(full)} aria-pressed={frame === full}
          className="rounded border border-line px-3 py-1 text-sm font-bold aria-pressed:border-accent aria-pressed:text-accent" onClick={() => setFrame(full)}>
          {full ? t("Кадр 9:16", "9:16 frame") : t("Текст крупно", "Text detail")}
        </button>)}
      </div>
      <LivePreview style={style} frame={frame}/>
      <details open={showFonts} onToggle={event => setShowFonts(event.currentTarget.open)}>
        <summary className="cursor-pointer font-bold">{t("Сравнить шрифты", "Compare fonts")} ({presets.length})</summary>
        {showFonts && <div className="mt-3 grid gap-2 sm:grid-cols-2">
          {presets.map(p => <button key={p.preset} type="button" disabled={pending} aria-pressed={p.preset === style.preset}
            onClick={() => change(presetStyle(p))} className="rounded-lg border border-line p-2 text-left aria-pressed:border-accent focus-visible:outline-accent">
            <Image unoptimized width={1080} height={260} alt="" className="w-full rounded"
              src={"/montage/subtitles/preview?" + new URLSearchParams({ preset: p.preset, accent: p.accent, language })} />
            <span className="mt-1 block text-sm font-bold">{p.family}</span>
          </button>)}
        </div>}
      </details>
    </div>
    <div className="grid min-w-0 gap-4">
      <fieldset disabled={pending} className="relative flex flex-wrap items-end gap-5">
        <ColorPicker label={t("Основной цвет", "Text color")} value={style.color} onChange={color => change({ ...style, color })}/>
        <ColorPicker label={t("Цвет акцента", "Highlight color")} value={style.accent} onChange={accent => change({ ...style, accent })}/>
        <label className={fieldLabel}>{t("Оформление", "Finish")}
          <select aria-label={t("Оформление", "Finish")} className={field} value={style.finish} onChange={e => change({ ...style, finish: e.target.value as SubtitleStyle["finish"] })}>
            <option value="outline">{t("Обводка", "Outline")}</option>
            <option value="shadow">{t("Тень", "Shadow")}</option>
            <option value="depth">{t("Объём", "Extrusion")}</option>
          </select>
        </label>
      </fieldset>
      <fieldset disabled={pending} className="grid min-w-0 gap-4">
        <Appearance style={style} update={patch => { change({ ...style, ...patch }); if (patch.placement) setFrame(true); }}/>
      </fieldset>
      {folder && <button className={primaryButton + " justify-self-start"} disabled={pending} onClick={() => start(async () => {
        const result = await saveSubtitles(project, folder.id, style, version);
        if (result.version) {
          setVersion(result.version);
          setStatus("saved");
        } else {
          setStatus(result.status === 409 ? "conflict" : "error");
          if (result.status === 409) router.refresh();
        }
      })}>{pending ? t("Сохраняем…", "Saving…") : t("Сохранить для стиля", "Save for this style")}</button>}
      {status && <p role="status">{status === "saved" ? t("Субтитры сохранены для следующих роликов.", "Subtitles saved for future videos.")
        : status === "conflict" ? t("Настройки изменились в другом окне.", "The settings changed in another window.")
        : t("Не удалось сохранить субтитры.", "Could not save subtitles.")}</p>}
      {status === "conflict" && folder && <button className="justify-self-start font-bold text-accent underline"
        disabled={pending || version === folder.version} onClick={() => { change(folder.style); setVersion(folder.version); }}>
        {t("Загрузить сохранённые настройки", "Load saved settings")}
      </button>}
    </div>
  </section>;
}

export function SubtitleStudio({ projects, project, folders, presets }: { projects: Project[]; project?: Project; folders: StyleFolder[]; presets: SubtitlePreset[] }) {
  const t = useTranslator();
  const router = useRouter();
  const [folderId, selectFolder] = useState(folders[0]?.id ?? "");
  const folder = folders.find(f => f.id === folderId);
  return <div className="grid gap-5">
    <div className="flex flex-wrap gap-4">
      {project && <label className={fieldLabel}>{t("Проект", "Project")}
        <select aria-label={t("Проект", "Project")} className={field} value={project.public_id} onChange={e => router.push("/montage?tab=subtitles&project=" + encodeURIComponent(e.target.value))}>
          {projects.map(p => <option key={p.id} value={p.public_id}>{p.name}</option>)}
        </select>
      </label>}
      {folder && <label className={fieldLabel}>{t("Стиль монтажа", "Editing style")}
        <select aria-label={t("Стиль монтажа", "Editing style")} className={field} value={folder.id} onChange={e => selectFolder(e.target.value)}>
          {folders.map(f => <option key={f.id} value={f.id}>{t(f.name, f.english || f.name)}</option>)}
        </select>
      </label>}
    </div>
    {!folder && <Link className="font-bold text-accent underline" href={project ? "/montage?project=" + project.public_id : "/projects"}>
      {project ? t("Добавьте стиль монтажа в проект, чтобы сохранить субтитры.", "Add an editing style to your project to save subtitles.") : t("Создайте проект, чтобы сохранить субтитры.", "Create a project to save subtitles.")}
    </Link>}
    <StyleEditor key={folder?.id} project={project?.id ?? ""} folder={folder} presets={presets}/>
  </div>;
}
