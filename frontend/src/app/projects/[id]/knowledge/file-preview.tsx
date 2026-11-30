"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";
import { PreviewPlayer } from "./preview-player";
import Markdown from "react-markdown";
import { useTranslator } from "@/app/interface-language";
import { eyebrow, kbDocumentHead, secondaryButton } from "@/app/ui-styles";

export function FileDialog({ name, path, children, onClose, wide }: {
  wide?: boolean; name: string; path: string; children: ReactNode; onClose: () => void;
}) {
  const t = useTranslator();
  const title = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current;
    const opener = document.activeElement;
    element?.showModal();
    return () => {
      element?.close();
      if (opener instanceof HTMLElement) opener.focus({ preventScroll: true });
    };
  }, []);

  return (
    <dialog ref={dialog} onCancel={onClose} aria-labelledby={title}
      className={(wide ? "w-[min(1080px,calc(100vw-30px))] " : "w-[min(780px,calc(100vw-30px))] ")+"m-auto max-h-[85vh] overflow-auto rounded-2xl border border-line bg-surface text-ink shadow-[0_25px_80px_#0006] backdrop:bg-[rgb(8_15_28/72%)] backdrop:backdrop-blur-[3px]"}>
      <header className={kbDocumentHead + " sticky top-0 z-10 bg-surface"}>
        <div className="min-w-0">
          <span className={eyebrow}>{path}</span>
          <h2 className="mt-1 wrap-anywhere text-lg" id={title}>{name}</h2>
        </div>
        <button type="button" aria-label={t("Закрыть", "Close")} className={secondaryButton + " text-[22px]"} onClick={onClose}>×</button>
      </header>
      {children}
    </dialog>
  );
}

export function DocumentBody({ content, format }: { content: string; format: string }) {
  const t = useTranslator();
  if (format === "markdown" && content) {
    return (
      <article className="wrap-anywhere p-6 [&_:is(h1,h2,h3)]:mt-[1em] [&_:is(h1,h2,h3)]:mb-[.4em] [&_:is(h1,h2,h3)]:font-bold [&_h1]:text-[1.65rem] [&_h2]:text-[1.3rem] [&_p]:my-[.75em] [&_:is(ul,ol)]:pl-[1.6em] [&_ul]:list-disc [&_ol]:list-decimal [&_a]:text-accent [&_a]:underline [&_img]:max-h-[45vh]">
        <Markdown>{content}</Markdown>
      </article>
    );
  }
  return <pre className="wrap-anywhere p-[26px] font-mono leading-[1.8] whitespace-pre-wrap">{content || t("Документ пуст.", "The document is empty.")}</pre>;
}

export function MediaBody({ format, url, openUrl, name, onError }: {
  format: string; url: string; openUrl: string; name: string; onError: () => void;
}) {
  const t = useTranslator();
  return (
    <div className="grid min-h-[120px] place-items-center" onErrorCapture={onError}>
      {format.startsWith("video/") || format.startsWith("audio/") ? (
        <PreviewPlayer key={url} video={format.startsWith("video/")} url={url} name={name}/>
      ) : format.startsWith("image/") ? (
        // eslint-disable-next-line @next/next/no-img-element -- signed original from project storage
        <img className="max-h-[55vh] max-w-full object-contain" src={url} alt={name} />
      ) : (
        <a href={openUrl} target="_blank" rel="noreferrer">{format === "application/pdf" ? t("Открыть PDF", "Open PDF") : t("Открыть оригинал ↗", "Open original ↗")}</a>
      )}
    </div>
  );
}
