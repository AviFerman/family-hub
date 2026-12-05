#!/usr/bin/env bash
# Deploy the merged main branch on aviserver. Refuses to deploy anything that is not a clean main.
set -euo pipefail
cd "$(dirname "$0")/.."

branch=$(git rev-parse --abbrev-ref HEAD)
[[ "$branch" == "main" ]] || { echo "Refusing: on branch '$branch', not main." >&2; exit 1; }
[[ -z "$(git status --porcelain)" ]] || { echo "Refusing: local changes present." >&2; exit 1; }
[[ -f deploy/.env ]] || { echo "Missing deploy/.env (see deploy/.env.example)." >&2; exit 1; }

git pull --ff-only origin main
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build --remove-orphans
docker image prune -f >/dev/null
docker compose -f deploy/docker-compose.yml --env-file deploy/.env ps
