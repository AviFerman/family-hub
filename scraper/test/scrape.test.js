import { test } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { createHandler } from "../src/server.js";
import { isOtpFailure, normalize, validateRequest } from "../src/scrape.js";

const ISRACARD = { id: "000000018", card6Digits: "123456", password: "pw" };
const today = new Date().toISOString().slice(0, 10);

async function call(handler, body, method = "POST", path = "/scrape") {
  const server = createServer(handler).listen(0);
  const { port } = server.address();
  try {
    const res = await fetch(`http://127.0.0.1:${port}${path}`, {
      method,
      headers: { "content-type": "application/json" },
      body: method === "POST" ? (typeof body === "string" ? body : JSON.stringify(body)) : undefined,
    });
    return { status: res.status, body: await res.json() };
  } finally {
    server.close();
  }
}

test("rejects unknown company and extra credential fields (no OTP retriever can be passed)", () => {
  assert.throws(() => validateRequest({ company: "hapoalim", credentials: {}, startDate: today }));
  assert.throws(() =>
    validateRequest({ company: "isracard", credentials: { ...ISRACARD, otpLongTermToken: "x" }, startDate: today }),
  );
  assert.throws(() => validateRequest({ company: "max", credentials: { username: "u" }, startDate: today }));
  assert.throws(() => validateRequest({ company: "max", credentials: { username: "u", password: "p" } }));
  assert.throws(() => validateRequest(null));
});

test("startDate is clamped to about a year back", () => {
  const r = validateRequest({ company: "isracard", credentials: ISRACARD, startDate: "2000-01-01" });
  assert.ok(Date.now() - r.startDate.getTime() < 380 * 86400_000);
});

test("OTP requests are detected", () => {
  assert.ok(isOtpFailure({ errorType: "TWO_FACTOR_RETRIEVER_MISSING" }));
  assert.ok(isOtpFailure({ errorType: "GENERIC", errorMessage: "נא להזין קוד אימות" }));
  assert.ok(isOtpFailure({ errorType: "GENERIC", errorMessage: "SMS verification required" }));
  assert.ok(!isOtpFailure({ errorType: "INVALID_PASSWORD", errorMessage: "wrong password" }));
});

test("failures return only the error type", () => {
  assert.deepEqual(normalize({ success: false, errorType: "INVALID_PASSWORD", errorMessage: "secret page" }), {
    status: "failed",
    errorType: "INVALID_PASSWORD",
  });
});

test("normalizes transactions", () => {
  const out = normalize({
    success: true,
    accounts: [
      {
        accountNumber: "1111",
        txns: [
          {
            type: "installments",
            date: "2026-11-01T00:00:00.000Z",
            processedDate: "2026-12-02T00:00:00.000Z",
            originalAmount: -300,
            originalCurrency: "ILS",
            chargedAmount: -100,
            description: "מחסני חשמל",
            status: "completed",
            installments: { number: 1, total: 3 },
            identifier: 123,
            rawTransaction: { secret: true },
          },
        ],
      },
    ],
  });
  assert.equal(out.status, "ok");
  const t = out.accounts[0].txns[0];
  assert.equal(t.chargedAmount, -100);
  assert.equal(t.identifier, "123");
  assert.deepEqual(t.installments, { number: 1, total: 3 });
  assert.equal(t.rawTransaction, undefined);
});

test("POST /scrape: OTP → skipped, credentials never logged", async () => {
  const logs = [];
  const handler = createHandler({
    runScraper: async () => ({ success: false, errorType: "TWO_FACTOR_RETRIEVER_MISSING" }),
    log: (m) => logs.push(m),
  });
  const r = await call(handler, { company: "isracard", credentials: ISRACARD, startDate: today });
  assert.equal(r.status, 200);
  assert.deepEqual(r.body, { status: "skipped_otp_required" });
  assert.equal(logs.length, 1);
  assert.ok(!logs[0].includes("000000018") && !logs[0].includes("pw"));
});

test("POST /scrape: bad input → 400, scraper crash → failed", async () => {
  const handler = createHandler({
    runScraper: async () => {
      throw new Error("boom");
    },
    log: () => {},
  });
  assert.equal((await call(handler, "{not json")).status, 400);
  assert.equal((await call(handler, { company: "x" })).status, 400);
  const r = await call(handler, { company: "max", credentials: { username: "u", password: "p" }, startDate: today });
  assert.deepEqual(r.body, { status: "failed", errorType: "GENERIC" });
  assert.equal((await call(handler, null, "GET", "/nope")).status, 404);
});
