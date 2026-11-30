"use client";

import { useRef, useState } from "react";
import { useTranslator, useInterfaceLanguage } from "@/app/interface-language";
import { fieldLabel, secondaryButton } from "@/app/ui-styles";
import { FileDialog } from "../projects/[id]/knowledge/file-preview";
import { uploadMediaVersion } from "../projects/[id]/knowledge/upload-media";
import { animationRequest } from "./animation-actions";
import { ProjectReferencePicker } from "./reference-picker";
import type { Preset } from "./animation-studio";

export type Reference = {
  reference?: string;
  preset?: string;
  analysis?: string;
  name: string;
  url: string;
  video: boolean;
};
export function StyleReference({
  project,
  projectName,
  presets,
  value,
  onChange,
  busy,
  onWorking,
}: {
  project: string;
  projectName: string;
  presets: Preset[];
  value?: Reference;
  onChange: (v?: Reference) => void;
  busy: boolean;
  onWorking: (v: boolean) => void;
}) {
  const t = useTranslator(),
    language = useInterfaceLanguage();
  const [picker, setPicker] = useState<"project" | "preset">();
  const [error, setError] = useState("");
  const [progress, setProgress] = useState("");
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null),
    running = useRef(false);
  async function run(job: () => Promise<void>) {
    if (busy || running.current) return;
    running.current = true;
    onWorking(true);
    setError("");
    try {
      await job();
    } catch (e) {
      setError(
        e instanceof Error
          ? e.message
          : t(
              "Не удалось обработать референс.",
              "Could not process the reference.",
            ),
      );
    } finally {
      running.current = false;
      onWorking(false);
      setProgress("");
    }
  }
  async function analyze(ref: Reference) {
    onChange(ref);
    setProgress(
      t("Codex описывает графику…", "Codex is describing the graphic…"),
    );
    const result = await animationRequest(project, "analyze", {
      reference: ref.reference,
      language,
    });
    if (!result.data) throw new Error(result.error);
    onChange({ ...ref, analysis: result.data.description });
  }
  function upload(files: File[]) {
    void run(async () => {
      const file = files[0];
      if (
        files.length !== 1 ||
        !file ||
        !/\.(png|jpe?g|webp)$/i.test(file.name) ||
        (file.type &&
          !["image/png", "image/jpeg", "image/webp"].includes(file.type))
      )
        throw new Error(
          t(
            "Выберите одно фото PNG, JPEG или WebP.",
            "Choose one PNG, JPEG or WebP photo.",
          ),
        );
      setProgress(
        t("Загружаем фото в проект…", "Uploading photo to the project…"),
      );
      const { node, version } = await uploadMediaVersion(project, null, file);
      await analyze({
        reference: version.id,
        name: node.name,
        video: false,
        url: `/projects/${project}/knowledge/files/${node.id}/${version.version}`,
      });
    });
  }
  return (
    <div className="grid gap-3">
      <span className={fieldLabel}>
        {t("Референс стиля", "Style reference")}
      </span>
      <button
        type="button"
        disabled={busy}
        className={
          "rounded-lg border border-dashed p-4 text-left hover:bg-tint " +
          (over ? "border-accent bg-tint" : "border-line")
        }
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          upload(Array.from(e.dataTransfer.files));
        }}
      >
        {t(
          "Перетащите фото или выберите файл",
          "Drop a photo or choose a file",
        )}{" "}
        <small className="block text-muted">PNG · JPEG · WebP</small>
      </button>
      <input
        ref={input}
        hidden
        type="file"
        accept="image/png,image/jpeg,image/webp"
        aria-label={t("Загрузить фото-референс", "Upload reference photo")}
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          e.target.value = "";
          if (files.length) upload(files);
        }}
      />
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={busy}
          className={secondaryButton}
          onClick={() => setPicker("preset")}
        >
          {t("Из готовых шаблонов", "From starter templates")}
        </button>
        <button
          type="button"
          disabled={busy}
          className={secondaryButton}
          onClick={() => setPicker("project")}
        >
          {t("Из базы знаний проекта", "From project knowledge base")}
        </button>
      </div>
      {value && (
        <div className="flex flex-wrap items-start gap-3 rounded-lg border border-line p-3">
          {value.video ? (
            <video
              muted
              controls
              playsInline
              src={value.url}
              className="max-h-36 max-w-36 rounded"
            />
          ) : (
            // eslint-disable-next-line @next/next/no-img-element -- authenticated project media
            <img
              src={value.url}
              alt={value.name}
              className="max-h-36 max-w-36 rounded object-contain"
            />
          )}
          <div className="min-w-40 flex-1">
            <strong>{value.name}</strong>
            {value.analysis && (
              <p className="mt-2 whitespace-pre-wrap">{value.analysis}</p>
            )}
          </div>
          <button
            type="button"
            className={secondaryButton}
            disabled={busy}
            onClick={() => {
              onChange(undefined);
              setError("");
            }}
          >
            {t("Убрать", "Remove")}
          </button>
        </div>
      )}
      {progress && <p role="status">{progress}</p>}
      {error && <p role="alert">{error}</p>}
      {value?.reference && !value.analysis && !busy && (
        <button
          type="button"
          className={secondaryButton}
          onClick={() => void run(() => analyze(value))}
        >
          {t("Повторить анализ", "Retry analysis")}
        </button>
      )}
      {picker === "project" && (
        <ProjectReferencePicker
          project={project}
          name={projectName}
          onClose={() => setPicker(undefined)}
          onSelect={(n, v) => {
            setPicker(undefined);
            void run(() =>
              analyze({
                reference: v.id,
                name: n.name,
                video: n.kind === "video",
                url: `/projects/${project}/knowledge/files/${n.id}/${v.version}`,
              }),
            );
          }}
        />
      )}
      {picker === "preset" && (
        <FileDialog
          wide
          name={t("Готовые шаблоны", "Starter templates")}
          path={t("Референс стиля", "Style reference")}
          onClose={() => setPicker(undefined)}
        >
          <div className="grid grid-cols-2 gap-4 p-4 md:grid-cols-4">
            {presets.map((p) => (
              <article key={p.slug} className="grid content-start gap-2">
                <video
                  muted
                  controls
                  playsInline
                  preload="metadata"
                  src={`/montage/animations/${p.slug}/preview`}
                  className="aspect-[9/16] max-h-52 w-full rounded bg-black"
                  aria-label={t(p.name, p.english)}
                />
                <strong>{t(p.name, p.english)}</strong>
                <button
                  type="button"
                  className={secondaryButton}
                  onClick={() => {
                    onChange({
                      preset: p.slug,
                      name: t(p.name, p.english),
                      video: true,
                      url: `/montage/animations/${p.slug}/preview`,
                    });
                    setError("");
                    setPicker(undefined);
                  }}
                >
                  {t("Выбрать стиль", "Use this style")}
                </button>
              </article>
            ))}
          </div>
        </FileDialog>
      )}
    </div>
  );
}
