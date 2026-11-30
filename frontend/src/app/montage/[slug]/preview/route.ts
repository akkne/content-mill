import { projectRequest } from "@/lib/projects";

export async function GET(request: Request, { params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const range = request.headers.get("range");
  const sample = new URL(request.url).searchParams.get("sample");
  const query = sample === null ? "" : "?sample=" + encodeURIComponent(sample);
  const response = await projectRequest(`/api/v1/montage/${encodeURIComponent(slug)}/preview${query}`, {
    headers: range ? { Range: range } : {},
  });
  const headers = new Headers({ "Cache-Control": "private, no-cache" });
  for (const name of ["Content-Type", "Content-Length", "Content-Range", "Accept-Ranges", "ETag"]) {
    const value = response.headers.get(name);
    if (value) headers.set(name, value);
  }
  return new Response(response.body, { status: response.status, headers });
}
