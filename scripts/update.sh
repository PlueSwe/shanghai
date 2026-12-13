#!/usr/bin/env bash
# Schemalagd uppdatering: hämta jobb, committa data, pusha till GitHub och publicera på jobb.shade.se.
# Körs av Windows Schemaläggaren (uppgiften "Shanghai IT-jobb") kl 07:00 och 15:00.
set -uo pipefail
cd "$(dirname "$0")/.."
mkdir -p logs
LOG="logs/update-$(date +%Y-%m-%d).log"
exec >>"$LOG" 2>&1
echo "=== $(date '+%Y-%m-%d %H:%M:%S') start ==="
export PYTHONIOENCODING=utf-8

if ! python -u fetch_jobs.py; then
  echo "Hämtningen misslyckades – publicerar inget."
  exit 1
fi

git add data site
if git diff --cached --quiet; then
  echo "Inga ändringar i datan."
else
  git commit -q -m "Uppdatera jobb $(date '+%Y-%m-%d %H:%M')"
  git push -q || echo "VARNING: git push misslyckades"
fi

bash scripts/deploy_site.sh main --yes || { echo "Publiceringen misslyckades"; exit 1; }
find logs -name 'update-*.log' -mtime +30 -delete
echo "=== $(date '+%Y-%m-%d %H:%M:%S') klar ==="
