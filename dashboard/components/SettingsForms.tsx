"use client";

import { CreditCard, Loader2, MessageCircle, RefreshCw, Trash2 } from "lucide-react";
import { useState } from "react";
import { dateTime } from "@/lib/format";
import type { SettingsData } from "@/lib/types";

const FIELD_LABEL: Record<string, string> = {
  id: "תעודת זהות",
  card6Digits: "6 ספרות ראשונות של הכרטיס",
  username: "שם משתמש",
  password: "סיסמה",
};
const RUN_STATUS: Record<string, string> = {
  ok: "✅ סונכרן",
  failed: "❌ נכשל",
  running: "⏳ רץ",
  skipped_otp_required: "🔐 האתר ביקש קוד — העלו קובץ ידנית",
};

async function send(path: string, method: string, body?: unknown) {
  const res = await fetch(path, {
    method,
    headers: body ? { "content-type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    const detail = Array.isArray(data.detail) ? data.detail[0]?.msg : data.detail;
    throw new Error(detail || `שגיאה ${res.status}`);
  }
  return res.status === 204 ? null : res.json();
}

export function SettingsForms({ initial }: { initial: SettingsData }) {
  const [data, setData] = useState(initial);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [company, setCompany] = useState(initial.supported_companies[0]?.company ?? "");
  const [creds, setCreds] = useState<Record<string, string>>({});
  const [prefs, setPrefs] = useState({
    whatsapp_number: initial.whatsapp_number ?? "",
    quiet_start: initial.quiet_start,
    quiet_end: initial.quiet_end,
    high_amount_floor_ils: initial.high_amount_floor_ils,
  });

  async function act(key: string, fn: () => Promise<void>, ok: string) {
    setBusy(key);
    setMsg(null);
    try {
      await fn();
      setMsg({ ok: true, text: ok });
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(null);
    }
  }
  const reload = async () => setData(await send("/api/settings", "GET"));
  const fields = data.supported_companies.find((c) => c.company === company)?.fields ?? [];

  return (
    <div className="space-y-6">
      {msg && (
        <p className={`rounded-xl p-3 text-sm ${msg.ok ? "bg-emerald-50 text-emerald-800" : "bg-red-50 text-red-700"}`}>{msg.text}</p>
      )}

      {data.finance_enabled && (
        <section className="card space-y-4">
          <h2 className="flex items-center gap-2 font-semibold">
            <CreditCard className="size-4 text-brand-600" aria-hidden /> כרטיסי אשראי — סנכרון אוטומטי
          </h2>
          <p className="text-sm text-slate-500">
            הסיסמאות מוצפנות מיד ואינן מוצגות שוב. כניסה בסיסמה בלבד: אם האתר מבקש קוד חד-פעמי, הסנכרון מדלג ותקבלו הודעה להעלות קובץ.
            סנכרון יומי ב-05:30.
          </p>
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {data.cards.map((c) => (
              <li key={c.company} className="flex flex-wrap items-center gap-3 py-3 text-sm">
                <span className="font-medium">{c.label}</span>
                <span className="text-slate-500">
                  {c.last_run
                    ? `${RUN_STATUS[c.last_run.status] ?? c.last_run.status}${c.last_run.finished_at ? ` · ${dateTime(c.last_run.finished_at)}` : ""}${
                        c.last_run.error ? ` · ${c.last_run.error}` : ""
                      }`
                    : "טרם סונכרן"}
                </span>
                <span className="ms-auto flex gap-2">
                  <button
                    className="btn-ghost"
                    disabled={busy !== null}
                    onClick={() => act(`sync-${c.company}`, async () => void (await send(`/api/settings/cards/${c.company}/sync`, "POST")), "הסנכרון התחיל — זה לוקח כמה דקות")}
                  >
                    {busy === `sync-${c.company}` ? <Loader2 className="size-4 animate-spin" /> : <RefreshCw className="size-4" />} סנכרון עכשיו
                  </button>
                  <button
                    className="btn-ghost text-red-700"
                    disabled={busy !== null}
                    onClick={() =>
                      confirm(`למחוק את פרטי הכניסה של ${c.label}?`) &&
                      act(`del-${c.company}`, async () => {
                        await send(`/api/settings/cards/${c.company}`, "DELETE");
                        await reload();
                      }, "נמחק")
                    }
                  >
                    <Trash2 className="size-4" /> מחיקה
                  </button>
                </span>
              </li>
            ))}
            {!data.cards.length && <li className="py-3 text-sm text-slate-500">עדיין לא נשמרו פרטי כניסה.</li>}
          </ul>

          <form
            className="grid gap-3 rounded-xl bg-slate-50 p-4 sm:grid-cols-2 dark:bg-slate-800/50"
            autoComplete="off"
            onSubmit={(e) => {
              e.preventDefault();
              act(
                "save-card",
                async () => {
                  const payload = Object.fromEntries(fields.map((f) => [f, creds[f] ?? ""]));
                  await send(`/api/settings/cards/${company}`, "PUT", { credentials: payload });
                  setCreds({});
                  await reload();
                },
                "נשמר ומוצפן",
              );
            }}
          >
            <label className="text-sm sm:col-span-2">
              <span className="mb-1 block text-slate-600 dark:text-slate-400">חברת אשראי</span>
              <select value={company} onChange={(e) => (setCompany(e.target.value), setCreds({}))} className="input w-full">
                {data.supported_companies.map((c) => (
                  <option key={c.company} value={c.company}>
                    {c.label}
                  </option>
                ))}
              </select>
            </label>
            {fields.map((f) => (
              <label key={f} className="text-sm">
                <span className="mb-1 block text-slate-600 dark:text-slate-400">{FIELD_LABEL[f] ?? f}</span>
                <input
                  required
                  dir="ltr"
                  type={f === "password" ? "password" : "text"}
                  inputMode={f === "card6Digits" || f === "id" ? "numeric" : undefined}
                  autoComplete={f === "password" ? "new-password" : "off"}
                  value={creds[f] ?? ""}
                  onChange={(e) => setCreds({ ...creds, [f]: e.target.value })}
                  className="input w-full"
                />
              </label>
            ))}
            <div className="sm:col-span-2">
              <button className="btn-primary" disabled={busy !== null}>
                {busy === "save-card" && <Loader2 className="size-4 animate-spin" />} שמירה מוצפנת
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="card">
        <h2 className="mb-4 flex items-center gap-2 font-semibold">
          <MessageCircle className="size-4 text-emerald-600" aria-hidden /> התראות וואטסאפ
        </h2>
        <form
          className="grid gap-4 sm:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault();
            act(
              "prefs",
              async () => {
                const updated = (await send("/api/settings", "PUT", {
                  ...prefs,
                  whatsapp_number: prefs.whatsapp_number || null,
                })) as SettingsData;
                setData(updated);
                setPrefs((p) => ({ ...p, whatsapp_number: updated.whatsapp_number ?? "" }));
              },
              "ההגדרות נשמרו",
            );
          }}
        >
          <label className="text-sm sm:col-span-2">
            <span className="mb-1 block text-slate-600 dark:text-slate-400">מספר וואטסאפ</span>
            <input
              dir="ltr"
              placeholder="050-1234567"
              value={prefs.whatsapp_number}
              onChange={(e) => setPrefs({ ...prefs, whatsapp_number: e.target.value })}
              className="input w-full sm:w-64"
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-slate-600 dark:text-slate-400">שעות שקט — מ-</span>
            <input type="time" value={prefs.quiet_start} onChange={(e) => setPrefs({ ...prefs, quiet_start: e.target.value })} className="input" />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-slate-600 dark:text-slate-400">עד</span>
            <input type="time" value={prefs.quiet_end} onChange={(e) => setPrefs({ ...prefs, quiet_end: e.target.value })} className="input" />
          </label>
          {data.finance_enabled && (
            <label className="text-sm sm:col-span-2">
              <span className="mb-1 block text-slate-600 dark:text-slate-400">
                התראה מיידית על ״סכום חריג״ רק מעל (₪)
              </span>
              <input
                type="number"
                min={50}
                max={100000}
                value={prefs.high_amount_floor_ils}
                onChange={(e) => setPrefs({ ...prefs, high_amount_floor_ils: Number(e.target.value) })}
                className="input w-32"
              />
            </label>
          )}
          <div className="sm:col-span-2">
            <button className="btn-primary" disabled={busy !== null}>
              {busy === "prefs" && <Loader2 className="size-4 animate-spin" />} שמירה
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
