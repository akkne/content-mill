"use server";

import { loadKnowledge } from "@/lib/knowledge";
import { projectRequest } from "@/lib/projects";
import { getTranslator } from "@/lib/server-language";
import { apiError } from "@/lib/api-error";
import { revalidatePath } from "next/cache";

export async function referenceTree(project: string) {
  return loadKnowledge(project);
}

export async function animationRequest(project: string, action: "detail" | "analyze" | "generate" | "preview" | "save" | "style", body: object, id = "") {
  const t = await getTranslator();
  const path = `/api/v1/projects/${encodeURIComponent(project)}/animations`;
  const suffix = action === "save" ? "" : action === "detail" || action === "style" ? "/" + encodeURIComponent(id) + (action === "style" ? "/style" : "") : "/" + action;
  try {
    const response = await projectRequest(path + suffix, action === "detail" ? undefined : {
      method: action === "style" ? "PUT" : "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify(body)
    });
    const result = await response.json();
    if (!response.ok) return { error: apiError(t, result.error?.message, t("Проверьте параметры анимации и повторите.", "Check the animation settings and try again.")) };
    if (action === "save" || action === "style") revalidatePath("/montage");
    return { data: result };
  } catch {
    return { error: t("Не удалось получить ответ сервера.", "Could not reach the server.") };
  }
}
