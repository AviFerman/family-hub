## Summary
<!-- What changes and why (phase / feature from docs/ROADMAP.md) -->

## Changes
- 

## Security checklist
- [ ] No OTP can reach logs, DB, notifications or AI (new ingress paths call `otp_filter` first, with a test)
- [ ] No secrets, real transactions, messages or documents committed (fixtures are anonymized)
- [ ] Health data stays out of WhatsApp/email text
- [ ] No change to agent-screener ports/resources (ours: 8510, 8511)

## AI cost impact
<!-- Expected monthly Claude cost change (budget ≈ $20/month) -->

## How to test
<!-- Commands and manual steps; screenshots for dashboard changes (RTL, light + dark) -->

## Docs
- [ ] Updated relevant docs (`CLAUDE.md`, `docs/*.md`)
