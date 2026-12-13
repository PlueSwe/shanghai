"""Extra jobbkällor (kopplas in i sources.LIST_FUNCS / DETAIL_FUNCS)."""
import json
import re
import time
from urllib.parse import quote

from bs4 import BeautifulSoup

from sources import get, log, html_to_text, is_shanghai, UA  # noqa: F401


def _iso(ts):
    try:
        return time.strftime("%Y-%m-%d", time.gmtime(int(ts)))
    except Exception:
        return ""


# ---------------------------------------------------------------- eFinancialCareers (fintech/bank-IT)
def efc_list():
    out = []
    for page in range(1, 16):
        r = get("https://job-search-api.efinancialcareers.com/v1/efc/jobs/search"
                f"?countryCode2=CN&location=Shanghai&page={page}&pageSize=50", base_sleep=0.8)
        if not r or r.status_code != 200:
            break
        d = r.json()
        for j in d.get("data", []):
            loc = (j.get("jobLocation") or {}).get("displayName", "")
            if not is_shanghai(loc):
                continue
            out.append({
                "id": f"efc-{j['id']}", "title": j.get("title", ""),
                "company": j.get("companyName") or j.get("clientBrandName", ""),
                "location": loc, "url": "https://www.efinancialcareers.com" + j.get("detailsPageUrl", ""),
                "posted": (j.get("postedDate") or "")[:10], "source": "eFinancialCareers",
                "description": html_to_text(j.get("description") or j.get("summary") or ""),
                "extra": {"employment_type": j.get("employmentType", ""),
                          "workplace": j.get("workArrangementType", ""),
                          "salary": "" if (j.get("salary") or "").lower() in ("", "negotiable", "competitive") else j["salary"]},
            })
        meta = d.get("meta") or {}
        if page >= (meta.get("pageCount") or 0):
            break
    log(f"  eFinancialCareers: {len(out)}")
    return out


# ---------------------------------------------------------------- AMD (Jibe)
def amd_list():
    out = []
    for page in range(1, 20):
        r = get(f"https://careers.amd.com/api/jobs?location=Shanghai&limit=50&page={page}", base_sleep=0.6)
        if not r or r.status_code != 200:
            break
        d = r.json()
        jobs = d.get("jobs") or []
        for x in jobs:
            j = x.get("data") or {}
            loc = j.get("full_location") or j.get("city", "")
            if not is_shanghai(loc + " " + j.get("location_name", "")):
                continue
            desc = "\n".join(html_to_text(j.get(k, "")) for k in ("description", "responsibilities", "qualifications"))
            lo, hi = (j.get("tags2") or [""])[0], (j.get("tags3") or [""])[0]
            out.append({
                "id": f"amd-{j.get('req_id') or j.get('slug')}", "title": j.get("title", ""), "company": "AMD",
                "location": loc, "url": f"https://careers.amd.com/careers-home/jobs/{j.get('slug')}",
                "posted": (j.get("posted_date") or "")[:10], "source": "AMD Careers", "description": desc,
                "extra": {"employment_type": j.get("employment_type", ""),
                          "salary": f"{lo} – {hi}" if lo and hi else ""},
            })
        if page * 50 >= (d.get("totalCount") or 0) or not jobs:
            break
    log(f"  AMD: {len(out)}")
    return out


# ---------------------------------------------------------------- Oracle Recruiting Cloud (JPMorgan m.fl.)
ORACLE = [
    # (företag, host, siteNumber, platsfacett-id för Shanghai, publik jobb-URL-bas)
    ("JPMorganChase", "jpmc.fa.oraclecloud.com", "CX_1001", "300000020278183",
     "https://jpmc.fa.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1001/job/"),
]


def oracle_list():
    out = []
    for name, host, site, loc_id, job_base in ORACLE:
        n = 0
        for offset in range(0, 500, 25):
            u = (f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true"
                 f"&expand=requisitionList.secondaryLocations&finder=findReqs;siteNumber={site},"
                 f"selectedLocationsFacet={loc_id},limit=25,offset={offset},sortBy=POSTING_DATES_DESC")
            r = get(u, base_sleep=0.6)
            if not r or r.status_code != 200:
                break
            items = r.json().get("items") or []
            if not items:
                break
            it = items[0]
            reqs = it.get("requisitionList") or []
            for j in reqs:
                desc = "\n".join(html_to_text(j.get(k) or "") for k in
                                 ("ShortDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr"))
                out.append({
                    "id": f"orc-{host.split('.')[0]}-{j['Id']}", "title": j.get("Title", ""), "company": name,
                    "location": j.get("PrimaryLocation", ""), "url": job_base + str(j["Id"]),
                    "posted": j.get("PostedDate") or "", "source": f"{name} Careers", "description": desc,
                    "extra": {"function": j.get("JobFunction") or "", "workplace": j.get("WorkplaceType") or ""},
                })
                n += 1
            if offset + 25 >= (it.get("TotalJobsCount") or 0):
                break
        log(f"  Oracle {name}: {n}")
    return out


# ---------------------------------------------------------------- Google Careers
def google_list():
    out = []
    seen = set()
    for page in range(1, 15):
        r = get("https://www.google.com/about/careers/applications/jobs/results/"
                f"?location=Shanghai%2C%20China&page={page}", base_sleep=1)
        if not r or r.status_code != 200:
            break
        m = re.search(r"AF_initDataCallback\(\{key: 'ds:1'.*?data:(.*?), sideChannel", r.text, re.S)
        if not m:
            break
        try:
            d = json.loads(m.group(1))
        except ValueError:
            break
        jobs = d[0] or []
        new = 0
        for j in jobs:
            jid = str(j[0])
            if jid in seen:
                continue
            seen.add(jid)
            locs = " / ".join(l[0] for l in (j[9] or []) if l)
            if not is_shanghai(locs):
                continue

            def part(i):
                try:
                    return html_to_text(j[i][1] or "")
                except (IndexError, TypeError):
                    return ""
            slug = re.sub(r"[^a-z0-9]+", "-", (j[1] or "").lower()).strip("-")
            out.append({
                "id": f"goog-{jid}", "title": j[1] or "", "company": j[7] or "Google", "location": locs,
                "url": f"https://www.google.com/about/careers/applications/jobs/results/{jid}-{slug}",
                "posted": _iso((j[12] or [None])[0]) if len(j) > 12 and j[12] else "",
                "source": "Google Careers",
                "description": "\n".join(part(i) for i in (10, 3, 4, 19, 15)),
            })
            new += 1
        total = d[2] if len(d) > 2 and isinstance(d[2], int) else 0
        if not new or len(seen) >= total:
            break
    log(f"  Google: {len(out)}")
    return out


# ---------------------------------------------------------------- Michael Page China (IT)
def michaelpage_list():
    out = {}
    for page in range(0, 10):
        r = get(f"https://www.michaelpage.com.cn/en/jobs/shanghai/information-technology?page={page}", base_sleep=1)
        if not r or r.status_code != 200:
            break
        soup = BeautifulSoup(r.text, "lxml")
        new = 0
        for a in soup.select('a[href*="/en/job-detail/"]'):
            href = a["href"].split("?")[0]
            m = re.search(r"/ref/([a-z0-9-]+)", href)
            if not m or m.group(1) in out:
                continue
            title = re.sub(r"\s+", " ", a.get_text(" ")).strip()
            out[m.group(1)] = {
                "id": f"mp-{m.group(1)}", "title": title, "company": "Michael Page (kund)",
                "location": "Shanghai", "url": "https://www.michaelpage.com.cn" + href, "posted": "",
                "source": "Michael Page China", "_detail": ("michaelpage", "https://www.michaelpage.com.cn" + href),
            }
            new += 1
        if not new:
            break
    log(f"  Michael Page: {len(out)}")
    return list(out.values())


def michaelpage_detail(url):
    r = get(url, base_sleep=1)
    if not r or r.status_code != 200:
        return None
    soup = BeautifulSoup(r.text, "lxml")
    for sc in soup.select('script[type="application/ld+json"]'):
        try:
            x = json.loads(sc.string or "", strict=False)
        except ValueError:
            continue
        for y in (x if isinstance(x, list) else [x]):
            if isinstance(y, dict) and y.get("@type") == "JobPosting":
                loc = y.get("jobLocation") or {}
                if isinstance(loc, list):
                    loc = loc[0] if loc else {}
                addr = (loc.get("address") or {}) if isinstance(loc, dict) else {}
                return {
                    "title": html_to_text(y.get("title", "")),
                    "company": (y.get("hiringOrganization") or {}).get("name", "") or "Michael Page (kund)",
                    "description": html_to_text(y.get("description", "")),
                    "location": " ".join(str(addr.get(k, "")) for k in ("addressLocality", "addressRegion")).strip() or "Shanghai",
                    "posted_date": (y.get("datePosted") or "")[:10],
                    "extra": {"employment_type": str(y.get("employmentType", ""))},
                }
    main = soup.select_one("main") or soup.body
    h1 = soup.select_one("h1")
    return {"title": h1.get_text(" ", strip=True) if h1 else "", "description": html_to_text(str(main))[:6000]}


# ---------------------------------------------------------------- Apple
def apple_list():
    out = {}
    for page in range(1, 30):
        r = get(f"https://jobs.apple.com/en-us/search?location=shanghai-SGI&page={page}", base_sleep=1)
        if not r or r.status_code != 200:
            break
        m = re.search(r'window.__staticRouterHydrationData = JSON.parse\("(.*?)"\);', r.text, re.S)
        if not m:
            break
        try:
            d = json.loads(json.loads('"' + m.group(1) + '"'))["loaderData"]["search"]
        except (ValueError, KeyError):
            break
        res = d.get("searchResults") or []
        for x in res:
            locs = " / ".join((l.get("name") or "") for l in x.get("locations") or [])
            if not is_shanghai(locs) or x.get("positionId") in out:
                continue
            pid = x.get("positionId")
            out[pid] = {
                "id": f"apple-{pid}", "title": x.get("postingTitle", ""), "company": "Apple", "location": locs,
                "url": f"https://jobs.apple.com/en-us/details/{x.get('reqId') or pid}/{x.get('transformedPostingTitle', '')}",
                "posted": (x.get("postDateInGMT") or "")[:10], "source": "Apple Careers",
                "_detail": ("apple", f"https://jobs.apple.com/en-us/details/{x.get('reqId') or pid}/{x.get('transformedPostingTitle', '')}"),
                "extra": {"function": (x.get("team") or {}).get("teamName", "")},
            }
        if not res or page * 20 >= (d.get("totalRecords") or 0):
            break
    log(f"  Apple: {len(out)}")
    return list(out.values())


def apple_detail(url):
    r = get(url, base_sleep=1)
    if not r or r.status_code != 200:
        return None
    m = re.search(r'window.__staticRouterHydrationData = JSON.parse\("(.*?)"\);', r.text, re.S)
    try:
        j = json.loads(json.loads('"' + m.group(1) + '"'))["loaderData"]["jobDetails"]["jobsData"]
    except (AttributeError, ValueError, KeyError, TypeError):
        return None
    parts = [("", j.get("jobSummary")), ("Description", j.get("description")),
             ("Minimum Qualifications", j.get("minimumQualifications")),
             ("Preferred Qualifications", j.get("preferredQualifications"))]
    return {"description": "\n".join(f"{h}\n{html_to_text(t)}" if h else html_to_text(t) for h, t in parts if t),
            "posted_date": (j.get("postDateInGMT") or "")[:10]}


# ---------------------------------------------------------------- Arm (Radancy/TalentBrew)
def arm_list():
    out = {}
    for page in range(1, 40):
        r = get(f"https://careers.arm.com/search-jobs/Shanghai?p={page}", base_sleep=0.8)
        if not r or r.status_code != 200:
            break
        soup = BeautifulSoup(r.text, "lxml")
        links = soup.select('a[href^="/job/"]')
        if not links:
            break
        for a in links:
            href = a["href"]
            if not href.startswith("/job/shanghai/"):
                continue
            jid = href.rstrip("/").rsplit("/", 1)[-1]
            if jid in out:
                continue
            h = a.select_one("h2, h3")
            out[jid] = {
                "id": f"arm-{jid}", "title": (h or a).get_text(" ", strip=True), "company": "Arm",
                "location": "Shanghai", "url": "https://careers.arm.com" + href, "posted": "",
                "source": "Arm Careers", "_detail": ("ldjson", "https://careers.arm.com" + href),
            }
        m = re.search(r'data-total-pages="(\d+)"', r.text)
        if m and page >= int(m.group(1)):
            break
    log(f"  Arm: {len(out)}")
    return list(out.values())


def ldjson_detail(url):
    """Generisk detaljhämtning för sidor med schema.org JobPosting."""
    r = get(url, base_sleep=0.8)
    if not r or r.status_code != 200:
        return None
    soup = BeautifulSoup(r.text, "lxml")
    for sc in soup.select('script[type="application/ld+json"]'):
        try:
            x = json.loads(sc.string or "", strict=False)
        except ValueError:
            continue
        for y in (x if isinstance(x, list) else x.get("@graph", [x]) if isinstance(x, dict) else []):
            if isinstance(y, dict) and y.get("@type") == "JobPosting":
                return {"title": html_to_text(y.get("title", "")),
                        "description": html_to_text(y.get("description", "")),
                        "posted_date": (y.get("datePosted") or "")[:10],
                        "extra": {"employment_type": str(y.get("employmentType", ""))}}
    main = soup.select_one("main") or soup.body
    return {"description": html_to_text(str(main))[:6000]}


def swedish_cos_list():
    """Svenska bolag (sources_swedish). Importeras lazy för att undvika cirkulär import via sources.py."""
    import sources_swedish
    return sources_swedish.swedish_cos_list()


def alt_list():
    """Workday-bolag via egna karriärsajter (sources_alt). Lazy import mot cirkulär import."""
    import sources_alt
    return sources_alt.alt_list()


EXTRA_LIST = [
    ("eFinancialCareers", efc_list),
    ("AMD", amd_list),
    ("Oracle", oracle_list),
    ("Google", google_list),
    ("MichaelPage", michaelpage_list),
    ("Apple", apple_list),
    ("Arm", arm_list),
    ("SvenskaBolag", swedish_cos_list),
    ("Alternativa", alt_list),
]
EXTRA_DETAIL = {"michaelpage": michaelpage_detail, "ldjson": ldjson_detail, "apple": apple_detail}
