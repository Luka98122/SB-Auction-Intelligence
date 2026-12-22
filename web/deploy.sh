#!/usr/bin/env bash
# Publish web/site to luka98122.com/projects/skyblock/. Usage: web/deploy.sh [host]
# First time only: add web/nginx.conf to the luka98122.com server block and reload nginx.
set -euo pipefail
HOST="${1:-luka98122.com}"
DEST="/var/www/luka98122-projects/skyblock"
cd "$(dirname "$0")/site"

build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
cp index.html style.css app.js items.json "$build/"
gzip -9 -k "$build"/*
chmod 755 "$build" && chmod 644 "$build"/*
rsync -rlptz --delete "$build/" "$HOST:$DEST/"
curl -fsS -o /dev/null -w "https://luka98122.com/projects/skyblock/ answered %{http_code}\n" https://luka98122.com/projects/skyblock/
