#!/usr/bin/env python3
"""Felsökning som körs PÅ Oderland-servern (Python 3.6, bara standardbiblioteket) av arbetsflödet
"Serverstatus": provar Novartis Workday och novartis.com därifrån."""
import json
import urllib.request

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def fetch(url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept": "application/json, text/html",
                                                        "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return None, repr(e)


base = "https://novartis.wd3.myworkdayjobs.com/wday/cxs/novartis/Novartis_Careers/jobs"
for q in ("Shanghai", "China", ""):
    code, t = fetch(base, {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": q})
    print("Novartis Workday, sök '%s': HTTP %s" % (q, code))
    try:
        d = json.loads(t)
        print("  totalt:", d.get("total"))
        for p in d.get("jobPostings", [])[:8]:
            print("  -", p.get("title"), "|", p.get("locationsText"), "|", p.get("externalPath"))
        for f in d.get("facets", []):
            if "ocation" in f.get("facetParameter", ""):
                vals = [v for v in f.get("values", []) if "hang" in json.dumps(v, ensure_ascii=False).lower()
                        or "china" in json.dumps(v, ensure_ascii=False).lower()]
                print("  facett", f.get("facetParameter"), json.dumps(vals, ensure_ascii=False)[:800])
    except Exception:
        print("  ", t[:200].replace("\n", " "))

# Med landsfiltret Kina (id från facetten ovan)
code, t = fetch(base, {"appliedFacets": {"locationCountry": ["6cb77610a8a543aea2d6bc10457e35d4"]}, "limit": 20,
                       "offset": 0, "searchText": ""})
print("Novartis Workday, filter Kina: HTTP %s" % code)
try:
    d = json.loads(t)
    print("  totalt:", d.get("total"))
    for p in d.get("jobPostings", []):
        print("  -", p.get("title"), "|", p.get("locationsText"), "|", p.get("externalPath"))
except Exception:
    print("  ", t[:300].replace("\n", " "))

# Alla filter som nämner Kina/Shanghai, och prova olika nycklar
code, t = fetch(base, {"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""})
hits = []
def walk(fs, parent=""):
    for f in fs or []:
        prm = f.get("facetParameter", "")
        for v in f.get("values") or []:
            if v.get("facetParameter"):
                walk([v], prm)
            elif any(w in (v.get("descriptor") or "").lower() for w in ("china", "shanghai")):
                hits.append((parent, prm, v.get("descriptor"), v.get("id"), v.get("count")))
walk(json.loads(t).get("facets"))
for h in hits:
    print("  filter:", h)
for parent, prm, desc, vid, cnt in hits:
    for key in {prm, parent} - {""}:
        code, t = fetch(base, {"appliedFacets": {key: [vid]}, "limit": 20, "offset": 0, "searchText": ""})
        d = json.loads(t) if code == 200 else {}
        print("  %s=%s (%s): totalt %s" % (key, desc, cnt, d.get("total")))
        for p in (d.get("jobPostings") or [])[:5]:
            print("    -", p.get("title"), "|", p.get("locationsText"))

for q in ("REQ-10093525", "REQ-10085342", "Lead Data Scientist, Gen-AI Expert"):
    code, t = fetch(base, {"appliedFacets": {}, "limit": 5, "offset": 0, "searchText": q})
    d = json.loads(t) if code == 200 else {}
    print("  sök %r: totalt %s %s" % (q, d.get("total"), [(p.get("title"), p.get("locationsText")) for p in d.get("jobPostings") or []]))

code, t = fetch("https://www.novartis.com/careers/career-search?search_api_fulltext=Shanghai&page=0")
print("novartis.com karriärsök: HTTP %s, %s" % (code, "Cloudflare-spärr" if "Just a moment" in t else "%d tecken" % len(t)))

# AMD (svarar inte GitHubs servrar)
code, t = fetch("https://careers.amd.com/api/jobs?location=Shanghai&limit=50&page=1")
try:
    d = json.loads(t)
    print("AMD: HTTP %s, totalCount %s, på sidan %d" % (code, d.get("totalCount"), len(d.get("jobs") or [])))
except Exception:
    print("AMD: HTTP %s, %s" % (code, t[:150].replace("\n", " ")))
