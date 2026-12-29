#!/usr/bin/env bash
# Build the frontend on this computer and copy it to the Pi, which serves it on port 8000.
# The Pi needs no Node. Run from the repo after a frontend change:
#   bash deploy/push_frontend.sh                 # to pi@elsa.local, or $ELSA_PI
# The page picks it up on the next reload. The backend needs one restart the first time
# (when frontend-dist did not exist yet).
set -euo pipefail

PI="${1:-${ELSA_PI:-pi@elsa.local}}"
REPO="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"

cd "$REPO/frontend"
[ -d node_modules ] || npm ci
npm run build
ssh "$PI" 'mkdir -p ~/elsa/frontend-dist'
tar -C dist -c . | ssh "$PI" 'rm -rf ~/elsa/frontend-dist/* && tar -C ~/elsa/frontend-dist -x'
echo "Copied to $PI:~/elsa/frontend-dist"
