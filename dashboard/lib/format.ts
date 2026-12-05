const ILS = new Intl.NumberFormat("he-IL", { style: "currency", currency: "ILS", maximumFractionDigits: 0 });
const ILS2 = new Intl.NumberFormat("he-IL", { style: "currency", currency: "ILS", minimumFractionDigits: 2 });

/** Agorot → "‏1,234 ₪". `exact` keeps the agorot. */
export function ils(agorot: number, exact = false): string {
  return (exact ? ILS2 : ILS).format(agorot / 100);
}

export function shortDate(iso: string): string {
  return new Intl.DateTimeFormat("he-IL", { day: "numeric", month: "numeric", timeZone: "UTC" }).format(new Date(iso));
}

export function monthLabel(ym: string, style: "short" | "long" = "short"): string {
  const [y, m] = ym.split("-").map(Number);
  return new Intl.DateTimeFormat("he-IL", { month: style, year: style === "long" ? "numeric" : undefined, timeZone: "UTC" }).format(
    new Date(Date.UTC(y, m - 1, 1)),
  );
}

export function dateTime(iso: string): string {
  return new Intl.DateTimeFormat("he-IL", {
    day: "numeric",
    month: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Asia/Jerusalem",
  }).format(new Date(iso));
}
