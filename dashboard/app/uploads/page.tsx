import { notFound } from "next/navigation";
import { UploadPanel } from "@/components/UploadPanel";
import { apiGet } from "@/lib/server";
import type { Overview, UploadItem } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function UploadsPage() {
  if (!(await apiGet<Overview>("/api/overview")).finance_enabled) notFound();
  const uploads = await apiGet<UploadItem[]>("/api/uploads");
  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <header>
        <h1 className="text-3xl font-bold">העלאות</h1>
        <p className="text-sm text-slate-500">
          לחשבון העו״ש (בלי גישה ישירה לבנק) ולכל כרטיס שהסנכרון שלו ביקש קוד חד-פעמי.
        </p>
      </header>
      <UploadPanel initial={uploads} />
    </div>
  );
}
