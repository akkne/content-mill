import { headers } from "next/headers";
import { isAdminHost } from "@/lib/admin-host";
import { getTranslator } from "@/lib/server-language";
import { AuthPage } from "./auth-page";
import { startAdminLogin } from "./admin-sso";

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ error?: string }>;
}) {
  if (!isAdminHost((await headers()).get("host"))) return <AuthPage />;
  const t = await getTranslator();
  const { error } = await searchParams;
  return (
    <main className="mx-auto mt-20 grid max-w-md gap-5 border border-slate-300 bg-white p-8 text-slate-900">
      <h1 className="text-2xl font-bold">Content Mill CRM</h1>
      <p>
        {t(
          "Войдите с подтверждённой почтой зарегистрированного администратора.",
          "Sign in with the verified email of a registered administrator.",
        )}
      </p>
      {error && (
        <p role="alert">
          {error === "unavailable"
            ? t(
                "SSO недоступен. Проверьте настройки провайдера или повторите позже.",
                "SSO is unavailable. Check the provider settings or try again later.",
              )
            : t(
                "Вход не подтверждён. Проверьте аккаунт и попробуйте снова.",
                "Sign-in was denied. Check your account and try again.",
              )}
        </p>
      )}
      <form action={startAdminLogin}>
        <button className="rounded bg-blue-800 px-4 py-2 font-semibold text-white">
          {t("Войти через SSO", "Sign in with SSO")}
        </button>
      </form>
    </main>
  );
}
