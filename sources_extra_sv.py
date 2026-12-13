"""Swedcham China – medlemsföretagens jobbannonser (alla yrken)."""
import re
from datetime import datetime, timedelta, timezone
from bs4 import BeautifulSoup
from sources import get, log

def _ago(txt):
    m = re.search(r"(\d+|an?|one)\s+(minute|hour|day|week|month|year)s?\s+ago", txt or "", re.I)
    if not m:
        return ""
    n = 1 if m.group(1).lower() in ("a", "an", "one") else int(m.group(1))
    days = {"minute": 0, "hour": 0, "day": 1, "week": 7, "month": 30, "year": 365}[m.group(2).lower()] * n
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")

def swedcham_list(max_pages=5):
    out = []
    for page in range(max_pages):
        r = get(f"https://www.swedcham.cn/jobs?title=&page={page}", base_sleep=1.0)
        if not r or r.status_code != 200:
            break
        s = BeautifulSoup(r.text, "lxml")
        rows = s.select("div.row-right")
        for row in rows:
            a = row.select_one(".row-title a[href]")
            if not a:
                continue
            desc = row.select_one(".row-description")
            meta = desc.get_text(" ", strip=True) if desc else ""
            parts = [p.strip() for p in meta.split("|")]
            loc = parts[1] if len(parts) > 1 else ""
            if loc and not re.search(r"shanghai|上海|global|mainland|china|remote", loc, re.I):
                continue
            title = a.get_text(" ", strip=True)
            m = re.match(r"(.+?) is hiring (?:an? )?(.+)", title, re.I)
            company, t = (m.group(1), m.group(2)) if m else ("", title)
            out.append({"id": "swedcham-" + a["href"].rstrip("/").split("/")[-1], "title": t, "company": company or "Swedcham-medlem",
                        "location": loc or "Shanghai", "url": "https://www.swedcham.cn" + a["href"], "posted": _ago(parts[0]),
                        "source": "Swedcham", "_detail": ("swedcham", a["href"]), "_sv_hint": True})
        if not s.select_one('a[rel="next"]') or not rows:
            break
    log(f"  Swedcham: {len(out)}")
    return out

def swedcham_detail(href):
    r = get("https://www.swedcham.cn" + href, base_sleep=1.0)
    if not r or r.status_code != 200:
        return None
    s = BeautifulSoup(r.text, "lxml")
    body = s.select_one(".region-content") or s.select_one("article")
    text = body.get_text("\n", strip=True) if body else ""
    return {"description": text}
