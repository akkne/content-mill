"use client";

import { useEffect, useState } from "react";
import { useTranslator } from "@/app/interface-language";
import { primaryButton, secondaryButton } from "@/app/ui-styles";
import type { KnowledgeNode } from "@/lib/knowledge";
import { MediaBody } from "./file-preview";
import { mediaPreview } from "./media-actions";

export function isPreviewable(node?: KnowledgeNode) {
  return node && ["image", "video", "audio"].includes(node.kind);
}

export function QuickLook({
  project,
  node,
  onClose,
  onChoose,
}: {
  project: string;
  node: KnowledgeNode;
  onClose: () => void;
  onChoose?: (version: { id: string; version: number }) => void;
}) {
  const t = useTranslator();
  const [media, setMedia] = useState<{
    url: string;
    version: { id: string; format: string; version: number };
  }>();
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let current = true;
    mediaPreview(project, node.id)
      .then((result) => {
        if (current) {
          setMedia(result.data);
          setFailed(!result.data);
        }
      })
      .catch(() => {
        if (current) setFailed(true);
      });
    return () => {
      current = false;
    };
  }, [project, node.id, node.revision, attempt]);
  return (
    <aside
      aria-label={t("Предпросмотр", "Preview")}
      className="min-w-0 self-start rounded-lg border border-line bg-surface p-3"
    >
      <div className="mb-3 flex items-start justify-between gap-2">
        <h3 className="wrap-anywhere font-semibold">{node.name}</h3>
        <button
          type="button"
          className={secondaryButton}
          aria-label={t("Закрыть предпросмотр", "Close preview")}
          onClick={onClose}
        >
          ×
        </button>
      </div>
      {failed ? (
        <div role="alert">
          {t("Не удалось открыть файл.", "Could not open the file.")}
          <button
            type="button"
            className={secondaryButton}
            onClick={() => {
              setMedia(undefined);
              setFailed(false);
              setAttempt((n) => n + 1);
            }}
          >
            {t("Повторить", "Retry")}
          </button>
        </div>
      ) : media ? (
        <MediaBody
          key={media.url}
          format={media.version.format}
          url={media.url}
          openUrl={`/files/${node.public_id}/${media.version.version}`}
          name={node.name}
          onError={() => setFailed(true)}
        />
      ) : (
        <p role="status">{t("Открываем файл…", "Opening file…")}</p>
      )}
      {onChoose && node.kind !== "audio" && (
        <button
          type="button"
          className={primaryButton + " mt-3"}
          disabled={!media || failed}
          onClick={() => media && onChoose(media.version)}
        >
          {t("Выбрать референс", "Use as reference")}
        </button>
      )}
    </aside>
  );
}
