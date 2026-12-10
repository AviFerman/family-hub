"use client";

import { LogOut } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { visibleNav } from "@/lib/nav";

const LIVE_PHASE = 1; // sections up to this roadmap phase are built

export function Sidebar({ financeEnabled }: { financeEnabled: boolean }) {
  const pathname = usePathname();
  if (pathname === "/login") return null;

  async function logout() {
    await fetch("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  }

  return (
    <aside className="hidden w-64 shrink-0 flex-col border-s border-slate-200 bg-white p-4 md:flex dark:border-slate-800 dark:bg-slate-900">
      <div className="mb-8 flex items-center gap-2 px-2">
        <span className="grid size-9 place-items-center rounded-xl bg-brand-600 text-lg font-bold text-white">פ</span>
        <div>
          <p className="font-bold leading-tight">Family Hub</p>
          <p className="text-xs text-slate-500">הבית החכם של המשפחה</p>
        </div>
      </div>
      <nav className="flex-1 space-y-1">
        {visibleNav(financeEnabled).map(({ href, label, icon: Icon, phase }) => {
          const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
          return (
            <Link
              key={href}
              href={href}
              aria-current={active ? "page" : undefined}
              className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm ${
                active
                  ? "bg-brand-50 font-medium text-brand-700 dark:bg-slate-800 dark:text-white"
                  : "text-slate-700 hover:bg-brand-50 hover:text-brand-700 dark:text-slate-300 dark:hover:bg-slate-800"
              }`}
            >
              <Icon className="size-4" aria-hidden />
              <span className="flex-1">{label}</span>
              {phase > LIVE_PHASE && (
                <span className="rounded bg-slate-100 px-1.5 text-[10px] text-slate-500 dark:bg-slate-800">שלב {phase}</span>
              )}
            </Link>
          );
        })}
      </nav>
      <button onClick={logout} className="mt-4 flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-slate-500 hover:bg-slate-50 dark:hover:bg-slate-800">
        <LogOut className="size-4" aria-hidden />
        יציאה
      </button>
    </aside>
  );
}
