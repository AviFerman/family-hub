/** Server-side API base URL (inside Docker the API is reachable as http://api:8000). */
export const API_URL = process.env.API_URL ?? "http://localhost:8511";

export type Health = { status: "ok" | "degraded"; db: boolean; redis: boolean; version: string };

export async function getHealth(): Promise<Health | null> {
  try {
    const res = await fetch(`${API_URL}/health`, { cache: "no-store" });
    return res.ok ? ((await res.json()) as Health) : null;
  } catch {
    return null;
  }
}
