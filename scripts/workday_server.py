#!/usr/bin/env python3
"""Hämtar Workday-jobb i Shanghai från Oderland-servern (Workday spärrar GitHubs servrar).

Körs av cron på servern före varje GitHub-körning. Bara Pythons standardbibliotek (servern har 3.6).
Resultatet läggs i ~/jobb.shade.se/wd/workday.json, som GitHub-körningen läser.

  python3 workday_server.py            # hämta och skriv fil
"""
import html
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
TENANTS = os.path.join(HERE, "workday_tenants.json")
CACHE = os.path.join(HERE, "workday_cache.json")
OUT_DIR = os.path.expanduser("~/jobb.shade.se/wd")
OUT = os.path.join(OUT_DIR, "workday.json")
UA = "Mozilla/5.0 (compatible; jobb.shade.se job list; personal use)"


def log(*a):
    print(datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def req(url, body=None, tries=4):
    for i in range(tries):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(url, data=data, headers={
            "User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                out = json.loads(resp.read().decode("utf-8", "replace"))
            time.sleep(1.2 + random.random())
            return out
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504):
                wait = 30 * (i + 1)
                log("  HTTP", e.code, "– väntar", wait, "s")
                time.sleep(wait)
                continue
            return None
        except Exception as e:
            log("  nätverksfel", type(e).__name__)
            time.sleep(5 * (i + 1))
    return None


def html_to_text(h):
    h = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>|</div>", "\n", h or "")
    h = re.sub(r"(?i)<li[^>]*>", "• ", h)
    t = html.unescape(re.sub(r"<[^>]+>", " ", h))
    t = re.sub(r"[ \t\xa0]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n\n", t).strip()


def shanghai(s):
    s = (s or "").lower()
    return "shanghai" in s or "上海" in s


def location_facet(d):
    """Hittar Workday-filtret för Shanghai (ort), annars Kina (land), i ett svar från /jobs."""
    best = {}

    def walk(facets):
        for f in facets or []:
            param = f.get("facetParameter", "")
            for v in f.get("values") or []:
                if v.get("facetParameter"):  # grupp med underfilter
                    walk([v])
                    continue
                desc = (v.get("descriptor") or "").lower()
                if "shanghai" in desc or "上海" in desc:
                    best.setdefault("ort", {}).setdefault(param, []).append(v.get("id"))
                elif desc in ("china", "中国", "china mainland", "mainland china") and "ountry" in param:
                    best.setdefault("land", {}).setdefault(param, []).append(v.get("id"))
    walk((d or {}).get("facets"))
    return best.get("ort") or best.get("land")


def main():
    tenants = json.load(open(TENANTS, encoding="utf-8"))
    cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
    jobs, failed = [], []
    for name, host, tenant, site in tenants:
        base = "https://%s.myworkdayjobs.com/wday/cxs/%s/%s" % (host, tenant, site)
        n = 0

        def search(q, sv, facets):
            """Bläddrar igenom en sökning och lägger Shanghai-jobben i jobs. None = svarade inte."""
            found, offset, total = 0, 0, None
            while offset < 600:
                d = req(base + "/jobs", {"appliedFacets": facets, "limit": 20, "offset": offset, "searchText": q})
                if d is None:
                    return None if offset == 0 else found
                posts = d.get("jobPostings") or []
                for p in posts:
                    loc, path = p.get("locationsText", ""), p.get("externalPath", "")
                    if not shanghai(loc + " " + path) and "location" not in loc.lower():
                        continue
                    jid = "wd-%s-%s" % (tenant, path.rsplit("_", 1)[-1])
                    jobs.append({"id": jid, "title": p.get("title", ""), "company": name, "location": loc,
                                 "url": "https://%s.myworkdayjobs.com/%s%s" % (host, site, path),
                                 "posted": p.get("postedOn", ""), "source": "%s (Workday)" % name,
                                 "_detail": ["workday", base + path], "_sv_hint": sv})
                    found += 1
                offset += 20
                if total is None:
                    total = d.get("total") or 0
                if offset >= total or not posts:
                    break
            return found

        r = search("Shanghai", False, {})
        if r is None:
            failed.append(name)
        else:
            n += r
            if r == 0:
                # En del bolag (t.ex. Novartis) söker inte på ort i fritexten – filtrera på ort/land i stället
                f = location_facet(req(base + "/jobs", {"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""}))
                if f:
                    log("  %s: söker via filtret %s" % (name, f))
                    n += search("", False, f) or 0
        n += search("Swedish", True, {}) or 0
        log("Workday %s: %d" % (name, n))

    # unika id:n (Shanghai-sökningen först)
    seen, uniq = set(), []
    for j in jobs:
        if j["id"] not in seen:
            seen.add(j["id"])
            uniq.append(j)

    # annonstexter för nya jobb (cachas mellan körningar)
    new = [j for j in uniq if j["id"] not in cache]
    log("Annonstexter att hämta:", len(new), "(cache:", len(cache), ")")
    for j in new:
        d = req(j["_detail"][1])
        if not d:
            continue
        info = d.get("jobPostingInfo", {})
        locs = [info.get("location", "")] + (info.get("additionalLocations") or [])
        cache[j["id"]] = {"description": html_to_text(info.get("jobDescription", "")),
                          "location": " / ".join(x for x in locs if x),
                          "posted_date": info.get("startDate", ""),
                          "extra": {"employment_type": info.get("timeType", "")},
                          "fetched": datetime.now().date().isoformat()}
    live = {j["id"] for j in uniq}
    cache = {k: v for k, v in cache.items() if k in live}  # släng texter för borttagna annonser
    json.dump(cache, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)

    for j in uniq:
        if j["id"] in cache:
            j["detail"] = cache[j["id"]]
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = OUT + ".tmp"
    json.dump({"generated": datetime.now(timezone.utc).isoformat(), "failed": failed, "jobs": uniq},
              open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(tmp, OUT)
    log("Klart:", len(uniq), "jobb,", len(failed), "företag svarade inte →", OUT)


if __name__ == "__main__":
    sys.exit(main())
