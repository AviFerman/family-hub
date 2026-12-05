# Data model

All tables: `id` (bigint identity), `user_id` (FK `users`), `created_at`, `updated_at`.
Money: `amount_agorot` (bigint, negative = expense) + `currency` (ISO 4217). Times: `timestamptz` (UTC).

Phase 0 creates only `users` and `agent_runs`; other tables are added by their phase's migration.

## Core
| Table | Key columns |
|---|---|
| `users` | `email`, `display_name`, `phone_whatsapp`, `locale` (default `he`), `role` (`owner`/`member`) |
| `agent_runs` | `agent`, `model`, `status`, `started_at`, `finished_at`, `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens`, `cost_usd`, `error` |
| `secrets_vault` | `kind` (`card_site`, `graph_token`), `label`, `ciphertext` |

## Finance (phase 1, migration `0002_finance`)
| Table | Key columns |
|---|---|
| `accounts` | `kind` (`bank`/`card`), `institution` (`hapoalim`, `isracard`, `amex`, `max`, `cal`), `ref` (account no. / card last 4), `label`, `scrape_enabled`, `last_synced_at` |
| `uploads` | `filename`, `sha256`, `detected_source`, `status` (`queued`, `processing`, `done`, `failed`), `rows_imported`, `rows_skipped`, `error` |
| `scraper_runs` | `company`, `status` (`running`, `ok`, `failed`, `skipped_otp_required`), `started_at`, `finished_at`, `rows_imported`, `rows_skipped`, `error` (type only) |
| `transactions` | `account_id`, `txn_date`, `charge_date`, `amount_agorot`, `currency`, `original_amount_agorot`, `original_currency`, `description`, `merchant_id`, `category_id`, `category_hint`, `installment_no`, `installments_total`, `is_foreign`, `is_recurring`, `status` (`posted`/`pending`), `kind` (`expense`, `refund`, `income`, `transfer`, `card_settlement`, `loan`, `fee`, `benefit`), `reference`, `balance_agorot`, `notes`, `dedup_key` (unique), `upload_id` / `scraper_run_id` |
| `card_debits` | `card_last4`, `card_label`, `charge_date`, `amount_agorot` — bank-side totals used to detect missing card data |
| `merchants` | `normalized_name` (unique), `display_name`, `category_id`, `category_source` (`known`, `hint`, `ai`, `user`) |
| `merchant_rules` | `pattern`, `category_id` — created when the owner changes a category |
| `categories` | `name_he`, `icon`, `is_spending`, `budget_monthly_agorot` (16 seeded rows) |
| `anomalies` | `transaction_id`, `kind` (`high_amount`, `duplicate`, `new_merchant`, `foreign`, `price_increase`), `score`, `explanation_he`, `status` (`open`, `confirmed_ok`, `suspicious`), `notify`, `notified_at` |
| `insights` | `agent`, `kind`, `title_he`, `body_he`, `period` (e.g. `2026-W49`) |
| `user_settings` | `whatsapp_number`, `quiet_start`, `quiet_end`, `high_amount_floor_agorot` |
| `outbound_messages` | `channel`, `template`, `payload`, `not_before`, `sent_at`, `provider_id`, `attempts`, `error` — the send queue |

## Auth (phase 1)
| Table | Key columns |
|---|---|
| `auth_authenticators` | `credential_id` (unique), `public_key`, `sign_count`, `transports`, `name`, `last_used_at` |
| `auth_sessions` | `token_hash` (SHA-256, unique), `expires_at` |

## Assets, insurance, providers (phase 5)
`vehicles` (plate, model, year, km), `vehicle_events` (kind: service/test/insurance/license, due_date, cost),
`insurance_policies` (type, insurer, policy_no_last4, premium_monthly_agorot, renewal_date),
`providers` (kind: telecom/electricity/gas/water/groceries, name, plan), `bills` (provider_id, period, amount_agorot).

## Life (phases 2–4)
`people` (name, relation, birthday), `events`, `reminders` (title_he, due_at, source, escalation_level, health flag),
`reminder_acks` (reminder_id, channel, acked_at), `tasks`, `messages` (channel email/sms, sender, subject, summary_he — never OTPs, never full body for health).

## Jobs (phase 6)
`job_sources` (kind: email_alert/board/career_page/linkedin, config, enabled), `job_postings` (title, company,
location, is_hybrid, is_remote, salary_min/max, url, source_id, dedup_key), `job_scores` (posting_id, score 0–100,
why_he), `cv_profile` (text, skills, target_titles, min_salary, regions).

## Health (phase 7) — encrypted columns
`health_appointments` (person_id, provider, specialty, at, location), `medications` (name, dose, schedule,
refill_due, prescription_expires), `medication_doses`, `medical_documents` (file_ref, kind, date),
`medical_findings` (document_id, finding_he, follow_up_due).
