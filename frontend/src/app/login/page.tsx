import { headers } from "next/headers";
import { isAdminHost } from "@/lib/admin-host";
import { getTranslator } from "@/lib/server-language";
import { AuthPage } from "./auth-page";
import { LoginForm } from "./login-form";

export default async function LoginPage() {
  if (!isAdminHost((await headers()).get("host"))) return <AuthPage />;
  const t = await getTranslator();
  return (
    <main className="mx-auto mt-20 grid max-w-md gap-5 border border-slate-300 bg-white p-8 text-slate-900">
      <h1 className="text-2xl font-bold">Content Mill CRM</h1>
      <p>{t("Войдите с почтой и паролем администратора Content Mill.", "Sign in with your Content Mill administrator email and password.")}</p>
      <LoginForm register={false} />
    </main>
  );
}
