#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8080}"
TOKEN="${GLASS_AGENT_TOKEN:-change-me}"

curl -fsS "$BASE_URL/health"
printf "\n"
curl -fsS \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"text":"status"}' \
  "$BASE_URL/command"
printf "\n"
