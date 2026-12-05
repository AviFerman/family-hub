# Agents

All agents live in `backend/app/agents/` and extend `BaseAgent` (`base.py`), which provides:
- an Anthropic client (`anthropic` Python SDK), model selection, prompt caching on the system prompt,
- refusal / `max_tokens` stop-reason handling,
- cost tracking into `agent_runs` (tokens × price table in `app/config.py`).

## Models and budget (~$20/month)
| Use | Model | Price (input / output per 1M tokens) |
|---|---|---|
| Classification, scoring, extraction (`model_fast`) | `claude-haiku-5-5` | $0.10 / $0.50 |
| Insights, summaries, daily brief (`model_smart`) | `claude-sonnet-5-5` | $2 / $10 |

Cost levers, in order: rules/SQL before AI → Haiku before Sonnet → prompt caching of stable system prompts →
Message Batches (50% off) for nightly non-urgent work → small outputs (structured JSON).
The dashboard shows month-to-date cost; at 80% of `AI_MONTHLY_BUDGET_USD` the owner gets a WhatsApp alert, at 100%
only the daily brief and anomaly alerts keep running.

## Agent catalogue
| Agent | Phase | Job | Schedule | Model |
|---|---|---|---|---|
| `card_sync` | 1 | Run scraper per card (password-only, skip on OTP), dedup, normalize | 05:30 daily | — |
| `ingest` | 1 | Parse uploaded Hapoalim / card Excel-CSV | on upload | — |
| `categorizer` | 1 | Merchant + category (rules first) | after sync/ingest | Haiku |
| `anomaly` | 1 | z-score per merchant/category, duplicates, new merchant, foreign, subscription price rise → **immediate WhatsApp** with "✅ זה אני" / "⚠️ חשוד" | after sync | Haiku (explanation) |
| `finance_insights` | 1/8 | Trends per card/category, saving tips | weekly + monthly | Sonnet |
| `reminders` | 2 | Birthdays, events, expiries, acknowledgement ladder | every 15 min | — |
| `daily_brief` | 2 | 07:00 WhatsApp (short, buttons) + email (full): today, unacked reminders, anomalies, top-3 jobs, generic health line | 07:00 | Sonnet |
| `email` | 3 | Outlook scan → tasks, bills, renewals, reminders | every 2 h | Haiku → Sonnet for summaries |
| `calendar` | 3 | Outlook calendar read/create, meeting reminders | every 15 min + on demand | Haiku |
| `sms` | 4 | SMS → tasks, reminders, daily SMS summary | on arrival + daily | Haiku |
| `assets` | 5 | Vehicles: service, טסט, insurance, licence | daily | — / Haiku |
| `insurance` | 5 | Policies, costs, renewals, recommendations | daily | Sonnet (monthly review) |
| `utilities` | 5 | Telecom/electricity/gas/water/groceries price drift + plan tips | monthly | Sonnet |
| `jobs` | 6 | Collect Java Backend / Team Lead / Project Manager postings, filter (central Israel, hybrid/remote, salary), score vs CV, "why it fits" | every 4 h | Haiku score, Sonnet top-N |
| `health` | 7 | Appointments from SMS/email/calendar, medication & refill reminders, findings from medical PDFs | daily + on upload | Sonnet |

## Rules for every agent
- Input from SMS/email/scraper has already passed the OTP filter.
- Output is a Pydantic model; user-facing text is Hebrew.
- Agents write to the DB; only `notify/` sends messages.
- Health output is flagged so `notify/` uses the generic template.
- Agents have no tools that send money, delete data, or email third parties.
