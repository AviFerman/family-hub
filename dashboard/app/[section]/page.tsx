import { notFound } from "next/navigation";
import { NAV } from "@/lib/nav";

export function generateStaticParams() {
  return NAV.filter((n) => n.phase > 1).map((n) => ({ section: n.href.slice(1) }));
}

export default async function SectionPage({ params }: { params: Promise<{ section: string }> }) {
  const { section } = await params;
  const item = NAV.find((n) => n.href === `/${section}`);
  if (!item || item.phase <= 1) notFound();
  const Icon = item.icon;
  return (
    <div className="mx-auto max-w-3xl">
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center dark:border-slate-700 dark:bg-slate-900">
        <Icon className="mx-auto size-10 text-brand-500" aria-hidden />
        <h1 className="mt-4 text-2xl font-bold">{item.label}</h1>
        <p className="mt-2 text-slate-500">העמוד ייבנה בשלב {item.phase} של מפת הדרכים.</p>
      </div>
    </div>
  );
}
