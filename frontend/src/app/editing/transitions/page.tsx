import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { AppShell } from "@/app/app-shell";
import { EditingNav } from "@/app/montage/editing-nav";
import { content, pageTitle, workPanel } from "@/app/ui-styles";
import { fetchCurrentUser } from "@/lib/backend";
import { projectRequest } from "@/lib/projects";
import { getTranslator } from "@/lib/server-language";
import { accessCookie } from "@/lib/session";

type Preset = {
  slug: string; name: string; english: string; description: string; english_description: string;
  frames: number; version: number; code: string; optics_code?: string;
};

export default async function Transitions({ searchParams }: { searchParams: Promise<{ project?: string }> }) {
  const token = (await cookies()).get(accessCookie)?.value;
  const user = token && (await fetchCurrentUser(token));
  if (!user) redirect("/login");
  const t = await getTranslator();
  const [{ project }, response] = await Promise.all([searchParams, projectRequest("/api/v1/transitions")]);
  const presets: Preset[] = response.ok ? await response.json() : [];
  const order = ["swipe", "wipe", "zoom_in", "zoom_out", "dissolve"];
  presets.sort((a, b) => order.indexOf(a.slug) - order.indexOf(b.slug));
  return <AppShell userName={user.display_name} section="Монтаж">
    <main id="main-content" className={content}>
      <h1 className={pageTitle + " mb-5"}>{t("Шаблоны монтажа", "Editing templates")}</h1>
      <EditingNav active="transitions" project={project ?? ""} />
      {response.ok ? <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
        {presets.map(preset => {
          const name = t(preset.name, preset.english);
          return <article key={preset.slug} className={workPanel + " grid min-w-0 grid-cols-1 content-start gap-3"}>
            <video controls loop muted playsInline preload="metadata" aria-label={name}
              className="aspect-[9/16] max-h-80 w-full rounded-lg bg-black"
              poster={preset.version === 3 ? `/transitions/${preset.slug}-v3.webp` : undefined}
              src={`/editing/transitions/${preset.slug}/preview?v=${preset.version}`} />
            <h2 className="text-xl font-bold">{name}</h2>
            <p>{t(preset.description, preset.english_description)}</p>
            <details><summary className="cursor-pointer font-bold">{t("Вызов из раскадровки", "Storyboard call")}</summary>
              <pre className="mt-2 overflow-x-auto whitespace-pre-wrap text-sm">{JSON.stringify({ transition: { kind: preset.slug, frames: preset.frames, version: preset.version } }, null, 2)}</pre>
              <p className="mt-2 text-sm">{t("Добавьте в visual входящего фото или видеоплана.", "Add this to the incoming photo or video shot’s visual object.")}</p>
            </details>
            <details><summary className="cursor-pointer font-bold">{t("Исходник Python", "Python source")}</summary>
              <pre className="mt-2 max-h-80 overflow-auto text-sm">{preset.code}</pre>
              {preset.slug === "wipe" && <a className="underline" download href="/transitions/lamppost.png">lamppost.png</a>}
              {preset.optics_code && <><p className="mt-3 font-mono text-sm">optics.py</p>
                <pre className="mt-2 max-h-80 overflow-auto text-sm">{preset.optics_code}</pre></>}
              <p className="mt-3 text-sm text-muted">
                {t("Видеофрагменты и маска адаптированы из фильма ", "Footage and matte adapted from ")}
                <a className="underline" href="https://mango.blender.org/about/">Tears of Steel</a>
                {" · © Blender Foundation · "}<a className="underline" href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>
              </p>
            </details>
          </article>;
        })}
      </div> : <p role="alert">{t("Не удалось загрузить склейки.", "Could not load transitions.")}</p>}
    </main>
  </AppShell>;
}
