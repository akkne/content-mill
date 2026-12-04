"use client";

import { useEffect, useRef, useState } from "react";
import { useTranslator } from "@/app/interface-language";
import { field, fieldLabel, formError, primaryButton, secondaryButton } from "@/app/ui-styles";
import type { KnowledgeNode } from "@/lib/knowledge";
import { createProduct, type ProductCard } from "./actions";
import { uploadMedia } from "./upload-media";

export function ProductForm({ project, parent, onCancel, onSave }: {
  project: string;
  parent: string;
  onCancel: () => void;
  onSave: (card: ProductCard, images: KnowledgeNode[]) => void;
}) {
  const t = useTranslator();
  const dialog = useRef<HTMLDialogElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [card, setCard] = useState<ProductCard>();
  const [images, setImages] = useState<KnowledgeNode[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");

  useEffect(() => {
    const el = dialog.current;
    el?.showModal();
    return () => el?.close();
  }, []);

  function close() {
    if (busy) return;
    if (card) onSave(card, images);
    else onCancel();
  }

  function addFiles(incoming: File[]) {
    setError("");
    if (incoming.some(file => !/\.(jpe?g|png|webp)$/i.test(file.name) || !file.size || file.size > 64 * 1024 * 1024)) {
      setError(t("Выберите JPG, PNG или WebP до 64 МиБ на фото.", "Choose JPG, PNG or WebP images up to 64 MiB each."));
      return;
    }
    const names = new Set([...files, ...images].map(item => item.name.toLowerCase()));
    const next = incoming.filter(file => {
      const key = file.name.toLowerCase();
      if (names.has(key)) return false;
      names.add(key);
      return true;
    });
    if (next.length !== incoming.length) setError(t("Фото с таким именем уже добавлено.", "A photo with this name has already been added."));
    setFiles(previous => [...previous, ...next]);
  }

  async function save() {
    if (busy) return;
    setBusy(true);
    setError("");
    let saved = card;
    const uploaded = [...images];
    try {
      if (!saved) {
        setStatus(t("Сохраняем карточку…", "Saving product…"));
        const result = await createProduct(project, parent, name.trim(), description.trim());
        if (!result.card) { setError(result.error); return; }
        saved = result.card;
        setCard(saved);
      }
      for (const file of files) {
        setStatus(t(`Загружаем «${file.name}»…`, `Uploading “${file.name}”…`));
        try {
          uploaded.push(await uploadMedia(project, saved.photos.id, file));
        } catch {
          setError(t(`Карточка сохранена. Не удалось загрузить «${file.name}». Повторите загрузку или уберите фото.`, `Product saved. Could not upload “${file.name}”. Retry the upload or remove the photo.`));
          return;
        }
        setImages([...uploaded]);
        setFiles(previous => previous.filter(item => item !== file));
      }
      onSave(saved, uploaded);
    } finally {
      setBusy(false);
      setStatus("");
    }
  }

  return <dialog ref={dialog} aria-labelledby="product-heading" onCancel={event => { event.preventDefault(); close(); }}
    className="m-auto max-h-[92dvh] w-[min(34rem,94vw)] overflow-auto rounded-2xl border border-line bg-surface p-5 text-ink shadow-xl backdrop:bg-black/60 sm:p-7">
    <form className="grid gap-5" onSubmit={event => { event.preventDefault(); void save(); }}>
      <h2 id="product-heading" className="text-xl font-semibold">{t("Новый товар", "New product")}</h2>
      <label className={fieldLabel}>{t("Название товара", "Product name")}
        <input autoFocus className={field} required maxLength={160} value={name} disabled={busy || !!card}
          onChange={event => setName(event.target.value)} />
      </label>
      <label className={fieldLabel}>{t("Описание товара", "Product description")}
        <textarea className={field} required rows={3} maxLength={20000} value={description} disabled={busy || !!card}
          placeholder={t("Что это за товар, чем он полезен и что показать в кадре", "What it is, what it does and what to show on camera")}
          onChange={event => setDescription(event.target.value)} />
      </label>
      <section className="grid gap-2" aria-label={t("Фото товара", "Product photos")}>
        <strong className="text-sm">{t("Фото товара", "Product photos")} <span className="font-normal text-muted">{t("· по желанию", "· optional")}</span></strong>
        <input ref={picker} hidden type="file" multiple accept=".jpg,.jpeg,.png,.webp" aria-label={t("Выбрать фотографии", "Choose photos")}
          onChange={event => { addFiles(Array.from(event.target.files ?? [])); event.target.value = ""; }} />
        <button type="button" disabled={busy} className="grid gap-1 rounded-xl border border-dashed border-line bg-control px-4 py-5 text-center hover:border-accent focus-visible:outline-accent"
          onClick={() => picker.current?.click()} onDragOver={event => event.preventDefault()}
          onDrop={event => { event.preventDefault(); event.stopPropagation(); if (!busy) addFiles(Array.from(event.dataTransfer.files)); }}>
          <span className="font-semibold text-accent">{t("Выберите или перетащите фото", "Choose or drop photos")}</span>
          <small className="text-muted">{t("JPG, PNG, WebP · до 64 МиБ каждое", "JPG, PNG, WebP · up to 64 MiB each")}</small>
        </button>
        {images.map(image => <p key={image.id} className="break-all text-sm text-muted">✓ {image.name}</p>)}
        {files.map(file => <div key={file.name} className="flex items-center justify-between gap-3 text-sm">
          <span className="break-all">{file.name}</span>
          <button type="button" disabled={busy} aria-label={t(`Убрать ${file.name}`, `Remove ${file.name}`)} className="text-accent hover:underline"
            onClick={() => setFiles(previous => previous.filter(item => item !== file))}>{t("Убрать", "Remove")}</button>
        </div>)}
      </section>
      {error && <p role="alert" className={formError}>{error}</p>}
      {busy && <p role="status" className="text-sm text-muted">{status}</p>}
      <div className="flex flex-wrap justify-end gap-2">
        <button type="button" className={secondaryButton} disabled={busy} onClick={close}>{card ? t("Готово", "Done") : t("Отмена", "Cancel")}</button>
        <button className={primaryButton} disabled={busy || !name.trim() || !description.trim()}>{card ? t("Сохранить фото", "Save photos") : t("Создать товар", "Create product")}</button>
      </div>
    </form>
  </dialog>;
}
