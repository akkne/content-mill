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
  const order = ["swipe", "wipe", "zoom_in", "zoom_out", "dissolve", "push_fast", "push_slow", "focus_dim", "focus_marker", "focus_outline", "caption_accent", "route_trace", "registered_reveal", "book_parallax", "year_counter"];
  if (library === "transitions") presets.sort((a, b) => order.indexOf(a.slug) - order.indexOf(b.slug));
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
              <p className="mt-2 text-sm">{library === "effects"
                ? t("Добавьте эти поля в visual видеоперебивки стиля «В фокусе».", "Add these fields to the visual object of an In Focus video cutaway.")
                : preset.slug === "caption_accent"
                ? t("Укажите accent_word в нужной группе captions. Индексы слов отсчитываются от начала мастер-записи.", "Set accent_word in the matching captions group. Word indices are counted from the start of the master recording.")
                : preset.slug === "year_counter"
                ? t("Добавьте сцену в раскадровку. Python ниже создаёт calendar-years.mov и привязывает слой к девятой сцене в assets.json.", "Add the scene to the storyboard. The Python below creates calendar-years.mov and binds the layer to scene nine in assets.json.")
                : preset.storyboard_call
                  ? t("Пример сцены из выпуска. Для своей речи замените номера слов и укажите материалы проекта.", "Example scene from the edit. Use your own word indices and project assets.")
                  : t("Добавьте в visual входящего фото или видеоплана.", "Add this to the incoming photo or video shot’s visual object.")}</p>
            </details>
            <details><summary className="cursor-pointer font-bold">{t("Исходник Python", "Python source")}</summary>
              <pre className="mt-2 max-h-80 overflow-auto text-sm">{preset.code}</pre>
              {library === "effects" && <a className="underline" download={`${preset.slug}_v${preset.version}.py`}
                href={`data:text/plain;charset=utf-8,${encodeURIComponent(preset.code)}`}>{t("Скачать Python-код", "Download Python source")}</a>}
              {preset.slug === "wipe" && <a className="underline" download href="/transitions/lamppost.png">lamppost.png</a>}
              {preset.optics_code && <><p className="mt-3 font-mono text-sm">optics.py</p>
                <pre className="mt-2 max-h-80 overflow-auto text-sm">{preset.optics_code}</pre></>}
              {preset.motion_code && <details className="mt-3">
                <summary className="cursor-pointer font-mono text-sm">detail_motion.py</summary>
                <pre className="mt-2 max-h-80 overflow-auto text-sm">{preset.motion_code}</pre>
              </details>}
              {library === "transitions" && preset.storyboard_call ? <p className="mt-3 text-sm text-muted">
                <a className="underline" href="https://github.com/akkne/content-mill/blob/main/docs/edit/focus/README.md">{t("Исходники, авторы и сборка «В фокусе»", "In Focus sources, credits and build guide")}</a>
              </p> : <p className="mt-3 text-sm text-muted">
                {library === "effects" ? t("Фрагмент фильма ", "Footage adapted from ") : t("Видеофрагменты и маска адаптированы из фильма ", "Footage and matte adapted from ")}
                <a className="underline" href="https://mango.blender.org/about/">Tears of Steel</a>
                {" · © Blender Foundation · "}<a className="underline" href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>
              </p>}
            </details>
          </article>;
        })}
      </div> : <p role="alert">{library === "effects" ? t("Не удалось загрузить эффекты.", "Could not load effects.") : t("Не удалось загрузить склейки.", "Could not load transitions.")}</p>}
    </main>
  </AppShell>;
}
