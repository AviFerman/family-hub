"use client";

import { AlertTriangle, BellRing, Check, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { ils, shortDate } from "@/lib/format";
import type { AnomalyItem } from "@/lib/types";

const KIND: Record<string, string> = {
  high_amount: "סכום חריג",
  duplicate: "חיוב כפול?",
  foreign: 'מטבע חוץ',
  new_merchant: "בית עסק חדש",
  price_increase: "עליית מחיר",
};

export function AnomalyInbox({ initial }: { initial: AnomalyItem[] }) {
  const [items, setItems] = useState(initial);

  async function decide(id: number, status: "confirmed_ok" | "suspicious") {
    const res = await fetch(`/api/finance/anomalies/${id}`, {
      method: "PATCH",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ status }),
    });
    if (res.ok) setItems((all) => all.map((a) => (a.id === id ? { ...a, status } : a)));
  }

  const open = items.filter((a) => a.status === "open");
  return (
    <section className="card">
      <h2 className="mb-3 flex items-center gap-2 font-semibold">
        <AlertTriangle className="size-4 text-amber-600" aria-hidden />
        חיובים לבדיקה
        <span className="rounded-full bg-slate-100 px-2 text-xs font-normal text-slate-600 dark:bg-slate-800">{open.length}</span>
      </h2>
      {!items.length && <p className="text-sm text-slate-500">אין חיובים חריגים. 👌</p>}
      <ul className="divide-y divide-slate-100 dark:divide-slate-800">
        {items.map((a) => (
          <li key={a.id} className={`flex flex-wrap items-center gap-3 py-3 ${a.status !== "open" ? "opacity-50" : ""}`}>
            <div className="min-w-0 flex-1">
              <p className="flex flex-wrap items-center gap-2 text-sm">
                <span className="rounded-md bg-amber-50 px-1.5 py-0.5 text-xs text-amber-800">{KIND[a.kind] ?? a.kind}</span>
                {a.alerted && <BellRing className="size-3.5 text-slate-400" aria-label="נשלחה התראה בוואטסאפ" />}
                <span className="font-medium">{a.description}</span>
                <span className="tabular-nums text-slate-500" dir="ltr">
                  {ils(a.agorot, true)}
                </span>
                <span className="text-xs text-slate-400">
                  {shortDate(a.date)} · {a.account}
                </span>
              </p>
              {a.explanation && <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{a.explanation}</p>}
            </div>
            {a.status === "open" ? (
              <div className="flex gap-2">
                <button className="btn-ghost" onClick={() => decide(a.id, "confirmed_ok")}>
                  <Check className="size-4" aria-hidden /> זה אני
                </button>
                <button className="btn-ghost text-red-700" onClick={() => decide(a.id, "suspicious")}>
                  <ShieldAlert className="size-4" aria-hidden /> חשוד
                </button>
              </div>
            ) : (
              <span className="text-xs text-slate-500">{a.status === "suspicious" ? "⚠️ סומן כחשוד" : "✅ אושר"}</span>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
