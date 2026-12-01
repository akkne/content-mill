import { useTranslator } from "@/app/interface-language";
import { FileIcon, FolderIcon } from "../knowledge/file-icons";

export function EditingMaterials({ styleName, trackName }: {
  styleName?: string; trackName?: string;
}) {
  const t = useTranslator();
  const row = "flex min-w-0 max-w-full items-center gap-2 rounded-lg bg-control px-2 py-1 text-sm";
  return <>
    {styleName && <li className={row}><FolderIcon /><span className="break-words">{t("Монтаж", "Editing")} / {styleName}</span></li>}
    {trackName && <li className={row}><FileIcon /><span className="break-words">{t("Музыка", "Music")} / {trackName}</span></li>}
  </>;
}
