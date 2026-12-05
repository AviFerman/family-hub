"use client";

import { Fingerprint, KeyRound, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { loginWithPasskey, passkeysSupported, registerPasskey } from "@/lib/passkey";

type State = { setup_required: boolean; user: { display_name: string } | null };

export default function LoginPage() {
  const [state, setState] = useState<State | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [supported, setSupported] = useState(true);
  const [form, setForm] = useState({ setup_token: "", display_name: "", email: "" });

  useEffect(() => {
    setSupported(passkeysSupported());
    fetch("/api/auth/state")
      .then((r) => r.json())
      .then((s: State) => {
        if (s.user) window.location.href = "/";
        else setState(s);
      })
      .catch(() => setError("השרת לא זמין"));
  }, []);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      window.location.href = "/";
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      setError(msg === "invalid setup token" ? "קוד ההתקנה שגוי" : msg.includes("NotAllowed") ? "הפעולה בוטלה" : msg);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-[80vh] place-items-center">
      <div className="w-full max-w-sm rounded-3xl border border-slate-200 bg-white p-8 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-6 flex items-center gap-3">
          <span className="grid size-11 place-items-center rounded-2xl bg-brand-600 text-xl font-bold text-white">פ</span>
          <div>
            <h1 className="text-xl font-bold">Family Hub</h1>
            <p className="text-sm text-slate-500">כניסה מאובטחת עם Passkey</p>
          </div>
        </div>

        {!supported && (
          <p className="mb-4 rounded-xl bg-amber-50 p-3 text-sm text-amber-800">
            הדפדפן הזה לא תומך ב-Passkeys. השתמשו ב-Chrome, Safari או Edge עדכניים, בכתובת HTTPS.
          </p>
        )}

        {state === null && !error && <Loader2 className="mx-auto size-6 animate-spin text-slate-400" />}

        {state?.setup_required ? (
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              run(() => registerPasskey(form));
            }}
          >
            <p className="text-sm text-slate-600 dark:text-slate-400">
              התקנה ראשונה: צרו Passkey לבעל החשבון. קוד ההתקנה נמצא בקובץ <code dir="ltr">deploy/.env</code>{" "}
              (<code dir="ltr">SETUP_TOKEN</code>).
            </p>
            <Field label="שם" value={form.display_name} onChange={(v) => setForm({ ...form, display_name: v })} />
            <Field label="אימייל" type="email" dir="ltr" value={form.email} onChange={(v) => setForm({ ...form, email: v })} />
            <Field
              label="קוד התקנה"
              type="password"
              dir="ltr"
              value={form.setup_token}
              onChange={(v) => setForm({ ...form, setup_token: v })}
            />
            <button disabled={busy || !supported} className="btn-primary w-full">
              {busy ? <Loader2 className="size-4 animate-spin" /> : <KeyRound className="size-4" />}
              יצירת Passkey
            </button>
          </form>
        ) : state ? (
          <button disabled={busy || !supported} onClick={() => run(loginWithPasskey)} className="btn-primary w-full py-3">
            {busy ? <Loader2 className="size-5 animate-spin" /> : <Fingerprint className="size-5" />}
            כניסה עם Passkey
          </button>
        ) : null}

        {error && <p className="mt-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      </div>
    </div>
  );
}

function Field({
  label,
  value,
  onChange,
  type = "text",
  dir,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  type?: string;
  dir?: "ltr";
}) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block text-slate-600 dark:text-slate-400">{label}</span>
      <input required type={type} dir={dir} value={value} onChange={(e) => onChange(e.target.value)} className="input w-full" />
    </label>
  );
}
