#!/bin/bash
# Save the Discord webhook for the daily recap, then post one now to check it works.
# Get the URL in Discord: channel settings > Integrations > Webhooks > New Webhook > Copy URL.
set -euo pipefail
cd "$(dirname "$0")/.."

read -rsp "Paste the webhook URL (it stays hidden): " url; echo
if [[ ! "$url" =~ ^https://([a-z]+\.)?discord(app)?\.com/api/webhooks/[0-9]+/[A-Za-z0-9_-]+$ ]]; then
    echo "That is not a Discord webhook URL. Nothing was changed." >&2
    exit 1
fi
umask 077
{ grep -v '^DISCORD_WEBHOOK_URL=' .env; echo "DISCORD_WEBHOOK_URL=$url"; } > .env.new
mv .env.new .env
docker compose up -d recap
docker compose exec recap python recap.py --now
