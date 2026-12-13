#!/usr/bin/env bash
# Publicerar site/ (index.html + jobs.json) till jobb.shade.se på Oderland via SSH.
# Publicerar bara committat innehåll från en git-ref (standard: main).
#
#   scripts/deploy_site.sh [ref]          # visa vad som skulle publiceras
#   scripts/deploy_site.sh [ref] --yes    # publicera
set -euo pipefail
REF="${1:-main}"
CONFIRM="${2:-}"
HOST="ftp.shade.se"
USER_NAME="sv469sha"
TARGET_DIR="${JOBB_TARGET_DIR:-jobb.shade.se}"   # relativt kontots hemkatalog
KEY="${JOBB_DEPLOY_KEY:-$HOME/.ssh/moorready_oderland_deploy}"
SSH=(ssh -i "$KEY" -o BatchMode=yes -o IdentitiesOnly=yes -o ConnectTimeout=20 "$USER_NAME@$HOST")

cd "$(git rev-parse --show-toplevel)"
git rev-parse --verify --quiet "$REF:site" >/dev/null || { echo "Ingen site/ i $REF" >&2; exit 1; }
echo "Filer i $REF:site (commit $(git rev-parse --short "$REF")):"
git ls-tree -r --name-only "$REF" site | sed 's|^site/|  |'
if [ "$CONFIRM" != "--yes" ]; then
  echo "Torrkörning. Kör igen med --yes för att publicera till $HOST:~/$TARGET_DIR"
  exit 0
fi
git archive --format=tar "$REF:site" | "${SSH[@]}" "mkdir -p ~/$TARGET_DIR && tar -C ~/$TARGET_DIR -xf - && ls -la ~/$TARGET_DIR"
echo "Publicerat $REF till https://jobb.shade.se"
