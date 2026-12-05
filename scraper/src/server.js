// Internal-only HTTP service (Docker network, no published port).
//   GET  /health
//   POST /scrape { company, credentials, startDate }
//     → { status: "ok", accounts } | { status: "skipped_otp_required" } | { status: "failed", errorType }
// Password-only login: if a site asks for an OTP the run is skipped — we never enter codes.
// Credentials live only in memory for the duration of one request and are never logged.
import { createServer } from "node:http";
import { BadRequest, LOGIN_FIELDS, normalize, validateRequest } from "./scrape.js";

const MAX_BODY = 16 * 1024;
const SCRAPE_TIMEOUT_MS = Number(process.env.SCRAPE_TIMEOUT_MS ?? 4 * 60 * 1000);

async function defaultRunScraper({ company, credentials, startDate }) {
  const { createScraper } = await import("israeli-bank-scrapers");
  const scraper = createScraper({
    companyId: company,
    startDate,
    combineInstallments: false,
    showBrowser: false,
    verbose: false,
    executablePath: process.env.CHROMIUM_PATH || undefined,
    args: ["--no-sandbox", "--disable-dev-shm-usage"],
    defaultTimeout: 60_000,
  });
  return scraper.scrape(credentials);
}

function send(res, code, body) {
  res.writeHead(code, { "content-type": "application/json" });
  res.end(JSON.stringify(body));
}

function readJson(req) {
  return new Promise((resolve, reject) => {
    let size = 0;
    const chunks = [];
    req.on("data", (c) => {
      size += c.length;
      if (size > MAX_BODY) {
        reject(new BadRequest("body too large"));
        req.destroy();
      } else chunks.push(c);
    });
    req.on("end", () => {
      try {
        resolve(JSON.parse(Buffer.concat(chunks).toString("utf8")));
      } catch {
        reject(new BadRequest("invalid JSON"));
      }
    });
    req.on("error", reject);
  });
}

function withTimeout(promise, ms) {
  let timer;
  const timeout = new Promise((resolve) => {
    timer = setTimeout(() => resolve({ success: false, errorType: "TIMEOUT" }), ms);
  });
  return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}

export function createHandler({ runScraper = defaultRunScraper, log = console.log } = {}) {
  let busy = false; // one browser at a time — keeps memory predictable on the home server

  return async function handler(req, res) {
    if (req.method === "GET" && req.url === "/health") {
      return send(res, 200, { status: "ok", scrapers: Object.keys(LOGIN_FIELDS) });
    }
    if (req.method !== "POST" || req.url !== "/scrape") return send(res, 404, { error: "not_found" });
    if (busy) return send(res, 429, { error: "busy" });

    let request;
    try {
      request = validateRequest(await readJson(req));
    } catch (err) {
      if (err instanceof BadRequest) return send(res, 400, { error: err.message });
      return send(res, 400, { error: "bad request" });
    }

    busy = true;
    const started = Date.now();
    try {
      let raw;
      try {
        raw = await withTimeout(runScraper(request), SCRAPE_TIMEOUT_MS);
      } catch {
        raw = { success: false, errorType: "GENERIC" };
      }
      const out = normalize(raw);
      const rows = out.accounts?.reduce((n, a) => n + a.txns.length, 0) ?? 0;
      log(`scrape company=${request.company} status=${out.status} rows=${rows} ms=${Date.now() - started}`);
      return send(res, 200, out);
    } finally {
      request.credentials = null;
      busy = false;
    }
  };
}

export const handler = createHandler();

if (process.argv[1] && import.meta.url === `file://${process.argv[1]}`) {
  const port = Number(process.env.PORT ?? 3100);
  createServer(handler).listen(port, () => console.log(`scraper listening on ${port}`));
}
