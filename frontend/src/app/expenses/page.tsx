import { cookies } from "next/headers";
import Link from "next/link";
import { redirect } from "next/navigation";

import { AppShell } from "@/app/app-shell";
import {
  content,
  field,
  pageLead,
  pageTitle,
  primaryButton,
  secondaryButton,
  workPanel,
} from "@/app/ui-styles";
import { fetchCurrentUser } from "@/lib/backend";
import { projectRequest } from "@/lib/projects";
import { getTranslator } from "@/lib/server-language";
import { accessCookie } from "@/lib/session";
import {
  activityName,
  amounts,
  money,
  timestamp,
  usageLabel,
  type Total,
} from "./format";

type Operation = Total & {
  id: string;
  activity: string;
  model: string;
  provider: string;
  basis: string;
  usage: Record<string, number | string>;
  occurred_at: string;
  email: string;
  video_id: string | null;
  video: string | null;
  project_id: string | null;
  project: string | null;
};
type Report = {
  totals: Total[];
  days: (Total & { day: string })[];
  activities: (Total & { activity: string })[];
  by_project: (Total & { project_id: string | null })[];
  projects: { id: string; name: string }[];
  owners?: { id: string; email: string }[];
  items: Operation[];
};

export default async function ExpensesPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const token = (await cookies()).get(accessCookie)?.value;
  const user = token && (await fetchCurrentUser(token));
  if (!user) redirect("/login");
  const t = await getTranslator();
  const params = await searchParams;
  const admin = user.is_admin && params.scope === "all";
  const query = new URLSearchParams();
  for (const key of [
    "project",
    "video",
    "start",
    "end",
    "page",
    ...(admin ? ["owner"] : []),
  ]) {
    const value = params[key];
    if (typeof value === "string" && value) query.set(key, value);
  }
  const result = await projectRequest(
    "/api/v1/" + (admin ? "admin/expenses" : "expenses") + "?" + query,
  );
  const invalid = result.status === 422;
  if (!result.ok && !invalid)
    throw new Error(
      t("Не удалось загрузить расходы.", "Could not load expenses."),
    );
  const report: Report = invalid
    ? {
        totals: [],
        days: [],
        activities: [],
        projects: [],
        by_project: [],
        items: [],
      }
    : await result.json();
  const count = report.totals.reduce((n, row) => n + row.count, 0);
  const unknown = report.totals.find((row) => !row.currency)?.count || 0;
  const dayGroups = Map.groupBy(report.days, (row) => row.day);
  const activities = Map.groupBy(report.activities, (row) => row.activity);
  const projectGroups = Map.groupBy(report.by_project, (row) => row.project_id);
  const projectNames = new Map(report.projects.map((p) => [p.id, p.name]));
  const dayPeaks = new Map<string, number>();
  for (const row of report.days) {
    if (row.currency)
      dayPeaks.set(
        row.currency,
        Math.max(dayPeaks.get(row.currency) || 0, Number(row.amount)),
      );
  }
  const page = Number(query.get("page") || 1);
  function link(values: Record<string, string>) {
    const next = new URLSearchParams(query);
    if (admin) next.set("scope", "all");
    for (const [key, value] of Object.entries(values)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    return "/expenses?" + next.toString();
  }
  const heading = "mb-4 text-lg font-bold";
  const label = "grid gap-1.5 text-sm font-semibold text-muted";
  return (
    <AppShell
      section="Расходы"
      userName={user.display_name}
      isAdmin={user.is_admin}
    >
      <main id="main-content" className={content}>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className={pageTitle}>{t("Расходы", "Expenses")}</h1>
            <p className={pageLead}>
              {t(
                "Стоимость генерации по дням, проектам и этапам работы.",
                "Generation costs by day, project and production stage.",
              )}
            </p>
          </div>
          {user.is_admin && (
            <nav
              className="flex gap-2"
              aria-label={t("Область отчёта", "Report scope")}
            >
              <Link
                className={admin ? secondaryButton : primaryButton}
                href="/expenses"
              >
                {t("Мои расходы", "My expenses")}
              </Link>
              <Link
                className={admin ? primaryButton : secondaryButton}
                href="/expenses?scope=all"
              >
                {t("Все пользователи", "All users")}
              </Link>
            </nav>
          )}
        </div>
        <form
          action="/expenses"
          className={workPanel + " mb-4 flex flex-wrap items-end gap-3"}
        >
          {admin && <input type="hidden" name="scope" value="all" />}
          {query.has("video") && (
            <input type="hidden" name="video" value={query.get("video")!} />
          )}
          <label className={label}>
            {t("С даты", "From")}
            <input
              className={field}
              type="date"
              name="start"
              defaultValue={query.get("start") || ""}
            />
          </label>
          <label className={label}>
            {t("По дату", "Through")}
            <input
              className={field}
              type="date"
              name="end"
              defaultValue={query.get("end") || ""}
            />
          </label>
          <label className={label + " min-w-40 grow"}>
            {t("Проект", "Project")}
            <select
              className={field}
              name="project"
              defaultValue={query.get("project") || ""}
            >
              <option value="">{t("Все проекты", "All projects")}</option>
              {report.projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          {admin && (
            <label className={label}>
              {t("Пользователь", "User")}
              <select
                className={field}
                name="owner"
                defaultValue={query.get("owner") || ""}
              >
                <option value="">{t("Все пользователи", "All users")}</option>
                {report.owners?.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.email}
                  </option>
                ))}
              </select>
            </label>
          )}
          <button className={primaryButton}>{t("Применить", "Apply")}</button>
          {query.size > 0 && (
            <Link
              className={secondaryButton}
              href={admin ? "/expenses?scope=all" : "/expenses"}
            >
              {t("Сбросить", "Reset")}
            </Link>
          )}
        </form>
        <nav
          aria-label={t("Период отчёта", "Report period")}
          className="mb-4 flex flex-wrap gap-2"
        >
          {[7, 30].map((days) => {
            const today = new Date().toLocaleDateString("en-CA", {
              timeZone: "Europe/Moscow",
            });
            const first = new Date(today + "T00:00:00Z");
            first.setUTCDate(first.getUTCDate() - days + 1);
            return (
              <Link
                className={secondaryButton}
                key={days}
                href={link({
                  start: first.toISOString().slice(0, 10),
                  end: today,
                  page: "",
                })}
              >
                {days} {t("дней", "days")}
              </Link>
            );
          })}
          <Link
            className={secondaryButton}
            href={link({ start: "", end: "", page: "" })}
          >
            {t("Всё время", "All time")}
          </Link>
        </nav>
        {query.has("video") && (
          <p className="mb-4 text-muted">
            {t("Расходы ролика", "Video expenses")} ·{" "}
            {report.items[0]?.video ?? query.get("video")}
          </p>
        )}
        {invalid ? (
          <p className={workPanel} role="alert">
            {t(
              "Проверьте фильтры. Конечная дата должна быть не раньше начальной.",
              "Check the filters. The end date must be on or after the start date.",
            )}
          </p>
        ) : (
          <>
            <section
              className="mb-5 grid gap-3 md:grid-cols-[2fr_1fr_1fr]"
              aria-label={t("Сводка", "Summary")}
            >
              <div className={workPanel}>
                <h2 className="text-sm text-muted">
                  {query.has("start") || query.has("end")
                    ? t("Расходы за период", "Period spend")
                    : t("Общие расходы", "Total spend")}
                </h2>
                <p className="mt-2 text-3xl font-bold tabular-nums text-accent">
                  {amounts(report.totals, t)}
                </p>
              </div>
              <div className={workPanel}>
                <h2 className="text-sm text-muted">
                  {t("Операции", "Operations")}
                </h2>
                <p className="mt-2 text-3xl font-bold tabular-nums">{count}</p>
              </div>
              <div className={workPanel}>
                <h2 className="text-sm text-muted">
                  {t("Без известной цены", "Unpriced operations")}
                </h2>
                <p className="mt-2 text-3xl font-bold tabular-nums">
                  {unknown}
                </p>
              </div>
            </section>
            {count === 0 ? (
              <section className={workPanel}>
                <h2 className={heading}>
                  {t("Расходов пока нет", "No expenses yet")}
                </h2>
                <p className="text-muted">
                  {t(
                    "Здесь появятся новые вызовы моделей и заказы генерации, подходящие под выбранные фильтры.",
                    "New model calls and generation orders matching these filters will appear here.",
                  )}
                </p>
              </section>
            ) : (
              <>
                <div className="mb-5 grid gap-4 lg:grid-cols-2">
                  <section className={workPanel}>
                    <h2 className={heading}>
                      {t("По дням", "By day")}{" "}
                      <span className="text-sm font-medium text-muted">
                        {t("МСК", "MSK")}
                      </span>
                    </h2>
                    <div className="max-h-80 overflow-y-auto">
                      {Array.from(dayGroups)
                        .reverse()
                        .map(([day, rows]) => (
                          <Link
                            key={day}
                            href={link({ start: day, end: day, page: "" })}
                            className="flex justify-between gap-4 border-t border-line py-2.5 hover:text-accent"
                          >
                            <time dateTime={day}>
                              {new Intl.DateTimeFormat(t("ru-RU", "en-GB"), {
                                dateStyle: "medium",
                                timeZone: "UTC",
                              }).format(new Date(day))}
                            </time>
                            <span className="grid min-w-28 gap-1.5 text-right">
                              {rows
                                .filter((row) => row.currency)
                                .map((row) => (
                                  <span
                                    key={row.currency}
                                    className="grid gap-1"
                                  >
                                    <strong className="tabular-nums">
                                      {money(row, t)}
                                    </strong>
                                    <span
                                      aria-hidden="true"
                                      className="block h-1 overflow-hidden rounded bg-tint"
                                    >
                                      <span
                                        className="block h-full rounded bg-action"
                                        style={{
                                          width:
                                            (dayPeaks.get(row.currency!)
                                              ? (Number(row.amount) /
                                                  dayPeaks.get(
                                                    row.currency!,
                                                  )!) *
                                                100
                                              : 0) + "%",
                                        }}
                                      />
                                    </span>
                                  </span>
                                ))}
                              {rows.some((r) => !r.currency) && (
                                <small className="text-muted">
                                  {t("Без цены", "Unpriced")} ·{" "}
                                  {rows.find((r) => !r.currency)?.count}
                                </small>
                              )}
                            </span>
                          </Link>
                        ))}
                    </div>
                  </section>
                  <section className={workPanel}>
                    <h2 className={heading}>
                      {t("На что потрачено", "Spend by activity")}
                    </h2>
                    <dl className="max-h-80 overflow-y-auto">
                      {Array.from(activities).map(([key, rows]) => (
                        <div
                          key={key}
                          className="flex justify-between gap-4 border-t border-line py-2.5"
                        >
                          <dt>{activityName(key, t)}</dt>
                          <dd className="font-bold tabular-nums">
                            {amounts(rows, t)}
                          </dd>
                        </div>
                      ))}
                    </dl>
                  </section>
                </div>
                <section className={workPanel + " mb-5"}>
                  <h2 className={heading}>{t("По проектам", "By project")}</h2>
                  <dl className="max-h-64 overflow-y-auto">
                    {Array.from(projectGroups).map(([id, rows]) => (
                      <div
                        key={id || "library"}
                        className="flex justify-between gap-4 border-t border-line py-2.5"
                      >
                        <dt>
                          {id ? (
                            <Link
                              className="text-accent"
                              href={link({ project: id, page: "" })}
                            >
                              {projectNames.get(id) ||
                                t("Удалённый проект", "Deleted project")}
                            </Link>
                          ) : (
                            t("Личная библиотека", "Personal library")
                          )}
                        </dt>
                        <dd className="font-bold tabular-nums">
                          {amounts(rows, t)}
                        </dd>
                      </div>
                    ))}
                  </dl>
                </section>
                <section className={workPanel}>
                  <h2 className={heading}>
                    {t("История операций", "Operation history")}
                  </h2>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-sm">
                      <thead className="text-muted">
                        <tr>
                          {[
                            t("Дата · МСК", "Date · MSK"),
                            t("Операция и модель", "Activity and model"),
                            t("Проект и ролик", "Project and video"),
                            t("Стоимость", "Cost"),
                          ].map((name) => (
                            <th key={name} className="p-2">
                              {name}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {report.items.map((row) => (
                          <tr
                            key={row.id}
                            className="border-t border-line align-top"
                          >
                            <td className="p-2 tabular-nums">
                              {timestamp(row.occurred_at, t)}
                            </td>
                            <td className="p-2">
                              <strong>{activityName(row.activity, t)}</strong>
                              <div className="text-muted">
                                {row.provider} · {row.model}
                              </div>
                              <div className="text-xs text-muted">
                                {usageLabel(row.usage, t)}
                              </div>
                            </td>
                            <td className="p-2">
                              {row.project ||
                                (row.project_id
                                  ? t("Удалённый проект", "Deleted project")
                                  : t("Личная библиотека", "Personal library"))}
                              {row.video && (
                                <div>
                                  {admin ? (
                                    row.video
                                  ) : (
                                    <Link
                                      className="text-accent"
                                      href={`/projects/${row.project_id}/videos/${row.video_id}`}
                                    >
                                      {row.video}
                                    </Link>
                                  )}
                                </div>
                              )}
                              {admin && (
                                <div className="text-muted">{row.email}</div>
                              )}
                            </td>
                            <td className="p-2">
                              <strong className="tabular-nums">
                                {money(row, t)}
                              </strong>
                              <div className="text-xs text-muted">
                                {row.basis === "estimated"
                                  ? t("По тарифу", "Rate estimate")
                                  : row.basis === "reported"
                                    ? t(
                                        "По данным провайдера",
                                        "Provider reported",
                                      )
                                    : t(
                                        "Вне суммы расходов",
                                        "Excluded from total",
                                      )}
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <nav
                    className="mt-4 flex gap-3"
                    aria-label={t(
                      "Страницы операций",
                      "Operation history pages",
                    )}
                  >
                    {page > 1 && (
                      <Link
                        className={secondaryButton}
                        href={link({ page: String(page - 1) })}
                      >
                        {t("Назад", "Previous")}
                      </Link>
                    )}
                    {page * 40 < count && (
                      <Link
                        className={secondaryButton}
                        href={link({ page: String(page + 1) })}
                      >
                        {t("Дальше", "Next")}
                      </Link>
                    )}
                  </nav>
                </section>
              </>
            )}
          </>
        )}
      </main>
    </AppShell>
  );
}
