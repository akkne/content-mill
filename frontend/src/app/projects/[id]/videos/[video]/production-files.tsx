"use client";

import { useEffect, useState } from "react";
import { useTranslator } from "@/app/interface-language";
import { kbDocumentFoot, kbEmpty, secondaryButton, workPanel } from "@/app/ui-styles";
import { DocumentBody, FileDialog, MediaBody } from "../../knowledge/file-preview";
import { productionFilePreview } from "../../knowledge/media-actions";

type ProductionFile = { node: string; version: string };

function ProductionFileContents({ project, file, code, name, retry }: {
  project: string; file: ProductionFile; code: string; name: string; retry: () => void;
}) {
  const t = useTranslator();
  const [result, setResult] = useState<Awaited<ReturnType<typeof productionFilePreview>>>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let active = true;
    productionFilePreview(project, file.node, file.version).then(
      result => { if (active) setResult(result); },
      () => { if (active) setFailed(true); },
    );
    return () => { active = false; };
  }, [project, file.node, file.version]);

  if (failed || result?.error) {
    return (
      <div role="alert" className="grid justify-items-start gap-3 p-6">
        {result?.error || t("Не удалось открыть файл.", "Could not open the file.")}
        <button type="button" className={secondaryButton} onClick={retry}>{t("Повторить", "Retry")}</button>
      </div>
    );
  }
  const preview = result?.data;
  if (!preview) return <p role="status" className={kbEmpty}>{t("Открываем файл…", "Opening file…")}</p>;
  const { version } = preview;
  return (
    <>
      {preview.kind === "document" ? (
        <DocumentBody content={preview.content} format={version.format} />
      ) : (
        <MediaBody format={version.format}
          url={preview.url} openUrl={`/files/${code}/${version.version}`} name={name} onError={() => setFailed(true)} />
      )}
      <footer className={kbDocumentFoot}>
        <span>{t("Версия", "Version")} {version.version}</span>
        <span>{Math.ceil(version.size_bytes / 1024)} {t("КиБ", "KiB")}</span>
      </footer>
    </>
  );
}

export function ProductionFiles({ project, files, codes }: { project: string; codes: Record<string,string>; files: Record<string, ProductionFile> }) {
  const t = useTranslator();
  const [selected, setSelected] = useState<{ name: string; file: ProductionFile }>();
  const [attempt, setAttempt] = useState(0);
  const title = t("Файлы сборки", "Production files");
  return (
    <section className={workPanel}>
      <h3 className="mb-2 font-bold">{title}</h3>
      {Object.entries(files).map(([name, file]) => (
        <button key={name} type="button" aria-haspopup="dialog" className="block max-w-full cursor-pointer text-left wrap-anywhere text-accent hover:underline"
          onClick={() => setSelected({ name, file })}>{name}</button>
      ))}
      {selected && (
        <FileDialog name={selected.name} path={title} onClose={() => setSelected(undefined)}>
          <ProductionFileContents key={attempt} project={project} file={selected.file} code={codes[selected.file.node]} name={selected.name}
            retry={() => setAttempt(value => value + 1)} />
        </FileDialog>
      )}
    </section>
  );
}
