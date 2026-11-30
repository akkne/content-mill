import { openPublicRoute, publicLinks } from "@/lib/public-links";
import Link from "next/link";
import { adminData } from "@/lib/admin";
import { getTranslator } from "@/lib/server-language";
import { ClientEditor } from "../../client-editor";
import { type ClientProject, modeLabels, type SalesMode } from "../../types";
import { crmLink, pageNumber, Pager, type AdminUser } from "../../directory";
import { field, secondaryButton } from "@/app/ui-styles";

export default async function UserProjects({
  params,
  searchParams,
}: {
  params: Promise<{ owner: string }>;
  searchParams: Promise<{ page?: string; q?: string; mode?: string }>;
}) {
  const { owner: ownerCode } = await params;
  const { owner } = await openPublicRoute("/admin/users/[owner]", { owner: ownerCode }, await searchParams);
  const t = await getTranslator();
  const labels = modeLabels(t);
  const filter = await searchParams;
  const mode = Object.hasOwn(labels, String(filter.mode))
    ? (filter.mode as SalesMode)
    : "";
  const q = String(filter.q ?? "")
    .trim()
    .slice(0, 160);
  const page = pageNumber(filter.page);
  const query = new URLSearchParams({ q, offset: String((page - 1) * 40) });
  if (mode) query.set("mode", mode);
  const data = await adminData<{
    user: AdminUser;
    items: ClientProject[];
    totals: Partial<Record<SalesMode, number>>;
    durations: number[];
    styles: string[];
  }>("users/" + encodeURIComponent(owner) + "?" + query);
  const count = mode
    ? (data.totals[mode] ?? 0)
    : Object.values(data.totals).reduce((sum, n) => sum + n, 0);
  const links = await publicLinks({ project: data.items.map(p => p.id) });
  const path = "/admin/users/" + ownerCode;
  return (
    <>
      <div>
        <Link className={crmLink} href="/admin">
          {t("← Пользователи", "← Users")}
        </Link>
        <h1 className="mt-2 text-2xl font-bold">{data.user.display_name}</h1>
        <p>{data.user.email}</p>
      </div>
      <Link className={crmLink} href={"/admin/expenses?owner=" + ownerCode}>
        {t("Расходы пользователя", "User expenses")}
      </Link>
      <h2 className="text-xl font-semibold">
        {t("Проекты", "Projects")} · {count}
      </h2>
      <form
        action={path}
        className="flex max-w-2xl flex-wrap gap-2 sm:flex-nowrap"
      >
        <input
          className={field}
          type="search"
          name="q"
          defaultValue={q}
          maxLength={160}
          aria-label={t("Название проекта", "Project name")}
          placeholder={t("Название проекта", "Project name")}
        />
        <select
          className={field}
          name="mode"
          defaultValue={mode}
          aria-label={t("Модель продажи", "Sales model")}
        >
          <option value="">{t("Все модели", "All sales models")}</option>
          {Object.entries(labels).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
        <button className={secondaryButton}>{t("Найти", "Search")}</button>
      </form>
      <div className="divide-y border border-slate-200 bg-white">
        {data.items.map((p) => (
          <section key={p.id} className="p-4">
            <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2">
              <Link className={crmLink + " text-lg"} href={path + "/" + links.project[p.id].code}>
                {p.name}
              </Link>
              <span>{labels[p.sales_mode]}</span>
              <span>
                {t("Ролики", "Videos")} · {p.video_count}
              </span>
              <Link
                className={crmLink}
                href={
                  "/admin/expenses?" +
                  new URLSearchParams({ owner: ownerCode, project: links.project[p.id].code })
                }
              >
                {t("Расходы проекта", "Project expenses")}
              </Link>
            </div>
            <details className="mt-2">
              <summary className="cursor-pointer">
                {t("Условия и настройки", "Agreement and settings")}
              </summary>
              <ClientEditor
                client={p}
                durations={data.durations}
                styles={data.styles}
              />
            </details>
          </section>
        ))}
      </div>
      {!data.items.length && (
        <p>{t("Проекты не найдены.", "No matching projects.")}</p>
      )}
      <Pager
        path={path}
        page={page}
        more={page * 40 < count}
        filters={{ q, mode }}
      />
    </>
  );
}
