"""Hämtar IT-jobb i Shanghai från många källor, klassar språkkrav och bygger sidan.

Körning:
    python fetch_jobs.py                 # allt
    python fetch_jobs.py --skip linkedin # hoppa över en källa
    python fetch_jobs.py --only workday  # bara en källa (övriga behålls från förra körningen)
    python fetch_jobs.py --build-only    # bygg om sidan från data/jobs_raw.json
"""
import argparse
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import classify as C
import sources as S

ROOT = Path(__file__).parent
CACHE = ROOT / "cache" / "details.json"
RAW = ROOT / "data" / "jobs_raw.json"
STATE = ROOT / "data" / "first_seen.json"
OUT_JSON = ROOT / "data" / "jobs.json"
TEMPLATE = ROOT / "template.html"
OUT_HTML = ROOT / "site" / "index.html"

CST = timezone(timedelta(hours=8))
LIST_BUDGET_S = 60 * 60  # efter 60 min hoppas resterande källor över (förra körningens jobb behålls)
DETAIL_BUDGET_S = 25 * 60  # max tid för annonstexter per körning; resten tas nästa gång
# Annonser äldre än så räknas som inaktuella. Jobbsajter rensar dåligt -> kort gräns.
# Arbetsgivarnas egna system visar bara öppna tjänster, men över ett år gamla är oftast "evergreen".
MAX_AGE_DAYS = {"default": 60}  # äldre annonser än 60 dagar visas inte, oavsett källa


def load(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def save(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=0), encoding="utf-8")
    tmp.replace(p)


def parse_posted(s, today):
    """Normaliserar postat-datum till ÅÅÅÅ-MM-DD."""
    if not s:
        return ""
    s = str(s).strip()
    m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
    if m:
        return m.group(1)
    l = s.lower()
    if "today" in l or "just" in l:
        return today.isoformat()
    if "yesterday" in l:
        return (today - timedelta(days=1)).isoformat()
    m = re.search(r"(\d+)\+?\s*(day|week|month|hour)", l)
    if m:
        n = int(m.group(1))
        d = {"hour": 0, "day": n, "week": 7 * n, "month": 30 * n}[m.group(2)]
        return (today - timedelta(days=d)).isoformat()
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return ""


# Källor som är jobbsajter/aggregatorer (övriga är arbetsgivarnas egna jobbsystem)
BOARDS = {"ChinaJob", "SmartShanghai", "LinkedIn", "eFinancialCareers", "MichaelPage", "Michael Page", "Expat.com",
          "Randstad", "JobSiteChina", "HiredChina", "eChinacities", "LaowaiCareer", "Hays", "Robert Walters"}


# Svenska bolag: deras annonser hämtas i sin helhet (inte bara IT) för att hitta krav på svenska.
SWEDISH_COS = re.compile(r"(?i)scania|volvo|ericsson|ikea|ingka|h&m|atlas\s*copco|epiroc|skf|electrolux|sandvik|"
                         r"husqvarna|tetra\s*pak|alfa\s*laval|assa\s*abloy|autoliv|hexagon|elekta|abb\b|saab|"
                         r"essity|getinge|astrazeneca|spotify|klarna|northvolt|polestar|nio\b|sinoqualis|business\s+sweden")


SWEDISH_SRCS = {"SvenskaBolag", "Swedcham"}


def source_label(j, company):
    """Visningsnamn för källan, t.ex. 'Riot Games (Greenhouse)'."""
    src = j.get("source", j.get("_src", ""))
    if src in ("Greenhouse", "Lever", "Ashby", "SmartRecruiters"):
        return f"{company or 'Okänt'} ({src})"
    return src


def norm_key(title, company):
    t = re.sub(r"\(j\d+\)|\[.*?\]|[^a-z0-9一-鿿]+", " ", (title or "").lower()).strip()
    c = re.sub(r"\b(inc|ltd|co|limited|corporation|corp|china|shanghai|group|technology|technologies)\b|[^a-z0-9]+", " ",
               (company or "").lower()).strip()
    return f"{c}|{t}"


def collect(args, prev_raw):
    jobs = []
    sources_ok = {}
    t_start = time.time()
    for name, fn in S.LIST_FUNCS:
        key = name.lower()
        over = time.time() - t_start > LIST_BUDGET_S
        if over or (args.only and key not in args.only) or key in args.skip:
            kept = [j for j in prev_raw if j.get("_src") == name]
            jobs += kept
            S.log(f"[{name}] behåller {len(kept)} från förra körningen")
            continue
        S.log(f"[{name}] hämtar…")
        try:
            got = fn()
        except Exception as e:  # en trasig källa ska inte stoppa resten
            S.log(f"[{name}] FEL: {e!r}")
            got = [j for j in prev_raw if j.get("_src") == name]
            S.log(f"[{name}] behåller {len(got)} från förra körningen")
        for j in got:
            j["_src"] = name
            j.pop("_kept", None)
        # Företag som inte svarade: behåll deras jobb från förra körningen (högst ~3 dygn)
        failed = {c for (src, c) in S.FAILED if src == name}
        if failed:
            have = {j["id"] for j in got}
            kept = [dict(j, _kept=j.get("_kept", 0) + 1) for j in prev_raw
                    if j.get("_src") == name and j.get("company") in failed and j["id"] not in have
                    and j.get("_kept", 0) < 14]
            S.log(f"[{name}] {len(failed)} företag svarade inte – behåller {len(kept)} jobb från förra körningen")
            got += kept
        sources_ok[name] = len(got)
        jobs += got
    return jobs, sources_ok


def enrich(jobs, cache, max_details):
    for k, v in S.PRELOAD.items():  # annonstexter från Oderland-servern
        cache.setdefault(k, v)
    todo = [j for j in jobs if j.get("_detail") and j["id"] not in cache]
    # lägg titlar som ser IT-ish ut först, och hoppa över uppenbart icke-IT (sparar anrop)
    todo = [j for j in todo if not j.get("title") or C.is_it(j["title"]) or j.get("_sv_hint")
            or SWEDISH_COS.search(j.get("company") or "")]
    todo.sort(key=lambda j: not j.get("_sv_hint"))  # svenska-kandidater först
    S.log(f"Detaljer att hämta: {len(todo)} (cache: {len(cache)})")
    t0 = time.time()
    for i, j in enumerate(todo[:max_details]):
        if time.time() - t0 > DETAIL_BUDGET_S:
            S.log(f"   tidsgräns för detaljer nådd – resten hämtas nästa körning ({len(todo) - i} kvar)")
            break
        kind, arg = j["_detail"]
        try:
            d = S.DETAIL_FUNCS[kind](arg)
        except Exception as e:
            S.log("   detaljfel", j["id"], repr(e)[:120])
            d = None
        if d is None:
            continue
        d["fetched"] = datetime.now(CST).date().isoformat()
        cache[j["id"]] = d
        if (i + 1) % 25 == 0:
            S.log(f"   {i+1}/{min(len(todo), max_details)} detaljer")
            save(CACHE, cache)
    save(CACHE, cache)


def build_records(jobs, cache, first_seen, today):
    recs = {}
    for j in jobs:
        d = cache.get(j["id"], {})
        title = d.get("title") or j.get("title", "")
        company = (j.get("company") if j.get("source") == "ChinaJob" else None) or d.get("company") or j.get("company", "")
        loc = d.get("location") or j.get("location", "")
        if not S.is_shanghai(loc) and not S.is_shanghai(j.get("location", "")):
            continue
        extra = {**(j.get("extra") or {}), **(d.get("extra") or {})}
        desc = d.get("description") or j.get("description") or ""
        it = C.is_it(title, extra.get("function", ""))
        sv, sv_ev = C.swedish_profile(desc)
        # svenskt bolag eller Swedcham-medlem: alla yrken tas med (LinkedIn-sökningar på "Swedish" räknas inte)
        swe = j.get("_src") in SWEDISH_SRCS or bool(SWEDISH_COS.search(company or "") and j.get("_sv_hint"))
        intl, intl_ev = C.intl_profile(desc)
        if not it and not sv and not swe and not intl:
            continue
        lang = C.language_profile(title, desc)
        if sv and not intl:
            intl, intl_ev = True, sv_ev
        if lang["cn"] == "not_required" and not intl:
            intl, intl_ev = True, lang.get("cn_ev", "")
        if lang["cn"] == "required":
            continue  # jobb som kräver kinesiska listas inte alls
        posted = parse_posted(d.get("posted_date") or j.get("posted"), today)
        limit = MAX_AGE_DAYS.get(j.get("_src"), MAX_AGE_DAYS["default"])
        if posted and (today - datetime.fromisoformat(posted).date()).days > limit:
            continue  # för gammal för att vara aktuell
        if (extra.get("login_required") or "") and not desc.strip() and not posted:
            continue
        fs = first_seen.setdefault(j["id"], today.isoformat())
        rec = {
            "id": j["id"],
            "title": title.strip(),
            "company": company.strip() or "Okänt företag",
            "location": re.sub(r"\s+", " ", loc).strip()[:120],
            "url": j.get("url", ""),
            "source": source_label(j, company),
            "srckind": "board" if j.get("_src") in BOARDS else "employer",
            "posted": posted,
            "first_seen": fs,
            "role": C.role_of(title) if it else "Ej IT",
            "it": it,
            "sv": sv,
            "sv_ev": sv_ev,
            "swe": swe,
            "intl": intl,
            "intl_ev": intl_ev,
            "seniority": C.seniority_of(title, extra.get("seniority", "")),
            "emp": C.employment_type(title, desc, extra.get("employment_type", "")),
            "mode": C.work_mode(desc, extra.get("workplace", "")),
            "salary": C.salary(desc, extra.get("salary", "")),
            "flags": C.flags(desc) + (["Internationell profil"] if intl else []),
            "recruiter": C.is_recruiter(company),
            "industry": extra.get("industry", ""),
            "applicants": extra.get("applicants", ""),
            "has_desc": bool(desc.strip()),
            "desc": desc[:3500],
            **lang,
        }
        k = norm_key(rec["title"], rec["company"])
        if k in recs:
            other = recs[k]
            # behåll arbetsgivarens egen sida före LinkedIn/aggregatorer, och den med text
            better = (rec["has_desc"] and not other["has_desc"]) or (
                other["source"] == "LinkedIn" and rec["source"] != "LinkedIn" and rec["has_desc"])
            keep, drop = (rec, other) if better else (other, rec)
            keep.setdefault("also", [])
            keep["also"].append({"source": drop["source"], "url": drop["url"]})
            keep["also"] += drop.get("also", [])
            keep["first_seen"] = min(keep["first_seen"], drop["first_seen"])
            recs[k] = keep
        else:
            recs[k] = rec
    return sorted(recs.values(), key=lambda r: (r["posted"] or r["first_seen"]), reverse=True)


def build_html(payload):
    """site/index.html + site/jobs.json (för publicering) och en fristående fil med inbäddad data."""
    tpl = TEMPLATE.read_text(encoding="utf-8")
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(tpl, encoding="utf-8")
    (OUT_HTML.parent / "jobs.json").write_text(data, encoding="utf-8")
    (ROOT / "shanghai-it-jobb.html").write_text(
        tpl.replace("/*__DATA__*/null", data.replace("</", "<\\/")), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=[], type=str.lower)
    ap.add_argument("--skip", nargs="*", default=[], type=str.lower)
    ap.add_argument("--max-details", type=int, default=3000)
    ap.add_argument("--build-only", action="store_true")
    args = ap.parse_args()

    today = datetime.now(CST).date()
    cache = load(CACHE, {})
    first_seen = load(STATE, {})
    prev_raw = load(RAW, [])
    prev_meta = load(OUT_JSON, {}).get("sources", {})

    if args.build_only:
        jobs, sources_ok = prev_raw, prev_meta
    else:
        jobs, sources_ok = collect(args, prev_raw)
        sources_ok = {**prev_meta, **sources_ok}
        save(RAW, jobs)
        enrich(jobs, cache, args.max_details)

    recs = build_records(jobs, cache, first_seen, today)
    save(STATE, first_seen)
    payload = {
        "updated": datetime.now(CST).strftime("%Y-%m-%d %H:%M"),
        "today": today.isoformat(),
        "count": len(recs),
        "sources": sources_ok,
        "jobs": recs,
    }
    save(OUT_JSON, payload)
    build_html(payload)
    S.log(f"\nKlart: {len(recs)} jobb i Shanghai ({sum(r['it'] for r in recs)} IT, {sum(r['swe'] for r in recs)} svenska bolag, "
          f"{sum(r['intl'] for r in recs)} internationell profil) → {OUT_HTML}")
    by = {}
    for r in recs:
        by[(r["en"], r["cn"])] = by.get((r["en"], r["cn"]), 0) + 1
    for k, v in sorted(by.items(), key=lambda x: -x[1]):
        S.log(f"   EN={k[0]:<9} CN={k[1]:<13} {v}")


if __name__ == "__main__":
    sys.exit(main())
