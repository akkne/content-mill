"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { useInterfaceLanguage, useTranslator } from "@/app/interface-language";
import { field, fieldLabel, primaryButton, workPanel } from "@/app/ui-styles";
import type { Project } from "@/lib/projects";
import { saveSubtitles } from "./actions";

export type SubtitleStyle = { preset: string; color: string; accent: string; finish: "outline" | "shadow" | "depth" };
export type SubtitlePreset = SubtitleStyle & { family: string };
export type StyleFolder = { id: string; name: string; english: string; style: SubtitleStyle; version: number };

function StyleEditor({ presets, folder, project }: { presets: SubtitlePreset[]; folder?: StyleFolder; project: string }) {
  const t = useTranslator();
  const language = useInterfaceLanguage();
  const router = useRouter();
  const [style, setStyle] = useState<SubtitleStyle>(folder?.style ?? presets[0]);
  const [showFonts, setShowFonts] = useState(false);
  const [version, setVersion] = useState(folder?.version ?? 1);
  const [status, setStatus] = useState("");
  const [pending, start] = useTransition();
  function change(next: SubtitleStyle) {
    setStatus("");
    setStyle({ preset: next.preset, color: next.color, accent: next.accent, finish: next.finish });
  }
  const query = new URLSearchParams({ preset: style.preset, color: style.color, accent: style.accent, finish: style.finish, language });
  return <section className={workPanel + " grid max-w-3xl gap-5"}>
    <label className={fieldLabel}>{t("Шрифт", "Font")}
      <select aria-label={t("Шрифт", "Font")} className={field} disabled={pending} value={style.preset}
        onChange={e => change(presets.find(p => p.preset === e.target.value)!)}>
        {presets.map(p => <option key={p.preset} value={p.preset}>{p.family}</option>)}
      </select>
    </label>
    <Image unoptimized width={1080} height={260} className="h-auto w-full rounded-xl"
      src={"/montage/subtitles/preview?" + query} alt={t("Пример субтитров с выделенным словом «бесплатно»", "Subtitle preview with the word ‘free’ highlighted")} />
    <details open={showFonts} onToggle={event => setShowFonts(event.currentTarget.open)}>
      <summary className="cursor-pointer font-bold">{t("Сравнить шрифты", "Compare fonts")} ({presets.length})</summary>
      {showFonts && <div className="mt-3 grid gap-2 sm:grid-cols-2">
        {presets.map(p => <button key={p.preset} type="button" disabled={pending} aria-pressed={p.preset === style.preset}
          onClick={() => change(p)} className="rounded-lg border border-line p-2 text-left aria-pressed:border-accent focus-visible:outline-accent">
          <Image unoptimized width={1080} height={260} alt="" className="w-full rounded"
            src={"/montage/subtitles/preview?" + new URLSearchParams({ preset: p.preset, accent: p.accent, language })} />
          <span className="mt-1 block text-sm font-bold">{p.family}</span>
        </button>)}
      </div>}
    </details>
    <fieldset disabled={pending} className="flex flex-wrap items-end gap-5">
      {(["color", "accent"] as const).map(key => <label key={key} className={fieldLabel}>
        {key === "color" ? t("Основной цвет", "Text color") : t("Цвет акцента", "Highlight color")}
        <input type="color" className="h-10 w-20 cursor-pointer rounded border border-line" value={style[key]}
          onChange={e => change({ ...style, [key]: e.target.value.toUpperCase() })}/>
      </label>)}
      <label className={fieldLabel}>{t("Оформление", "Finish")}
        <select aria-label={t("Оформление", "Finish")} className={field} value={style.finish} onChange={e => change({ ...style, finish: e.target.value as SubtitleStyle["finish"] })}>
          <option value="outline">{t("Обводка", "Outline")}</option>
          <option value="shadow">{t("Тень", "Shadow")}</option>
          <option value="depth">{t("Объём", "Extrusion")}</option>
        </select>
      </label>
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
