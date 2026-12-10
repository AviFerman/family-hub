import { ChevronLeft, ChevronRight, Lightbulb, TriangleAlert, Upload } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";
import { HBars, TrendBars } from "@/components/Charts";
import { AnomalyInbox } from "@/components/finance/AnomalyInbox";
import { TransactionsTable } from "@/components/finance/TransactionsTable";
import { dateTime, ils, monthLabel, shortDate } from "@/lib/format";
import { apiGet } from "@/lib/server";
import type { AnomalyItem, Category, InsightItem, Overview, Summary, Txn } from "@/lib/types";

export const dynamic = "force-dynamic";

function shift(ym: string, n: number): string {
  const [y, m] = ym.split("-").map(Number);
  const d = new Date(Date.UTC(y, m - 1 + n, 1));
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
}

const SYNC_STATUS: Record<string, string> = {
  ok: "הצליח",
  failed: "נכשל",
  running: "רץ עכשיו",
  skipped_otp_required: "האתר ביקש קוד חד-פעמי — נדרשת העלאה ידנית",
};

export default async function FinancePage({ searchParams }: { searchParams: Promise<{ month?: string }> }) {
  if (!(await apiGet<Overview>("/api/overview")).finance_enabled) notFound();
  const { month: requested } = await searchParams;
  const month = /^\d{4}-\d{2}$/.test(requested ?? "") ? requested : undefined;
  const qs = month ? `?month=${month}` : "";
  const [summary, txns, categories, anomalies, insights] = await Promise.all([
    apiGet<Summary>(`/api/finance/summary${qs}`),
    apiGet<{ total: number; items: Txn[] }>(`/api/finance/transactions${qs}${qs ? "&" : "?"}limit=500`),
    apiGet<Category[]>("/api/finance/categories"),
    apiGet<AnomalyItem[]>("/api/finance/anomalies"),
    apiGet<InsightItem[]>("/api/finance/insights"),
  ]);
  const current = summary.month;
  const diff = summary.avg_12m_agorot ? (summary.total_agorot / summary.avg_12m_agorot - 1) * 100 : null;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold">כספים</h1>
          <p className="text-sm text-slate-500">
            {summary.last_sync
              ? `סנכרון אחרון: ${dateTime(summary.last_sync.at)} · ${SYNC_STATUS[summary.last_sync.status] ?? summary.last_sync.status}`
              : "עדיין לא בוצע סנכרון כרטיסים — הוסיפו פרטי כניסה בהגדרות או העלו קובץ"}
          </p>
        </div>
        <nav className="flex items-center gap-1" aria-label="בחירת חודש">
          <Link href={`/finance?month=${shift(current, -1)}`} className="btn-ghost" aria-label="החודש הקודם">
            <ChevronRight className="size-4" />
          </Link>
          <span className="min-w-28 text-center font-medium">{monthLabel(current, "long")}</span>
          <Link href={`/finance?month=${shift(current, 1)}`} className="btn-ghost" aria-label="החודש הבא">
            <ChevronLeft className="size-4" />
          </Link>
        </nav>
      </header>

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Kpi title="הוצאות החודש" value={ils(summary.total_agorot)}>
          {diff !== null && (
            <span className={diff > 0 ? "text-red-700" : "text-emerald-700"}>
              {diff > 0 ? "▲" : "▼"} {Math.abs(Math.round(diff))}% מהממוצע
            </span>
          )}
        </Kpi>
        <Kpi title="ממוצע חודשי (12 חודשים)" value={ils(summary.avg_12m_agorot)} />
        <Kpi title="חיובים לבדיקה" value={String(summary.open_anomalies)}>
          {summary.open_anomalies > 0 ? <span className="text-amber-700">מחכים להחלטה שלך</span> : "הכול נראה תקין"}
        </Kpi>
        <Kpi title="עלות AI החודש" value={`$${summary.ai_cost_month_usd.toFixed(2)}`}>
          מתוך ${summary.ai_budget_usd}
        </Kpi>
      </section>

      {summary.missing_data.length > 0 && (
        <section className="flex gap-3 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
          <div>
            <p className="font-medium">חסרים נתונים: הבנק חייב יותר ממה שמופיע בעסקאות</p>
            <ul className="mt-1 space-y-0.5">
              {summary.missing_data.map((m) => (
                <li key={`${m.card_last4}-${m.charge_date}`}>
                  {m.card_label} {m.card_last4}, חיוב {shortDate(m.charge_date)}: חסרים {ils(m.missing_agorot)}
                </li>
              ))}
            </ul>
            <Link href="/uploads" className="mt-2 inline-flex items-center gap-1 font-medium underline">
              <Upload className="size-3.5" aria-hidden /> העלאת קובץ מהכרטיס
            </Link>
          </div>
        </section>
      )}

      <div className="grid gap-4 lg:grid-cols-5">
        <section className="card lg:col-span-3">
          <h2 className="mb-4 font-semibold">הוצאות לפי חודש</h2>
          <TrendBars data={summary.trend} current={current} />
        </section>
        <section className="card lg:col-span-2">
          <h2 className="mb-4 font-semibold">לפי כרטיס / חשבון</h2>
          <HBars
            total={summary.total_agorot}
            rows={summary.by_account.map((a) => ({ key: String(a.account_id), label: a.label, agorot: a.agorot }))}
          />
        </section>
      </div>

      <div className="grid gap-4 lg:grid-cols-5">
        <section className="card lg:col-span-3">
          <h2 className="mb-4 font-semibold">לפי קטגוריה</h2>
          <HBars
            total={summary.total_agorot}
            rows={summary.by_category
              .filter((c) => c.agorot > 0)
              .map((c) => ({ key: String(c.category_id ?? "none"), label: c.name, agorot: c.agorot }))}
          />
        </section>
        <section className="card lg:col-span-2">
          <h2 className="mb-3 flex items-center gap-2 font-semibold">
            <Lightbulb className="size-4 text-brand-600" aria-hidden /> טיפים לחיסכון
          </h2>
          {insights.length ? (
            <ul className="space-y-3">
              {insights.slice(0, 5).map((i) => (
                <li key={i.id}>
                  <p className="text-sm font-medium">{i.title}</p>
                  <p className="whitespace-pre-line text-sm text-slate-600 dark:text-slate-400">{i.body}</p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-slate-500">הטיפים נכתבים פעם בשבוע (יום ראשון בבוקר) כשיש מספיק נתונים.</p>
          )}
        </section>
      </div>

      <AnomalyInbox initial={anomalies} />
      <TransactionsTable key={current} initial={txns.items} categories={categories} />
    </div>
  );
}

function Kpi({ title, value, children }: { title: string; value: string; children?: React.ReactNode }) {
  return (
    <div className="card">
      <p className="text-sm text-slate-500">{title}</p>
      <p className="mt-2 text-3xl font-bold tabular-nums">{value}</p>
      {children && <p className="mt-1 text-xs text-slate-500">{children}</p>}
    </div>
  );
}
