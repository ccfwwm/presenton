import { NextResponse } from "next/server";
import { getFastApiBaseUrl } from "@/lib/fastapi-internal";
import { desktopRequestDenied, DESKTOP_TOKEN_HEADER } from "@/lib/desktop-auth";

export type ServerAuthStatus = {
  external_auth?: boolean;
  configured: boolean;
  authenticated: boolean;
  username: string | null;
  user_id: string | null;
  role: "admin" | "user" | null;
};

export async function sub2apiConfigResponse(request: Request, configOnly = false) {
  const headers = { "Cache-Control": "private, no-store" };
  try {
    const response = await fetch(`${getFastApiBaseUrl()}/api/v1/auth/sub2api/runtime`, {
      headers: { cookie: request.headers.get("cookie") || "" },
      cache: "no-store",
      redirect: "error",
    });
    const data = await response.json();
    if (!response.ok) {
      return NextResponse.json({ detail: data.detail }, { status: response.status, headers });
    }
    if (data.configured && data.config?.LLM) {
      return NextResponse.json(configOnly ? data.config : data, { headers });
    }
  } catch {
    // Never substitute the instance configuration when the gateway is unavailable.
  }
  return NextResponse.json({ detail: "Sub2API 模型配置暂时不可用" }, { status: 502, headers });
}

export async function authStatusForRequest(
  request: Request
): Promise<ServerAuthStatus> {
  if (desktopRequestDenied(request)) {
    return { configured: true, authenticated: false, username: null, user_id: null, role: null };
  }
  const cookie = request.headers.get("cookie") || "";
  try {
    const response = await fetch(`${getFastApiBaseUrl()}/api/v1/auth/status`, {
      headers: {
        ...(cookie ? { cookie } : {}),
        ...(request.headers.get(DESKTOP_TOKEN_HEADER) ? { [DESKTOP_TOKEN_HEADER]: request.headers.get(DESKTOP_TOKEN_HEADER)! } : {}),
      },
      cache: "no-store",
    });
    if (!response.ok) {
      return {
        configured: true,
        authenticated: false,
        username: null,
        user_id: null,
        role: null,
      };
    }
    return (await response.json()) as ServerAuthStatus;
  } catch {
    return {
      configured: true,
      authenticated: false,
      username: null,
      user_id: null,
      role: null,
    };
  }
}

export async function requireAdminApi(
  request: Request
): Promise<NextResponse | null> {
  const status = await authStatusForRequest(request);
  if (!status.authenticated) {
    return NextResponse.json({ detail: "Unauthorized" }, { status: 401 });
  }
  if (status.role !== "admin") {
    return NextResponse.json(
      { detail: "Admin access required" },
      { status: 403 }
    );
  }
  return null;
}
