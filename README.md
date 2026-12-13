# IT-jobb i Shanghai där engelska räcker

Hämtar IT-jobb i Shanghai från arbetsgivarnas egna jobbsystem (Workday, Greenhouse, Lever, Ashby,
SmartRecruiters), Amazon, Microsoft, SmartShanghai, ChinaJob och LinkedIn. Varje annons klassas automatiskt:

- **Engelska:** krävs / merit / engelsk annons (inget uttalat krav) / okänt
- **Kinesiska:** krävs / merit / krävs ej (uttryckligen) / ej nämnt. Annonser skrivna på kinesiska räknas som krav.

Den mening i annonsen som avgjorde visas på sidan. Sidan publiceras på https://jobb.shade.se.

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
