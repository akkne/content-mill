import { SubtitleStudio, type SubtitlePreset, type StyleFolder } from "./subtitles/studio";
import { openPublicRoute } from "@/lib/public-links";
import { EditingNav } from "./editing-nav";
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
  const section = query.tab === "subtitles" || query.tab === "animations" ? query.tab : "montage";
  const project = projects.find(p => p.id === route.project) ?? projects[0];
  const selected = project?.id ?? "";
  const projectCode = project?.public_id ?? "";
  const [catalog, copies] = await Promise.all([
    projectRequest("/api/v1/" + section),
    selected && projectRequest(`/api/v1/projects/${selected}/${section}`),
  ]);
  let studio;
  if (!catalog.ok || (copies && !copies.ok)) {
    studio = <p role="alert">{t("Не удалось загрузить шаблоны монтажа.", "Could not load editing templates.")}</p>;
  } else if (section === "subtitles") {
    studio = <SubtitleStudio key={selected} projects={projects} project={project}
      presets={await catalog.json() as SubtitlePreset[]} folders={copies ? await copies.json() as StyleFolder[] : []}/>;
  } else if (section === "animations") {
    studio = <AnimationStudio key={selected} projectCode={projectCode} project={selected} projects={projects}
      presets={await catalog.json() as Preset[]} library={copies ? await copies.json() as Library : {items:[], styles:[], references:[]}}/>;
  } else {
    studio = <Catalog projectCode={projectCode} templates={await catalog.json() as Template[]}
      selected={selected} projects={projects} installed={copies ? await copies.json() : []}/>;
  }
  return <AppShell userName={user.display_name} section="Монтаж">
    <main className={content} id="main-content">
      <h1 className={pageTitle + " mb-5"}>{t("Шаблоны монтажа", "Editing templates")}</h1>
      <EditingNav active={section} project={projectCode} />
      {studio}
    </main>
  </AppShell>;
}
