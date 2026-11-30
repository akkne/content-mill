import { publicLinks } from "@/lib/public-links";

export async function GET(request: Request, { params }: { params: Promise<{ id: string; node: string; version: string }> }) {
  const { id, node, version } = await params;
  if (!/^\d+$/.test(version)) return new Response(null, { status: 404 });
  const links = await publicLinks({ project: [id], node: [node] });
  const file = links.node[node];
  if (!file?.project || file.project !== links.project[id]?.id) return new Response(null, { status: 404 });
  return new Response(null, {
    status: 307, headers: { Location: `/files/${file.code}/${version}${new URL(request.url).search}`, "Cache-Control": "private, no-store" },
  });
}
