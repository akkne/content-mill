"use server";

import { projectRequest } from "@/lib/projects";
import { apiError } from "@/lib/api-error";
import { getTranslator } from "@/lib/server-language";
import { revalidatePath } from "next/cache";

export async function installMontage(project: string, slug: string) {
  const t = await getTranslator();
  try {
    const response = await projectRequest(`/api/v1/projects/${encodeURIComponent(project)}/montage/${encodeURIComponent(slug)}`, { method: "POST" });
    const result = await response.json();
    if (!response.ok) return apiError(t, result.error?.message, t("Не удалось добавить монтаж.", "Could not add the template."));
    revalidatePath("/montage");
    revalidatePath("/projects/[id]/knowledge", "page");
    return "";
  } catch {
    return t("Сервер недоступен. Попробуйте ещё раз.", "Server unavailable. Try again.");
  }
}
