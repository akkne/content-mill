import { fetchCurrentUser } from "@/lib/backend";
import { loadProjects } from "@/lib/projects";
import { accessCookie } from "@/lib/session";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";

export default async function Montage({
  searchParams,
}: {
  searchParams: Promise<{ project?: string }>;
}) {
  const token = (await cookies()).get(accessCookie)?.value;
  const user = token && (await fetchCurrentUser(token));
  if (!user) redirect("/login");
  const projects = await loadProjects();
  const selected = (await searchParams).project;
  const project =
    projects.find((p) => p.id === selected)?.id ?? projects[0]?.id ?? "";
  redirect(project ? `/projects/${project}/videos/new` : "/projects");
}
