/**
 * Hand-built, single-series charts (no chart library). One hue (brand) for magnitude; the current
 * month is emphasised, earlier months recede. Bars ≤ 24px with a 4px rounded data end, hairline grid,
 * hover tooltip on every bar, and an sr-only table for screen readers.
 */
import { ils, monthLabel } from "@/lib/format";

export function TrendBars({ data, current }: { data: { month: string; agorot: number }[]; current: string }) {
  const max = Math.max(1, ...data.map((d) => d.agorot));
  const avgPoints = data.filter((d) => d.month !== current && d.agorot > 0);
  const avg = avgPoints.length ? avgPoints.reduce((s, d) => s + d.agorot, 0) / avgPoints.length : 0;
  return (
    <figure>
      <div className="relative h-48">
        {[0.25, 0.5, 0.75, 1].map((f) => (
          <div key={f} className="absolute inset-x-0 border-t border-slate-100 dark:border-slate-800" style={{ bottom: `${f * 100}%` }} />
        ))}
        {avg > 0 && (
          <div
            className="absolute inset-x-0 border-t border-slate-400 dark:border-slate-500"
            style={{ bottom: `${(avg / max) * 100}%` }}
          >
            <span className="absolute -top-5 start-0 rounded bg-white/80 px-1 text-[11px] text-slate-500 dark:bg-slate-900/80">
              ממוצע {ils(avg)}
            </span>
          </div>
        )}
        <div className="absolute inset-0 flex items-end gap-0.5">
          {data.map((d) => {
            const isCurrent = d.month === current;
            return (
              <div key={d.month} className="group relative flex h-full flex-1 items-end justify-center">
                <div
                  className={`w-full max-w-6 rounded-t ${isCurrent ? "bg-brand-500" : "bg-brand-500/30 group-hover:bg-brand-500/50"}`}
                  style={{ height: `${(d.agorot / max) * 100}%`, minHeight: d.agorot > 0 ? 2 : 0 }}
                />
                <div className="pointer-events-none absolute bottom-full z-10 mb-1 hidden whitespace-nowrap rounded-lg bg-slate-900 px-2 py-1 text-xs text-white shadow group-hover:block">
                  {monthLabel(d.month, "long")}: {ils(d.agorot)}
                </div>
              </div>
            );
          })}
        </div>
      </div>
      <div className="mt-1 flex gap-0.5 text-center text-[11px] text-slate-500" aria-hidden>
        {data.map((d) => (
          <span key={d.month} className={`flex-1 ${d.month === current ? "font-semibold text-slate-900 dark:text-white" : ""}`}>
            {monthLabel(d.month)}
          </span>
        ))}
      </div>
      <table className="sr-only">
        <caption>הוצאות לפי חודש</caption>
        <tbody>
          {data.map((d) => (
            <tr key={d.month}>
              <th>{monthLabel(d.month, "long")}</th>
              <td>{ils(d.agorot)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}

/** Horizontal bars, sorted by the caller; label and value are text, the bar is the magnitude. */
export function HBars({
  rows,
  total,
  href,
}: {
  rows: { key: string; label: string; agorot: number }[];
  total: number;
  href?: (key: string) => string | undefined;
}) {
  const max = Math.max(1, ...rows.map((r) => r.agorot));
  if (!rows.length) return <p className="text-sm text-slate-500">אין עדיין נתונים לחודש הזה.</p>;
  return (
    <ul className="space-y-2.5">
      {rows.map((r) => {
        const link = href?.(r.key);
        const label = (
          <span className="truncate" title={r.label}>
            {r.label}
          </span>
        );
        return (
          <li key={r.key} className="group grid grid-cols-[8rem_1fr_auto] items-center gap-3 text-sm">
            {link ? (
              <a href={link} className="truncate hover:text-brand-700 hover:underline">
                {r.label}
              </a>
            ) : (
              label
            )}
            <span className="h-3 rounded-e bg-brand-500/80 group-hover:bg-brand-500" style={{ width: `${Math.max(1, (r.agorot / max) * 100)}%` }} />
            <span className="tabular-nums text-slate-700 dark:text-slate-300">
              {ils(r.agorot)}
              <span className="ms-1.5 text-xs text-slate-400">{total > 0 ? Math.round((r.agorot / total) * 100) : 0}%</span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}
