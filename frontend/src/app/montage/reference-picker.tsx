"use client";

import { useEffect, useState } from "react";
import { useTranslator } from "@/app/interface-language";
import { field, secondaryButton } from "@/app/ui-styles";
import type { KnowledgeNode } from "@/lib/knowledge";
import { FileDialog } from "../projects/[id]/knowledge/file-preview";
import {
  isPreviewable,
  QuickLook,
} from "../projects/[id]/knowledge/quick-look";
import { referenceTree } from "./animation-actions";

export function ProjectReferencePicker({
  project,
  name,
  onClose,
  onSelect,
}: {
  project: string;
  name: string;
  onClose: () => void;
  onSelect: (
    node: KnowledgeNode,
    version: { id: string; version: number },
  ) => void;
}) {
  const t = useTranslator();
  const [nodes, setNodes] = useState<KnowledgeNode[]>();
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [folder, setFolder] = useState<string | null>(null);
  const [selected, setSelected] = useState<KnowledgeNode>();
  const [show, setShow] = useState(true);
  const [query, setQuery] = useState("");
  useEffect(() => {
    let active = true;
    referenceTree(project)
      .then((items) => {
        if (active) setNodes(items);
      })
      .catch(() => {
        if (active) setFailed(true);
      });
    return () => {
      active = false;
    };
  }, [project, attempt]);
  function enter(id: string | null) {
    setFolder(id);
    setSelected(undefined);
    setQuery("");
  }
  const byId = new Map(nodes?.map((n) => [n.id, n]));
  const crumbs: KnowledgeNode[] = [];
  let parent = folder ? byId.get(folder) : undefined;
  while (parent) {
    crumbs.unshift(parent);
    parent = parent.parent_id ? byId.get(parent.parent_id) : undefined;
  }
  const label = (n: KnowledgeNode) => t(n.name, n.english_name || n.name);
  const search = query.trim().toLocaleLowerCase();
  const visible = nodes
    ?.filter(
      (n) =>
        (n.kind === "folder" || isPreviewable(n)) &&
        (search
          ? [n.name, n.english_name].some((value) =>
              value?.toLocaleLowerCase().includes(search),
            )
          : n.parent_id === folder),
    )
    .sort(
      (a, b) =>
        Number(b.kind === "folder") - Number(a.kind === "folder") ||
        label(a).localeCompare(label(b)),
    );
  return (
    <FileDialog
      wide
      name={t("База знаний проекта", "Project knowledge base")}
      path={name}
      onClose={onClose}
    >
      <div className="grid gap-4 p-4">
        <nav
          aria-label={t("Путь к папке", "Folder path")}
          className="flex flex-wrap gap-2 text-accent"
        >
          <button type="button" onClick={() => enter(null)}>
            {name}
          </button>
          {crumbs.map((n) => (
            <button type="button" key={n.id} onClick={() => enter(n.id)}>
              / {label(n)}
            </button>
          ))}
        </nav>
        <input
          className={field}
          type="search"
          aria-label={t("Найти файл", "Search files")}
          placeholder={t("Найти файл", "Search files")}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setSelected(undefined);
          }}
        />
        <div
          className={
            "grid min-h-48 gap-4 " +
            (selected && show
              ? "md:grid-cols-[minmax(0,1fr)_minmax(220px,1fr)]"
              : "")
          }
        >
          <div className="max-h-[55vh] overflow-y-auto">
            {failed ? (
              <button
                className={secondaryButton}
                type="button"
                onClick={() => {
                  setFailed(false);
                  setAttempt((n) => n + 1);
                }}
              >
                {t("Повторить загрузку папок", "Retry loading folders")}
              </button>
            ) : !visible ? (
              <p>{t("Загружаем файлы…", "Loading files…")}</p>
            ) : !visible.length ? (
              <p>{t("Файлов не найдено.", "No files found.")}</p>
            ) : (
              visible.map((n) => (
                <button
                  type="button"
                  key={n.id}
                  aria-pressed={selected?.id === n.id}
                  className="flex w-full items-center justify-between gap-2 rounded-lg border-b border-line px-3 py-2 text-left hover:bg-tint aria-pressed:bg-tint"
                  onClick={() => {
                    if (n.kind === "folder") enter(n.id);
                    else {
                      setSelected(n);
                      setShow(true);
                    }
                  }}
                >
                  <span className="wrap-anywhere">{label(n)}</span>
                  <small className="text-muted">
                    {n.kind === "folder"
                      ? "›"
                      : n.kind === "video"
                        ? t("Видео", "Video")
                        : n.kind === "audio"
                          ? t("Аудио", "Audio")
                          : t("Фото", "Photo")}
                  </small>
                </button>
              ))
            )}
          </div>
          {selected && show && (
            <QuickLook
              key={selected.id}
              project={project}
              node={selected}
              onClose={() => setShow(false)}
              onChoose={(v) => onSelect(selected, v)}
            />
          )}
          {selected && !show && (
            <button
              className={secondaryButton + " justify-self-start"}
              type="button"
              onClick={() => setShow(true)}
            >
              {t("Открыть предпросмотр", "Open preview")}
            </button>
          )}
        </div>
      </div>
    </FileDialog>
  );
}
