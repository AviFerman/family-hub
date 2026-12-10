import {
  Briefcase,
  Car,
  CalendarDays,
  HeartPulse,
  Home,
  Inbox,
  Lightbulb,
  Settings,
  Shield,
  Upload,
  Wallet,
  BellRing,
  type LucideIcon,
} from "lucide-react";

export type NavItem = { href: string; label: string; icon: LucideIcon; phase: number; finance?: true };

/** Dashboard pages (Hebrew). `phase` = roadmap phase that delivers the page (docs/ROADMAP.md).
 * `finance` pages are hidden while finance is switched off (FINANCE_ENABLED on the server). */
export const NAV: NavItem[] = [
  { href: "/", label: "בית", icon: Home, phase: 0 },
  { href: "/finance", label: "כספים", icon: Wallet, phase: 1, finance: true },
  { href: "/uploads", label: "העלאות", icon: Upload, phase: 1, finance: true },
  { href: "/reminders", label: "תזכורות ומשימות", icon: BellRing, phase: 2 },
  { href: "/calendar", label: "יומן", icon: CalendarDays, phase: 3 },
  { href: "/inbox", label: "תובנות מהדואר וה-SMS", icon: Inbox, phase: 3 },
  { href: "/vehicles", label: "רכבים", icon: Car, phase: 5 },
  { href: "/insurance", label: "ביטוחים", icon: Shield, phase: 5 },
  { href: "/providers", label: "ספקים וחשבונות", icon: Lightbulb, phase: 5 },
  { href: "/jobs", label: "חיפוש עבודה", icon: Briefcase, phase: 6 },
  { href: "/health", label: "בריאות", icon: HeartPulse, phase: 7 },
  { href: "/settings", label: "הגדרות", icon: Settings, phase: 1 },
];

export function visibleNav(financeEnabled: boolean): NavItem[] {
  return NAV.filter((n) => financeEnabled || !n.finance);
}
