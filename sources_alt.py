"""Alternativa (icke-Workday) källor för bolag i sources.WORKDAY.

*.myworkdayjobs.com svarar 429 från GitHub Actions för nästan alla tenants. Här hämtas samma
bolags Shanghai-jobb från deras egna karriärsajter. Företagsnamnen är EXAKT samma som i
sources.WORKDAY så att dedupen i fetch_jobs.py (titel+företag) slår ihop dubbletter.

Verifierade 2026-12:
  Phenom (/widgets, city=Shanghai)  – Roche, Thermo Fisher, Mastercard, MSD, Philips, ABB, Disney,
                                       Adobe, GE HealthCare
  TalentBrew (search-jobs/results)  – Citi
  Eightfold (/api/pcsx/search)      – NVIDIA, Micron
  Paradox (__PRELOAD_STATE__)       – Nike
  m-cloud/CWS jobsapi               – DXC Technology
  beesite JSON                      – Deutsche Bank
  Drupal HTML-tabell                – Novartis (avstängd: Cloudflare-spärr, tas via Workday)
Inget publikt alternativ (403/JS/bara Workday): Intel, Pfizer, Autodesk, HP, Cadence, Visa, KLA,
Logitech, Shell, Workday, Broadcom, Marvell, Analog Devices, Elekta, Ambarella.
AstraZeneca: careers.astrazeneca.com listar inga jobb i Kinas fastland.
"""
import html as htmllib
import json
import re
import time
from datetime import datetime
from urllib.parse import quote

from bs4 import BeautifulSoup

from sources import get, log, html_to_text, is_shanghai, FAILED

SRC = "Alternativa"  # samma namn som i sources_extra.EXTRA_LIST (fetch_jobs matchar FAILED mot det)


def _job(company, jid, title, loc, url, posted="", description="", kind="karriärsida"):
    j = {"id": jid, "title": htmllib.unescape(title or "").strip(), "company": company,
         "location": (loc or "").strip(), "url": url, "posted": posted or "",
         "source": f"{company} ({kind})"}
    if description:
        j["description"] = description
    else:
        j["_detail"] = ("ldjson", url)
    return j


def _slug(s):
    return re.sub(r"[^A-Za-z0-9]+", "-", s or "").strip("-") or "job"


# ---------------------------------------------------------------- Phenom (POST /widgets)
PHENOM = [
    # (företag, bas, country-segment, lang, refNum)
    ("Roche", "https://careers.roche.com", "global", "en_global", "ROCHGLOBAL"),
    ("Thermo Fisher", "https://jobs.thermofisher.com", "global", "en_global", "TFSCGLOBAL"),
    ("Mastercard", "https://careers.mastercard.com", "us", "en_us", "MASRUS"),
    ("MSD", "https://jobs.msd.com", "gb", "en_gb", "MSD1GB"),
    ("Philips", "https://www.careers.philips.com", "global", "en_global", "PHILUS"),
    ("ABB", "https://careers.abb", "global", "en_global", "ABB1GLOBAL"),
    ("Disney", "https://join.disneycareers.com", "global", "en_global", "TWNTWDUS"),
    ("Adobe", "https://careers.adobe.com", "us", "en_us", "ADOBUS"),
    ("GE HealthCare", "https://careers.gehealthcare.com", "global", "en_global", "GEVGHLGLOBAL"),
]


def _phenom(company, base, country, lang, ref):
    out, seen, start = [], set(), 0
    path_lang = lang.split("_")[0]
    while start < 600:
        body = {"lang": lang, "deviceType": "desktop", "country": country, "pageName": "search-results",
                "ddoKey": "refineSearch", "sortBy": "", "subsearch": "", "from": start, "jobs": True,
                "counts": False, "all_fields": ["country", "state", "city"], "size": 100, "clearAll": False,
                "jdsource": "facets", "isSliderEnable": False, "pageId": "page1", "siteType": "external",
                "keywords": "", "global": True, "selected_fields": {"city": ["Shanghai"]}, "refNum": ref}
        r = get(f"{base}/widgets", method="POST", json=body, base_sleep=0.5, retries=2)
        if not r or r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code if r else 'inget svar'}")
        d = r.json().get("refineSearch") or {}
        jobs = (d.get("data") or {}).get("jobs") or []
        for p in jobs:
            jid = p.get("jobId") or p.get("reqId")
            locs = p.get("multi_location") or []
            loc = p.get("location") or p.get("cityStateCountry") or ""
            if not jid or jid in seen or not is_shanghai(loc + " " + " ".join(map(str, locs))):
                continue
            seen.add(jid)
            if not is_shanghai(loc):
                loc = " / ".join(x for x in locs if is_shanghai(x)) or loc
            url = f"{base}/{country}/{path_lang}/job/{jid}/{_slug(p.get('title'))}"
            out.append(_job(company, f"alt-{_slug(company).lower()}-{jid}", p.get("title", ""), loc, url,
                            (p.get("postedDate") or "")[:10], kind="Phenom"))
        start += len(jobs)
        if not jobs or start >= (d.get("totalHits") or 0):
            break
    return out


# ---------------------------------------------------------------- TalentBrew / Radancy
TALENTBREW = [("Citi", "https://jobs.citi.com")]


def _talentbrew(company, base):
    out, seen = [], set()
    for page in range(1, 6):
        r = get(f"{base}/search-jobs/results?CurrentPage={page}&RecordsPerPage=100&Keywords=Shanghai&SearchType=5"
                "&SearchResultsModuleName=Search+Results&SearchFiltersModuleName=Search+Filters",
                headers={"X-Requested-With": "XMLHttpRequest"}, base_sleep=0.5, retries=2)
        if not r or r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code if r else 'inget svar'}")
        soup = BeautifulSoup(r.json().get("results", ""), "lxml")
        links = soup.select("a[data-job-id][href]")
        for a in links:
            jid = a["data-job-id"]
            if jid in seen:
                continue
            seen.add(jid)
            li = a.find_parent("li")
            l = li.select_one(".sr-job-location, .job-location, [class*=location]") if li else None
            loc = l.get_text(" ", strip=True) if l else ""
            if not is_shanghai(loc + " " + a["href"].split("/")[2]):
                continue
            t = a.select_one("h2, h3, .job-title") or a
            out.append(_job(company, f"alt-{_slug(company).lower()}-{jid}", t.get_text(" ", strip=True),
                            loc or "Shanghai, China", base + a["href"], kind="TalentBrew"))
        sec = soup.select_one("#search-results")
        pages = int(sec.get("data-total-pages") or 1) if sec else 1
        if page >= pages or not links:
            break
    return out


# ---------------------------------------------------------------- Eightfold (pcsx)
EIGHTFOLD = [("NVIDIA", "https://jobs.nvidia.com", "nvidia.com"),
             ("Micron", "https://careers.micron.com", "micron.com")]


def _eightfold(company, base, domain):
    out, start = [], 0
    while start < 500:
        r = get(f"{base}/api/pcsx/search", params={"domain": domain, "query": "", "location": "Shanghai",
                                                    "start": start}, base_sleep=0.5, retries=2)
        if not r or r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code if r else 'inget svar'}")
        d = r.json().get("data") or {}
        ps = d.get("positions") or []
        for p in ps:
            loc = " / ".join(p.get("standardizedLocations") or p.get("locations") or [])
            if not is_shanghai(loc + " " + " ".join(p.get("locations") or [])):
                continue
            url = base + p.get("positionUrl", f"/careers/job/{p['id']}")
            posted = time.strftime("%Y-%m-%d", time.gmtime(int(p["postedTs"]))) if p.get("postedTs") else ""
            out.append(_job(company, f"alt-{_slug(company).lower()}-{p['id']}", p.get("name", ""), loc, url,
                            posted, kind="Eightfold"))
        start += len(ps)
        if not ps or start >= (d.get("count") or 0):
            break
    return out


# ---------------------------------------------------------------- Nike (Paradox-karriärsajt)
def nike_list():
    out, seen = [], set()
    for page in range(1, 15):
        r = get(f"https://careers.nike.com/jobs?keyword=Shanghai&page_number={page}", base_sleep=0.5, retries=2)
        if not r or r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code if r else 'inget svar'}")
        key = "window.__PRELOAD_STATE__ = "
        i = r.text.find(key)
        if i < 0:
            raise RuntimeError("__PRELOAD_STATE__ saknas")
        st, _ = json.JSONDecoder().raw_decode(r.text[i + len(key):])
        js = st.get("jobSearch") or {}
        jobs = js.get("jobs") or []
        new = 0
        for p in jobs:
            jid = p.get("requisitionID") or p.get("uniqueID")
            if jid in seen:
                continue
            seen.add(jid)
            new += 1
            locs = [", ".join(x for x in (l.get("city"), l.get("country")) if x) for l in p.get("locations") or []]
            loc = " / ".join(x for x in locs if is_shanghai(x)) or " / ".join(locs)
            if not is_shanghai(loc):
                continue
            url = "https://careers.nike.com/" + (p.get("originalURL") or f"job/{jid}").lstrip("/")
            out.append(_job("Nike", f"alt-nike-{jid}", p.get("title", ""), loc, url,
                            (p.get("postedDate") or p.get("datePosted") or "")[:10], kind="karriärsida"))
        if not new or len(seen) >= (js.get("totalJob") or 0):
            break
    return out


# ---------------------------------------------------------------- DXC (m-cloud / CWS jobsapi)
def dxc_list():
    out, seen, offset = [], set(), 1
    while offset < 500:
        r = get("https://jobsapi-internal.m-cloud.io/api/job",
                params={"Organization": "2492", "limit": 100, "offset": offset, "searchText": "Shanghai"},
                base_sleep=0.5, retries=2)
        if not r or r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code if r else 'inget svar'}")
        t = r.text
        d = json.loads(t[t.find("{"):t.rfind("}") + 1])
        jobs = d.get("queryResult") or []
        for p in jobs:
            loc = ", ".join(x for x in (p.get("primary_city"), p.get("primary_state"), p.get("primary_country")) if x)
            extra = " ".join(str(x) for x in p.get("addtnl_locations") or [])
            if p.get("id") in seen or not is_shanghai(loc + " " + extra):
                continue
            seen.add(p["id"])
            url = p.get("url") or f"https://careers.dxc.com/job/{p['id']}/"
            out.append(_job("DXC Technology", f"alt-dxc-{p['id']}", p.get("title", ""), loc, url,
                            (p.get("open_date") or "")[:10], html_to_text(p.get("description", "")),
                            kind="karriärsida"))
        offset += len(jobs)
        if not jobs or offset > (d.get("totalHits") or 0):
            break
    return out


# ---------------------------------------------------------------- Deutsche Bank (beesite JSON)
def db_list():
    q = {"LanguageCode": "en", "SearchParameters": {"FirstItem": 1, "CountItem": 3000}, "SearchCriteria": []}
    r = get("https://api-deutschebank.beesite.de/search/?data=" + quote(json.dumps(q)), base_sleep=0.5,
            retries=2, timeout=60)
    if not r or r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code if r else 'inget svar'}")
    out = []
    for it in (r.json().get("SearchResult") or {}).get("SearchResultItems") or []:
        m = it.get("MatchedObjectDescriptor") or {}
        locs = [", ".join(x for x in (l.get("CityName"), l.get("CountryName")) if x)
                for l in m.get("PositionLocation") or []]
        loc = " / ".join(x for x in locs if is_shanghai(x))
        if not loc:
            continue
        pid = m.get("PositionID")
        url = f"https://careers.db.com/professionals/search-roles/#/professional/job/{pid}"
        desc = ""
        d = get(f"https://api-deutschebank.beesite.de/jobhtml/{pid}.json", base_sleep=0.4, retries=1)
        if d and d.status_code == 200:
            try:
                desc = html_to_text(d.json().get("html", ""))
            except ValueError:
                pass
        j = _job("Deutsche Bank", f"alt-db-{pid}", m.get("PositionTitle", ""), loc, url,
                 m.get("PublicationStartDate", ""), desc, kind="karriärsida")
        if not desc:
            j.pop("_detail", None)  # SPA-sida utan JSON-LD – ingen idé att hämta
        out.append(j)
    return out


# ---------------------------------------------------------------- Novartis (Drupal-tabell)
def novartis_list():
    out, seen = [], set()
    for page in range(0, 15):
        r = get(f"https://www.novartis.com/careers/career-search?search_api_fulltext=Shanghai&page={page}",
                base_sleep=0.5, retries=2)
        if not r or r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code if r else 'inget svar'}")
        rows = BeautifulSoup(r.text, "lxml").select("table tbody tr")
        new = 0
        for tr in rows:
            a = tr.select_one("td.views-field-field-job-title a[href]")
            if not a or a["href"] in seen:
                continue
            seen.add(a["href"])
            new += 1
            cell = lambda c: (tr.select_one(f"td.views-field-{c}").get_text(" ", strip=True)
                              if tr.select_one(f"td.views-field-{c}") else "")
            city = cell("field-job-work-location")
            country = cell("field-job-country").replace("+Alternative Locations", "").strip()
            loc = f"{city}, {country}".strip(", ")
            if not is_shanghai(loc):
                continue
            posted = ""
            try:
                posted = datetime.strptime(cell("field-job-posted-date"), "%b %d, %Y").date().isoformat()
            except ValueError:
                pass
            m = re.search(r"/(req-\d+)", a["href"])
            jid = m.group(1) if m else a["href"].rsplit("/", 1)[-1]
            out.append(_job("Novartis", f"alt-novartis-{jid}", a.get_text(" ", strip=True), loc,
                            "https://www.novartis.com" + a["href"], posted, kind="karriärsida"))
        if not new:
            break
    return out


# ---------------------------------------------------------------- samlad lista
def _parts():
    for c in PHENOM:
        yield c[0], (lambda c=c: _phenom(*c))
    for c in TALENTBREW:
        yield c[0], (lambda c=c: _talentbrew(*c))
    for c in EIGHTFOLD:
        yield c[0], (lambda c=c: _eightfold(*c))
    yield "Nike", nike_list
    yield "DXC Technology", dxc_list
    yield "Deutsche Bank", db_list
    # Novartis: novartis.com har Cloudflare-spärr sedan 2026-12-17 – hämtas via Workday på Oderland i stället


def alt_list():
    out, ids = [], set()
    for company, fn in _parts():
        try:
            got = fn()
        except Exception as e:  # ett trasigt bolag ska inte stoppa resten
            log(f"  Alt {company}: FEL {e!r}")
            FAILED.add((SRC, company))
            continue
        n = 0
        for j in got:
            if j["id"] not in ids:
                ids.add(j["id"])
                out.append(j)
                n += 1
        log(f"  Alt {company}: {n}")
    log(f"  Alternativa totalt: {len(out)}")
    return out
