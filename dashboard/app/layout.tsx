import type { Metadata } from "next";
import { Heebo } from "next/font/google";
import { Sidebar } from "@/components/Sidebar";
import { apiTry } from "@/lib/server";
import type { Overview } from "@/lib/types";
import "./globals.css";

const heebo = Heebo({ subsets: ["hebrew", "latin"], variable: "--font-heebo" });

// The sidebar depends on the server's FINANCE_ENABLED switch, so pages render per request.
export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Family Hub",
  description: "ניהול חכם של הבית והמשפחה",
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const overview = await apiTry<Overview>("/api/overview");
  return (
    <html lang="he" dir="rtl" className={heebo.variable}>
      <body className="font-sans">
        <div className="flex min-h-screen">
          <Sidebar financeEnabled={overview?.finance_enabled ?? false} />
          <main className="flex-1 p-6 md:p-10">{children}</main>
        </div>
      </body>
    </html>
  );
}
