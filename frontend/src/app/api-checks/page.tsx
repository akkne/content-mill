import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { Suspense } from "react";

import { AppShell } from "@/app/app-shell";
import { content, pageLead, pageTitle, workPanel } from "@/app/ui-styles";
import { fetchCurrentUser } from "@/lib/backend";
import { projectRequest } from "@/lib/projects";
import { getTranslator } from "@/lib/server-language";
import { accessCookie } from "@/lib/session";
import { RefreshChecks } from "./refresh-checks";

const purposes = {
  text_timing: ["Сценарии и разметка речи", "Scripts and speech timing"],
  script: ["Сценарии", "Scripts"],
  timing: ["Разметка речи", "Speech timing"],
  montage: ["Монтаж", "Editing"],
  image: ["Генерация кадров", "Frame generation"],
  video: ["Видеосцены", "Video scenes"],
  avatar: ["Говорящий ведущий", "Talking presenter"],
  lipsync: ["Синхронизация губ", "Lip sync"],
  voice: ["Озвучка", "Voiceover"],
  subtitles: ["Распознавание речи", "Speech recognition"],
} as const;
const statuses = {
  available: ["Доступно", "Available"],
  unavailable: ["Сбой проверки", "Check failed"],
  unconfigured: ["Не подключено", "Not connected"],
  not_cached: ["Ожидает загрузки модели", "Awaiting model download"],
} as const;

type Report = {
  checked_at: string;
  models: {
    model: string;
    purpose: keyof typeof purposes;
    status: keyof typeof statuses;
  }[];
};

async function Results() {
  const t = await getTranslator();
  let report: Report;
  try {
    const response = await projectRequest("/api/v1/model-health");
    if (!response.ok) throw new Error();
    report = await response.json();
  } catch {
    return (
      <p role="alert" className={workPanel}>
        {t(
          "Не удалось получить результаты. Попробуйте обновить проверку.",
          "Could not load the results. Try refreshing the checks.",
        )}
      </p>
    );
  }
  const count = report.models.filter(
    (row) => row.status === "available",
  ).length;
  const checkedAt = new Intl.DateTimeFormat(t("ru", "en-GB"), {
    dateStyle: "short",
    timeStyle: "medium",
    timeZone: "Europe/Moscow",
  }).format(new Date(report.checked_at));

  return (
    <section className={workPanel} aria-live="polite">
      <h2 className="text-lg font-bold">
        {count === report.models.length
          ? t("Все проверки пройдены", "All checks passed")
          : t(
              `Проверки пройдены: ${count} из ${report.models.length}`,
              `${count} of ${report.models.length} checks passed`,
            )}
      </h2>
      <p className="mt-1 text-xs text-muted">
        {t("Последняя проверка", "Last checked")} ·{" "}
        <time dateTime={report.checked_at}>
          {checkedAt} {t("МСК", "MSK")}
        </time>
      </p>
      <ul className="mt-5 divide-y divide-line border-t border-line">
        {report.models.map(({ model, purpose, status }) => (
          <li
            key={model}
            className="flex flex-wrap items-center justify-between gap-2 py-3"
          >
            <div>
              <h3 className="font-bold">
                {t(purposes[purpose][0], purposes[purpose][1])}
              </h3>
              <p className="break-all text-sm text-muted">{model}</p>
            </div>
            <span
              className={`rounded-lg px-2.5 py-1 text-xs font-bold ${status === "available" ? "bg-success-bg text-success" : "bg-warning-bg text-warning"}`}
            >
              {t(statuses[status][0], statuses[status][1])}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default async function ApiChecksPage() {
  const access = (await cookies()).get(accessCookie)?.value;
  const user = access && (await fetchCurrentUser(access));
  if (!user) redirect("/login");
  const t = await getTranslator();
  return (
    <AppShell
      userName={user.display_name}
      isAdmin={user.is_admin}
      section="Проверка API"
    >
      <main id="main-content" className={content}>
        <header className="mb-5 flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className={pageTitle}>{t("Проверка API", "API checks")}</h1>
            <p className={pageLead}>
              {t(
                "Проверяем доступ к API моделей и готовность локального распознавания речи. Генерации не запускаются. Результаты обновляются по запросу раз в минуту.",
                "Checks model API access and local speech recognition readiness. No generation runs. Results refresh on request, up to once a minute.",
              )}
            </p>
          </div>
          <RefreshChecks />
        </header>
        <Suspense
          fallback={
            <p role="status" className={workPanel}>
              {t("Проверяем модели…", "Checking models…")}
            </p>
          }
        >
          <Results />
        </Suspense>
      </main>
    </AppShell>
  );
}
