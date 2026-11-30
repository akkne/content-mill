import type { Translate } from "@/lib/interface-language";

export type Total = {
  currency: string | null;
  amount: string | number | null;
  count: number;
  estimates?: number;
};

export function money(
  row: Total | { currency: string | null; amount: string | number | null },
  t: Translate,
) {
  if (!row.currency || row.amount === null)
    return t("Сумма неизвестна", "Amount unknown");
  return new Intl.NumberFormat(t("ru-RU", "en-US"), {
    style: "currency",
    currency: row.currency,
    maximumFractionDigits: 8,
  }).format(Number(row.amount));
}

export function amounts(rows: Total[], t: Translate) {
  return (
    rows
      .filter((row) => row.currency)
      .map((row) => (row.estimates ? "≈ " : "") + money(row, t))
      .join(" + ") || "—"
  );
}

export function timestamp(value: string, t: Translate) {
  return new Intl.DateTimeFormat(t("ru-RU", "en-GB"), {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Europe/Moscow",
  }).format(new Date(value));
}

const activities: Record<string, [string, string]> = {
  animation_reference: ["Анализ референса анимации", "Animation reference analysis"],
  animation: ["Генерация шаблона анимации", "Animation template generation"],
  script: ["Сценарий", "Scriptwriting"],
  script_materials: ["Материалы сценария", "Script research"],
  narration: ["Озвучка ролика", "Narration"],
  speech: ["Синтез речи", "Speech synthesis"],
  narration_timing: ["Таймкоды слов", "Word alignment"],
  reference_analysis: ["Разбор референсов", "Reference analysis"],
  reference_plan: ["Раскадровка", "Storyboard"],
  storyboard: ["План сцен", "Scene planning"],
  reference_photo_search: ["Подбор фотографий", "Photo selection"],
  reference_office: ["Фон ведущего", "Presenter background"],
  reference_presenter: ["Анимация ведущего", "Presenter animation"],
  reference_precision: ["Синхронизация губ ведущего", "Presenter lip sync"],
  frame: ["Генерация кадра", "Frame generation"],
  submit: ["Генерация видеосцены", "Video scene generation"],
  precision: ["Синхронизация губ", "Lip sync"],
  sync: ["Анимация аватара", "Avatar animation"],
  edit: ["Монтаж", "Editing"],
  reel_select: ["Выбор фрагментов", "Clip selection"],
  reel_plan: ["План вставок", "Overlay planning"],
  reel_motion_score: ["Анимация вставок", "Overlay animation"],
  collect_overlay_design: ["Проверка иллюстрации", "Illustration review"],
};

export function activityName(key: string, t: Translate) {
  const pair = activities[key];
  return pair ? t(...pair) : key;
}

const units: Record<string, [string, string]> = {
  input_tokens: ["входных токенов", "input tokens"],
  output_tokens: ["выходных токенов", "output tokens"],
  cached_input_tokens: ["из входных в кэше", "cached input tokens"],
  cache_write_tokens: ["запись в кэш", "cache write tokens"],
  long_cache_write_tokens: ["долгая запись в кэш", "long cache write tokens"],
  total_tokens: ["токенов Lumean", "Lumean tokens"],
  tokens_from_quota: ["из квоты", "from quota"],
  tokens_from_payg: ["с баланса", "pay-as-you-go tokens"],
  seconds: ["с", "sec"],
  characters: ["символов", "characters"],
  orders: ["заказов", "orders"],
};

export function usageLabel(
  usage: Record<string, number | string>,
  t: Translate,
) {
  const number = new Intl.NumberFormat(t("ru-RU", "en-US"), {
    maximumFractionDigits: 3,
  });
  return Object.entries(usage)
    .filter(([key, value]) => units[key] && Number(value) > 0)
    .map(
      ([key, value]) => number.format(Number(value)) + " " + t(...units[key]),
    )
    .join(" · ");
}
