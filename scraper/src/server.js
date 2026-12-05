// Internal-only HTTP service (Docker network, no published port).
// Phase 0: health endpoint. Phase 1: POST /scrape { company } using israeli-bank-scrapers with
// password-only login; if the site asks for an OTP the result is { status: "skipped_otp_required" }.
import { createServer } from "node:http";

export function handler(req, res) {
  if (req.method === "GET" && req.url === "/health") {
    res.writeHead(200, { "content-type": "application/json" });
    res.end(JSON.stringify({ status: "ok", scrapers: [] }));
    return;
  }
  res.writeHead(404, { "content-type": "application/json" });
  res.end(JSON.stringify({ error: "not_found" }));
}

if (process.argv[1] && import.meta.url === `file://${process.argv[1]}`) {
  const port = Number(process.env.PORT ?? 3100);
  createServer(handler).listen(port, () => console.log(`scraper listening on ${port}`));
}
