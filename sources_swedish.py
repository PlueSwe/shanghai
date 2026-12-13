"""Svenska bolag i Shanghai – alla yrken (inte bara IT). Varje jobb märks med _sv_hint=True.

Fungerande publika källor (verifierade 2026-12):
  SuccessFactors RSS  – Volvo Group, Volvo Cars, Atlas Copco, Scania, Epiroc
  Teamtailor RSS      – Autoliv, Polestar
  Eightfold (pcsx)    – Ericsson
  TalentBrew JSON     – IKEA
  HTML-sök            – Alfa Laval
  SmartRecruiters     – H&M (HMGroup)
Sandvik ligger i sources.WORKDAY (sandvik.wd3).
"""
import html as htmllib
import re
import time
from email.utils import parsedate_to_datetime
from urllib.parse import quote

from bs4 import BeautifulSoup

from sources import get, log, html_to_text, is_shanghai, FAILED

SRC = "SvenskaBolag"


def _job(company, jid, title, loc, url, posted="", description="", detail=None, source=None):
    j = {"id": jid, "title": title.strip(), "company": company, "location": loc.strip(), "url": url,
         "posted": posted, "source": source or f"{company} (karriärsida)", "_sv_hint": True}
    if description:
        j["description"] = description
    if detail:
        j["_detail"] = detail
    return j


def _rfc_date(s):
    try:
        return parsedate_to_datetime(s).date().isoformat()
    except Exception:
        return ""


def _tag(item, name):
    m = re.search(rf"<{name}>(.*?)</{name}>", item, re.S)
    if not m:
        return ""
    v = m.group(1).strip()
    if v.startswith("<![CDATA["):
        v = v[9:-3]
    return htmllib.unescape(v) if name in ("link", "guid") else v


# ---------------------------------------------------------------- SuccessFactors Career Site Builder (RSS)
SF_CSB = [
    ("Volvo Group", "https://jobs.volvogroup.com"),
    ("Volvo Cars", "https://jobs.volvocars.com"),
    ("Atlas Copco", "https://www.jobs.atlascopcogroup.com"),
    ("Scania", "https://jobs.scania.com"),
    ("Epiroc", "https://www.careerprofile.epiroc.com"),
]


def sf_rss_list():
    """RSS-flödet returnerar max 20 träffar per sökord; titeln slutar med '(Ort, Region, Land)'."""
    out = []
    for name, base in SF_CSB:
        seen = set()
        n = 0
        for kw in ("Shanghai", "上海"):
            r = get(f"{base}/services/rss/job/?locale=en_US&keywords={quote(kw)}", base_sleep=0.5, retries=2)
            if not r or r.status_code != 200:
                FAILED.add((SRC, name))
                break
            for item in r.text.split("<item>")[1:]:
                title = _tag(item, "title")
                link = _tag(item, "link").split("?")[0]
                m = re.match(r"(.*)\(([^()]*)\)\s*$", title)
                if not m or not link:
                    continue  # t.ex. "No jobs currently available"
                t, loc = m.group(1).strip(), m.group(2)
                if not is_shanghai(loc) or link in seen:
                    continue
                seen.add(link)
                jid = re.search(r"/(\d+)/?$", link)
                desc = html_to_text(_tag(item, "description"))
                out.append(_job(name, f"sf-{name.lower().replace(' ', '')}-{jid.group(1) if jid else link}",
                                t, loc, link, _rfc_date(_tag(item, "pubDate")), desc,
                                None if desc else ("ldjson", link)))
                n += 1
        if n:
            log(f"  {name} (SuccessFactors): {n}")
    return out


# ---------------------------------------------------------------- Teamtailor (RSS)
TEAMTAILOR = [("Autoliv", "https://career.autoliv.com"), ("Polestar", "https://polestar.teamtailor.com")]


def teamtailor_list():
    out = []
    for name, base in TEAMTAILOR:
        r = get(f"{base}/jobs.rss?query=Shanghai", base_sleep=0.5, retries=2)
        if not r or r.status_code != 200:
            FAILED.add((SRC, name))
            continue
        n = 0
        for item in r.text.split("<item>")[1:]:
            cities = re.findall(r"<tt:city>(.*?)</tt:city>", item)
            names = re.findall(r"<tt:name>(.*?)</tt:name>", item)
            countries = re.findall(r"<tt:country>(.*?)</tt:country>", item)
            locs = [f"{c}, {k}" for c, k in zip(cities, countries)] or names
            loc = " / ".join(htmllib.unescape(x) for x in locs)
            if not is_shanghai(loc + " " + " ".join(names)):
                continue
            link = _tag(item, "link")
            guid = _tag(item, "guid")
            out.append(_job(name, f"tt-{name.lower()}-{guid or link}", htmllib.unescape(_tag(item, "title")), loc,
                            link, _rfc_date(_tag(item, "pubDate")),
                            html_to_text(htmllib.unescape(_tag(item, "description")))))
            n += 1
        if n:
            log(f"  {name} (Teamtailor): {n}")
    return out


# ---------------------------------------------------------------- Ericsson (Eightfold pcsx)
def ericsson_list():
    out = []
    start = 0
    while start < 300:
        r = get("https://jobs.ericsson.com/api/pcsx/search",
                params={"domain": "ericsson.com", "query": "", "location": "China", "start": start}, base_sleep=0.5)
        if not r or r.status_code != 200:
            FAILED.add((SRC, "Ericsson"))
            break
        d = r.json().get("data") or {}
        ps = d.get("positions") or []
        for p in ps:
            loc = " / ".join(p.get("standardizedLocations") or p.get("locations") or [])
            if not is_shanghai(loc):
                continue
            url = "https://jobs.ericsson.com" + p.get("positionUrl", f"/careers/job/{p['id']}")
            posted = ""
            if p.get("postedTs"):
                posted = time.strftime("%Y-%m-%d", time.gmtime(int(p["postedTs"])))
            out.append(_job("Ericsson", f"ericsson-{p['id']}", p.get("name", ""), loc, url, posted,
                            detail=("ldjson", url)))
        start += len(ps)
        if not ps or start >= (d.get("count") or 0):
            break
    if out:
        log(f"  Ericsson: {len(out)}")
    return out


# ---------------------------------------------------------------- IKEA (TalentBrew)
def ikea_list():
    r = get("https://jobs.ikea.com/en/search-jobs/results?CurrentPage=1&RecordsPerPage=100&Keywords=Shanghai"
            "&SearchType=5&SearchResultsModuleName=Search+Results&SearchFiltersModuleName=Search+Filters",
            headers={"X-Requested-With": "XMLHttpRequest"}, base_sleep=0.5)
    if not r or r.status_code != 200:
        FAILED.add((SRC, "IKEA"))
        return []
    soup = BeautifulSoup(r.json().get("results", ""), "lxml")
    out, seen = [], set()
    for a in soup.select("a.job-list__anchor[data-job-id]"):
        jid = a["data-job-id"]
        if jid in seen:
            continue
        seen.add(jid)
        t = a.select_one(".job-list__title")
        l = a.select_one(".job-list__location")
        loc = htmllib.unescape(l.get_text(" ", strip=True)) if l else ""
        if "changning" in loc.lower() and not is_shanghai(loc):
            loc = "Changning, Shanghai"  # Shanghai-distrikt som IKEA felaktigt kopplar till Shaanxi
        if not is_shanghai(loc):
            continue
        url = "https://jobs.ikea.com" + a["href"]
        out.append(_job("IKEA", f"ikea-{jid}", t.get_text(" ", strip=True) if t else "", loc, url,
                        detail=("ldjson", url)))
    log(f"  IKEA: {len(out)}")
    return out


# ---------------------------------------------------------------- Alfa Laval (HTML-sök)
def alfalaval_list():
    out, seen = [], set()
    for page in range(1, 8):
        r = get(f"https://career.alfalaval.com/jobs/search?page={page}&query=Shanghai", base_sleep=0.5)
        if not r or r.status_code != 200:
            FAILED.add((SRC, "Alfa Laval"))
            break
        soup = BeautifulSoup(r.text, "lxml")
        rows = soup.select("tr[data-job-url]")
        new = 0
        for tr in rows:
            url = tr["data-job-url"]
            if url in seen:
                continue
            seen.add(url)
            new += 1
            t = tr.select_one(".job-search-results-title a")
            locs = [li.get_text(strip=True) for li in tr.select(".job-search-results-location li")]
            loc = " / ".join(dict.fromkeys(locs))
            if not is_shanghai(loc):
                continue
            out.append(_job("Alfa Laval", "alfalaval-" + url.rstrip("/").rsplit("/", 1)[-1],
                            t.get_text(" ", strip=True) if t else "", loc, url, detail=("ldjson", url)))
        if not new:
            break
    log(f"  Alfa Laval: {len(out)}")
    return out


# ---------------------------------------------------------------- H&M (SmartRecruiters, konto HMGroup)
def hm_list():
    out = []
    r = get("https://api.smartrecruiters.com/v1/companies/HMGroup/postings?city=Shanghai&limit=100", base_sleep=0.4)
    if not r or r.status_code != 200:
        FAILED.add((SRC, "H&M"))
        return out
    for j in r.json().get("content", []):
        loc = j.get("location") or {}
        locs = loc.get("fullLocation") or loc.get("city", "")
        if not is_shanghai(locs):
            continue
        out.append(_job("H&M", f"sr-HMGroup-{j['id']}", j.get("name", ""), locs,
                        f"https://jobs.smartrecruiters.com/HMGroup/{j['id']}", (j.get("releasedDate") or "")[:10],
                        detail=("smartrecruiters",
                                f"https://api.smartrecruiters.com/v1/companies/HMGroup/postings/{j['id']}"),
                        source="H&M (SmartRecruiters)"))
    log(f"  H&M: {len(out)}")
    return out


# ---------------------------------------------------------------- samlad lista
PARTS = [sf_rss_list, teamtailor_list, ericsson_list, ikea_list, alfalaval_list, hm_list]


def swedish_cos_list():
    out, ids = [], set()
    for fn in PARTS:
        try:
            got = fn()
        except Exception as e:  # en trasig delkälla ska inte stoppa resten
            log(f"  {fn.__name__}: FEL {e!r}")
            continue
        for j in got:
            if j["id"] not in ids:
                ids.add(j["id"])
                out.append(j)
    log(f"  Svenska bolag totalt: {len(out)}")
    return out
