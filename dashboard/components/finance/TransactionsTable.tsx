"use client";

import { Search } from "lucide-react";
import { useMemo, useState } from "react";
import { ils, shortDate } from "@/lib/format";
import type { Category, Txn } from "@/lib/types";

const KIND_LABEL: Record<string, string> = {
  card_settlement: "חיוב כרטיס",
  loan: "הלוואה/משכנתא",
  fee: "עמלת בנק",
  income: "הכנסה",
  benefit: "קצבה",
  transfer: "העברה",
  refund: "זיכוי",
};

export function TransactionsTable({ initial, categories }: { initial: Txn[]; categories: Category[] }) {
  const [rows, setRows] = useState(initial);
  const [q, setQ] = useState("");
  const [cat, setCat] = useState<string>("");
  const [saving, setSaving] = useState<number | null>(null);
  const [note, setNote] = useState<string | null>(null);

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return rows.filter(
      (r) =>
        (!needle || r.description.toLowerCase().includes(needle) || r.account.toLowerCase().includes(needle)) &&
        (!cat || (cat === "none" ? r.category_id === null : String(r.category_id) === cat)),
    );
  }, [rows, q, cat]);

  async function change(t: Txn, categoryId: number) {
    setSaving(t.id);
    const res = await fetch(`/api/finance/transactions/${t.id}`, {
      method: "PATCH",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ category_id: categoryId }),
    });
    setSaving(null);
    if (!res.ok) return setNote("השמירה נכשלה");
    const { changed } = (await res.json()) as { changed: number };
    const name = categories.find((c) => c.id === categoryId)?.name ?? null;
    // The backend applies the correction to every transaction of the same merchant.
    setRows((all) =>
      all.map((r) => (r.id === t.id || (changed > 1 && r.description === t.description) ? { ...r, category_id: categoryId, category: name } : r)),
    );
    setNote(changed > 1 ? `עודכנו ${changed} עסקאות של בית העסק, והכלל יישמר להבא` : "נשמר, והכלל יישמר להבא");
  }

  return (
    <div className="card p-0">
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 p-4 dark:border-slate-800">
        <h2 className="me-auto font-semibold">עסקאות</h2>
        <label className="relative">
          <Search className="pointer-events-none absolute start-2.5 top-2.5 size-4 text-slate-400" aria-hidden />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="חיפוש בית עסק" className="input w-52 ps-8" />
        </label>
        <select value={cat} onChange={(e) => setCat(e.target.value)} className="input" aria-label="סינון לפי קטגוריה">
          <option value="">כל הקטגוריות</option>
          <option value="none">ללא קטגוריה</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
      </div>
      {note && <p className="border-b border-slate-100 bg-emerald-50 px-4 py-2 text-sm text-emerald-800 dark:border-slate-800">{note}</p>}
      <div className="max-h-[36rem] overflow-auto">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-slate-50 text-start text-xs text-slate-500 dark:bg-slate-900">
            <tr>
              <th className="px-4 py-2 text-start font-medium">תאריך</th>
              <th className="px-4 py-2 text-start font-medium">בית עסק</th>
              <th className="px-4 py-2 text-start font-medium">כרטיס/חשבון</th>
              <th className="px-4 py-2 text-start font-medium">קטגוריה</th>
              <th className="px-4 py-2 text-end font-medium">סכום</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {shown.map((t) => (
              <tr key={t.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                <td className="whitespace-nowrap px-4 py-2 tabular-nums text-slate-500">{shortDate(t.date)}</td>
                <td className="px-4 py-2">
                  <span className="font-medium">{t.description}</span>
                  <span className="ms-2 inline-flex gap-1">
                    {t.status === "pending" && <Tag>טרם נקלט</Tag>}
                    {t.installment && <Tag>תשלום {t.installment}</Tag>}
                    {t.original_currency && <Tag>{t.original_currency}</Tag>}
                    {KIND_LABEL[t.kind] && <Tag>{KIND_LABEL[t.kind]}</Tag>}
                  </span>
                </td>
                <td className="whitespace-nowrap px-4 py-2 text-slate-500">{t.account}</td>
                <td className="px-4 py-2">
                  {["expense", "refund", "transfer"].includes(t.kind) ? (
                    <select
                      value={t.category_id ?? ""}
                      disabled={saving === t.id}
                      onChange={(e) => change(t, Number(e.target.value))}
                      className={`rounded-lg border-0 bg-transparent py-1 text-sm hover:bg-slate-100 dark:hover:bg-slate-800 ${t.category_id ? "" : "text-amber-700"}`}
                      aria-label={`קטגוריה עבור ${t.description}`}
                    >
                      {!t.category_id && <option value="">בחרו קטגוריה</option>}
                      {categories.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.name}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <span className="text-slate-400">—</span>
                  )}
                </td>
                <td
                  className={`whitespace-nowrap px-4 py-2 text-end tabular-nums ${t.agorot > 0 ? "text-emerald-700" : ""}`}
                  dir="ltr"
                >
                  {ils(t.agorot, true)}
                </td>
              </tr>
            ))}
            {!shown.length && (
              <tr>
                <td colSpan={5} className="px-4 py-10 text-center text-slate-500">
                  אין עסקאות להצגה.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <p className="border-t border-slate-100 px-4 py-2 text-xs text-slate-400 dark:border-slate-800">
        {shown.length} מתוך {rows.length} עסקאות
      </p>
    </div>
  );
}

function Tag({ children }: { children: React.ReactNode }) {
  return <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-600 dark:bg-slate-800 dark:text-slate-400">{children}</span>;
}
