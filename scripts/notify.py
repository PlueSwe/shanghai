"""Mejlar en kort rapport efter varje körning av "Uppdatera jobb" – både när den går igenom och när den fallerar.

Anropas sist i .github/workflows/update.yml (if: always()). Uppgifterna kommer ur miljön, aldrig ur koden:
  SMTP_VARD (standard smtp.gmail.com), SMTP_PORT (standard 587), SMTP_ANV, SMTP_LOSEN,
  RAPPORT_FRAN (standard = SMTP_ANV), RAPPORT_TILL
– samma hemligheter som i butikspriser. Saknas de skrivs rapporten bara ut i loggen.
Stegens utfall kommer in som STEG_HAMTA, STEG_COMMIT, STEG_PUBLICERA (success/failure/cancelled/skipped).
"""
import json
import os
import re
import smtplib
import socket
import sys
import time
from email.message import EmailMessage
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STEG = [("STEG_HAMTA", "Hämta jobb"), ("STEG_COMMIT", "Committa data"), ("STEG_PUBLICERA", "Publicera på jobb.shade.se")]
SV = {"success": "OK", "failure": "MISSLYCKADES", "cancelled": "AVBRUTET", "skipped": "hoppades över", "": "kördes inte"}


def env(namn, standard=None):
    # En hemlighet som inte finns blir en TOM variabel i Actions – tom sträng ska betyda saknad.
    v = (os.environ.get(namn) or "").strip()
    return v or standard


def logglinjer(path):
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return [], ""
    rader = text.splitlines()
    nyckel = re.compile(r"Klart:|via Oderland|över SSH|gick inte att hämta|svarade inte|spärrar|tidsgräns|FEL|Traceback|Error|Svenska bolag totalt")
    return [r.strip() for r in rader if nyckel.search(r)][:25], "\n".join(rader[-15:])


def bygg():
    utfall = {k: env(k, "") for k, _ in STEG}
    ok = all(utfall[k] == "success" for k, _ in STEG)
    avbrutet = any(v == "cancelled" for v in utfall.values())
    try:
        d = json.loads((ROOT / "data" / "jobs.json").read_text(encoding="utf-8"))
        antal, uppd = d.get("count"), d.get("updated", "")
        jobs = d.get("jobs", [])
        intl = sum(1 for j in jobs if j.get("intl"))
        swe = sum(1 for j in jobs if j.get("swe"))
    except Exception:
        antal, uppd, intl, swe = None, "", 0, 0
    fore = env("ANTAL_FORE")
    start = env("START_TID")
    minuter = round((time.time() - int(start)) / 60) if start and start.isdigit() else None
    viktiga, svans = logglinjer(env("LOGGFIL", "run.log"))

    if ok:
        amne = f"Jobbsidan: klar – {antal} jobb" + (f" (förra körningen {fore})" if fore else "")
    else:
        fel = next((namn for k, namn in STEG if utfall[k] in ("failure", "cancelled")), "okänt steg")
        amne = f"Jobbsidan: {'AVBRUTEN' if avbrutet else 'MISSLYCKADES'} i steget '{fel}'"

    rader = [amne, ""]
    for k, namn in STEG:
        rader.append(f"  {namn}: {SV.get(utfall[k], utfall[k])}")
    rader.append("")
    if minuter is not None:
        rader.append(f"Körtid: {minuter} min")
    if antal is not None and not ok:
        rader.append(f"Sidan visar troligen fortfarande förra körningens data ({antal} jobb, från {uppd} Shanghaitid).")
    elif antal is not None:
        rader.append(f"På sidan: {antal} jobb (Internationell profil {intl}, Svenska bolag {swe}) – data från {uppd} Shanghaitid")
    if fore and antal is not None:
        rader.append(f"Förra körningen: {fore} jobb")
    if viktiga:
        rader += ["", "Ur loggen:"] + [f"  {r}" for r in viktiga]
    if not ok and svans:
        rader += ["", "Sista raderna i loggen:", svans]
    rader += ["", f"Körningen: {env('KORNING_URL', '')}", "Sidan: https://jobb.shade.se"]
    return amne, "\n".join(rader)


def skicka(amne, text):
    anv, losen, till = env("SMTP_ANV"), env("SMTP_LOSEN"), env("RAPPORT_TILL")
    saknas = [n for n, v in (("SMTP_ANV", anv), ("SMTP_LOSEN", losen), ("RAPPORT_TILL", till)) if not v]
    if saknas:
        print("Hoppar över mejlet – dessa hemligheter saknas i GitHub: " + ", ".join(saknas))
        return True
    vard, fran = env("SMTP_VARD", "smtp.gmail.com"), env("RAPPORT_FRAN") or anv
    try:
        port = int(env("SMTP_PORT", "587"))
    except ValueError:
        print(f"Hoppar över mejlet: SMTP_PORT är inte ett tal. 587 är det vanliga.")
        return False
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = amne, fran, till
    m.set_content(text)
    fel = None
    for forsok in range(1, 5):
        if forsok == 2:
            # "Network is unreachable" beror ofta på att servern saknar IPv6 – tvinga IPv4 från andra försöket
            _orig = socket.getaddrinfo
            socket.getaddrinfo = lambda h, p, fam=0, *a, **k: _orig(h, p, socket.AF_INET, *a, **k)
        try:
            # 465 är krypterad från start; 587 börjar öppet och lyfts med starttls()
            if port == 465:
                s = smtplib.SMTP_SSL(vard, port, timeout=60)
            else:
                s = smtplib.SMTP(vard, port, timeout=60)
                s.starttls()
            with s:
                s.login(anv, losen)
                s.send_message(m)
            break
        except smtplib.SMTPAuthenticationError as e:
            print(f"Mejlet kunde inte skickas – fel användarnamn/lösenord: {e!r}")
            return False
        except Exception as e:
            fel = e
            print(f"Försök {forsok}: mejlet gick inte iväg ({e!r})")
            if forsok < 4:
                time.sleep(20 * forsok)
    else:
        print(f"Mejlet kunde inte skickas: {fel!r}")
        return False
    print("Mejlet skickat.")
    return True


def main():
    amne, text = bygg()
    print(text)
    print()
    return 0 if skicka(amne, text) else 1


if __name__ == "__main__":
    sys.exit(main())
