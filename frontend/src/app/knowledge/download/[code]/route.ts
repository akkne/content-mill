import { projectRequest } from "@/lib/projects";
import { publicLinks } from "@/lib/public-links";
import { getTranslator } from "@/lib/server-language";

export async function GET(request: Request, { params }: { params: Promise<{ code: string }> }) {
  const { code } = await params;
  const t = await getTranslator();
  const missing = () => new Response(t("Папка недоступна.", "Folder unavailable."), { status: 404 });
  if (!/^[np]-\d{6,10}$/.test(code)) return missing();

  const kind = code.startsWith("p-") ? "project" : "node";
  const links = await publicLinks({ [kind]: [code] });
  const item = links[kind][code];
  if (!item) return missing();

  const project = kind === "project" ? item.id : item.project;
  const query = kind === "node" ? `?folder_id=${item.id}` : "";
  const response = await projectRequest(`/api/v1/projects/${project}/nodes/download-zip${query}`, { signal: request.signal });
  if (response.status === 404) return missing();
  if (!response.ok) return new Response(t("Не удалось скачать папку.", "Could not download the folder."), { status: response.status });

  return new Response(response.body, {
    headers: {
      "Content-Type": "application/zip",
      "Content-Disposition": response.headers.get("Content-Disposition")!,
      "Content-Length": response.headers.get("Content-Length")!,
      "Cache-Control": "private, no-store",
    },
  });
}
