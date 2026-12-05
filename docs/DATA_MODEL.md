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

## Finance (phase 1)
| Table | Key columns |
|---|---|
| `accounts` | `kind` (`bank`/`card`), `institution` (`hapoalim`, `isracard`, `amex`, `max`, `cal`), `label`, `last4` |
| `uploads` | `filename`, `sha256`, `detected_source`, `status`, `rows_imported` |
| `scraper_runs` | `account_id`, `status` (`ok`, `failed`, `skipped_otp_required`), `rows_imported` |
| `transactions` | `account_id`, `txn_date`, `charge_date`, `amount_agorot`, `currency`, `original_amount`, `merchant_raw`, `merchant_id`, `category_id`, `installment_no`, `installments_total`, `is_foreign`, `dedup_key` (unique), `source` |
| `merchants` | `name`, `normalized_name`, `default_category_id` |
| `categories` | `name_he`, `parent_id`, `budget_monthly_agorot` |
| `anomalies` | `transaction_id`, `kind` (`high_amount`, `duplicate`, `new_merchant`, `foreign`, `price_increase`), `score`, `explanation_he`, `status` (`open`, `confirmed_ok`, `suspicious`) |

## Assets, insurance, providers (phase 5)
`vehicles` (plate, model, year, km), `vehicle_events` (kind: service/test/insurance/license, due_date, cost),
`insurance_policies` (type, insurer, policy_no_last4, premium_monthly_agorot, renewal_date),
`providers` (kind: telecom/electricity/gas/water/groceries, name, plan), `bills` (provider_id, period, amount_agorot).

## Life (phases 2–4)
`people` (name, relation, birthday), `events`, `reminders` (title_he, due_at, source, escalation_level, health flag),
`reminder_acks` (reminder_id, channel, acked_at), `tasks`, `messages` (channel email/sms, sender, subject, summary_he — never OTPs, never full body for health), `insights` (agent, kind, title_he, body_he, period).

## Jobs (phase 6)
`job_sources` (kind: email_alert/board/career_page/linkedin, config, enabled), `job_postings` (title, company,
location, is_hybrid, is_remote, salary_min/max, url, source_id, dedup_key), `job_scores` (posting_id, score 0–100,
why_he), `cv_profile` (text, skills, target_titles, min_salary, regions).

## Health (phase 7) — encrypted columns
`health_appointments` (person_id, provider, specialty, at, location), `medications` (name, dose, schedule,
refill_due, prescription_expires), `medication_doses`, `medical_documents` (file_ref, kind, date),
`medical_findings` (document_id, finding_he, follow_up_due).
