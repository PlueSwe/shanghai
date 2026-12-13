#!/usr/bin/env bash
# Läser av om Oderland-servern kan köra jobbhämtningen (Python, cron, Workday-åtkomst).
# Ändrar ingenting på servern.
KEY="${JOBB_DEPLOY_KEY:-$HOME/.ssh/moorready_oderland_deploy}"
ssh -i "$KEY" -o IdentitiesOnly=yes sv469sha@ftp.shade.se bash -s <<'REMOTE'
echo "=== PYTHON"
for p in python3 python3.12 python3.11 python3.10 python3.9; do command -v $p >/dev/null && echo "$p: $($p --version 2>&1)"; done
python3 -c "import requests, bs4, lxml; print('moduler: requests, bs4, lxml finns')" 2>&1 | tail -1
ls -d ~/virtualenv 2>/dev/null && echo "(cPanel Python-appar finns)"
echo "=== CRON"
crontab -l 2>&1 | head -5
echo "=== WORKDAY FRÅN SERVERN"
body='{"appliedFacets":{},"limit":20,"offset":0,"searchText":"Shanghai"}'
for t in "intel.wd1 intel External" "pfizer.wd1 pfizer PfizerCareers" "nvidia.wd5 nvidia NVIDIAExternalCareerSite"; do
  set -- $t
  code=$(curl -s -m 25 -o /tmp/wd.json -w "%{http_code}" -X POST -H "Content-Type: application/json" -d "$body" "https://$1.myworkdayjobs.com/wday/cxs/$2/$3/jobs")
  total=$(grep -o '"total":[0-9]*' /tmp/wd.json | head -1)
  echo "$1: HTTP $code $total"
done
rm -f /tmp/wd.json
REMOTE
