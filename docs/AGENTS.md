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
| `ingest` | 1 | Parse uploaded Hapoalim PDF/Excel and card Excel files | on upload | — |
| `categorizer` | 1 | Merchant + category (rules first) | after sync/ingest | Haiku |
| `anomaly` | 1 | Unusual charges (below) | after sync/ingest | — |
| `finance_insights` | 1/8 | 3–5 Hebrew saving tips per week | Sunday 08:10 | Sonnet |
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

## Phase 1 finance agents in detail

### `categorizer`
Order, cheapest first: the owner's merchant rules → merchant cache (each merchant is classified once) →
transfers/card settlements → built-in table of Israeli chains (שופרסל, רמי לוי, פז, סלקום, חברת החשמל …) →
the card company's own category hint → **Haiku** in batches of 80, for unknown merchants only, with the answer
constrained to the category list. Changing a category in the Finance table creates a merchant rule and re-labels
all of that merchant's transactions.

### `anomaly` (pure statistics, no AI)
| Kind | Rule | Where |
|---|---|---|
| `high_amount` | robust z-score (median/MAD) ≥ 3.5 **and** ≥ 2× the usual amount **and** ≥ the floor (default ₪300, הגדרות). Compared with the same merchant (5+ past charges), else the category (10+), else all spending (20+), 12 months back | **WhatsApp now** + inbox |
| `duplicate` | same card, merchant and amount within a day (not installments) | inbox |
| `foreign` | first foreign-currency charge at a merchant | inbox |
| `new_merchant` | first charge at a merchant, ₪100 or more | inbox |
| `price_increase` | a steady monthly charge went up ≥ 5% and ≥ ₪3 | inbox |

The Hebrew explanation is a fixed template filled with the numbers (instant, free, no data leaves the server) —
the plan had Haiku write it, but the template says the same thing.

### `finance_insights`
SQL builds a 4-month summary (per category, recurring charges, bank fees, top merchants; card settlements excluded);
Sonnet only turns it into 3–5 tips, each with an estimated monthly saving. Runs once per ISO week.

### Expected cost
| Agent | Calls | Monthly cost |
|---|---|---|
| `categorizer` | first import: ~10 Haiku batches; then a few new merchants a week | < $0.10 (first month), then ≈ $0.01 |
| `finance_insights` | 4–5 Sonnet calls | ≈ $0.15 |
| **Phase 1 total** | | **< $0.50 / month** |

## Rules for every agent
- Input from SMS/email/scraper has already passed the OTP filter.
- Output is a Pydantic model; user-facing text is Hebrew.
- Agents write to the DB; only `notify/` sends messages.
- Health output is flagged so `notify/` uses the generic template.
- Agents have no tools that send money, delete data, or email third parties.
