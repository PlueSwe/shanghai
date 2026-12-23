#!/usr/bin/env bash
# Installerar Workday- och LinkedIn-hämtningen på Oderland-servern:
#  - kopierar workday_server.py, workday_tenants.json, linkedin_server.py och linkedin_config.json
#    (sökorden ur sources.py) till ~/shanghai-wd/
#  - lägger till cron-rader före GitHub-körningarna 06:00 och 14:00 UTC, utan att röra andra cron-rader:
#    Workday 04:45 och 12:45 UTC, LinkedIn 05:00 och 13:00 UTC
#  - startar en första körning i bakgrunden av det som är nytt (loggar: ~/shanghai-wd/run.log, li.log)
# Kör igen när listan med företag eller sökord ändrats – då uppdateras bara filerna.
# Kan köras från GitHub: Actions → Installera på servern.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
KEY="${JOBB_DEPLOY_KEY:-$HOME/.ssh/moorready_oderland_deploy}"
SSH=(ssh -i "$KEY" -o BatchMode=yes -o IdentitiesOnly=yes -o ConnectTimeout=20 sv469sha@ftp.shade.se)

python3 -c "import json, sources as S; json.dump({'sv': S.LI_SV, 'kw': S.LI_KEYWORDS, 'geo': S.LI_GEO}, open('scripts/linkedin_config.json', 'w'))"
tar -C scripts -cf - workday_server.py workday_tenants.json linkedin_server.py linkedin_config.json | "${SSH[@]}" 'mkdir -p ~/shanghai-wd && tar -C ~/shanghai-wd -xf - && ls -la ~/shanghai-wd'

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
# LinkedIn-listan: några sökord varje hel timme (läget 'del') i stället för allt två gånger per dygn
LI1="0 * * * * cd \$HOME/shanghai-wd && $PY linkedin_server.py del > li.log 2>&1  # shanghai-li"
LI3="30 * * * * cd \$HOME/shanghai-wd && $PY linkedin_server.py texter > li-texter.log 2>&1  # shanghai-li-texter"
CUR=$(crontab -l 2>/dev/null || true)
if ! echo "$CUR" | grep -q "# shanghai-li-texter"; then
  { echo "$CUR" | grep -v '^$' || true; echo "$LI3"; } | crontab -
  echo "Rad för LinkedIn-annonstexter (varje timme) tillagd."
  CUR=$(crontab -l)
fi
if echo "$CUR" | grep -qF "$LI1"; then
  echo "LinkedIn-raden finns redan."
  NY_LI=0
else
  # byt ut ev. äldre LinkedIn-rader (två gånger per dygn) mot raden varje timme
  { echo "$CUR" | grep -v '^$' | grep -v "# shanghai-li\$" || true; echo "$LI1"; } | crontab -
  echo "LinkedIn-raden (varje timme) inlagd."
  NY_LI=0
  [ -f ~/jobb.shade.se/wd/linkedin.json ] || NY_LI=1
fi
crontab -l | grep -E "shanghai-wd|shanghai-li|CRON_TZ"
echo "Serverns tid: $(date)  (UTC: $(date -u +%H:%M))"
cd ~/shanghai-wd
if [ "$NY_LI" = 1 ] || [ ! -f ~/jobb.shade.se/wd/linkedin.json ]; then
  pkill -f linkedin_server.py 2>/dev/null && sleep 2 || true  # aldrig två samtidigt
  setsid nohup "$PY" linkedin_server.py del > li.log 2>&1 < /dev/null &
  echo "Första LinkedIn-körningen startad i bakgrunden (logg ~/shanghai-wd/li.log)"
fi
if [ ! -f ~/jobb.shade.se/wd/workday.json ]; then
  setsid nohup "$PY" workday_server.py > run.log 2>&1 < /dev/null &
  echo "Första Workday-körningen startad i bakgrunden (logg ~/shanghai-wd/run.log)"
fi
REMOTE
