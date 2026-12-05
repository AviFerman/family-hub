#!/usr/bin/env bash
# Nightly encrypted backup: pg_dump → restic. Run by systemd timer family-hub-backup.timer.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source deploy/.env; set +a
: "${RESTIC_REPOSITORY:?set RESTIC_REPOSITORY}" "${RESTIC_PASSWORD:?set RESTIC_PASSWORD}"

docker compose -f deploy/docker-compose.yml --env-file deploy/.env exec -T postgres \
  pg_dump -U "${POSTGRES_USER:-familyhub}" -d "${POSTGRES_DB:-familyhub}" --format=custom \
  | restic backup --stdin --stdin-filename "familyhub-$(date +%F).dump" --tag family-hub

restic forget --tag family-hub --keep-daily 14 --keep-weekly 8 --keep-monthly 12 --prune
