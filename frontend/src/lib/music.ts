import "server-only";
import { projectRequest } from "./projects";
import { getTranslator } from "./server-language";

export type MusicTrack = {
  id: string; version_id: string; code: string; version: number; revision: number;
  name: string; duration_ms: number; start_ms: number;
};
export type MusicWorkspace = {
  project: string; folder: string; tracks: MusicTrack[]; default_volume: number;
};

export async function loadMusic(): Promise<MusicWorkspace> {
  const response = await projectRequest("/api/v1/music/workspace", { method: "POST" });
  if (!response.ok) {
    const t = await getTranslator();
    throw new Error(t("Не удалось открыть библиотеку музыки.", "Could not open the music library."));
  }
  return response.json();
}
