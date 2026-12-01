import { useTranslator } from "@/app/interface-language";
import { field, fieldLabel } from "@/app/ui-styles";
import { ColorPicker } from "./color-picker";
import type { SubtitleStyle } from "./style";

function Slider({ label, value, min = 0, max, step = 1, unit, onChange }: {
  label: string; value: number; min?: number; max: number; step?: number; unit?: string; onChange: (value: number) => void;
}) {
  return <label className="grid gap-2 text-sm font-medium">
    <span className="flex items-center justify-between gap-2">{label}
      <span className="tabular-nums text-muted">{value}{unit && " " + unit}</span>
    </span>
    <input aria-label={label} type="range" className="w-full accent-accent" value={value} min={min} max={max} step={step}
      onChange={event => onChange(event.currentTarget.valueAsNumber)}/>
  </label>;
}

export function Appearance({ style: s, update }: { style: SubtitleStyle; update: (patch: Partial<SubtitleStyle>) => void }) {
  const t = useTranslator();
  const grid = "relative mt-3 grid gap-x-5 gap-y-4 sm:grid-cols-2";
  const group = "border-t border-line pt-3";
  const summary = "cursor-pointer rounded font-bold focus-visible:outline-accent";
  const px = t("пкс", "px");
  const check = "flex items-center gap-2 text-sm font-bold";
  return <>
    <details className={group} open><summary className={summary}>{t("Текст и абзац", "Text and paragraph")}</summary>
      <div className={grid}>
        <Slider label={t("Размер шрифта", "Font size")} value={s.font_size} min={28} max={112} unit={px} onChange={font_size => update({font_size})}/>
        <Slider label={t("Насыщенность шрифта", "Font weight")} value={s.weight} min={300} max={900} step={50} onChange={weight => update({weight})}/>
        <Slider label={t("Межбуквенный интервал", "Letter spacing")} value={s.tracking} min={-3} max={12} unit={px} onChange={tracking => update({tracking})}/>
        <Slider label={t("Интервал между строками", "Line spacing")} value={s.line_gap} max={48} unit={px} onChange={line_gap => update({line_gap})}/>
        <label className={check}><input type="checkbox" checked={s.italic} onChange={e => update({italic:e.target.checked})}/>{t("Курсив", "Italic")}</label>
        <label className={check}><input type="checkbox" checked={s.underline} onChange={e => update({underline:e.target.checked})}/>{t("Подчёркивание", "Underline")}</label>
        <label className={fieldLabel}>{t("Регистр", "Letter case")}
          <select aria-label={t("Регистр", "Letter case")} className={field} value={s.letter_case} onChange={e => update({letter_case:e.target.value as SubtitleStyle["letter_case"]})}>
            <option value="original">{t("Как в тексте", "As written")}</option><option value="upper">{t("Прописные", "Uppercase")}</option><option value="lower">{t("Строчные", "Lowercase")}</option>
          </select>
        </label>
        <label className={fieldLabel}>{t("Выравнивание", "Alignment")}
          <select aria-label={t("Выравнивание", "Alignment")} className={field} value={s.alignment} onChange={e => update({alignment:e.target.value as SubtitleStyle["alignment"]})}>
            <option value="left">{t("Слева", "Left")}</option><option value="center">{t("По центру", "Center")}</option><option value="right">{t("Справа", "Right")}</option>
          </select>
        </label>
        <label className={fieldLabel}>{t("Положение в кадре", "Frame position")}
          <select aria-label={t("Положение в кадре", "Frame position")} className={field} value={s.placement} onChange={e => update({placement:e.target.value as SubtitleStyle["placement"]})}>
            <option value="scene">{t("По сцене", "Follow scene")}</option><option value="top">{t("Вверху", "Top")}</option><option value="middle">{t("Посередине", "Middle")}</option><option value="bottom">{t("Внизу", "Bottom")}</option>
          </select>
        </label>
        <Slider label={t("Непрозрачность заливки", "Fill opacity")} value={s.fill_opacity} max={100} unit="%" onChange={fill_opacity => update({fill_opacity})}/>
      </div>
    </details>
    <details className={group}><summary className={summary}>{t("Обводка", "Stroke")}</summary>
      <div className={grid}>
        <Slider label={t("Толщина обводки", "Stroke width")} value={s.stroke_width === "auto" ? (s.finish === "outline" ? 3 : 1) : s.stroke_width} max={12} unit={px} onChange={stroke_width => update({stroke_width})}/>
        <Slider label={t("Непрозрачность обводки", "Stroke opacity")} value={s.stroke_opacity} max={100} unit="%" onChange={stroke_opacity => update({stroke_opacity})}/>
        <label className={fieldLabel}>{t("Положение обводки", "Stroke position")}
          <select aria-label={t("Положение обводки", "Stroke position")} className={field} value={s.stroke_position} onChange={e => update({stroke_position:e.target.value as SubtitleStyle["stroke_position"]})}>
            <option value="outer">{t("Снаружи", "Outside")}</option><option value="center">{t("По контуру", "Centered")}</option><option value="inner">{t("Внутри", "Inside")}</option>
          </select>
        </label>
        <label className={check}><input type="checkbox" checked={s.stroke_color === "auto"} onChange={e => update({stroke_color:e.target.checked ? "auto" : "#19191D"})}/>{t("Автоконтраст", "Automatic contrast")}</label>
        {s.stroke_color !== "auto" && <ColorPicker label={t("Цвет обводки", "Stroke color")} value={s.stroke_color} onChange={stroke_color => update({stroke_color})}/>}
      </div>
    </details>
    <details className={group}><summary className={summary}>{t("Параметры тени", "Shadow settings")}</summary>
      <div className={grid}>
        <label className={fieldLabel}>{t("Тень текста", "Text shadow")}
          <select aria-label={t("Тень текста", "Text shadow")} value={s.shadow} className={field} onChange={e => update({shadow:e.target.value as SubtitleStyle["shadow"]})}>
            <option value="auto">{t("По оформлению", "Follow finish")}</option><option value="on">{t("Включена", "On")}</option><option value="off">{t("Выключена", "Off")}</option>
          </select>
        </label>
        {(s.shadow === "on" || (s.shadow === "auto" && s.finish === "shadow")) && <>
          <ColorPicker label={t("Цвет тени", "Shadow color")} value={s.shadow_color} onChange={shadow_color => update({shadow_color})}/>
          <Slider label={t("Непрозрачность тени", "Shadow opacity")} value={s.shadow_opacity} max={100} unit="%" onChange={shadow_opacity => update({shadow_opacity})}/>
          <Slider label={t("Угол тени", "Shadow angle")} value={s.shadow_angle} min={-180} max={180} unit="°" onChange={shadow_angle => update({shadow_angle})}/>
          <Slider label={t("Смещение тени", "Shadow distance")} value={s.shadow_distance} max={40} unit={px} onChange={shadow_distance => update({shadow_distance})}/>
          <Slider label={t("Размытие тени", "Shadow blur")} value={s.shadow_blur} max={16} step={0.5} unit={px} onChange={shadow_blur => update({shadow_blur})}/>
          <Slider label={t("Расширение тени", "Shadow spread")} value={s.shadow_spread} max={10} unit={px} onChange={shadow_spread => update({shadow_spread})}/>
        </>}
      </div>
    </details>
    <details className={group}><summary className={summary}>{t("Подложка", "Background")}</summary>
      <div className={grid}>
        <label className={check}><input type="checkbox" checked={s.background} onChange={e => update({background:e.target.checked})}/>{t("Фон под строками", "Background behind lines")}</label>
        {s.background && <>
          <ColorPicker label={t("Цвет подложки", "Background color")} value={s.background_color} onChange={background_color => update({background_color})}/>
          <Slider label={t("Непрозрачность подложки", "Background opacity")} value={s.background_opacity} max={100} unit="%" onChange={background_opacity => update({background_opacity})}/>
          <Slider label={t("Отступ подложки", "Background padding")} value={s.background_padding} max={36} unit={px} onChange={background_padding => update({background_padding})}/>
          <Slider label={t("Скругление углов", "Corner radius")} value={s.background_radius} max={36} unit={px} onChange={background_radius => update({background_radius})}/>
        </>}
      </div>
    </details>
    {s.finish === "depth" && <div className={grid}><Slider label={t("Глубина объёма", "Extrusion depth")} value={s.depth_size} min={1} max={18} unit={px} onChange={depth_size => update({depth_size})}/>
      <label className={check}><input type="checkbox" checked={s.depth_color === "auto"} onChange={e => update({depth_color:e.target.checked ? "auto" : "#55545E"})}/>{t("Грань в тон текста", "Tint extrusion from fill")}</label>
      {s.depth_color !== "auto" && <ColorPicker label={t("Цвет грани", "Extrusion color")} value={s.depth_color} onChange={depth_color => update({depth_color})}/>}
    </div>}
  </>;
}
