"use server";
import { publicLinks } from "@/lib/public-links";
import { failureCode, videoFailureMessage } from "@/lib/video-failure";
import { apiError } from "@/lib/api-error";
import { getTranslator } from "@/lib/server-language";

import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { videoRequest } from "@/lib/videos";

async function submitVideo(project: string, path: string, body: object): Promise<{ code: string } | { error: string }> {
  const t = await getTranslator();
  try {
    const res = await videoRequest(project, path, body);
    const result = await res.json();
    if (res.ok && typeof result.public_id === "string" && result.public_id) return { code: result.public_id };
    if (result.error?.failure?.stage === "script") {
      const failure = result.error.failure;
      return { error: [t("Подготовка сценария", "Script preparation"), videoFailureMessage(t, failure.reason), failureCode(failure)].join(" · ") };
    }
    return { error: apiError(t, result.error?.message, t("Не удалось сохранить ролик", "Could not save video")) };
  } catch {
    return { error: t("Сервер недоступен. Попробуйте ещё раз.", "Server unavailable. Try again.") };
  }
}

export async function createVideo(project: string, data: FormData) {
  return submitVideo(project, "", {
    ...Object.fromEntries(data),
    action: undefined,
    duration: Number(data.get("duration")),
    music: data.has("music") ? JSON.parse(String(data.get("music"))) : undefined,
    characters: JSON.parse(String(data.get("characters") || "[]")),
    product_ids: data.getAll("product_ids"),
    sources: data.getAll("sources"),
    assemble: data.get("action") === "assemble",
  });
}

export async function saveVideo(project: string, video: string, data: FormData): Promise<string> {
  const action = String(data.get("action") || "");
  const result = await submitVideo(project, "/" + encodeURIComponent(video) + "/actions", {
    action, value: data.get("value") || "",
  });
  if ("error" in result) return result.error;
  revalidatePath("/projects/[id]/videos", "layout");
  if (action === "duplicate" || action === "delete") {
    const links = await publicLinks({ project: [project] });
    const base = `/projects/${links.project[project].code}/videos`;
    redirect(action === "duplicate" ? base + "/" + result.code : base);
  }
  return "";
}
