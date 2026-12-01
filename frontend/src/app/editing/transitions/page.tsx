import { PresetGallery } from "../preset-gallery";

export default async function Page({ searchParams }: { searchParams: Promise<{ project?: string }> }) {
  const { project } = await searchParams;
  return <PresetGallery library="transitions" project={project} />;
}
