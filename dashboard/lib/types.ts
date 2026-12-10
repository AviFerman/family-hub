export type Summary = {
  month: string;
  total_agorot: number;
  avg_12m_agorot: number;
  open_anomalies: number;
  by_category: { category_id: number | null; name: string; icon: string | null; agorot: number }[];
  by_account: { account_id: number; label: string; kind: string; agorot: number }[];
  trend: { month: string; agorot: number }[];
  accounts: { id: number; label: string; kind: string; institution: string; last_synced_at: string | null }[];
  last_sync: { company: string; status: string; at: string } | null;
  missing_data: { card_last4: string; card_label: string; charge_date: string; missing_agorot: number }[];
  ai_cost_month_usd: number;
  ai_budget_usd: number;
};

export type Overview = { finance_enabled: boolean; ai_cost_month_usd: number; ai_budget_usd: number };

export type Txn = {
  id: number;
  date: string;
  charge_date: string | null;
  description: string;
  agorot: number;
  original_agorot: number | null;
  original_currency: string | null;
  account: string;
  category_id: number | null;
  category: string | null;
  kind: string;
  status: "posted" | "pending";
  installment: string | null;
  notes: string | null;
};

export type Category = { id: number; name: string; icon: string | null; is_spending: boolean };

export type AnomalyItem = {
  id: number;
  kind: string;
  status: "open" | "confirmed_ok" | "suspicious";
  explanation: string | null;
  alerted: boolean;
  date: string;
  description: string;
  agorot: number;
  account: string;
};

export type InsightItem = { id: number; title: string; body: string; period: string | null; created_at: string };

export type UploadItem = {
  id: number;
  filename: string;
  source: string | null;
  status: "queued" | "processing" | "done" | "failed";
  rows_imported: number;
  rows_skipped: number;
  error: string | null;
  created_at: string | null;
};

export type SettingsData = {
  finance_enabled: boolean;
  whatsapp_number: string | null;
  quiet_start: string;
  quiet_end: string;
  high_amount_floor_ils: number;
  cards: {
    company: string;
    label: string;
    saved_at: string | null;
    last_run: { status: string; finished_at: string | null; rows_imported: number; error: string | null } | null;
  }[];
  supported_companies: { company: string; label: string; fields: string[] }[];
};
