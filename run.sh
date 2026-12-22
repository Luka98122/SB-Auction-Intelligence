#!/bin/bash
# Start the stack in the background, using the image build.sh made.
set -euo pipefail
cd "$(dirname "$0")"

IMAGE="sb-auction-intelligence-scraper:latest"
if ! built=$(docker image inspect -f '{{.Created}}' "$IMAGE" 2>/dev/null); then
    echo "No build found. Run ./build.sh first." >&2
    exit 1
fi
echo "Starting the stack (scraper image built $built)..."
docker compose up -d
