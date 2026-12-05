// Pure helpers for the /scrape endpoint: request validation, OTP detection, result normalization.
// No network or browser here, so everything is unit-testable.

// Password-only login fields per company. Anything else (notably otpCodeRetriever / otpLongTermToken)
// is rejected: this service must never be able to complete an OTP login.
export const LOGIN_FIELDS = {
  isracard: ["id", "card6Digits", "password"],
  amex: ["id", "card6Digits", "password"],
  max: ["username", "password"],
  visaCal: ["username", "password"],
};

const OTP_HINTS = [/otp/i, /two.?factor/i, /2fa/i, /sms/i, /קוד/, /אימות/, /חד.?פעמי/];

export class BadRequest extends Error {}

export function validateRequest(body) {
  if (!body || typeof body !== "object") throw new BadRequest("body must be a JSON object");
  const { company, credentials, startDate } = body;
  const fields = LOGIN_FIELDS[company];
  if (!fields) throw new BadRequest("unsupported company");
  if (!credentials || typeof credentials !== "object") throw new BadRequest("credentials required");
  const keys = Object.keys(credentials);
  const extra = keys.filter((k) => !fields.includes(k));
  if (extra.length) throw new BadRequest("unexpected credential fields");
  for (const f of fields) {
    if (typeof credentials[f] !== "string" || !credentials[f]) throw new BadRequest(`missing ${f}`);
  }
  const start = new Date(startDate);
  if (!startDate || Number.isNaN(start.getTime())) throw new BadRequest("startDate must be an ISO date");
  const oldest = new Date();
  oldest.setFullYear(oldest.getFullYear() - 1);
  oldest.setDate(oldest.getDate() - 7);
  return { company, credentials: { ...credentials }, startDate: start < oldest ? oldest : start };
}

export function isOtpFailure(result) {
  if (result?.errorType === "TWO_FACTOR_RETRIEVER_MISSING") return true;
  return OTP_HINTS.some((re) => re.test(result?.errorMessage ?? ""));
}

const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);

export function normalize(result) {
  if (!result?.success) {
    if (isOtpFailure(result)) return { status: "skipped_otp_required" };
    // Only the error *type* leaves this service: messages can echo page content.
    return { status: "failed", errorType: String(result?.errorType ?? "GENERIC") };
  }
  const accounts = (result.accounts ?? []).map((a) => ({
    accountNumber: String(a.accountNumber ?? ""),
    txns: (a.txns ?? []).map((t) => ({
      date: t.date,
      processedDate: t.processedDate ?? null,
      chargedAmount: num(t.chargedAmount),
      chargedCurrency: t.chargedCurrency ?? null,
      originalAmount: num(t.originalAmount),
      originalCurrency: t.originalCurrency ?? null,
      description: String(t.description ?? ""),
      memo: t.memo ? String(t.memo) : null,
      status: t.status === "pending" ? "pending" : "completed",
      installments: t.installments ? { number: t.installments.number, total: t.installments.total } : null,
      identifier: t.identifier != null ? String(t.identifier) : null,
      category: t.category ?? null,
    })),
  }));
  return { status: "ok", accounts };
}
