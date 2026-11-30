import { cookies } from "next/headers";
import { type NextRequest } from "next/server";
import { requireAdminHost } from "@/lib/admin";
import { backendUrl } from "@/lib/backend";
import { setSession } from "@/lib/session";

export async function GET(request: NextRequest) {
  await requireAdminHost();
  const jar = await cookies();
  const raw = jar.get("__Host-mill_sso")?.value;
  jar.delete("__Host-mill_sso");
  const query = request.nextUrl.searchParams;
  let destination = "/login?error=denied";
  try {
    const txn = JSON.parse(raw || "null");
    if (txn?.state && txn.state === query.get("state") && query.get("code")) {
      const response = await fetch(
        backendUrl("/api/v1/auth/admin-sso/complete"),
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          cache: "no-store",
          body: JSON.stringify({
            code: query.get("code"),
            nonce: txn.nonce,
            code_verifier: txn.code_verifier,
          }),
        },
      );
      if (response.ok) {
        // The first navigation back from the identity provider is cross-site.
        await setSession(await response.json(), "lax");
        destination = "/admin";
      } else if (response.status >= 500)
        destination = "/login?error=unavailable";
    }
  } catch {
    destination = "/login?error=unavailable";
  }
  return new Response(null, {
    status: 303,
    headers: {
      Location: destination,
      "Cache-Control": "private, no-store",
      "Referrer-Policy": "no-referrer",
    },
  });
}
