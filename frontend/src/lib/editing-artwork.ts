import { projectRequest } from "@/lib/projects";

export async function editingArtwork(section: "transitions" | "effects", filename: string) {
  const response = await projectRequest(`/api/v1/editing/artwork/${section}/${encodeURIComponent(filename)}`);
  return new Response(response.body, {
    status: response.status,
    headers: {
      "Content-Type": response.headers.get("Content-Type") ?? "application/octet-stream",
      "Cache-Control": "private, no-cache",
    },
  });
}
