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
  frames: number; version: number; code: string; optics_code?: string; motion_code?: string;
  storyboard_call?: Record<string, unknown>; poster?: string;
};

export async function PresetGallery({ library, project }: {
  library: "effects" | "transitions"; project?: string;
}) {
  const token = (await cookies()).get(accessCookie)?.value;
  const user = token && (await fetchCurrentUser(token));
  if (!user) redirect("/login");
  const t = await getTranslator();
  const response = await projectRequest(`/api/v1/${library}`);
  const presets: Preset[] = response.ok ? await response.json() : [];
  const order = library === "transitions"
    ? ["swipe", "wipe", "zoom_in", "zoom_out", "dissolve", "push_fast", "push_slow", "registered_reveal"]
    : ["black_window", "focus_dim", "focus_marker", "focus_outline", "route_trace", "book_parallax"];
  presets.sort((a, b) => order.indexOf(a.slug) - order.indexOf(b.slug));
  return <AppShell userName={user.display_name} section="Монтаж">
    <main id="main-content" className={content}>
      <h1 className={pageTitle + " mb-5"}>{t("Шаблоны монтажа", "Editing templates")}</h1>
      <EditingNav active={library} project={project ?? ""} />
      {response.ok ? <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
        {presets.map(preset => {
          const name = t(preset.name, preset.english);
          return <article id={preset.slug} key={preset.slug} className={workPanel + " grid min-w-0 grid-cols-1 content-start gap-3"}>
            <video controls loop muted playsInline preload="metadata" aria-label={name}
              className="aspect-[9/16] max-h-80 w-full rounded-lg bg-black"
              poster={preset.poster ?? (preset.version === 3 ? `/transitions/${preset.slug}-v3.webp` : undefined)}
              src={`/editing/${library}/${preset.slug}/preview?v=${preset.version}`} />
            <h2 className="text-xl font-bold">{name}</h2>
            <p>{t(preset.description, preset.english_description)}</p>
            <details><summary className="cursor-pointer font-bold">{t("Вызов из раскадровки", "Storyboard call")}</summary>
              <pre className="mt-2 overflow-x-auto whitespace-pre-wrap text-sm">{JSON.stringify(preset.storyboard_call ?? { transition: { kind: preset.slug, frames: preset.frames, version: preset.version } }, null, 2)}</pre>
              <p className="mt-2 text-sm">{preset.slug === "black_window"
                ? t("Добавьте эти поля в visual видеоперебивки стиля «Быстрый монтаж рилса с вставкой фото».", "Add these fields to the visual object of a video cutaway in the Fast reel edit with photo inserts style.")
                : preset.storyboard_call
                  ? t("Подставьте материалы, координаты и номера слов своей сцены.", "Use your scene’s assets, coordinates and word indices.")
                  : t("Добавьте в visual входящего фото или видеоплана.", "Add this to the incoming photo or video shot’s visual object.")}</p>
            </details>
            <details><summary className="cursor-pointer font-bold">{t("Исходник Python", "Python source")}</summary>
              <pre className="mt-2 max-h-80 overflow-auto text-sm">{preset.code}</pre>
              {preset.storyboard_call && <a className="underline" download={`${preset.slug}_v${preset.version}.py`}
                href={`data:text/plain;charset=utf-8,${encodeURIComponent(preset.code)}`}>{t("Скачать Python-код", "Download Python source")}</a>}
              {preset.slug === "wipe" && <a className="underline" download href="/transitions/lamppost.png">lamppost.png</a>}
              {preset.optics_code && <><p className="mt-3 font-mono text-sm">optics.py</p>
                <pre className="mt-2 max-h-80 overflow-auto text-sm">{preset.optics_code}</pre></>}
              {preset.motion_code && <details className="mt-3">
                <summary className="cursor-pointer font-mono text-sm">detail_motion.py</summary>
                <pre className="mt-2 max-h-80 overflow-auto text-sm">{preset.motion_code}</pre>
              </details>}
              {preset.version === 2 && <p className="mt-3 text-sm">
                {t("Запуск в Python-окружении Content Mill", "Run in the Content Mill Python environment")}
                <code className="block overflow-x-auto">python {preset.slug}_v2.py {preset.slug} preview.mp4{preset.slug === "registered_reveal" && " --detail detail.png"}</code>
                {preset.slug === "registered_reveal" && t("Без --detail появится чёрный квадрат.", "Omit --detail to use the black square.")}
              </p>}
              <p className="mt-3 text-sm text-muted">
                {t("Кадры из фильма ", "Footage from ")}
                <a className="underline" href="https://mango.blender.org/about/">Tears of Steel</a>
                {" · © Blender Foundation · "}<a className="underline" href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>
              </p>
            </details>
          </article>;
        })}
      </div> : <p role="alert">{library === "effects" ? t("Не удалось загрузить эффекты.", "Could not load effects.") : t("Не удалось загрузить склейки.", "Could not load transitions.")}</p>}
    </main>
  </AppShell>;
}
