import { NextRequest, NextResponse } from "next/server";

import { isAdminHost } from "@/lib/admin-host";
import { backendUrl, type TokenPair } from "@/lib/backend";
import { accessCookie, cookieOptions, refreshCookie } from "@/lib/session";

import {
  isInterfaceLanguage,
  languageCookie,
  languageCookieOptions,
} from "@/lib/interface-language";

function redirectOnHost(request: NextRequest, path: string) {
  const url = new URL(path, request.url);
  if (request.headers.get("x-forwarded-proto") === "https")
    url.protocol = "https:";
  const host = request.headers.get("host");
  if (host) {
    // Setting URL.host without a port would retain the Next.js listener port.
    url.port = "";
    url.host = host;
  }
  return NextResponse.redirect(url);
}

export async function proxy(request: NextRequest) {
  const path = request.nextUrl.pathname;
  const adminHost = isAdminHost(request.headers.get("host"));
  const adminRoute = path === "/admin" || path.startsWith("/admin/");
  if (adminRoute && !adminHost) return new NextResponse(null, { status: 404 });
  if (adminHost && path === "/") return redirectOnHost(request, "/admin");
  if (
    adminHost &&
    !adminRoute &&
    path !== "/login"
  )
    return new NextResponse(null, { status: 404 });
  if (["/login", "/register", "/owner-setup"].includes(path))
    return NextResponse.next();
  // Preserve bookmarks to the original home-page language switch.
  const lang = request.nextUrl.searchParams.get("lang");
  if (
    request.method === "GET" &&
    request.nextUrl.pathname === "/" &&
    isInterfaceLanguage(lang)
  ) {
    const params = new URLSearchParams(request.nextUrl.searchParams);
    params.delete("lang");
    const response = redirectOnHost(request, params.size ? `/?${params}` : "/");
    response.cookies.set(languageCookie, lang, languageCookieOptions);
    return response;
  }
  const access = request.cookies.get(accessCookie)?.value;
  if (access) {
    try {
      const check = await fetch(backendUrl("/api/v1/me"), {
        headers: { Authorization: `Bearer ${access}` },
        cache: "no-store",
      });
      if (check.ok) return NextResponse.next();
      if (check.status !== 401) return new NextResponse(null, { status: 503 });
    } catch {
      return new NextResponse(null, { status: 503 });
    }
  }

  const refresh = request.cookies.get(refreshCookie)?.value;
  if (!refresh) return redirectOnHost(request, "/login");
  try {
    const result = await fetch(backendUrl("/api/v1/auth/refresh"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refresh }),
      cache: "no-store",
    });
    if (result.ok) {
      const tokens = (await result.json()) as TokenPair;
      request.cookies.set(accessCookie, tokens.access_token);
      request.cookies.set(refreshCookie, tokens.refresh_token);
      const response = NextResponse.next({ request });
      response.cookies.set(
        accessCookie,
        tokens.access_token,
        cookieOptions(tokens.access_expires_at),
      );
      response.cookies.set(
        refreshCookie,
        tokens.refresh_token,
        cookieOptions(tokens.refresh_expires_at),
      );
      return response;
    }
    if (result.status !== 401) return new NextResponse(null, { status: 503 });
  } catch {
    return new NextResponse(null, { status: 503 });
  }
  const response = redirectOnHost(request, "/login");
  response.cookies.delete(accessCookie);
  response.cookies.delete(refreshCookie);
  return response;
}

export const config = {
  matcher: [
    "/((?!_next/static/|_next/image$|favicon\\.ico$|mill-(?:logo|mascot)\\.png$|(?:icons|effects|transitions)/[^/]+\\.(?:png|webp)$).*)",
  ],
};
