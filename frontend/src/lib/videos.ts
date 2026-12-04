import type { VideoFailure } from "./video-failure";
import { getTranslator } from "@/lib/server-language";
import "server-only";
import { notFound } from "next/navigation";
import { projectRequest } from "./projects";

export type VideoSource = {
  id: string;
  name: string;
  version: number;
  format?: string;
  selected?: boolean;
  path?: string;
  node_id?: string;
  parent_id?: string | null;
  character_id?: string | null;
};
export type VideoOptions = {
  project: string;
  products: string[];
  knowledge_products: { id: string; name: string; versions: string[] }[];
  montages: { id: string; slug: string; name: string; english: string | null }[];
  folders: { id: string; parent_id: string | null; name: string }[];
  sources: VideoSource[];
  avatars: {id:string;name:string;default_voice_id:string|null}[];
  lipsync_available: boolean;
  cast_voices: {id:string;name:string;preview:string|null;external_id:string}[];
  voices: Record<string, string>;
  defaults: { duration: number; editing_style: string };
  options: {
    method: string[];
    editing_style: string[];
    platform: string[];
    duration: number[];
    language: string[];
  };
};
export type VideoCard = {
  public_id: string;
  id: string;
  title: string;
  status: string;
  created_at: string;
  duration: number;
  platform: string;
};
export type ProjectVideo = Omit<VideoCard, "duration" | "platform"> & {
  generation_started_at: string | null;
  generation_finished_at: string | null;
  expenses: import("@/app/expenses/format").Total[];
  motion_title?: {ru:string; en:string} | null;
  settings: {
    edit_profile?: "edit" | "numbers" | "story";
    montage_title?: string;
    montage_slug?: string;
    product_video_model?: string;
    music?: { name: string } | null;
    montage_english_title?: string | null;
    narration_first?: boolean;
    narrator?: {name: string} | null;
    production?: { location?: string; narration_measurement?: { recorded_ms: number; target_words: number }; stop_requested?: boolean; photo_issue?: {id:string;scene:number;start_frame:number;end_frame:number;reasons:string[];brief:{subject:string;cue:string;era?:string|null;place?:string|null;query:string;image_type:"documentary"|"illustrative"}}; reel_ms?: number; motion_export?: { project: string }; stage: string; clip_model?: string; index?: number; line?: number; operation?: string; error?: string; failure?: VideoFailure; files?: Record<string, { node: string; version: string }> };
    short_shots?: boolean;
    presenter_photo_id?: string;
    speaker_source_id?: string;
    library_voice_id?: string;
    voice?: string;
    duration: number;
    platform: string;
    method: string;
    editing_style?: string;
    sources: (VideoSource & { node_id: string; format: string })[];
    publication?: string;
  };
  progress: number;
  script: string;
  caption: string;
  journal: string[];
};

export async function videoRequest(project: string, path = "", body?: object) {
  return projectRequest(
    `/api/v1/projects/${encodeURIComponent(project)}/videos${path}`,
    body && {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    },
  );
}

export async function loadVideos<T>(project: string, path = ""): Promise<T> {
  const t = await getTranslator();
  const response = await videoRequest(project, path);
  if (response.status === 404) notFound();
  if (!response.ok) throw new Error(t("Не удалось загрузить ролики проекта", "Could not load project videos"));
  return response.json();
}
