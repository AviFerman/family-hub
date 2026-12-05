"use client";

import { CheckCircle2, FileUp, Loader2, XCircle } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { dateTime } from "@/lib/format";
import type { UploadItem } from "@/lib/types";

const SOURCE: Record<string, string> = {
  isracard: "ישראכרט / אמריקן אקספרס",
  max: "מקס",
  cal_poalim: "כאל (דרך אתר הפועלים)",
  poalim_card_totals: "חיובי כרטיסים בבנק",
  hapoalim: "עו״ש בנק הפועלים",
};
const MAX_BYTES = 10 * 1024 * 1024;

export function UploadPanel({ initial }: { initial: UploadItem[] }) {
  const [items, setItems] = useState(initial);
  const [drag, setDrag] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => {
    const res = await fetch("/api/uploads");
    if (res.ok) setItems(await res.json());
  }, []);

  const busy = items.some((i) => i.status === "queued" || i.status === "processing");
  useEffect(() => {
    if (!busy) return;
    const t = setInterval(refresh, 2000);
    return () => clearInterval(t);
  }, [busy, refresh]);

  async function send(files: FileList | null) {
    setError(null);
    for (const file of Array.from(files ?? [])) {
      if (!/\.(xlsx|xls|pdf)$/i.test(file.name)) {
        setError(`${file.name}: רק קבצי Excel או PDF`);
        continue;
      }
      if (file.size > MAX_BYTES) {
        setError(`${file.name}: הקובץ גדול מ-10MB`);
        continue;
      }
      const body = new FormData();
      body.append("file", file);
      const res = await fetch("/api/uploads", { method: "POST", body });
      if (!res.ok) setError(`${file.name}: ההעלאה נכשלה (${res.status})`);
    }
    await refresh();
  }

  return (
    <div className="space-y-6">
      <button
        type="button"
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          send(e.dataTransfer.files);
        }}
        className={`flex w-full flex-col items-center gap-2 rounded-3xl border-2 border-dashed p-10 text-center transition ${
          drag ? "border-brand-500 bg-brand-50" : "border-slate-300 bg-white hover:border-brand-500 dark:border-slate-700 dark:bg-slate-900"
        }`}
      >
        <FileUp className="size-10 text-brand-500" aria-hidden />
        <span className="font-medium">גררו לכאן קבצים, או לחצו לבחירה</span>
        <span className="text-sm text-slate-500">
          Excel מישראכרט, אמריקן אקספרס, מקס, כאל · PDF ״תנועות בחשבון״ מבנק הפועלים · עד 10MB
        </span>
        <input ref={input} type="file" multiple accept=".xlsx,.xls,.pdf" hidden onChange={(e) => send(e.target.files)} />
      </button>
      {error && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}

      <section className="card p-0">
        <h2 className="border-b border-slate-100 p-4 font-semibold dark:border-slate-800">העלאות אחרונות</h2>
        {!items.length && <p className="p-4 text-sm text-slate-500">עוד לא הועלו קבצים.</p>}
        <ul className="divide-y divide-slate-100 dark:divide-slate-800">
          {items.map((u) => (
            <li key={u.id} className="flex flex-wrap items-center gap-3 px-4 py-3 text-sm">
              <StatusIcon status={u.status} />
              <span className="font-medium" dir="auto">
                {u.filename}
              </span>
              {u.source && <span className="text-slate-500">{SOURCE[u.source] ?? u.source}</span>}
              <span className="ms-auto text-slate-500">
                {u.status === "done" && `${u.rows_imported} חדשות · ${u.rows_skipped} כפולות דולגו`}
                {u.status === "failed" && <span className="text-red-700">{u.error}</span>}
                {(u.status === "queued" || u.status === "processing") && "בעיבוד…"}
              </span>
              {u.created_at && <span className="text-xs text-slate-400">{dateTime(u.created_at)}</span>}
            </li>
          ))}
        </ul>
      </section>
      <p className="text-xs text-slate-500">
        הקובץ נשמר זמנית בשרת הביתי, מעובד ונמחק מיד. נשמרות רק העסקאות. העלאה חוזרת של אותו קובץ לא יוצרת כפילויות.
      </p>
    </div>
  );
}

function StatusIcon({ status }: { status: UploadItem["status"] }) {
  if (status === "done") return <CheckCircle2 className="size-4 text-emerald-600" aria-label="הושלם" />;
  if (status === "failed") return <XCircle className="size-4 text-red-600" aria-label="נכשל" />;
  return <Loader2 className="size-4 animate-spin text-slate-400" aria-label="בעיבוד" />;
}
