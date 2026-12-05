/** Native WebAuthn JSON helpers (Chrome 129+, Safari 18+, Firefox 119+) — no library needed. */
type PKC = typeof PublicKeyCredential & {
  parseCreationOptionsFromJSON(json: unknown): PublicKeyCredentialCreationOptions;
  parseRequestOptionsFromJSON(json: unknown): PublicKeyCredentialRequestOptions;
};
type JsonCredential = PublicKeyCredential & { toJSON(): unknown };

export function passkeysSupported(): boolean {
  return typeof window !== "undefined" && "PublicKeyCredential" in window && "parseCreationOptionsFromJSON" in PublicKeyCredential;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body ?? {}),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : `שגיאה ${res.status}`);
  return data as T;
}

export async function registerPasskey(setup: { setup_token?: string; email?: string; display_name?: string }) {
  const { nonce, options } = await post<{ nonce: string; options: unknown }>("/api/auth/register/options", setup);
  const publicKey = (PublicKeyCredential as PKC).parseCreationOptionsFromJSON(options);
  const cred = (await navigator.credentials.create({ publicKey })) as JsonCredential | null;
  if (!cred) throw new Error("הפעולה בוטלה");
  await post("/api/auth/register/verify", { nonce, credential: cred.toJSON() });
}

export async function loginWithPasskey() {
  const { nonce, options } = await post<{ nonce: string; options: unknown }>("/api/auth/login/options", {});
  const publicKey = (PublicKeyCredential as PKC).parseRequestOptionsFromJSON(options);
  const cred = (await navigator.credentials.get({ publicKey })) as JsonCredential | null;
  if (!cred) throw new Error("הפעולה בוטלה");
  await post("/api/auth/login/verify", { nonce, credential: cred.toJSON() });
}
