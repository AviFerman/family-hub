import Link from "next/link";
import { getHealth } from "@/lib/api";
import { ils } from "@/lib/format";
import { visibleNav } from "@/lib/nav";
import { apiGet } from "@/lib/server";
import type { Overview, Summary } from "@/lib/types";

export const dynamic = "force-dynamic";

function greeting(): string {
  const hour = Number(
    new Intl.DateTimeFormat("en-US", { hour: "numeric", hour12: false, timeZone: "Asia/Jerusalem" }).format(new Date()),
  );
  if (hour < 12) return "בוקר טוב";
  if (hour < 18) return "צהריים טובים";
  return "ערב טוב";
}

export default async function HomePage() {
  const [health, overview, auth] = await Promise.all([
    getHealth(),
    apiGet<Overview>("/api/overview"),
    apiGet<{ user: { display_name: string } | null }>("/api/auth/state"),
  ]);
  const summary = overview.finance_enabled ? await apiGet<Summary>("/api/finance/summary") : null;
  const diff = summary?.avg_12m_agorot ? Math.round((summary.total_agorot / summary.avg_12m_agorot - 1) * 100) : null;
  const today = new Intl.DateTimeFormat("he-IL", {
    weekday: "long",
    day: "numeric",
    month: "long",
    timeZone: "Asia/Jerusalem",
  }).format(new Date());

  return (
    <div className="mx-auto max-w-6xl space-y-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm text-slate-500">{today}</p>
          <h1 className="text-3xl font-bold">{greeting()}, {auth.user?.display_name ?? ""} 👋</h1>
          <p className="mt-1 text-slate-600 dark:text-slate-400">המטרה: פחות הוצאות, יותר שקט בשגרה.</p>
        </div>
        <StatusPill ok={health?.status === "ok"} />
      </header>

      <section className={`grid gap-4 sm:grid-cols-2 ${summary ? "lg:grid-cols-4" : ""}`}>
        {summary && (
          <>
            <Kpi
              title="הוצאות החודש"
              value={ils(summary.total_agorot)}
              hint={diff === null ? "אין עדיין ממוצע" : `${diff > 0 ? "▲" : "▼"} ${Math.abs(diff)}% מהממוצע החודשי`}
              href="/finance"
            />
            <Kpi
              title="חיובים לבדיקה"
              value={String(summary.open_anomalies)}
              hint={summary.open_anomalies ? "מחכים להחלטה שלך" : "הכול נראה תקין"}
              href="/finance"
            />
          </>
        )}
        <Kpi title="תזכורות שממתינות לאישור" value="—" hint="יתחבר בשלב 2" />
        <Kpi
          title="עלות AI החודש"
          value={`$${overview.ai_cost_month_usd.toFixed(2)}`}
          hint={`תקציב: $${overview.ai_budget_usd}`}
        />
      </section>

      <section>
        <h2 className="mb-3 text-lg font-semibold">תחומים</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {visibleNav(overview.finance_enabled)
            .filter((n) => n.href !== "/")
            .map(({ href, label, icon: Icon, phase }) => (
            <Link
              key={href}
              href={href}
              className="group flex items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md dark:border-slate-800 dark:bg-slate-900"
            >
              <span className="grid size-10 place-items-center rounded-xl bg-brand-50 text-brand-600 dark:bg-slate-800">
                <Icon className="size-5" aria-hidden />
              </span>
              <span className="flex-1 font-medium">{label}</span>
              {phase > 1 && <span className="text-xs text-slate-400">שלב {phase}</span>}
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}

function Kpi({ title, value, hint, href }: { title: string; value: string; hint: string; href?: string }) {
  const body = (
    <>
      <p className="text-sm text-slate-500">{title}</p>
      <p className="mt-2 text-3xl font-bold tabular-nums">{value}</p>
      <p className="mt-1 text-xs text-slate-400">{hint}</p>
    </>
  );
  return href ? (
    <Link href={href} className="card block transition hover:-translate-y-0.5 hover:shadow-md">
      {body}
    </Link>
  ) : (
    <div className="card">{body}</div>
  );
}

function StatusPill({ ok }: { ok: boolean }) {
  return (
    <span
      className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-sm ${
        ok ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"
      }`}
    >
      <span className={`size-2 rounded-full ${ok ? "bg-emerald-500" : "bg-amber-500"}`} />
      {ok ? "כל המערכות פעילות" : "השרת לא זמין"}
    </span>
  );
}
