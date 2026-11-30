import { projectRequest } from "@/lib/projects";
import { publicLinks } from "@/lib/public-links";

export async function GET(request: Request, { params }: { params: Promise<{ node: string; version: string }> }) {
  const { node, version } = await params;
  if (!/^n-\d{6,10}$/.test(node) || !/^\d+$/.test(version)) return new Response(null, { status: 404 });
  const links = await publicLinks({ node: [node] });
  const file = links.node[node];
  if (!file) return new Response(null, { status: 404 });
  const attachment = new URL(request.url).searchParams.has("download") ? "&attachment=true" : "";
  const result = await projectRequest(`/api/v1/projects/${file.project}/nodes/${file.id}/download?version=${version}${attachment}`);
  if (!result.ok) return new Response(null, { status: result.status });
  const { url } = await result.json() as { url: string };
  return new Response(null, { status: 307, headers: { Location: url, "Cache-Control": "private, no-store" } });
}
