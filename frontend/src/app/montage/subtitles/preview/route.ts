import { projectRequest } from "@/lib/projects";

export async function GET(request: Request) {
  const response = await projectRequest("/api/v1/subtitles/preview" + new URL(request.url).search);
  return new Response(response.body, {
    status: response.status,
    headers: {
      "Content-Type": response.headers.get("Content-Type") ?? "application/octet-stream",
      "Cache-Control": response.ok ? "private, max-age=3600" : "no-store",
    },
  });
}
