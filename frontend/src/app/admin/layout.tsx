import Link from "next/link";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { requireAdminHost } from "@/lib/admin";
import { accessCookie } from "@/lib/session";
import { fetchCurrentUser } from "@/lib/backend";
import { getTranslator } from "@/lib/server-language";
import { AdminControls } from "./controls";

export default async function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  await requireAdminHost();
  const token = (await cookies()).get(accessCookie)?.value;
  const user = token && (await fetchCurrentUser(token));
  if (!user) redirect("/login");
  const t = await getTranslator();
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b bg-white px-6 py-3">
        <strong>Content Mill CRM</strong>
        {user.is_admin && (
          <nav className="flex gap-4 text-blue-800">
            <Link href="/admin">{t("Пользователи", "Users")}</Link>
            <Link href="/admin/expenses">{t("Расходы", "Expenses")}</Link>
          </nav>
        )}
        <span className="ml-auto">{user.display_name}</span>
        <AdminControls />
      </header>
      <main className="mx-auto grid max-w-screen-2xl gap-5 p-4 sm:p-8">
        {user.is_admin ? (
          children
        ) : (
          <p role="alert">
            {t(
              "Для входа в CRM нужен доступ администратора.",
              "Administrator access is required to enter the CRM.",
            )}
          </p>
        )}
      </main>
    </div>
  );
}
