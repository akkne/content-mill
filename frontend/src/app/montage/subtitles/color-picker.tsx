import { useEffect, useRef, type CSSProperties } from "react";
import { useTranslator } from "@/app/interface-language";
import { fieldLabel } from "@/app/ui-styles";

export function ColorPicker({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  const t = useTranslator();
  const menu = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    function closeOutside(event: PointerEvent) {
      if (menu.current?.open && !menu.current.contains(event.target as Node)) menu.current.open = false;
    }
    document.addEventListener("pointerdown", closeOutside);
    return () => document.removeEventListener("pointerdown", closeOutside);
  }, []);
  function close() {
    if (menu.current) {
      menu.current.open = false;
      menu.current.querySelector("summary")?.focus();
    }
  }
  const channels = [1, 3, 5].map(i => Number.parseInt(value.slice(i, i + 2), 16));
  const names = [t("Красный", "Red"), t("Зелёный", "Green"), t("Синий", "Blue")];
  function update(index: number, number: number) {
    if (!Number.isInteger(number) || number < 0 || number > 255) return;
    const rgb = channels.map((channel, i) => i === index ? number : channel);
    onChange("#" + rgb.map(c => c.toString(16).padStart(2, "0")).join("").toUpperCase());
  }
  return <details ref={menu} name="subtitle-palette" className="sm:relative"
    onKeyDown={e => { if (e.key === "Escape") close(); }}>
    <summary className={fieldLabel + " cursor-pointer list-none rounded focus-visible:outline-accent"}>
      {label}
      <span className="flex h-10 items-center gap-2 rounded-lg border border-line px-3 font-mono">
        <span aria-hidden="true" className="size-5 rounded border border-line bg-(--swatch)" style={{ "--swatch": value } as CSSProperties}/>
        {value}
      </span>
    </summary>
    <div role="group" aria-label={label + " RGB"} className="absolute left-0 top-full z-10 mt-1 grid w-64 gap-3 rounded-xl border border-line bg-surface p-3 shadow-panel">
      <label className="flex items-center justify-between gap-2 text-sm font-bold">
        {t("Палитра", "Color palette")}
        <input type="color" value={value} className="h-8 w-14 cursor-pointer rounded border border-line"
          onInput={e => onChange(e.currentTarget.value.toUpperCase())}/>
      </label>
      {channels.map((channel, i) => <label key={names[i]} className="grid gap-1">
        <span className="flex justify-between text-sm font-bold">{names[i]} <output>{channel}</output></span>
        <input aria-label={names[i]} type="range" min="0" max="255" value={channel} className="w-full accent-accent"
          onInput={e => update(i, e.currentTarget.valueAsNumber)}/>
      </label>)}
      <button type="button" className="justify-self-end rounded px-2 py-1 font-bold text-accent" onClick={close}>{t("Готово", "Done")}</button>
    </div>
  </details>;
}
