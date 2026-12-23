"""Jobbkällor. Varje källa returnerar en lista med dictar:
{id, title, company, location, url, posted, description, source, extra}
Detaljtext hämtas via cache (se fetch_jobs.py) för att inte belasta sajterna.
"""
import html as htmllib
import json
import re
import time
import os
import random
from datetime import datetime, timezone
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}
S = requests.Session()
S.headers.update(UA)


def log(*a):
    print(*a, flush=True)


WORKDAY_BUDGET_S = 20 * 60  # max tid för Workday-listorna per körning
FAILED = set()  # (källa, företag) som inte svarade denna körning -> behåll förra körningens jobb
HITS429 = {}  # totalt antal 429 per värd under körningen (nollställs inte)
DEADLINE = {}  # värd -> time.time() då vi slutar fråga den
BLOCKED = {}  # host -> antal 429 i rad; spärrade värdar hoppas över resten av körningen


def get(url, *, method="GET", retries=3, base_sleep=0.6, **kw):
    """HTTP med artig paus och backoff vid 429/5xx. Värdar som spärrar oss upprepat hoppas över."""
    kw.setdefault("timeout", 30)
    host = url.split("/")[2]
    slow = "myworkdayjobs" in host or "linkedin" in host
    limit = 8 if slow else 3
    if BLOCKED.get(host, 0) >= limit or HITS429.get(host, 0) >= 25:
        return None
    if host in DEADLINE and time.time() > DEADLINE[host]:
        return None
    for i in range(retries):
        try:
            r = S.request(method, url, **kw)
        except requests.RequestException as e:
            log("   nätverksfel", url[:90], e.__class__.__name__)
            time.sleep(2 * (i + 1))
            continue
        if r.status_code == 429 or r.status_code >= 500:
            if r.status_code == 429:
                BLOCKED[host] = BLOCKED.get(host, 0) + 1
                HITS429[host] = HITS429.get(host, 0) + 1
                if HITS429[host] >= 25:
                    log(f"   {host}: 25 spärrar denna körning – slutar fråga")
                    return None
                if BLOCKED[host] >= limit:
                    log(f"   {host} spärrar (429) – hoppar över resten av körningen")
                    return None
            wait = (60 if "linkedin" in host else 40 if slow else 12) * (i + 1) + random.random() * 4
            log(f"   {r.status_code} på {url[:80]} – väntar {wait:.0f}s")
            time.sleep(wait)
            continue
        BLOCKED[host] = 0
        time.sleep(base_sleep + random.random() * base_sleep)
        return r
    return None


def html_to_text(h):
    if not h:
        return ""
    soup = BeautifulSoup(h, "lxml")
    for br in soup.find_all(["br"]):
        br.replace_with("\n")
    for tag in soup.find_all(["p", "li", "div", "h1", "h2", "h3", "h4", "tr"]):
        tag.insert_after("\n")
    t = soup.get_text(" ")
    t = htmllib.unescape(t)
    t = re.sub(r"[ \t\xa0]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n", t)
    return t.strip()


def is_shanghai(loc):
    l = (loc or "").lower()
    return "shanghai" in l or "上海" in l


# ---------------------------------------------------------------- LinkedIn
LI_SV = ["Swedish", "Swedish speaking", "Nordic", "Scandinavian"]  # körs först, innan LinkedIn hinner spärra
LI_KEYWORDS = [
    "software engineer", "developer", "backend", "frontend", "full stack",
    "data engineer", "data scientist", "data analyst", "machine learning", "AI engineer",
    "algorithm engineer", "devops", "site reliability", "cloud engineer", "QA engineer",
    "test engineer", "security engineer", "network engineer", "IT support", "IT manager",
    "SAP", "solution architect", "android", "iOS", "embedded software", "firmware",
    "product manager technical", "technical program manager", "infrastructure engineer",
    "database", "game developer", "C++", "Java", "Python", "golang", "salesforce",
    "business intelligence", "system engineer", "english speaking IT", "AMD",
]
LI_GEO = "102772228"  # Shanghai, China


def server_json(url, env_name):
    """Läser en fil från Oderland-servern. Helst den som arbetsflödet redan hämtat över SSH (sökväg i env_name),
    annars via HTTPS – med nya försök om Oderlands robotskydd svarar med en HTML-sida i stället för JSON."""
    path = os.environ.get(env_name, "")
    if path and os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            d["generated"]
            log(f"  {url.rsplit('/', 1)[-1]} hämtad över SSH")
            return d
        except Exception as e:
            log(f"  {path} gick inte att läsa ({e.__class__.__name__}) – provar HTTPS")
    for i in range(3):
        r = get(url, base_sleep=5, retries=4)
        if r is not None and r.status_code == 200:
            try:
                d = r.json()
                d["generated"]
                return d
            except Exception:
                why = "Oderlands skyddssida" if "<html" in r.text[:500].lower() else "ogiltig JSON"
        else:
            why = f"HTTP {r.status_code}" if r is not None else "inget svar"
        log(f"  {url} försök {i + 1}: {why}")
        if i < 2:
            time.sleep(45)
    log(f"  {url} gick inte att hämta – hämtar direkt i stället")
    return None


LI_SERVER_URL = "https://jobb.shade.se/wd/linkedin.json"


def linkedin_from_server():
    """LinkedIn spärrar GitHubs servrar – Oderland-servern hämtar i stället (scripts/linkedin_server.py)."""
    d = server_json(LI_SERVER_URL, "LI_FIL")
    if d is None:
        return None
    try:
        gen = datetime.fromisoformat(d["generated"].replace("Z", "+00:00"))
    except Exception:
        log("  serverfilen saknar giltig tidsstämpel – hämtar direkt i stället")
        return None
    age_h = (datetime.now(timezone.utc) - gen).total_seconds() / 3600
    if age_h > 20 or not d.get("jobs"):
        log(f"  LinkedIn-filen från servern är {age_h:.0f} h gammal eller tom – hämtar direkt i stället")
        return None
    out, n_det = [], 0
    for j in d["jobs"]:
        j["_detail"] = tuple(j["_detail"])
        det = j.pop("detail", None)
        if det:
            PRELOAD[j["id"]] = det
            n_det += 1
        out.append(j)
    log(f"  LinkedIn via Oderland-servern: {len(out)} jobb ({n_det} med annonstext), "
        f"{d.get('blocks', 0)} spärrar på servern")
    return out


def linkedin_list(max_pages=6):
    srv = linkedin_from_server()
    if srv is not None:
        return srv
    seen = {}
    DEADLINE["www.linkedin.com"] = time.time() + 15 * 60  # listan max 15 min

    for kw in LI_SV + LI_KEYWORDS:
        n_kw = 0
        for page in range(max_pages):
            url = ("https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
                   f"?keywords={quote(kw)}&location=Shanghai&geoId={LI_GEO}&f_TPR=r2592000&start={page*25}")
            r = get(url, base_sleep=1.5, retries=5)
            if not r or r.status_code != 200 or not r.text.strip():
                break
            soup = BeautifulSoup(r.text, "lxml")
            cards = soup.select("div.base-card, li")
            found = 0
            for c in cards:
                urn = c.get("data-entity-urn") or ""
                if not urn:
                    inner = c.select_one("[data-entity-urn]")
                    urn = inner.get("data-entity-urn") if inner else ""
                m = re.search(r"jobPosting:(\d+)", urn)
                if not m:
                    continue
                jid = m.group(1)
                if jid in seen:
                    continue
                t = c.select_one(".base-search-card__title")
                co = c.select_one(".base-search-card__subtitle")
                loc = c.select_one(".job-search-card__location")
                dt = c.select_one("time")
                a = c.select_one("a.base-card__full-link")
                seen[jid] = {
                    "id": "li-" + jid,
                    "title": t.get_text(strip=True) if t else "",
                    "company": co.get_text(strip=True) if co else "",
                    "location": loc.get_text(strip=True) if loc else "",
                    "url": f"https://www.linkedin.com/jobs/view/{jid}/",
                    "posted": dt.get("datetime") if dt else "",
                    "source": "LinkedIn",
                    "_detail": ("linkedin", jid),
                    "_sv_hint": kw in LI_SV,
                }
                found += 1
            n_kw += found
            if len(cards) < 10:
                break
        log(f"  LinkedIn '{kw}': +{n_kw} (totalt {len(seen)})")
    DEADLINE.pop("www.linkedin.com", None)  # detaljerna styrs av detaljbudgeten
    return list(seen.values())


def linkedin_detail(jid):
    r = get(f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{jid}", base_sleep=4.0, retries=4)
    if not r or r.status_code != 200:
        return None
    soup = BeautifulSoup(r.text, "lxml")
    d = soup.select_one(".show-more-less-html__markup") or soup.select_one(".description__text")
    crit = {}
    for li in soup.select(".description__job-criteria-item"):
        k = li.select_one("h3")
        v = li.select_one("span")
        if k and v:
            crit[k.get_text(strip=True)] = v.get_text(strip=True)
    applicants = soup.select_one(".num-applicants__caption")
    return {
        "description": html_to_text(str(d)) if d else "",
        "extra": {
            "seniority": crit.get("Seniority level", ""),
            "employment_type": crit.get("Employment type", ""),
            "function": crit.get("Job function", ""),
            "industry": crit.get("Industries", ""),
            "applicants": applicants.get_text(strip=True) if applicants else "",
        },
    }


# ---------------------------------------------------------------- Workday
WORKDAY = [
    # (visningsnamn, host, tenant, site)
    ("NVIDIA", "nvidia.wd5", "nvidia", "NVIDIAExternalCareerSite"),
    ("Intel", "intel.wd1", "intel", "External"),
    ("Cadence", "cadence.wd1", "cadence", "External_Careers"),
    ("HP", "hp.wd5", "hp", "ExternalCareerSite"),
    ("Citi", "citi.wd5", "citi", "2"),
    ("Visa", "visa.wd5", "visa", "Visa"),
    ("Mastercard", "mastercard.wd1", "mastercard", "CorporateCareers"),
    ("Pfizer", "pfizer.wd1", "pfizer", "PfizerCareers"),
    ("Roche", "roche.wd3", "roche", "roche-ext"),
    ("AstraZeneca", "astrazeneca.wd3", "astrazeneca", "Careers"),
    ("Philips", "philips.wd3", "philips", "jobs-and-careers"),
    ("Nike", "nike.wd1", "nike", "nke"),
    ("Thermo Fisher", "thermofisher.wd5", "thermofisher", "ThermoFisherCareers"),
    ("Deutsche Bank", "db.wd3", "db", "DBWebsite"),
    ("ABB", "abb.wd3", "abb", "external_career_page"),
    ("Ambarella", "ambarella.wd108", "ambarella", "ambarella"),
    ("DXC Technology", "dxctechnology.wd1", "dxctechnology", "dxcjobs"),
    ("Elekta", "elekta.wd3", "elekta", "Elekta_Careers"),
    ("KLA", "kla.wd1", "kla", "search"),
    ("Logitech", "logitech.wd5", "logitech", "logitech"),
    ("MSD", "msd.wd5", "msd", "SearchJobs"),
    ("Shell", "shell.wd3", "shell", "ShellCareers"),
    ("Salesforce", "salesforce.wd12", "salesforce", "External_Career_Site"),
    ("Autodesk", "autodesk.wd1", "autodesk", "Ext"),
    ("Novartis", "novartis.wd3", "novartis", "Novartis_Careers"),
    ("Disney", "disney.wd5", "disney", "disneycareer"),
    ("Adobe", "adobe.wd5", "adobe", "external_experienced"),
    ("Workday", "workday.wd5", "workday", "Workday"),
    ("Analog Devices", "analogdevices.wd1", "analogdevices", "External"),
    ("Micron", "micron.wd1", "micron", "External"),
    ("Marvell", "marvell.wd1", "marvell", "MarvellCareers"),
    ("Broadcom", "broadcom.wd1", "broadcom", "External_Career"),
    ("Cisco", "cisco.wd5", "cisco", "Cisco_Careers"),
    ("Accenture", "accenture.wd103", "accenture", "AccentureCareers"),
    ("Morgan Stanley", "ms.wd5", "ms", "External"),
    ("Medtronic", "medtronic.wd1", "medtronic", "MedtronicCareers"),
    ("GE HealthCare", "gehc.wd5", "gehc", "GEHC_ExternalSite"),
    ("Johnson & Johnson", "jj.wd5", "jj", "JJ"),
    ("Unilever", "unilever.wd3", "unilever", "Unilever_Experienced_Professionals"),
    ("Sandvik", "sandvik.wd3", "sandvik", "sandvik-jobs"),
]


PRELOAD = {}  # id -> annonstext som Oderland-servern redan hämtat
WD_SERVER_URL = "https://jobb.shade.se/wd/workday.json"
WD_FROM_SERVER = False


def workday_from_server():
    """Workday spärrar GitHubs servrar – Oderland-servern hämtar i stället (scripts/workday_server.py)."""
    global WD_FROM_SERVER
    d = server_json(WD_SERVER_URL, "WD_FIL")
    if d is None:
        return None
    try:
        gen = datetime.fromisoformat(d["generated"].replace("Z", "+00:00"))
    except Exception:
        log("  serverfilen saknar giltig tidsstämpel – hämtar direkt i stället")
        return None
    age_h = (datetime.now(timezone.utc) - gen).total_seconds() / 3600
    if age_h > 20:
        log(f"  Workday-filen från servern är {age_h:.0f} h gammal – hämtar direkt i stället")
        return None
    out = []
    for j in d.get("jobs", []):
        j["_detail"] = tuple(j["_detail"])
        det = j.pop("detail", None)
        if det:
            PRELOAD[j["id"]] = det
        out.append(j)
    for name in d.get("failed", []):
        FAILED.add(("Workday", name))
    WD_FROM_SERVER = True
    log(f"  Workday via Oderland-servern: {len(out)} jobb ({len(PRELOAD)} med annonstext), {len(d.get('failed', []))} företag svarade inte")
    return out


def workday_list():
    srv = workday_from_server()
    if srv is not None:
        return srv
    out = []
    t0 = time.time()
    order = WORKDAY[:]
    random.shuffle(order)  # slumpad ordning så att inte samma företag alltid hamnar sist
    for name, host, tenant, site in order:
        if time.time() - t0 > WORKDAY_BUDGET_S:
            FAILED.add(("Workday", name))  # tiden slut: behåll förra körningens jobb
            continue
        base = f"https://{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}"
        n = 0
        offset = 0
        total = None
        while offset < 600:
            r = get(base + "/jobs", method="POST",
                    json={"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": "Shanghai"},
                    base_sleep=1.2, retries=4)
            if not r or r.status_code != 200:
                FAILED.add(("Workday", name))
                if offset == 0:
                    log(f"  Workday {name}: misslyckades ({r.status_code if r else 'inget svar'})")
                break
            data = r.json()
            posts = data.get("jobPostings") or []
            for p in posts:
                loc = p.get("locationsText", "")
                path = p.get("externalPath", "")
                if not is_shanghai(loc + " " + path):
                    # "2 Locations" etc – låt detaljen avgöra
                    if "location" not in loc.lower():
                        continue
                out.append({
                    "id": f"wd-{tenant}-{path.rsplit('_', 1)[-1]}",
                    "title": p.get("title", ""),
                    "company": name,
                    "location": loc,
                    "url": f"https://{host}.myworkdayjobs.com/{site}{path}",
                    "posted": p.get("postedOn", ""),
                    "source": f"{name} (Workday)",
                    "_detail": ("workday", base + path),
                })
                n += 1
            offset += 20
            if total is None:  # Workday skickar bara total på första sidan
                total = data.get("total") or 0
            if offset >= total or not posts:
                break
        if n:
            log(f"  Workday {name}: {n}")
    return out


def workday_swedish_list():
    """Sök 'Swedish' i alla Workday-arbetsgivare och behåll Shanghai-annonser (alla yrken)."""
    out = []
    if WD_FROM_SERVER:  # servern söker redan 'Swedish'
        return out
    t0 = time.time()
    for name, host, tenant, site in WORKDAY:
        if ("Workday", name) in FAILED or time.time() - t0 > 5 * 60:
            continue
        base = f"https://{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}"
        for q in ("Swedish", "Svenska"):
            r = get(base + "/jobs", method="POST", retries=1,
                    json={"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": q}, base_sleep=0.3)
            if not r or r.status_code != 200:
                break
            for p in r.json().get("jobPostings") or []:
                loc, path = p.get("locationsText", ""), p.get("externalPath", "")
                if not is_shanghai(loc + " " + path) and "location" not in loc.lower():
                    continue
                out.append({
                    "id": f"wd-{tenant}-{path.rsplit('_', 1)[-1]}", "title": p.get("title", ""), "company": name,
                    "location": loc, "url": f"https://{host}.myworkdayjobs.com/{site}{path}",
                    "posted": p.get("postedOn", ""), "source": f"{name} (Workday)",
                    "_detail": ("workday", base + path), "_sv_hint": True,
                })
    log(f"  Workday 'Swedish': {len(out)}")
    return out


def workday_detail(url):
    r = get(url, base_sleep=1.0, retries=4)
    if not r or r.status_code != 200:
        return None
    j = r.json().get("jobPostingInfo", {})
    locs = [j.get("location", "")] + (j.get("additionalLocations") or [])
    return {
        "description": html_to_text(j.get("jobDescription", "")),
        "location": " / ".join(x for x in locs if x),
        "posted_date": j.get("startDate", ""),
        "extra": {"employment_type": j.get("timeType", "")},
    }


# ---------------------------------------------------------------- Greenhouse / Lever / Ashby / SmartRecruiters
GREENHOUSE = ["riotgames", "eclipsetrading", "coupang", "jumptrading", "workstream", "thetradedesk",
              "optiver", "databricks", "stripe", "airbnb", "tripadvisor", "imc", "pinterest", "reddit",
              "figma", "discord", "unity3d", "epicgames", "roblox", "mongodb", "cloudflare", "elastic",
              "okta", "twilio", "datadog", "gitlab", "hashicorp", "dropbox", "grammarly", "nuro",
              "pony", "momenta", "wintermute", "drw", "flowtraders", "virtu", "squarepoint", "marshallwace",
              "point72", "worldquant", "kraken", "okx", "binance", "bybit", "cryptocom", "gemini", "anchorage",
              "canva", "agoda", "shopee", "grab", "lazada", "klook", "airwallex", "wise", "revolut",
              "ninjavan", "bytedance", "tiktok", "zilliz", "pingcap", "emqx", "kyligence", "jina"]
LEVER = ["xsolla", "weride", "binance", "nio", "kraken", "palantir", "spotify", "netflix", "shield-ai",
         "pony", "momenta", "jobgether", "aurora", "highspot", "tusimple", "zoox", "voleon", "luxoft",
         "deepl", "tiktok", "agicap", "mistral", "huggingface", "plaid", "ripple", "deribit", "matrixport"]
ASHBY = ["kong", "openai", "notion", "ramp", "linear", "vercel", "supabase", "replit", "anthropic",
         "perplexity", "cohere", "deel", "zapier", "posthog", "hex", "modal", "runway", "elevenlabs",
         "synthesia", "langchain", "pinecone", "weaviate", "manus", "moonshot", "minimax", "heygen"]
SMARTRECRUITERS = ["BoschGroup", "Visa", "IKEA", "Ubisoft2", "SKFGroup", "Scania", "AtlasCopco",
                   "Continental", "ServiceNow", "Square", "LinkedIn3", "Equinix", "Wolters Kluwer",
                   "McDonaldsCorporation", "AbbVie", "Sanofi", "Electrolux", "Sandvik", "HM", "Epiroc",
                   "Siemens", "Allianz", "AXA", "Amadeus", "Capgemini", "Nagarro", "Experian", "Publicis"]


def greenhouse_list():
    out = []
    for b in GREENHOUSE:
        r = get(f"https://boards-api.greenhouse.io/v1/boards/{b}/jobs?content=true", base_sleep=0.3, retries=2)
        if not r or r.status_code != 200:
            continue
        n = 0
        for j in r.json().get("jobs", []):
            loc = (j.get("location") or {}).get("name", "")
            offices = " ".join(o.get("name", "") for o in j.get("offices", []))
            if not is_shanghai(loc + " " + offices):
                continue
            out.append({
                "id": f"gh-{b}-{j['id']}", "title": j.get("title", ""),
                "company": j.get("company_name") or b.title(), "location": loc or offices,
                "url": j.get("absolute_url", ""), "posted": (j.get("first_published") or j.get("updated_at") or "")[:10],
                "source": "Greenhouse", "description": html_to_text(htmllib.unescape(j.get("content", ""))),
            })
            n += 1
        if n:
            log(f"  Greenhouse {b}: {n}")
    return out


def lever_list():
    out = []
    for c in LEVER:
        r = get(f"https://api.lever.co/v0/postings/{c}?mode=json", base_sleep=0.3, retries=2)
        if not r or r.status_code != 200:
            continue
        n = 0
        for j in r.json():
            cat = j.get("categories") or {}
            loc = cat.get("location", "") + " " + " ".join(cat.get("allLocations") or [])
            if not is_shanghai(loc):
                continue
            desc = j.get("descriptionPlain", "") + "\n" + "\n".join(
                l.get("text", "") + "\n" + html_to_text(l.get("content", "")) for l in j.get("lists", [])
            ) + "\n" + (j.get("additionalPlain") or "")
            ts = j.get("createdAt")
            out.append({
                "id": f"lv-{c}-{j['id']}", "title": j.get("text", ""), "company": c.replace("-", " ").title(),
                "location": loc.strip(), "url": j.get("hostedUrl", ""),
                "posted": time.strftime("%Y-%m-%d", time.gmtime(ts / 1000)) if ts else "",
                "source": "Lever", "description": desc,
                "extra": {"employment_type": cat.get("commitment", ""), "workplace": j.get("workplaceType", "")},
            })
            n += 1
        if n:
            log(f"  Lever {c}: {n}")
    return out


def ashby_list():
    out = []
    for c in ASHBY:
        r = get(f"https://api.ashbyhq.com/posting-api/job-board/{c}?includeCompensation=true", base_sleep=0.3, retries=2)
        if not r or r.status_code != 200:
            continue
        n = 0
        for j in r.json().get("jobs", []):
            loc = j.get("location", "") + " " + " ".join(
                (s.get("location") or "") for s in j.get("secondaryLocations") or [])
            addr = json.dumps(j.get("address") or {})
            if not is_shanghai(loc + addr):
                continue
            out.append({
                "id": f"ab-{c}-{j['id']}", "title": j.get("title", ""), "company": c.title(),
                "location": loc.strip(), "url": j.get("jobUrl", ""), "posted": (j.get("publishedAt") or "")[:10],
                "source": "Ashby", "description": j.get("descriptionPlain", ""),
                "extra": {"employment_type": j.get("employmentType", ""),
                          "workplace": "Remote" if j.get("isRemote") else (j.get("workplaceType") or ""),
                          "salary": (j.get("compensation") or {}).get("compensationTierSummary", "")},
            })
            n += 1
        if n:
            log(f"  Ashby {c}: {n}")
    return out


def smartrecruiters_list():
    out = []
    for c in SMARTRECRUITERS:
        offset = 0
        n = 0
        while True:
            r = get(f"https://api.smartrecruiters.com/v1/companies/{quote(c)}/postings?city=Shanghai&limit=100&offset={offset}",
                    base_sleep=0.3, retries=2)
            if not r or r.status_code != 200:
                break
            d = r.json()
            for j in d.get("content", []):
                loc = j.get("location") or {}
                if not is_shanghai(json.dumps(loc)):
                    continue
                out.append({
                    "id": f"sr-{c}-{j['id']}", "title": j.get("name", ""),
                    "company": (j.get("company") or {}).get("name", c),
                    "location": loc.get("fullLocation") or loc.get("city", ""),
                    "url": f"https://jobs.smartrecruiters.com/{quote(c)}/{j['id']}",
                    "posted": (j.get("releasedDate") or "")[:10], "source": "SmartRecruiters",
                    "_detail": ("smartrecruiters", f"https://api.smartrecruiters.com/v1/companies/{quote(c)}/postings/{j['id']}"),
                    "extra": {"employment_type": (j.get("typeOfEmployment") or {}).get("label", ""),
                              "workplace": "Remote" if loc.get("remote") else ("Hybrid" if loc.get("hybrid") else "")},
                })
                n += 1
            offset += 100
            if offset >= d.get("totalFound", 0):
                break
        if n:
            log(f"  SmartRecruiters {c}: {n}")
    return out


def smartrecruiters_detail(url):
    r = get(url, base_sleep=0.3)
    if not r or r.status_code != 200:
        return None
    sec = (r.json().get("jobAd") or {}).get("sections") or {}
    return {"description": "\n".join(html_to_text((sec.get(k) or {}).get("text", ""))
                                    for k in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"))}


# ---------------------------------------------------------------- Amazon
def amazon_list():
    out = []
    offset = 0
    while True:
        r = get(f"https://www.amazon.jobs/en/search.json?loc_query=Shanghai&country=CHN&result_limit=100&offset={offset}")
        if not r or r.status_code != 200:
            break
        d = r.json()
        for j in d.get("jobs", []):
            if not is_shanghai(j.get("location", "") + j.get("city", "")):
                continue
            desc = "\n".join([j.get("description", ""), "BASIC QUALIFICATIONS", j.get("basic_qualifications", ""),
                              "PREFERRED QUALIFICATIONS", j.get("preferred_qualifications", "")])
            out.append({
                "id": f"amz-{j['id_icims']}", "title": j.get("title", ""), "company": "Amazon",
                "location": j.get("normalized_location") or j.get("location", ""),
                "url": "https://www.amazon.jobs" + j.get("job_path", ""), "posted": j.get("posted_date", ""),
                "source": "Amazon Jobs", "description": html_to_text(desc),
                "extra": {"function": j.get("job_category", "")},
            })
        offset += 100
        if offset >= d.get("hits", 0):
            break
    log(f"  Amazon: {len(out)}")
    return out


# ---------------------------------------------------------------- Microsoft (Eightfold)
def microsoft_list():
    out = []
    start = 0
    while start < 400:
        r = get("https://apply.careers.microsoft.com/api/pcsx/search?domain=microsoft.com&query="
                f"&location=Shanghai%2C%20China&start={start}", base_sleep=2, retries=5)
        if not r or r.status_code != 200:
            break
        d = (r.json() or {}).get("data") or {}
        pos = d.get("positions") or []
        for p in pos:
            locs = " / ".join(p.get("locations") or [])
            if not is_shanghai(locs):
                continue
            out.append({
                "id": f"ms-{p['id']}", "title": p.get("name", ""), "company": "Microsoft", "location": locs,
                "url": f"https://apply.careers.microsoft.com/careers/job/{p['id']}",
                "posted": time.strftime("%Y-%m-%d", time.gmtime(p["postedTs"])) if p.get("postedTs") else "",
                "source": "Microsoft Careers",
                "_detail": ("microsoft", str(p["id"])),
                "extra": {"workplace": p.get("workLocationOption", ""), "function": p.get("department", "")},
            })
        start += len(pos) or 10
        if not pos or start >= (d.get("count") or 0):
            break
    log(f"  Microsoft: {len(out)}")
    return out


def microsoft_detail(pid):
    r = get(f"https://apply.careers.microsoft.com/api/pcsx/position_details?position_id={pid}&domain=microsoft.com",
            base_sleep=2, retries=5)
    if not r or r.status_code != 200:
        return None
    d = (r.json() or {}).get("data") or {}
    return {"description": html_to_text(d.get("jobDescription", ""))}


# ---------------------------------------------------------------- SmartShanghai
def smartshanghai_list():
    out = []
    seen = set()
    # Listan pagineras med JS; förstasidorna visar de senaste annonserna i alla kategorier.
    for url in ["https://www.smartshanghai.com/jobs/list/", "https://www.smartshanghai.com/jobs/"]:
        r = get(url, base_sleep=1)
        if not r or r.status_code != 200:
            continue
        ids = re.findall(r'href="((?:https://www\.smartshanghai\.com)?/jobs/(?:it-and-web|engineering)/(\d+))"', r.text)
        ids = [(u if u.startswith("http") else "https://www.smartshanghai.com" + u, i) for u, i in ids]
        new = [(u, i) for u, i in ids if i not in seen]
        if not new:
            break
        soup = BeautifulSoup(r.text, "lxml")
        for u, i in new:
            seen.add(i)
            a = soup.find("a", href=u)
            card = a.find_parent("article") if a else None
            txt = card.get_text(" | ", strip=True) if card else ""
            parts = [p for p in txt.split(" | ") if p]
            out.append({
                "id": f"ss-{i}", "title": parts[0] if parts else "", "company": parts[1] if len(parts) > 1 else "",
                "location": "Shanghai", "url": u, "posted": "", "source": "SmartShanghai",
                "_detail": ("smartshanghai", u),
            })
    log(f"  SmartShanghai: {len(out)}")
    return out


def smartshanghai_detail(url):
    r = get(url, base_sleep=1)
    if not r or r.status_code != 200:
        return None
    soup = BeautifulSoup(r.text, "lxml")
    title = soup.select_one("h1")
    ld = None
    for s in soup.select('script[type="application/ld+json"]'):
        try:
            x = json.loads(s.string or "")
        except Exception:
            continue
        if isinstance(x, dict) and x.get("@type") == "JobPosting":
            ld = x
    if ld:
        return {
            "title": ld.get("title") or (title.get_text(strip=True) if title else ""),
            "company": (ld.get("hiringOrganization") or {}).get("name", ""),
            "description": html_to_text(ld.get("description", "")),
            "posted_date": (ld.get("datePosted") or "")[:10],
            "extra": {"employment_type": str(ld.get("employmentType", "")),
                      "salary": _ld_salary(ld)},
        }
    main = soup.select_one("main") or soup
    return {"title": title.get_text(strip=True) if title else "", "description": html_to_text(str(main))[:6000]}


def _ld_salary(ld):
    bs = ld.get("baseSalary")
    if not isinstance(bs, dict):
        return ""
    v = bs.get("value") or {}
    if isinstance(v, dict):
        lo, hi, unit = v.get("minValue"), v.get("maxValue"), v.get("unitText", "")
        if lo or hi:
            return f"{bs.get('currency', '')} {lo or ''}–{hi or ''} / {unit}".strip()
    return ""


# ---------------------------------------------------------------- ChinaJob
CJ_TERMS = ["software", "developer", "engineer", "IT", "data", "AI", "algorithm", "programmer", "web",
            "devops", "network", "system", "cloud", "test", "security", "machine learning", "product manager",
            "Swedish", "Scandinavian", "Nordic"]


def chinajob_list():
    """ChinaJob kräver en sessions-POST innan resultatsidorna kan bläddras."""
    out = {}
    for term in CJ_TERMS:
        sess = requests.Session()
        sess.headers.update(UA)
        try:
            r = sess.post("https://www.chinajob.com/job/search_do.php",
                          data={"SearchQuery": term, "SearchQueryLocation": "Shanghai", "searchMode": "s"}, timeout=30)
        except requests.RequestException:
            continue
        page = 1
        while r is not None and r.status_code == 200 and page <= 15:
            soup = BeautifulSoup(r.text, "lxml")
            items = soup.select(".cj-job-item")
            new = 0
            for it in items:
                left = it.select_one("[onclick]")
                m = re.search(r"jobid=([A-Za-z0-9]+)", left.get("onclick", "") if left else "")
                if not m or m.group(1) in out:
                    continue
                t = it.select_one(".job-title")
                post = it.select_one(".job-post")
                emp = post.select_one("a") if post else None
                dm = re.search(r"Posted on ([A-Za-z]{3} \d{1,2}, \d{4})", post.get_text(" ", strip=True) if post else "")
                info = it.select_one(".job-info")
                out[m.group(1)] = {
                    "id": f"cj-{m.group(1)}", "title": re.sub(r"\s+", " ", t.get_text()).strip() if t else "",
                    "company": emp.get_text(strip=True) if emp else "", "location": "Shanghai",
                    "url": f"https://www.chinajob.com/job/job-detail.php?jobid={m.group(1)}",
                    "posted": dm.group(1) if dm else "", "source": "ChinaJob",
                    "_detail": ("chinajob", f"https://www.chinajob.com/job/job-detail.php?jobid={m.group(1)}"),
                    "_sv_hint": term in ("Swedish", "Scandinavian", "Nordic"),
                    "extra": {"employment_type": info.get_text(" ", strip=True)[:60] if info else ""},
                }
                new += 1
            if len(items) < 10:
                break
            page += 1
            time.sleep(1)
            try:
                r = sess.get("https://www.chinajob.com/job/index.php",
                             params={"p": page, "q": term, "l": "Shanghai", "m": "s"}, timeout=30)
            except requests.RequestException:
                break
        time.sleep(1)
    log(f"  ChinaJob: {len(out)}")
    return list(out.values())


def chinajob_detail(url):
    r = get(url, base_sleep=1)
    if not r or r.status_code != 200:
        return None
    soup = BeautifulSoup(r.text, "lxml")
    main = soup.select_one(".cj-wrap-main")
    if not main:
        return {"description": ""}
    for junk in main.select("script, style, nav, .cj-share-list"):
        junk.decompose()
    txt = html_to_text(str(main))
    if re.search(r"(?i)please\s+login", txt) and len(txt) < 600:
        return {"description": "", "extra": {"login_required": "1"}}
    return {"description": txt[:8000]}


DETAIL_FUNCS = {
    "linkedin": linkedin_detail,
    "workday": workday_detail,
    "smartrecruiters": smartrecruiters_detail,
    "microsoft": microsoft_detail,
    "smartshanghai": smartshanghai_detail,
    "chinajob": chinajob_detail,
}

LIST_FUNCS = [
    ("Amazon", amazon_list),
    ("Microsoft", microsoft_list),
    ("Greenhouse", greenhouse_list),
    ("Lever", lever_list),
    ("Ashby", ashby_list),
    ("SmartRecruiters", smartrecruiters_list),
    ("Workday", workday_list),
    ("WorkdaySvenska", workday_swedish_list),
    ("SmartShanghai", smartshanghai_list),
    ("ChinaJob", chinajob_list),
    ("LinkedIn", linkedin_list),
]


try:
    from sources_extra import EXTRA_LIST, EXTRA_DETAIL
    LIST_FUNCS[-1:-1] = EXTRA_LIST  # före LinkedIn
    DETAIL_FUNCS.update(EXTRA_DETAIL)
except ImportError as e:
    log("sources_extra saknas:", e)

try:
    from sources_extra_sv import swedcham_list, swedcham_detail
    LIST_FUNCS[-1:-1] = [("Swedcham", swedcham_list)]
    DETAIL_FUNCS["swedcham"] = swedcham_detail
except ImportError as e:
    log("sources_extra_sv saknas:", e)
