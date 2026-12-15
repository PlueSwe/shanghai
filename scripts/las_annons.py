"""Läser hela annonstexten för en eller flera jobbannonser och skriver ut den – används av arbetsflödet "Läs annons".

    python scripts/las_annons.py URL [URL ...]

Fungerar för arbetsgivarsidor med schema.org JobPosting, Phenom (t.ex. careers.roche.com), Workday, LinkedIn
och vanliga HTML-sidor. Varje annons klassas också (engelska, kinesiska, svenska, internationell profil).
Resultatet skrivs i loggen och, i GitHub Actions, i körningens sammanfattning.
"""
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bs4 import BeautifulSoup  # noqa: E402

import classify as C  # noqa: E402
import sources as S  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36", "Accept-Language": "en-US,en;q=0.9"}


def _phenom(html):
    """Phenom-sidor bär annonsen i phApp.ddo = {...};"""
    m = re.search(r"phApp\.ddo\s*=\s*(\{.*?\});\s*phApp\.", html, re.S)
    if not m:
        return None
    try:
        ddo = json.loads(m.group(1))
    except ValueError:
        return None
    job = ((ddo.get("jobDetail") or {}).get("data") or {}).get("job") or {}
    if not job.get("description"):
        return None
    return {"title": job.get("title", ""), "location": job.get("cityStateCountry") or job.get("location", ""),
            "posted_date": (job.get("postedDate") or job.get("dateCreated") or "")[:10],
            "description": S.html_to_text(job.get("description", "") + " " + job.get("qualifications", "")
                                          + " " + job.get("responsibilities", ""))}


def _workday_api(url):
    m = re.match(r"https://([^/]+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([^/]+)/(job/.+)", url)
    if not m:
        return None
    host, site, path = m.groups()
    tenant = host.split(".")[0]
    return f"https://{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/{path}"


def las(url):
    api = _workday_api(url)
    if api:
        d = S.DETAIL_FUNCS["workday"](api)
        if d and d.get("description"):
            return d
    m = re.search(r"linkedin\.com/jobs/view/(?:[^/]*-)?(\d+)", url)
    if m:
        d = S.DETAIL_FUNCS["linkedin"](m.group(1))
        if d and d.get("description"):
            return d
    r = S.get(url, headers=UA, base_sleep=0.8, retries=3)
    if not r or r.status_code != 200:
        return {"error": f"sidan svarade {r.status_code if r else 'inte'}"}
    d = _phenom(r.text)
    if d:
        return d
    soup = BeautifulSoup(r.text, "lxml")
    for sc in soup.select('script[type="application/ld+json"]'):
        try:
            x = json.loads(sc.string or "", strict=False)
        except ValueError:
            continue
        for y in (x if isinstance(x, list) else x.get("@graph", [x]) if isinstance(x, dict) else []):
            if isinstance(y, dict) and y.get("@type") == "JobPosting":
                loc = y.get("jobLocation") or {}
                loc = loc[0] if isinstance(loc, list) and loc else loc
                addr = (loc.get("address") or {}) if isinstance(loc, dict) else {}
                return {"title": S.html_to_text(y.get("title", "")),
                        "location": ", ".join(str(addr.get(k, "")) for k in ("addressLocality", "addressCountry")
                                              if addr.get(k)),
                        "posted_date": (y.get("datePosted") or "")[:10],
                        "description": S.html_to_text(y.get("description", ""))}
    main = soup.select_one("main") or soup.body
    for junk in (main.select("script, style, nav, header, footer") if main else []):
        junk.decompose()
    t = soup.title.get_text(strip=True) if soup.title else ""
    return {"title": t, "description": S.html_to_text(str(main))[:12000] if main else ""}


def rapport(url, d):
    if d.get("error"):
        return f"## {url}\n\nKunde inte läsas: {d['error']}\n"
    desc = d.get("description") or ""
    lang = C.language_profile(d.get("title", ""), desc)
    sv, sv_ev = C.swedish_profile(desc)
    intl, intl_ev = C.intl_profile(desc)
    rader = [f"## {d.get('title') or url}", "", url, ""]
    for k, v in (("Ort", d.get("location")), ("Publicerad", d.get("posted_date"))):
        if v:
            rader.append(f"- {k}: {v}")
    rader += [f"- Engelska: {lang['en']} – {lang.get('en_ev', '')}",
              f"- Kinesiska: {lang['cn']} – {lang.get('cn_ev', '')}",
              f"- Svenska: {sv or 'nämns inte'} {('– ' + sv_ev) if sv_ev else ''}",
              f"- Internationell profil: {'ja – ' + intl_ev if intl else 'nej'}",
              "", "### Annonstext", "", desc or "(ingen text hittades)", ""]
    return "\n".join(rader)


def main(urls):
    urls = [u for x in urls for u in re.split(r"[\s,]+", x) if u.startswith("http")]
    if not urls:
        print("Ange minst en länk.")
        return 1
    ut = []
    for u in urls:
        try:
            d = las(u)
        except Exception as e:  # en trasig sida ska inte stoppa resten
            d = {"error": repr(e)}
        ut.append(rapport(u, d))
        print(ut[-1])
        print("=" * 80)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("\n\n".join(ut))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
