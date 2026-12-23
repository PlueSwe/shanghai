#!/usr/bin/env python3
"""Hämtar LinkedIn-jobb i Shanghai från Oderland-servern (LinkedIn spärrar GitHubs servrar).

Körs av cron på servern före varje GitHub-körning. Bara Pythons standardbibliotek (servern har 3.6).
Sökorden kommer från linkedin_config.json (skapas ur sources.py när skriptet installeras).
Annonstexter sparas i linkedin_cache.json så att bara nya annonser hämtas.
Resultatet läggs i ~/jobb.shade.se/wd/linkedin.json, som GitHub-körningen läser.

  python3 linkedin_server.py          # sök och hämta lista (+ annonstexter så långt det går)
  python3 linkedin_server.py texter   # bara annonstexter som saknas, i en liten omgång (cron varje timme)
"""
import fcntl
import html
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "linkedin_config.json")
CACHE = os.path.join(HERE, "linkedin_cache.json")
OUT_DIR = os.path.expanduser("~/jobb.shade.se/wd")
OUT = os.path.join(OUT_DIR, "linkedin.json")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
BUDGET_S = 50 * 60  # hela körningen max 50 min, så att filen är klar före GitHub-körningen
MAX_BLOCKS = 40     # så många 429/999-svar innan vi slutar fråga denna körning
T0 = time.time()
BLOCKS = [0]
PER_DEL = 4  # sökord per timme i läget 'del' (43 sökord → alla ungefär två gånger per dygn)
KEEP_S = 4 * 24 * 3600  # så länge ett jobb behålls efter att det senast syntes i en lista
WAIT = [45]  # sekunder att vänta efter en spärr (ökas i läget 'texter')


def log(*a):
    print(datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def get(url, sleep=2.0, tries=3):
    for i in range(tries):
        if BLOCKS[0] >= MAX_BLOCKS or time.time() - T0 > BUDGET_S:
            return None
        r = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                body = resp.read().decode("utf-8", "replace")
            time.sleep(sleep + random.random() * sleep)
            return body
        except urllib.error.HTTPError as e:
            if e.code in (429, 999, 500, 502, 503):
                BLOCKS[0] += 1
                wait = WAIT[0] * (i + 1)  # LinkedIn släpper efter en stund om man väntar
                log("  HTTP", e.code, "– väntar", wait, "s (spärrar hittills:", BLOCKS[0], ")")
                time.sleep(wait)
                continue
            return None
        except Exception as e:
            log("  nätverksfel", type(e).__name__)
            time.sleep(5 * (i + 1))
    return None


def text(h):
    h = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>|</div>", "\n", h or "")
    h = re.sub(r"(?i)<li[^>]*>", "• ", h)
    t = html.unescape(re.sub(r"<[^>]+>", " ", h))
    t = re.sub(r"[ \t\xa0]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n\n", t).strip()


def first(pattern, s):
    m = re.search(pattern, s, re.S)
    return text(m.group(1)) if m else ""


def list_jobs(cfg, only=None):
    seen = {}
    if only is not None:
        order = only
    else:
        # Turas om vilket sökord som går först, så att inte samma sökord alltid faller bort när LinkedIn spärrar
        kws = cfg["kw"]
        r = int(time.time() // (6 * 3600)) % max(len(kws), 1)
        order = cfg["sv"] + kws[r:] + kws[:r]
    for kw in order:
        n = 0
        for page in range(6):
            url = ("https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords="
                   + urllib.parse.quote(kw) + "&location=Shanghai&geoId=" + cfg["geo"]
                   + "&f_TPR=r2592000&start=" + str(page * 25))
            body = get(url, sleep=3.0)
            if not body or not body.strip():
                break
            cards = re.split(r"<li[\s>]", body)[1:]
            for c in cards:
                m = re.search(r"jobPosting:(\d+)", c)
                if not m or m.group(1) in seen:
                    continue
                jid = m.group(1)
                dt = re.search(r'<time[^>]*datetime="([^"]+)"', c)
                seen[jid] = {
                    "id": "li-" + jid,
                    "title": first(r'class="base-search-card__title"[^>]*>(.*?)</h3>', c),
                    "company": first(r'class="base-search-card__subtitle"[^>]*>(.*?)</h4>', c),
                    "location": first(r'class="job-search-card__location"[^>]*>(.*?)</span>', c),
                    "url": "https://www.linkedin.com/jobs/view/%s/" % jid,
                    "posted": dt.group(1) if dt else "",
                    "source": "LinkedIn",
                    "_detail": ["linkedin", jid],
                    "_sv_hint": kw in cfg["sv"],
                }
                n += 1
            if len(cards) < 10:
                break
        log("  '%s': +%d (totalt %d)" % (kw, n, len(seen)))
        if BLOCKS[0] >= MAX_BLOCKS:
            log("  LinkedIn spärrar – slutar söka")
            break
    return list(seen.values())


def detail(jid, sleep=4.0):
    body = get("https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/" + jid, sleep=sleep)
    if not body:
        return None
    m = re.search(r'class="show-more-less-html__markup[^"]*"[^>]*>(.*?)</div>\s*<button', body, re.S) or \
        re.search(r'class="description__text[^"]*"[^>]*>(.*?)</section>', body, re.S)
    crit = {}
    for k, v in re.findall(r'description__job-criteria-subheader[^>]*>(.*?)</h3>\s*<span[^>]*>(.*?)</span>', body, re.S):
        crit[text(k)] = text(v)
    return {
        "description": text(m.group(1)) if m else "",
        "extra": {
            "seniority": crit.get("Seniority level", ""),
            "employment_type": crit.get("Employment type", ""),
            "function": crit.get("Job function", ""),
            "industry": crit.get("Industries", ""),
            "applicants": first(r'num-applicants__caption[^>]*>(.*?)<', body),
        },
        "fetched": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    }


def load(p, default):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save(p, obj):
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, p)


def main():
    lock = open(os.path.join(HERE, "linkedin.lock"), "w")
    try:  # bara en körning åt gången – två samtidiga fördubblar spärrarna
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log("En annan LinkedIn-körning pågår redan – avslutar")
        return 0
    cfg = load(CONFIG, None)
    if not cfg:
        log("linkedin_config.json saknas")
        return 1
    cache = load(CACHE, {})
    texter = "texter" in sys.argv[1:]
    if texter:
        # Bara annonstexter för senaste listan – körs varje timme i små omgångar, eftersom LinkedIn
        # spärrar efter ett par hundra frågor i följd. Listan behålls som den är.
        global MAX_BLOCKS, BUDGET_S
        MAX_BLOCKS, BUDGET_S = 6, 25 * 60
        WAIT[0] = 180  # hellre få frågor med långa pauser än många spärrar
        prev = load(OUT, {})
        jobs = [{k: v for k, v in j.items() if k != "detail"} for j in prev.get("jobs", [])]
        if not jobs:
            log("Ingen lista än – kör utan 'texter' först")
            return 0
    else:
        if "del" in sys.argv[1:]:
            # Några sökord i taget varje timme (cron) i stället för alla på en gång – LinkedIn spärrar
            # efter ett par hundra frågor i följd men tål små omgångar med långa pauser.
            MAX_BLOCKS, BUDGET_S = 6, 25 * 60
            WAIT[0] = 180
            alla = cfg["sv"] + cfg["kw"]
            start = (int(time.time() // 3600) * PER_DEL) % len(alla)
            del_kw = (alla + alla)[start:start + PER_DEL]
            log("Del-sökning:", ", ".join(del_kw))
            jobs = list_jobs(cfg, del_kw)
        else:
            jobs = list_jobs(cfg)
        now_ts = time.time()
        for j in jobs:
            j["seen"] = now_ts
        # Behåll jobb från förra listan som inte syntes nu (oftast för att LinkedIn spärrade innan sökningen
        # hann dit) – i upp till KEEP_S sedan de senast syntes. Annars hoppar antalet upp och ner mellan körningar.
        ids = {j["id"] for j in jobs}
        by_id = {j["id"]: j for j in jobs}
        kept = 0
        for j in load(OUT, {}).get("jobs", []):
            seen = j.get("seen") or now_ts
            if j["id"] in by_id and j.get("_sv_hint"):
                by_id[j["id"]]["_sv_hint"] = True  # hittad via en svenska-sökning tidigare
            if j["id"] not in ids and now_ts - seen < KEEP_S:
                j = {k: v for k, v in j.items() if k != "detail"}
                j["seen"] = seen
                jobs.append(j)
                kept += 1
        log("Listan klar: %d jobb (%d sparade från tidigare listor), %d spärrar" % (len(jobs), kept, BLOCKS[0]))
    todo = [j for j in jobs if j["id"] not in cache]
    # Viktigast först: svenska-sökningar, sedan IT-titlar på engelska; titlar på kinesiska sist (kräver kinesiska ändå)
    it = re.compile(r"(?i)\bit\b|software|developer|engineer|data|cloud|devops|security|network|infrastructure|"
                    r"architect|sap|system|product manager|program manager|ai\b|machine learning")
    cjk = re.compile("[\u4e00-\u9fff]")
    todo.sort(key=lambda j: (not j["_sv_hint"], not it.search(j["title"]), bool(cjk.search(j["title"]))))
    got = 0
    for j in todo:
        if BLOCKS[0] >= MAX_BLOCKS or time.time() - T0 > BUDGET_S:
            log("  slutar hämta annonstexter (spärr eller tidsgräns) –", len(todo) - got, "kvar till nästa körning")
            break
        d = detail(j["_detail"][1], sleep=7.0 if texter else 4.0)
        if d and d["description"]:
            cache[j["id"]] = d
            got += 1
            if got % 25 == 0:
                save(CACHE, cache)
                log("  %d annonstexter hämtade" % got)
    ids = {j["id"] for j in jobs}
    cache = {k: v for k, v in cache.items() if k in ids}  # släng annonser som inte längre finns
    save(CACHE, cache)
    for j in jobs:
        if j["id"] in cache:
            j["detail"] = cache[j["id"]]
    os.makedirs(OUT_DIR, exist_ok=True)
    if jobs:  # skriv aldrig över en bra fil med en tom lista
        now = datetime.now(timezone.utc).isoformat()
        gen = load(OUT, {}).get("generated", now) if texter else now  # "generated" = när listan hämtades
        save(OUT, {"generated": gen, "texts_updated": now, "blocks": BLOCKS[0], "jobs": jobs})
    log("Klart: %d jobb, %d med annonstext (%d nya), %d spärrar, %.0f min"
        % (len(jobs), sum(1 for j in jobs if "detail" in j), got, BLOCKS[0], (time.time() - T0) / 60))
    return 0


if __name__ == "__main__":
    sys.exit(main())
