# IT-jobb i Shanghai där engelska räcker

Hämtar IT-jobb i Shanghai från arbetsgivarnas egna jobbsystem (Workday, Greenhouse, Lever, Ashby,
SmartRecruiters), Amazon, Microsoft, SmartShanghai, ChinaJob och LinkedIn. Varje annons klassas automatiskt:

- **Engelska:** krävs / merit / engelsk annons (inget uttalat krav) / okänt
- **Kinesiska:** krävs / merit / krävs ej (uttryckligen) / ej nämnt. Annonser skrivna på kinesiska räknas som krav.

Den mening i annonsen som avgjorde visas på sidan.

Flikar på sidan:
- **IT-jobb** – alla IT-jobb där kinesiska inte krävs.
- **Internationell profil** – jobb (alla yrken) där annonsen tyder på att man söker folk utifrån: expat/utlänning,
  visum/arbetstillstånd, relocation, engelska som modersmål, europeiska/nordiska språk, team i Europa,
  eller att kinesiska uttryckligen inte krävs (`classify.intl_profile`).
- **Svenska bolag** – alla jobb (inte bara IT) från svenska bolag och Swedcham-medlemmar.
- **Svenska önskvärt** – annonser där svenska krävs eller är merit. Sidan publiceras på https://jobb.shade.se.

## Automatisk uppdatering

GitHub Actions (`.github/workflows/update.yml`) kör kl 07:00 och 15:00 svensk tid (vintertid; 08/16 sommartid):
hämtar jobb, committar `data/` och `site/` och laddar upp `site/` till Oderland via SSH.
Kräver hemligheten `ODERLAND_SSH_KEY` (privat SSH-nyckel med åtkomst till kontot). Kör manuellt under fliken Actions → Uppdatera jobb → Run workflow.

## Köra

```
pip install requests beautifulsoup4 lxml
python fetch_jobs.py                  # hämta allt och bygg site/
python fetch_jobs.py --skip linkedin  # utan LinkedIn (snabbare)
python fetch_jobs.py --only workday   # bara en källa, övriga behålls
python fetch_jobs.py --build-only     # bygg om sidan från sparad data
scripts/deploy_site.sh main --yes     # publicera site/ till jobb.shade.se
```

Filer: `sources.py` (källor), `classify.py` (IT-filter, roll, senioritet, språkregler),
`fetch_jobs.py` (körning, dubblettrensning, bygg), `template.html` (sidan), `data/` (senaste data),
`site/` (det som publiceras). `cache/` håller hämtade annonstexter lokalt och committas inte.
