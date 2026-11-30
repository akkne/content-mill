"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { useTranslator } from "@/app/interface-language";
import { field, fieldLabel, primaryButton, secondaryButton, workPanel } from "@/app/ui-styles";
import { installMontage } from "./actions";

export type Template = {
  slug: string; title: string; english_title: string;
  description: string; english_description: string;
  samples: { slug: string; title: string; english: string }[];
  documents: { name: string; text: string }[];
};
type Installed = { public_id: string; id: string; slug: string };

export function Catalog({ projectCode, templates, projects, selected, installed }: {
  projectCode: string; templates: Template[]; projects: { public_id: string; id: string; name: string }[]; selected: string; installed: Installed[];
}) {
  const t = useTranslator();
  const router = useRouter();
  const [sampleByTemplate, setSample] = useState<Record<string, string>>({});
  const [pending, start] = useTransition();
  const [error, setError] = useState("");
  return (
    <div className="grid gap-5">
      {projects.length > 0 && <label className={fieldLabel + " max-w-sm"}>
        {t("Проект", "Project")}
        <select className={field} value={projectCode} disabled={pending}
          onChange={event => {
            const id = event.target.value;
            setError("");
            start(() => router.replace("/montage?project=" + encodeURIComponent(id)));
          }}>
          {projects.map(p => <option key={p.id} value={p.public_id}>{p.name}</option>)}
        </select>
      </label>}
      {templates.map(template => {
        const folder = installed.find(item => item.slug === template.slug);
        const title = t(template.title, template.english_title);
        const sample = sampleByTemplate[template.slug] ?? "";
        return <article key={template.slug} className={workPanel + " grid items-start gap-6 sm:grid-cols-[minmax(160px,240px)_1fr]"}>
          <video className="aspect-[9/16] w-full max-w-60 rounded-xl bg-black" controls loop muted={template.slug !== "focus"} playsInline preload="metadata"
            aria-label={t("Предпросмотр монтажа", "Editing preview") + " · " + title}
            src={`/montage/${template.slug}/preview${sample ? "?sample=" + encodeURIComponent(sample) : ""}`} />
          <div className="grid gap-4">
            <h2 className="text-2xl font-bold">{title}</h2>
            <p className="text-muted">{t(template.description, template.english_description)}</p>
            {template.samples.length > 0 && <label className={fieldLabel + " max-w-sm"}>
              {t("Посмотреть в плеере", "Show in player")}
              <select className={field} value={sample}
                onChange={event => setSample({ ...sampleByTemplate, [template.slug]: event.target.value })}>
                <option value="">{t("Весь выпуск", "Full edit")}</option>
                {template.samples.map(item => <option key={item.slug} value={item.slug}>
                  {t(item.slug === "zoom" ? "Быстрый наезд" : item.title, item.english)}
                </option>)}
              </select>
            </label>}
            <div className="flex flex-wrap items-center gap-3">
              {folder ? <>
                <Link className={primaryButton} href={`/projects/${projectCode}/videos/new?montage=${folder.public_id}`}>{t("Создать ролик", "Create video")}</Link>
                <Link className={secondaryButton} href={`/projects/${projectCode}/knowledge?folder=${folder.public_id}`}>{t("Открыть папку монтажа", "Open project folder")}</Link>
              </> : selected ? <button className={primaryButton} disabled={pending}
                onClick={() => start(async () => setError(await installMontage(selected, template.slug)))}>
                {pending ? t("Добавляем…", "Adding…") : t("Добавить в проект", "Add to project")}
              </button> : <Link href="/projects" className={primaryButton}>{t("Создать проект", "Create a project")}</Link>}
            </div>
            <details className="border-t border-line pt-3">
              <summary className="cursor-pointer font-bold">{t("Монтажные промпты", "Editing prompts")} ({template.documents.length})</summary>
              {template.documents.map(doc => <details key={doc.name} className="ml-4 mt-3">
                <summary className="cursor-pointer">{doc.name}</summary>
                <div className="my-3 max-h-80 overflow-y-auto whitespace-pre-wrap text-sm">{doc.text}</div>
              </details>)}
            </details>
          </div>
        </article>;
      })}
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
