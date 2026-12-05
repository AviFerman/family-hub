/**
 * Same-origin proxy to the backend API (read at runtime, so the Docker image works anywhere).
 * Keeps the session cookie first-party: the browser only ever talks to the dashboard.
 */
import { API_URL } from "@/lib/api";
import type { NextRequest } from "next/server";

export const dynamic = "force-dynamic";

const FORWARD_REQUEST = ["cookie", "content-type", "accept"];
const FORWARD_RESPONSE = ["content-type", "set-cookie", "cache-control"];

async function proxy(req: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const { path } = await params;
  const url = `${API_URL}/api/${path.map(encodeURIComponent).join("/")}${req.nextUrl.search}`;
  const headers = new Headers();
  for (const h of FORWARD_REQUEST) {
    const v = req.headers.get(h);
    if (v) headers.set(h, v);
  }
  const hasBody = !["GET", "HEAD"].includes(req.method);
  let res: Response;
  try {
    res = await fetch(url, {
      method: req.method,
      headers,
      body: hasBody ? await req.arrayBuffer() : undefined,
      cache: "no-store",
      redirect: "manual",
    });
  } catch {
    return Response.json({ detail: "השרת לא זמין" }, { status: 502 });
  }
  const out = new Headers();
  for (const h of FORWARD_RESPONSE) {
    if (h === "set-cookie") res.headers.getSetCookie().forEach((c) => out.append("set-cookie", c));
    else {
      const v = res.headers.get(h);
      if (v) out.set(h, v);
    }
  }
  return new Response(res.status === 204 ? null : res.body, { status: res.status, headers: out });
}

export { proxy as GET, proxy as POST, proxy as PUT, proxy as PATCH, proxy as DELETE };
