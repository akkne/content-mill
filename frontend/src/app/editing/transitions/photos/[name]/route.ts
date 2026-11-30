import { projectRequest } from "@/lib/projects";

export async function GET(_request: Request, { params }: { params: Promise<{ name: string }> }) {
  const { name } = await params;
  const response = await projectRequest("/api/v1/transitions/photos/" + encodeURIComponent(name));
  return new Response(response.body, {
    status: response.status, headers: { "Content-Type": response.headers.get("Content-Type") ?? "application/octet-stream", "Cache-Control": "private, no-cache" },
  });
}
