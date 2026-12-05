import Link from "next/link";
import { NAV } from "@/lib/nav";

export function Sidebar() {
  return (
    <aside className="hidden w-64 shrink-0 border-s border-slate-200 bg-white p-4 md:block dark:border-slate-800 dark:bg-slate-900">
      <div className="mb-8 flex items-center gap-2 px-2">
        <span className="grid size-9 place-items-center rounded-xl bg-brand-600 text-lg font-bold text-white">פ</span>
        <div>
          <p className="font-bold leading-tight">Family Hub</p>
          <p className="text-xs text-slate-500">הבית החכם של המשפחה</p>
        </div>
      </div>
      <nav className="space-y-1">
        {NAV.map(({ href, label, icon: Icon, phase }) => (
          <Link
            key={href}
            href={href}
            className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-slate-700 hover:bg-brand-50 hover:text-brand-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <Icon className="size-4" aria-hidden />
            <span className="flex-1">{label}</span>
            {phase > 0 && (
              <span className="rounded bg-slate-100 px-1.5 text-[10px] text-slate-500 dark:bg-slate-800">
                שלב {phase}
              </span>
            )}
          </Link>
        ))}
      </nav>
    </aside>
  );
}
