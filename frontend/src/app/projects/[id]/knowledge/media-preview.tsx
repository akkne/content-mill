"use client";
import { useTranslator, useInterfaceLanguage } from "@/app/interface-language";

import { kbDocumentFoot, kbEmpty } from "@/app/ui-styles";
import { useEffect, useState, useTransition } from "react";
import type { KnowledgeNode } from "@/lib/knowledge";
import { FileDialog, MediaBody } from "./file-preview";
import { mediaPreview } from "./media-actions";
import { acceptedMedia, uploadMedia } from "./upload-media";

export function MediaPreview({ project, node, path, onChange, onClose }: {
  project: string; node: KnowledgeNode; path: string; onChange: (node: KnowledgeNode) => void; onClose: () => void;
}) {
  const locale = useInterfaceLanguage();
  const t = useTranslator();
  const [number, setNumber] = useState<number>();
  const [preview, setPreview] = useState<Awaited<ReturnType<typeof mediaPreview>>["data"]>();
  const [error, setError] = useState("");
  const [pending, start] = useTransition();
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    mediaPreview(project, node.id, number).then(result => {
      if (active) { setPreview(result.data); setError(result.error || ""); }
    });
    return () => { active = false; };
  }, [project, node.id, node.revision, number, attempt]);

  const openUrl = preview ? `/files/${node.public_id}/${preview.version.version}` : "";
  return (
    <FileDialog name={node.name} path={path} onClose={onClose}>
      {preview ? (
        <>
          <MediaBody format={preview.version.format} url={preview.url} openUrl={openUrl} name={node.name}
            onError={() => setError(t("Не удалось открыть файл. Обновите ссылку или скачайте оригинал.", "Could not open the file. Refresh the link or download the original."))} />
          <div className={kbDocumentFoot}>
            <label>
              {t("Версия", "Version")}{" "}
              <select
                value={preview.version.version}
                onChange={(event) => {
                  setPreview(undefined);
                  setNumber(Number(event.target.value));
                }}
              >
                {preview.versions.map((v) => (
                  <option key={v.id} value={v.version}>
                    {v.version} · {new Date(v.created_at).toLocaleString(locale)}
                  </option>
                ))}
              </select>
            </label>
            <span>
              {preview.version.format} · {Math.ceil(preview.version.size_bytes / 1024)} {t("КиБ", "KiB")}
            </span>
            <a download={node.name} href={openUrl + "?download"}>
              {t("Скачать", "Download")}
            </a>
            <a href={openUrl} target="_blank" rel="noreferrer">
              {t("Открыть оригинал ↗", "Open original ↗")}
            </a>
          </div>
        </>
      ) : (
        !error && <p className={kbEmpty}>{t("Открываем файл…", "Opening file…")}</p>
      )}
      <div className="grid gap-3 px-[22px] py-4 [&_input]:block [&_input]:max-w-full">
        <label>
          {t("Загрузить новую версию", "Upload new version")}{" "}
          <input
            type="file"
            accept={acceptedMedia}
            disabled={pending}
            onChange={(event) => {
              const file = event.target.files?.[0];
              event.target.value = "";
              if (!file) return;
              start(async () => {
                try {
                  const updated = await uploadMedia(project, node.parent_id, file, node);
                  setNumber(undefined);
                  onChange(updated);
                } catch (e) {
                  setError(e instanceof Error ? e.message : t("Ошибка загрузки", "Upload failed"));
                }
              });
            }}
          />
        </label>
        {node.kind === "audio" && (node.voice_language || node.voice_model) && <p className="text-muted">{[node.voice_language, node.voice_model].filter(Boolean).join(" · ")}</p>}
        {pending && <span role="status">{t("Сохраняем…", "Saving…")}</span>}
        {error && (
          <div role="alert">
            {error} <button onClick={() => setAttempt(attempt + 1)}>{t("Обновить ссылку", "Refresh link")}</button>
          </div>
        )}
      </div>
    </FileDialog>
  );
}
