import Link from "next/link";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { AppShell } from "@/app/app-shell";
import { backLink, content, pageLead, pageTitle, workPanel } from "@/app/ui-styles";
import { fetchCurrentUser } from "@/lib/backend";
import { accessCookie } from "@/lib/session";
import { getTranslator } from "@/lib/server-language";
import { loadMusic } from "@/lib/music";
import { MusicPanel } from "./music-panel";

export default async function MusicPage() {
  const t = await getTranslator();
  const token = (await cookies()).get(accessCookie)?.value;
  const user = token && await fetchCurrentUser(token);
  if (!user) redirect("/login");
  return <AppShell userName={user.display_name} section="База знаний">
    <main className={content} id="main-content">
      <Link href="/knowledge" className={backLink}>{t("← База знаний", "← Knowledge base")}</Link>
      <h1 className={pageTitle}>{t("Музыка", "Music")}</h1>
      <p className={pageLead}>{t("Загрузите MP3 и сохраните момент, с которого трек обычно звучит в ваших рилсах.", "Upload an MP3 and save the point where it should start in your reels.")}</p>
      <div className={workPanel + " max-w-3xl"}><MusicPanel library={await loadMusic()} /></div>
    </main>
  </AppShell>;
}
