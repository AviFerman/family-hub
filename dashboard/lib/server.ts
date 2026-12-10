import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { API_URL } from "@/lib/api";

/** GET from the backend in a server component, forwarding the session cookie. 401 → /login. */
export async function apiGet<T>(path: string): Promise<T> {
  const jar = await cookies();
  const session = jar.get("fh_session")?.value;
  const res = await fetch(`${API_URL}${path}`, {
    headers: session ? { cookie: `fh_session=${session}` } : {},
    cache: "no-store",
  });
  if (res.status === 401) redirect("/login");
  if (!res.ok) throw new Error(`API ${path} → ${res.status}`);
  return (await res.json()) as T;
}

/** Like apiGet, but never redirects: null when logged out or the API is down (for the shared layout). */
export async function apiTry<T>(path: string): Promise<T | null> {
  const session = (await cookies()).get("fh_session")?.value; // outside try: marks the page as per-request
  if (!session) return null;
  try {
    const res = await fetch(`${API_URL}${path}`, { headers: { cookie: `fh_session=${session}` }, cache: "no-store" });
    return res.ok ? ((await res.json()) as T) : null;
  } catch {
    return null;
  }
}
