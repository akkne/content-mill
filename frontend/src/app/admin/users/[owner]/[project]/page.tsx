import { openPublicRoute } from "@/lib/public-links";
import Link from "next/link";
import { notFound } from "next/navigation";
import { adminData } from "@/lib/admin";
import { getTranslator } from "@/lib/server-language";
import type { KnowledgeNode } from "@/lib/knowledge";
import { AgentAccess } from "@/app/projects/[id]/agent-access";
import { crmLink } from "../../../directory";

type Node = Pick<
  KnowledgeNode,
  "id" | "public_id" | "parent_id" | "kind" | "name" | "folder_role"
>;
type Library = {
  name: string;
  nodes: Node[];
  videos: { title: string; node_id: string }[];
};
type Preview = {
  versions: number[];
  selected: number | null;
  content?: string;
  url?: string;
};

export default async function ProjectLibrary({
  params,
  searchParams,
}: {
  params: Promise<{ owner: string; project: string }>;
  searchParams: Promise<{ node?: string; version?: string; view?: string }>;
}) {
  const codes = await params;
  const query = await searchParams;
  const { owner, project, node: nodeId } = await openPublicRoute("/admin/users/[owner]/[project]", codes, query, ["node"]);
  const api =
    "users/" +
    encodeURIComponent(owner) +
    "/projects/" +
    encodeURIComponent(project);
  const data = await adminData<Library>(api);
  const t = await getTranslator();
  const byId = new Map(data.nodes.map((n) => [n.id, n]));
  const node = nodeId ? byId.get(nodeId) : undefined;
  if (query.node && !node) notFound();
  const videos = query.view === "videos";
  const path = "/admin/users/" + codes.owner + "/" + codes.project;
  function href(id?: string, version?: number) {
    const search = new URLSearchParams();
    if (videos) search.set("view", "videos");
    if (id) search.set("node", byId.get(id)!.public_id);
    if (version) search.set("version", String(version));
    return path + "?" + search;
  }
  const children = data.nodes
    .filter((n) => n.parent_id === (node?.id ?? null))
    .sort(
      (a, b) =>
        Number(b.kind === "folder") - Number(a.kind === "folder") ||
        a.name.localeCompare(b.name),
    );
  const preview =
    node && node.kind !== "folder"
      ? await adminData<Preview>(
          api +
            "/nodes/" +
            node.id +
            (query.version
              ? "?version=" + encodeURIComponent(query.version)
              : ""),
        )
      : undefined;
  const reels = data.videos;
  return (
    <>
      <div>
        <Link className={crmLink} href={"/admin/users/" + codes.owner}>
          {t("← Проекты пользователя", "← User projects")}
        </Link>
        <h1 className="mt-2 text-2xl font-bold">{data.name}</h1>
      </div>
      <nav className="flex flex-wrap gap-5 border-b pb-3">
        <Link className={crmLink} href={path}>
          {t("База знаний", "Knowledge base")}
        </Link>
        <Link className={crmLink} href={path + "?view=videos"}>
          {t("Готовые ролики", "Generated videos")} · {reels.length}
        </Link>
        <Link
          className={crmLink}
          href={"/admin/expenses?" + new URLSearchParams(codes)}
        >
          {t("Расходы проекта", "Project expenses")}
        </Link>
      </nav>
      <section className="grid gap-3 border border-slate-200 bg-white p-5">
        {node && (
          <Link
            className={crmLink}
            href={href(videos ? undefined : (node.parent_id ?? undefined))}
          >
            {t("← Назад", "← Back")}
          </Link>
        )}
        <h2 className="text-lg font-bold">
          {node?.name ??
            (videos
              ? t("Готовые ролики", "Generated videos")
              : t("База знаний", "Knowledge base"))}
        </h2>
        {preview && node ? (
          <>
            {preview.versions.length > 0 && (
              <nav
                className="flex flex-wrap gap-2"
                aria-label={t("Версии файла", "File versions")}
              >
                {preview.versions.map((v) => (
                  <Link
                    className={crmLink}
                    key={v}
                    aria-current={preview.selected === v ? "page" : undefined}
                    href={href(node.id, v)}
                  >
                    {t("Версия", "Version")} {v}
                  </Link>
                ))}
              </nav>
            )}
            {preview.content !== undefined && (
              <pre className="whitespace-pre-wrap break-words text-sm">
                {preview.content || t("Пустой документ", "Empty document")}
              </pre>
            )}
            {preview.url && (
              <>
                {node.kind === "video" && (
                  <video
                    key={preview.url}
                    controls
                    preload="metadata"
                    className="max-h-[65vh] max-w-full"
                    src={preview.url}
                  />
                )}
                {node.kind === "audio" && <audio controls src={preview.url} />}
                {node.kind === "image" && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    className="max-h-[65vh] object-contain"
                    src={preview.url}
                    alt={node.name}
                  />
                )}
                <a
                  className={crmLink}
                  href={preview.url}
                  target="_blank"
                  rel="noreferrer"
                >
                  {t("Открыть файл в новой вкладке", "Open file in a new tab")}
                </a>
              </>
            )}
          </>
        ) : videos ? (
          <>
            {reels.map((v) => (
              <Link className={crmLink} key={v.node_id} href={href(v.node_id)}>
                {v.title}
              </Link>
            ))}
            {!reels.length && (
              <p>
                {t("Готовых роликов пока нет.", "No generated videos yet.")}
              </p>
            )}
          </>
        ) : (
          <>
            {children.map((n) => (
              <Link className={crmLink} key={n.id} href={href(n.id)}>
                {n.name}
                {n.kind === "folder" ? "/" : ""}
              </Link>
            ))}
            {!children.length && (
              <p>{t("Папка пуста.", "This folder is empty.")}</p>
            )}
          </>
        )}
      </section>
      <AgentAccess projectId={project} />
    </>
  );
}
