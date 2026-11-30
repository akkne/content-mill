import { publicLinks } from "@/lib/public-links";
import Link from "next/link";
import { adminData } from "@/lib/admin";
import { getTranslator } from "@/lib/server-language";
import { field, secondaryButton } from "../ui-styles";
import { crmLink, pageNumber, Pager, type AdminUser } from "./directory";

export default async function Directory({
  searchParams,
}: {
  searchParams: Promise<{ q?: string; page?: string }>;
}) {
  const params = await searchParams;
  const q = String(params.q ?? "")
    .trim()
    .slice(0, 160);
  const page = pageNumber(params.page);
  const query = new URLSearchParams({ q, offset: String((page - 1) * 40) });
  const data = await adminData<{ items: AdminUser[]; has_more: boolean }>(
    "users?" + query,
  );
  const links = await publicLinks({ owner: data.items.map(u => u.id) });
  const t = await getTranslator();
  return (
    <>
      <h1 className="text-2xl font-bold">{t("Пользователи", "Users")}</h1>
      <form className="flex max-w-xl gap-2" action="/admin">
        <input
          className={field}
          type="search"
          name="q"
          defaultValue={q}
          maxLength={160}
          aria-label={t("Имя или email", "Name or email")}
          placeholder={t("Имя или email", "Name or email")}
        />
        <button className={secondaryButton}>{t("Найти", "Search")}</button>
      </form>
      <div className="overflow-x-auto">
        <table className="w-full border-collapse bg-white text-left [&_td]:border-b [&_td]:p-3 [&_th]:bg-slate-100 [&_th]:p-3">
          <thead>
            <tr>
              <th>{t("Пользователь", "User")}</th>
              <th>Email</th>
              <th>{t("Проекты", "Projects")}</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((user) => (
              <tr key={user.id}>
                <td>
                  <Link className={crmLink} href={"/admin/users/" + links.owner[user.id].code}>
                    {user.display_name}
                  </Link>
                </td>
                <td>{user.email}</td>
                <td>{user.project_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!data.items.length && (
        <p>{t("Пользователи не найдены.", "No matching users.")}</p>
      )}
      <Pager page={page} more={data.has_more} path="/admin" filters={{ q }} />
    </>
  );
}
