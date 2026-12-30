#!/bin/bash
# Rebuild the scraper image and start the stack in the foreground.
set -euo pipefail
cd "$(dirname "$0")"

[ -f .env ] || { echo "No .env file. Copy .env.example to .env and fill it in." >&2; exit 1; }
docker compose down
docker compose up --build
