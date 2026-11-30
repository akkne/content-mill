import { openPublicRoute } from "@/lib/public-links";
import Link from "next/link";
import { AnimationStudio, type Library, type Preset } from "./animation-studio";
import { AppShell } from "@/app/app-shell";
import { content, pageTitle } from "@/app/ui-styles";
import { fetchCurrentUser } from "@/lib/backend";
import { loadProjects, projectRequest } from "@/lib/projects";
import { getTranslator } from "@/lib/server-language";
import { accessCookie } from "@/lib/session";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { Catalog, type Template } from "./catalog";

export default async function Montage({ searchParams }: { searchParams: Promise<{ project?: string; tab?: string }> }) {
  const token = (await cookies()).get(accessCookie)?.value;
  const user = token && (await fetchCurrentUser(token));
  if (!user) redirect("/login");
  const t = await getTranslator();
  const [projects, query] = await Promise.all([loadProjects(), searchParams]);
  const route = await openPublicRoute("/montage", {}, query, ["project"]);
  const animations = query.tab === "animations";
  const section = animations ? "animations" : "montage";
  const selected = projects.find(p => p.id === route.project)?.id ?? projects[0]?.id ?? "";
  const projectCode = projects.find(p => p.id === selected)?.public_id ?? "";
  const [catalog,copies] = await Promise.all([projectRequest("/api/v1/"+section),selected && projectRequest(`/api/v1/projects/${selected}/${section}`)]);
  return <AppShell userName={user.display_name} section="Монтаж">
    <main className={content} id="main-content">
      <h1 className={pageTitle + " mb-5"}>{t("Шаблоны монтажа", "Editing templates")}</h1>
      <nav className="mb-5 flex gap-2 border-b border-line" aria-label={t("Разделы монтажа","Editing sections")}>
        {[[false,t("Примеры монтажа","Editing examples")],[true,t("Анимации","Animations")]].map(([active,label])=><Link key={String(label)} aria-current={animations===active?"page":undefined} className="border-b-2 border-transparent px-4 py-2 font-bold aria-[current=page]:border-accent aria-[current=page]:text-accent" href={`/montage?project=${projectCode}${active?"&tab=animations":""}`}>{label}</Link>)}
      </nav>
      {catalog.ok && (!copies || copies.ok)
        ? animations ? <AnimationStudio projectCode={projectCode} key={selected} project={selected} projects={projects} presets={await catalog.json() as Preset[]} library={copies ? await copies.json() as Library : {items:[],styles:[],references:[]}}/> : <Catalog projectCode={projectCode} templates={await catalog.json() as Template[]} selected={selected} projects={projects} installed={copies ? await copies.json() : []}/>
        : <p role="alert">{t("Не удалось загрузить шаблоны монтажа.", "Could not load editing templates.")}</p>}
    </main>
  </AppShell>;
}
