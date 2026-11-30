"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { requireAdminHost } from "@/lib/admin";
import { backendUrl } from "@/lib/backend";

export async function startAdminLogin() {
  await requireAdminHost();
  let url: string;
  try {
    const response = await fetch(backendUrl("/api/v1/auth/admin-sso/start"), {
      method: "POST",
      cache: "no-store",
    });
    if (!response.ok) throw new Error("SSO unavailable");
    const {
      url: authorize,
      state,
      nonce,
      code_verifier,
    } = await response.json();
    (await cookies()).set(
      "__Host-mill_sso",
      JSON.stringify({ state, nonce, code_verifier }),
      {
        secure: true,
        httpOnly: true,
        sameSite: "lax",
        path: "/",
        maxAge: 600,
      },
    );
    url = authorize;
  } catch {
    redirect("/login?error=unavailable");
  }
  redirect(url);
}
