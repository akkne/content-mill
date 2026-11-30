import "server-only";
import { headers } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { isAdminHost } from "./admin-host";
import { projectRequest } from "./projects";
import { getTranslator } from "./server-language";

export async function requireAdminHost() {
  if (!isAdminHost((await headers()).get("host"))) notFound();
}

export async function adminData<T>(path: string): Promise<T> {
  await requireAdminHost();
  const response = await projectRequest("/api/v1/admin/" + path);
  if (response.status === 401) redirect("/login");
  if ([403, 404, 422].includes(response.status)) notFound();
  if (!response.ok) {
    const t = await getTranslator();
    throw new Error(
      t("Не удалось загрузить данные CRM.", "Could not load CRM data."),
    );
  }
  return response.json();
}
