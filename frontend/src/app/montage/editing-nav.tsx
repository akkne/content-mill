import Link from "next/link";
import { getTranslator } from "@/lib/server-language";

export async function EditingNav({ active, project }: {
  active: "montage" | "animations" | "transitions" | "effects" | "subtitles"; project: string;
}) {
  const t = await getTranslator();
  const query = project ? "?project=" + encodeURIComponent(project) : "";
  const items = [
    ["montage", t("Примеры монтажа", "Editing examples"), "/montage" + query],
    ["animations", t("Анимации", "Animations"), "/montage" + query + (query ? "&" : "?") + "tab=animations"],
    ["transitions", t("Склейки", "Transitions"), "/editing/transitions" + query],
    ["effects", t("Эффекты", "Effects"), "/editing/effects" + query],
    ["subtitles", t("Субтитры", "Subtitles"), "/montage" + query + (query ? "&" : "?") + "tab=subtitles"],
  ];
  return <nav className="mb-5 flex flex-wrap gap-2 border-b border-line" aria-label={t("Разделы монтажа", "Editing sections")}>
    {items.map(([id, label, href]) => <Link key={id} href={href} aria-current={active === id ? "page" : undefined}
      className="border-b-2 border-transparent px-4 py-2 font-bold aria-[current=page]:border-accent aria-[current=page]:text-accent">{label}</Link>)}
  </nav>;
}
