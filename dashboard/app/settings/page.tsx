import { SettingsForms } from "@/components/SettingsForms";
import { apiGet } from "@/lib/server";
import type { SettingsData } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function SettingsPage() {
  const settings = await apiGet<SettingsData>("/api/settings");
  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <header>
        <h1 className="text-3xl font-bold">הגדרות</h1>
        <p className="text-sm text-slate-500">{settings.finance_enabled ? "כרטיסי אשראי, התראות ושעות שקט." : "התראות ושעות שקט."}</p>
      </header>
      <SettingsForms initial={settings} />
    </div>
  );
}
