import { openPublicRoute } from "@/lib/public-links";
import { randomUUID } from "node:crypto";
import { loadVideos, type VideoOptions } from "@/lib/videos";
import { loadMusic } from "@/lib/music";
import { Wizard } from "./wizard";

export default async function NewVideo({
  params, searchParams,
}: {
  searchParams: Promise<{montage?: string}>;
  params: Promise<{ id: string }>;
}) {
  const { id: code } = await params;
  const { project: id, montage } = await openPublicRoute("/projects/[project]/videos/new", { project: code }, await searchParams, ["montage"]);
  const [data, music] = await Promise.all([loadVideos<VideoOptions>(id, "/options"), loadMusic()]);
  return (
    <Wizard
      initialMontage={montage}
      projectCode={code}
      projectId={id}
      initialCreationId={randomUUID()}
      data={data}
      library={music}
    />
  );
}
