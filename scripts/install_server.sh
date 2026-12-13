#!/usr/bin/env bash
# Installerar Workday-hämtningen på Oderland-servern:
#  - kopierar workday_server.py + workday_tenants.json till ~/shanghai-wd/
#  - lägger till två cron-rader (04:45 och 12:45 UTC, före GitHub-körningarna 06:00 och 14:00 UTC)
#    utan att röra befintliga cron-rader
#  - startar en första körning i bakgrunden (logg: ~/shanghai-wd/run.log)
# Kör igen när listan med Workday-företag ändrats – då uppdateras bara filerna.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
KEY="${JOBB_DEPLOY_KEY:-$HOME/.ssh/moorready_oderland_deploy}"
SSH=(ssh -i "$KEY" -o BatchMode=yes -o IdentitiesOnly=yes -o ConnectTimeout=20 sv469sha@ftp.shade.se)

tar -C scripts -cf - workday_server.py workday_tenants.json | "${SSH[@]}" 'mkdir -p ~/shanghai-wd && tar -C ~/shanghai-wd -xf - && ls -la ~/shanghai-wd'

"${SSH[@]}" bash -s <<'REMOTE'
set -e
PY=$(command -v python3)
LINE1="45 4 * * * cd \$HOME/shanghai-wd && $PY workday_server.py > run.log 2>&1  # shanghai-wd"
LINE2="45 12 * * * cd \$HOME/shanghai-wd && $PY workday_server.py > run.log 2>&1  # shanghai-wd"
CUR=$(crontab -l 2>/dev/null || true)
if echo "$CUR" | grep -q "# shanghai-wd"; then
  echo "Cron-raderna finns redan."
else
  { echo "$CUR" | grep -v '^$' || true; echo "CRON_TZ=UTC"; echo "$LINE1"; echo "$LINE2"; } | crontab -
  echo "Cron-rader tillagda:"
fi
crontab -l | grep -E "shanghai-wd|CRON_TZ"
echo "Serverns tid: $(date)  (UTC: $(date -u +%H:%M))"
cd ~/shanghai-wd && nohup "$PY" workday_server.py > run.log 2>&1 &
echo "Första körningen startad i bakgrunden – följ den med: tail -f ~/shanghai-wd/run.log"
REMOTE
