import type { CSSProperties } from "react";
import { useInterfaceLanguage, useTranslator } from "@/app/interface-language";
import type { SubtitleStyle } from "./studio";

function outline(color: string) {
  const rgb = Number.parseInt(color.slice(1), 16);
  const luminance = (rgb >> 16) * 0.2126 + ((rgb >> 8) & 255) * 0.7152 + (rgb & 255) * 0.0722;
  return luminance > 110 ? "#19191D" : "#F5F4EE";
}

export function LivePreview({ style }: { style: SubtitleStyle }) {
  const language = useInterfaceLanguage();
  const t = useTranslator();
  const query = new URLSearchParams({ preset: style.preset, finish: style.finish, language, masks: "true" });
  const inks = [style.color, style.accent];
  const layers = [
    ...inks.map(c => style.finish === "shadow" ? "#55545E" : `color-mix(in srgb, ${c} 55%, #1E1E1E)`),
    ...inks.map(outline), ...inks,
  ];
  return <div role="img" aria-label={t("Пример субтитров с выделенным словом «бесплатно»", "Subtitle preview with the word ‘free’ highlighted")}
    className="relative aspect-[1080/260] w-full overflow-hidden rounded-xl bg-[#101012]"
    style={{ "--masks": `url("/montage/subtitles/preview?${query}")` } as CSSProperties}>
    {layers.map((ink, i) => <span key={i} aria-hidden="true"
      className="absolute inset-0 bg-(--ink) [mask-image:var(--masks)] [mask-position:0_var(--row)] [mask-repeat:no-repeat] [mask-size:100%_600%]"
      style={{ "--ink": ink, "--row": `${i * 20}%` } as CSSProperties} />)}
  </div>;
}
