"use server";
import { projectRequest } from "@/lib/projects";
import { apiError } from "@/lib/api-error";
import { getTranslator } from "@/lib/server-language";

export async function saveMusicStart(track: string, start_ms: number, revision: number) {
  const t = await getTranslator();
  const response = await projectRequest(`/api/v1/music/${encodeURIComponent(track)}/start`, {
    method: "PUT", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ start_ms, revision }),
  });
  if (response.ok) return "";
  return apiError(t, (await response.json()).error?.message, t("Не удалось сохранить время начала.", "Could not save start time."));
}
