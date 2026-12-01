"use server";

import { revalidatePath } from "next/cache";
import { projectRequest } from "@/lib/projects";
import type { SubtitleStyle } from "./studio";

export async function saveSubtitles(project: string, folder: string, style: SubtitleStyle, version: number) {
  try {
    const response = await projectRequest(`/api/v1/projects/${encodeURIComponent(project)}/montage/${encodeURIComponent(folder)}/subtitles`, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ style, version }),
    });
    if (!response.ok) return { status: response.status };
    const result = await response.json() as { version: number };
    revalidatePath("/montage");
    revalidatePath("/projects/[id]/knowledge", "page");
    return { status: 200, version: result.version };
  } catch {
    return { status: 503 };
  }
}
