import Link from "next/link";
import { getTranslator } from "@/lib/server-language";

export const crmLink = "font-medium text-blue-800 underline underline-offset-2";
export type AdminUser = {
  id: string;
  display_name: string;
  email: string;
  project_count: number;
};
export function pageNumber(value?: string) {
  return Math.max(1, Math.min(1_000_000, Math.floor(Number(value)) || 1));
}
export async function Pager({
  path,
  filters,
  page,
  more,
}: {
  path: string;
  filters: Record<string, string>;
  page: number;
  more: boolean;
}) {
  const t = await getTranslator();
  const href = (n: number) =>
    path + "?" + new URLSearchParams({ ...filters, page: String(n) });
  return (
    <nav className="flex gap-4">
      {page > 1 && (
        <Link className={crmLink} href={href(page - 1)}>
          {t("Назад", "Previous")}
        </Link>
      )}
      {more && (
        <Link className={crmLink} href={href(page + 1)}>
          {t("Дальше", "Next")}
        </Link>
      )}
    </nav>
  );
}
