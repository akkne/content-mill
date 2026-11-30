import { openPublicRoute } from "@/lib/public-links";
import { randomUUID } from "node:crypto";
import { loadVideos, type VideoOptions } from "@/lib/videos";
import { Wizard } from "./wizard";

export default async function NewVideo({
  params, searchParams,
}: {
  searchParams: Promise<{montage?: string}>;
  params: Promise<{ id: string }>;
}) {
  const { id: code } = await params;
  const { project: id, montage } = await openPublicRoute("/projects/[project]/videos/new", { project: code }, await searchParams, ["montage"]);
  return (
    <Wizard
      initialMontage={montage}
      projectCode={code}
      projectId={id}
      initialCreationId={randomUUID()}
      data={await loadVideos<VideoOptions>(id, "/options")}
    />
  );
}
