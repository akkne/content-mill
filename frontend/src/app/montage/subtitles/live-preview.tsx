import { useEffect, useState, type CSSProperties } from "react";
import { useInterfaceLanguage, useTranslator } from "@/app/interface-language";
import type { SubtitleStyle } from "./style";

function outline(color: string) {
  const rgb = Number.parseInt(color.slice(1), 16);
  const luminance = (rgb >> 16) * 0.2126 + ((rgb >> 8) & 255) * 0.7152 + (rgb & 255) * 0.0722;
  return luminance > 110 ? "#19191D" : "#F5F4EE";
}

export function LivePreview({ style, frame }: { style: SubtitleStyle; frame: boolean }) {
  const language = useInterfaceLanguage();
  const t = useTranslator();
  const {color, accent, fill_opacity, stroke_color, stroke_opacity, shadow_color, shadow_opacity,
    depth_color, background_color, background_opacity, ...geometry} = style;
  const query = new URLSearchParams({language, masks:"true", panel:frame ? "frame" : "sample"});
  for (const [key,value] of Object.entries(geometry)) query.set(key, String(value));
  const src = "/montage/subtitles/preview?" + query;
  const [mask, setMask] = useState(src);
  useEffect(() => {
    const timer = setTimeout(() => setMask(src), 75);
    return () => clearTimeout(timer);
  }, [src]);
  const inks = [color, accent];
  const colors = [background_color, shadow_color, shadow_color, ...inks.map(c => depth_color !== "auto" ? depth_color : `color-mix(in srgb, ${c} 55%, #1E1E1E)`),
    ...inks.map(c => stroke_color === "auto" ? outline(c) : stroke_color), ...inks];
  const opacity = [background_opacity,shadow_opacity,shadow_opacity,100,100,stroke_opacity,stroke_opacity,fill_opacity,fill_opacity];
  return <div role="img" aria-label={t("Пример субтитров с выделенным словом «бесплатно»", "Subtitle preview with the word ‘free’ highlighted")}
    className={"relative mx-auto w-full overflow-hidden rounded-xl bg-[#101012] " + (frame ? "aspect-[9/16] max-w-48" : "aspect-[1080/520]")}
    style={{ "--masks": `url("${mask}")` } as CSSProperties}>
    {[0,1,2,3,4,7,8,5,6].map(i => <span key={i} aria-hidden="true"
      className="absolute inset-0 bg-(--ink) opacity-(--opacity) [mask-image:var(--masks)] [mask-position:0_var(--row)] [mask-repeat:no-repeat] [mask-size:100%_900%]"
      style={{ "--ink":colors[i], "--opacity":opacity[i]/100, "--row":`${i * 12.5}%` } as CSSProperties} />)}
  </div>;
}
