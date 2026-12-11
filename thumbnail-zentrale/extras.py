"""Extras der Kommandobrücke: Logbuch, Serie (Streak), Monatsziel, Einnahmen-Buch, Erfolgs-Beweis,
Ideen-Funk, Kunden-Wetter und Antwortquoten der Vorlagen.

Alles läuft ohne KI-Dienst mit festen Regeln (0 €). Zahlen sind immer echte Werte aus deinen Daten
oder aus der YouTube-API, nie geschätzt, außer wo es ausdrücklich „Schätzung“ heißt (Monatsprognose).
"""
import base64
import calendar
import datetime as dt
import hashlib
import html
import io
import re
import traceback

import radar
import store

KLEIN_VORJAHR = 25000      # Kleinunternehmer-Grenze: Umsatz im Vorjahr (seit 2025)
KLEIN_LAUFEND = 100000     # und im laufenden Jahr
OFFEN = ("neu", "freigabe", "bereit", "in_gmail", "aenderung")
ANTWORT_STATUS = ("antwort", "probe", "kunde", "abo")
MESS_TAGE = 7


def heute():
    return dt.date.today()


def _d(t):
    try:
        return dt.date.fromisoformat(str(t)[:10])
    except ValueError:
        return None


def _dt(t):
    try:
        x = dt.datetime.fromisoformat(str(t))
        return x if x.tzinfo else x.astimezone()
    except ValueError:
        return None


# ======================= Fristen =======================
def frist(a, e):
    """Liefer-Frist eines Auftrags: Eingang + Lieferzeit (Einstellungen)."""
    if a.get("frist"):
        return _dt(a["frist"])
    start = _dt(a.get("eingang") or "")
    if not start:
        return None
    return start + dt.timedelta(hours=float(e.get("lieferzeit_stunden") or 24))


def faellige(s):
    """Offene Aufträge mit Frist, dringendste zuerst."""
    e = s["einstellungen"]
    jetzt = dt.datetime.now().astimezone()
    liste = []
    for a in s["auftraege"]:
        if a.get("status") not in OFFEN:
            continue
        f = frist(a, e)
        if not f:
            continue
        rest = (f - jetzt).total_seconds() / 3600
        liste.append({"id": a["id"], "kanal": a.get("kanal") or a.get("name") or a.get("email") or "Ohne Namen",
                      "thema": a.get("thema", ""), "paket": a.get("paket", ""), "status": a.get("status"),
                      "frist": f.isoformat(timespec="minutes"), "stunden": round(rest, 1),
                      "stufe": "alarm" if rest < 0 else "knapp" if rest < 6 else "ok"})
    liste.sort(key=lambda x: x["stunden"])
    return liste


# ======================= Serie (Streak) =======================
def serie(s, ziel):
    """Tage in Folge mit geschafftem Kontakt-Ziel. Pro Kalenderwoche zählt ein verpasster Tag als freier Tag."""
    tage = s.get("kontakte_tage") or {}
    ziel = max(1, int(ziel or 1))
    erster = min((_d(k) for k in tage if _d(k)), default=None)
    t = heute()
    folge, frei_wochen = 0, set()
    if int(tage.get(t.isoformat()) or 0) >= ziel:
        folge += 1
    d = t - dt.timedelta(days=1)
    for _ in range(400):
        if not erster or d < erster:
            break
        if int(tage.get(d.isoformat()) or 0) >= ziel:
            folge += 1
        else:
            woche = d.isocalendar()[:2]
            if woche in frei_wochen:
                break
            frei_wochen.add(woche)
        d -= dt.timedelta(days=1)
    montag = t - dt.timedelta(days=t.weekday())
    woche = []
    for i in range(7):
        x = montag + dt.timedelta(days=i)
        n = int(tage.get(x.isoformat()) or 0)
        st = "zukunft" if x > t else "ziel" if n >= ziel else "heute" if x == t else "verpasst"
        woche.append({"tag": x.isoformat(), "kurz": "MDMDFSS"[i], "anzahl": n, "status": st})
    verpasst = [w for w in woche if w["status"] == "verpasst"]
    if verpasst:  # der zuletzt verpasste Tag der Woche ist der freie Tag (wie oben beim Zählen)
        verpasst[-1]["status"] = "frei"
    return {"tage": folge, "woche": woche, "heute_geschafft": int(tage.get(t.isoformat()) or 0) >= ziel}


# ======================= Monatsziel =======================
def monatsziel(s, einnahmen_monat):
    e = s["einstellungen"]
    ziel = max(1.0, float(e.get("monatsziel") or 100))
    t = heute()
    tage_im_monat = calendar.monthrange(t.year, t.month)[1]
    prognose = round(einnahmen_monat / t.day * tage_im_monat, 2) if einnahmen_monat else 0
    return {"ziel": ziel, "ist": einnahmen_monat, "prozent": min(100, round(100 * einnahmen_monat / ziel)),
            "prognose": prognose, "tag": t.day, "tage": tage_im_monat}


# ======================= Logbuch (Morgen-Briefing) =======================
def logbuch(s, k):
    """Höchstens 4 Sätze. Feste Regeln statt KI: kostenlos, ohne Altersgrenze, immer gleich zuverlässig."""
    f = faellige(s)
    heute_ende = dt.datetime.combine(heute(), dt.time(23, 59)).astimezone()
    faellig_heute = [x for x in f if _dt(x["frist"]) and _dt(x["frist"]) <= heute_ende]
    alarm = [x for x in f if x["stufe"] == "alarm"]
    neu_funde = sum(1 for x in s.get("radar_funde", []) if x.get("status") == "neu"
                    and _dt(x.get("gefunden") or "") and _dt(x["gefunden"]) > dt.datetime.now().astimezone() - dt.timedelta(hours=24))
    nachfragen = int(k.get("leads_nachfassen") or 0)
    teile = [f"{len(faellig_heute)} {'Auftrag' if len(faellig_heute) == 1 else 'Aufträge'} fällig",
             f"{neu_funde} neue Radar-Funde", f"{nachfragen} {'Nachfrage' if nachfragen == 1 else 'Nachfragen'}"]
    saetze = ["Heute: " + ", ".join(teile[:-1]) + " und " + teile[-1] + "."]
    if alarm:
        wichtig = f"„{alarm[0]['kanal']}“ ist überfällig, liefere das zuerst."
    elif k.get("freigabe"):
        wichtig = f"{k['freigabe']} {'Auftrag wartet' if k['freigabe'] == 1 else 'Aufträge warten'} auf deine Freigabe."
    elif k.get("aenderungen"):
        wichtig = f"{k['aenderungen']} {'Kunde wartet' if k['aenderungen'] == 1 else 'Kunden warten'} auf eine Änderung."
    elif k.get("leads_antwort"):
        wichtig = f"{k['leads_antwort']} {'Creator hat' if k['leads_antwort'] == 1 else 'Creator haben'} geantwortet, schick die Gratis-Probe."
    elif k.get("ueberfaellig"):
        wichtig = f"{k['ueberfaellig']} {'Rechnung ist' if k['ueberfaellig'] == 1 else 'Rechnungen sind'} überfällig, freundlich erinnern."
    elif nachfragen:
        wichtig = "Die fälligen Nachfragen gehen in der Serie in ein paar Minuten."
    else:
        wichtig = f"Starte eine Serie, Tagesziel sind {k.get('kontakt_ziel') or 50} Kontakte."
    saetze.append("Wichtigstes zuerst: " + wichtig)
    st = serie(s, k.get("kontakt_ziel"))
    if st["tage"] >= 2:
        saetze.append(f"Deine Serie steht bei {st['tage']} Tagen, heute weitermachen.")
    if k.get("abos_faellig"):
        saetze.append(f"{k['abos_faellig']} {'Abo wird' if k['abos_faellig'] == 1 else 'Abos werden'} in den nächsten Tagen fällig.")
    return {"datum": heute().isoformat(), "saetze": saetze[:4]}


# ======================= Einnahmen-Buch =======================
def _kunde_name(s, email):
    k = next((x for x in s.get("kunden", []) if x.get("email") == (email or "").lower()), None)
    if k:
        return k.get("kanal") or k.get("name") or email
    return email or "–"


def einnahmen(s, jahr=None, monat=None):
    jahr = str(jahr or heute().year)
    praefix = jahr + (f"-{int(monat):02d}" if monat else "")
    zeilen = []
    for z in s.get("zahlungen", []):
        if not str(z.get("zeit", "")).startswith(praefix):
            continue
        zeilen.append({"datum": z["zeit"][:10], "kunde": _kunde_name(s, z.get("email")), "text": z.get("text", ""),
                       "betrag": round(float(z.get("betrag") or 0), 2), "zahlungsart": z.get("zahlungsart") or "Überweisung",
                       "kategorie": z.get("kategorie") or ""})
    zeilen.sort(key=lambda x: x["datum"])
    j = int(jahr)
    summe_jahr = lambda y: round(sum(float(z.get("betrag") or 0) for z in s.get("zahlungen", []) if str(z.get("zeit", "")).startswith(str(y))), 2)
    return {"jahr": jahr, "monat": int(monat) if monat else None, "zeilen": zeilen, "summe": round(sum(x["betrag"] for x in zeilen), 2),
            "vorjahr": summe_jahr(j - 1), "laufend": summe_jahr(j), "grenze_vorjahr": KLEIN_VORJAHR, "grenze_laufend": KLEIN_LAUFEND}


def einnahmen_csv(s, jahr=None, monat=None):
    import csv
    b = einnahmen(s, jahr, monat)
    puffer = io.StringIO()
    w = csv.writer(puffer, delimiter=";")
    w.writerow(["Datum", "Kunde", "Beschreibung", "Zahlungsart", "Betrag (EUR)"])
    for z in b["zeilen"]:
        w.writerow([z["datum"], z["kunde"], z["text"], z["zahlungsart"], f"{z['betrag']:.2f}".replace(".", ",")])
    w.writerow(["", "", "Summe", "", f"{b['summe']:.2f}".replace(".", ",")])
    return "﻿" + puffer.getvalue()


MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]


def _euro(x):
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def einnahmen_html(s, jahr=None, monat=None, drucken=False):
    b = einnahmen(s, jahr, monat)
    e = s["einstellungen"]
    zeitraum = (MONATE[b["monat"] - 1] + " " if b["monat"] else "Jahr ") + b["jahr"]
    zeilen = "".join(f"<tr><td>{html.escape(z['datum'][8:10] + '.' + z['datum'][5:7] + '.' + z['datum'][:4])}</td><td>{html.escape(z['kunde'])}</td>"
                     f"<td>{html.escape(z['text'])}</td><td>{html.escape(z['zahlungsart'])}</td><td class=z>{_euro(z['betrag'])}</td></tr>"
                     for z in b["zeilen"]) or "<tr><td colspan=5 class=leer>Keine Einnahmen in diesem Zeitraum.</td></tr>"
    knopf = "<button onclick='print()'>Drucken / als PDF speichern</button>" if drucken else ""
    return f"""<!doctype html><html lang=de><meta charset=utf-8><title>Einnahmen {html.escape(zeitraum)}</title>
<style>body{{font:13px/1.5 -apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:#111;margin:40px}}h1{{font-size:22px;margin:0}}
.sub{{color:#666;margin:2px 0 22px}}table{{width:100%;border-collapse:collapse}}th,td{{text-align:left;padding:7px 8px;border-bottom:1px solid #ddd}}
th{{font-size:11px;text-transform:uppercase;letter-spacing:.05em;color:#666}}.z{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
tfoot td{{font-weight:700;border-top:2px solid #111;border-bottom:0}}.leer{{color:#888;text-align:center;padding:24px}}
.note{{margin-top:26px;font-size:11.5px;color:#555}}button{{position:fixed;right:20px;top:20px;padding:8px 14px;border-radius:8px;border:1px solid #ccc;background:#fff;cursor:pointer}}
@media print{{button{{display:none}}body{{margin:18mm}}}}</style>
{knopf}<h1>Einnahmen · {html.escape(zeitraum)}</h1>
<p class=sub>{html.escape(e.get('absender_name') or e.get('dein_name') or '')} · erstellt am {heute().strftime('%d.%m.%Y')} mit der Thumbnail-Zentrale</p>
<table><thead><tr><th>Datum</th><th>Kunde</th><th>Beschreibung</th><th>Zahlungsart</th><th class=z>Betrag</th></tr></thead>
<tbody>{zeilen}</tbody><tfoot><tr><td colspan=4>Summe ({len(b['zeilen'])} Zahlungen)</td><td class=z>{_euro(b['summe'])}</td></tr></tfoot></table>
<p class=note>Umsatz {int(b['jahr']) - 1}: {_euro(b['vorjahr'])} von {_euro(KLEIN_VORJAHR)} · Umsatz {b['jahr']}: {_euro(b['laufend'])} von {_euro(KLEIN_LAUFEND)} (Kleinunternehmer-Grenzen).
Nur eine Übersicht deiner eingetragenen Zahlungen, keine Steuerberatung.</p></html>"""


# ======================= Erfolgs-Beweis =======================
VIDEO_ID = re.compile(r"(?:v=|youtu\.be/|/shorts/|/live/|/embed/)([\w-]{11})")


def video_id(url):
    url = (url or "").strip()
    if re.fullmatch(r"[\w-]{11}", url):
        return url
    m = VIDEO_ID.search(url)
    if not m:
        raise ValueError("Das ist kein YouTube-Video-Link. Beispiel: https://www.youtube.com/watch?v=abc123XYZ00")
    return m.group(1)


def erfolg(a):
    """Zusammenfassung der Messungen eines Auftrags (nur echte API-Werte)."""
    m = a.get("aufrufe") or []
    if not m:
        return None
    start, ende = m[0], m[-1]
    d0, d1 = _d(start["datum"]), _d(ende["datum"])
    return {"start": start["views"], "ende": ende["views"], "plus": ende["views"] - start["views"],
            "tage": (d1 - d0).days if d0 and d1 else 0, "messungen": len(m), "fertig": len(m) >= MESS_TAGE + 1 or ((d1 - d0).days if d0 and d1 else 0) >= MESS_TAGE}


def _messen(schluessel, ids):
    d = radar._api("videos", schluessel, part="statistics,snippet", id=",".join(ids))
    return {x["id"]: {"views": int(x.get("statistics", {}).get("viewCount") or 0), "titel": x.get("snippet", {}).get("title", "")}
            for x in d.get("items", [])}


def video_setzen(auftrag_id, url):
    """Video-Link zum gelieferten Thumbnail speichern und gleich die erste Messung machen (falls Schlüssel da)."""
    vid = video_id(url) if url else ""
    with store.aendern() as s:
        a = store.auftrag(s, auftrag_id)
        if not a:
            raise ValueError("Auftrag nicht gefunden.")
        if a.get("video_id") != vid:
            a["video_id"], a["video_url"], a["aufrufe"] = vid, (f"https://www.youtube.com/watch?v={vid}" if vid else ""), []
        schluessel = s["einstellungen"].get("youtube_schluessel")
    if vid and schluessel:
        erfolge_messen(nur=auftrag_id)
    return vid


def erfolge_messen(nur=None):
    """Einmal am Tag: Aufrufe aller Videos in der 7-Tage-Messung abfragen (1 Einheit pro 50 Videos)."""
    s = store.lesen()
    schluessel = s["einstellungen"].get("youtube_schluessel")
    if not schluessel:
        return 0
    t = heute().isoformat()
    offen = []
    for a in s["auftraege"]:
        if not a.get("video_id") or (nur and a["id"] != nur):
            continue
        m = a.get("aufrufe") or []
        if m and m[-1]["datum"] == t:
            continue
        if m and (_d(t) - _d(m[0]["datum"])).days > MESS_TAGE:
            continue
        offen.append(a)
    if not offen:
        return 0
    werte = {}
    for i in range(0, len(offen), 50):
        werte.update(_messen(schluessel, [a["video_id"] for a in offen[i:i + 50]]))
    with store.aendern() as s2:
        for a in offen:
            w = werte.get(a["video_id"])
            x = store.auftrag(s2, a["id"])
            if not w or not x:
                continue
            x.setdefault("aufrufe", []).append({"datum": t, "views": w["views"], "zeit": store.jetzt()})
            if w["titel"]:
                x["video_titel"] = w["titel"]
            er = erfolg(x)
            if er and er["fertig"] and not x.get("erfolg_gemeldet"):
                x["erfolg_gemeldet"] = True
                store.ereignis(s2, f"Erfolgs-Beweis fertig: {x.get('kanal') or x.get('email')} +{er['plus']:,} Aufrufe in {er['tage']} Tagen".replace(",", "."), x["id"])
    return len(offen)


def im_hintergrund():
    """Für den Zeitplan. Fehler (z. B. Kontingent leer) bremsen den Rest nicht aus."""
    try:
        erfolge_messen()
    except Exception:
        traceback.print_exc()


def _bild_klein(pfad, groesse=(480, 270), qualitaet=72):
    """Thumbnail für die Website verkleinern (JPEG, 480 px breit), als data-URL."""
    from PIL import Image
    with Image.open(pfad) as im:
        im = im.convert("RGB")
        im.thumbnail(groesse)
        puffer = io.BytesIO()
        im.save(puffer, "JPEG", quality=qualitaet, optimize=True, progressive=True)
    return "data:image/jpeg;base64," + base64.b64encode(puffer.getvalue()).decode("ascii")


def fallstudie_anlegen(auftrag_id, variante, erlaubt, bild_pfad):
    if not erlaubt:
        raise ValueError("Bitte erst bestätigen, dass der Kunde erlaubt hat, das zu zeigen.")
    with store.aendern() as s:
        a = store.auftrag(s, auftrag_id)
        er = erfolg(a or {})
        if not er or er["messungen"] < 2:
            raise ValueError("Es gibt noch keine zwei Messungen. Die Zentrale misst einmal am Tag, 7 Tage lang.")
        liste = s.setdefault("fallstudien", [])
        liste[:] = [f for f in liste if f["auftrag"] != auftrag_id]
        liste.insert(0, {"id": store.neue_id(), "auftrag": auftrag_id, "kanal": a.get("kanal") or a.get("name") or "",
                         "thema": a.get("video_titel") or a.get("thema") or "", "plus": er["plus"], "tage": er["tage"],
                         "variante": variante, "bild": _bild_klein(bild_pfad) if bild_pfad else "", "erlaubt": True,
                         "online": False, "angelegt": store.jetzt()})
        store.ereignis(s, f"Fallstudie angelegt: {a.get('kanal') or a.get('email')}", auftrag_id)


def cases_fuer_website(s):
    return [{"kanal": f["kanal"], "thema": f["thema"], "plus": f["plus"], "tage": f["tage"], "bild": f.get("bild", "")}
            for f in s.get("fallstudien", []) if f.get("erlaubt")][:6]


# ======================= Galerie (echte Kundenarbeiten, nur mit Erlaubnis) =======================
GALERIE_MAX = 8


def galerie_anlegen(auftrag_id, variante, erlaubt, bild_pfad):
    if not erlaubt:
        raise ValueError("Bitte erst abhaken, dass der Kunde erlaubt hat, das Thumbnail zu zeigen.")
    if not bild_pfad:
        raise ValueError("Zu dieser Variante gibt es noch kein fertiges Bild.")
    bild = _bild_klein(bild_pfad, (960, 540), 80)
    with store.aendern() as s:
        a = store.auftrag(s, auftrag_id)
        if not a:
            raise ValueError("Auftrag nicht gefunden.")
        liste = s.setdefault("galerie", [])
        liste[:] = [g for g in liste if g["auftrag"] != auftrag_id]
        liste.insert(0, {"id": store.neue_id(), "auftrag": auftrag_id, "kanal": a.get("kanal") or a.get("name") or "",
                         "titel": a.get("video_titel") or a.get("thema") or "", "nische": a.get("stil") or "",
                         "variante": variante, "bild": bild, "erlaubt": True, "online": False, "angelegt": store.jetzt()})
        del liste[GALERIE_MAX * 2:]
        store.ereignis(s, f"In die Galerie gelegt: {a.get('kanal') or a.get('email')}. Unter Plan → Galerie kommt es auf die Website.", auftrag_id)


def works_fuer_website(s):
    return [{"bild": g["bild"], "titel": g.get("titel", ""), "kanal": g.get("kanal", ""), "nische": g.get("nische", "")}
            for g in s.get("galerie", []) if g.get("erlaubt") and g.get("bild")][:GALERIE_MAX]


def _zeit(t):
    try:
        z = dt.datetime.fromisoformat(str(t).replace("Z", "+00:00"))
        return z if z.tzinfo else z.replace(tzinfo=dt.timezone.utc)
    except (TypeError, ValueError):
        return None


def stats_fuer_website(s):
    """Echte Zahlen für die Vertrauens-Leiste der Website (erscheint dort erst ab 10 Lieferungen)."""
    geliefert = [a for a in s.get("auftraege", []) if a.get("geliefert")]
    stunden = []
    for a in geliefert:
        von, bis = _zeit(a.get("eingang")), _zeit(a.get("geliefert"))
        if von and bis and 0 < (bis - von).total_seconds() < 14 * 86400:
            stunden.append((bis - von).total_seconds() / 3600)
    return {"geliefert": len(geliefert), "lieferzeit_h": round(sum(stunden) / len(stunden), 1) if stunden else 0}


# ======================= Empfehlungen (eigener Link, Gratis-Thumbnail, höchstens 3) =======================
EMPFEHLUNG_MAX = 3


def ref_code(email):
    """Fester Code pro Kunde, damit derselbe Link immer gilt (kein Speichern nötig)."""
    email = (email or "").strip().lower()
    return hashlib.sha1(("thumbforge:" + email).encode()).hexdigest()[:6] if email else ""


def empfehlungslink(s, email):
    code = ref_code(email)
    url = (s["einstellungen"].get("website_url") or "").rstrip("/")
    return f"{url}/?ref={code}" if code and url else ""


def empfehlung_buchen(s, a):
    """Bei jeder neuen Bestellung: Kam sie über einen Empfehlungs-Link, bekommt der Werber ein Gratis-Thumbnail
    gut (höchstens 3 Neukunden). Hat der Besteller selbst eins gut, wird dieses Einzel-Thumbnail gratis."""
    email = a.get("email") or ""
    code = (a.get("ref") or "").lower()
    name = a.get("kanal") or a.get("name") or email
    if code and email:
        werber = next((k for k in s.get("kunden", []) if k.get("email") and k["email"] != email and ref_code(k["email"]) == code), None)
        if werber:
            liste = werber.setdefault("empfehlungen", [])
            wer = werber.get("kanal") or werber.get("name") or werber["email"]
            neukunde = sum(1 for x in s.get("auftraege", []) if x.get("email") == email) <= 1
            if not neukunde or email in [x.get("email") for x in liste]:
                store.ereignis(s, f"{name} kam über den Empfehlungs-Link von {wer}, ist aber kein Neukunde. Kein Bonus.", a["id"])
            elif len(liste) >= EMPFEHLUNG_MAX:
                store.ereignis(s, f"{name} kam über {wer}. {wer} hat schon {EMPFEHLUNG_MAX} Empfehlungen, also kein weiterer Bonus.", a["id"])
            else:
                liste.append({"email": email, "kanal": a.get("kanal", ""), "datum": store.jetzt()})
                werber["gratis_offen"] = int(werber.get("gratis_offen") or 0) + 1
                a["empfohlen_von"] = werber["email"]
                store.ereignis(s, f"Empfehlung: {name} kam über {wer}. {wer} bekommt dafür das nächste Thumbnail gratis "
                                  f"({len(liste)} von {EMPFEHLUNG_MAX}).", a["id"])
    k = next((k for k in s.get("kunden", []) if email and k.get("email") == email), None)
    if k and int(k.get("gratis_offen") or 0) > 0 and a.get("paket") == "Einzel-Thumbnail":
        k["gratis_offen"] = int(k["gratis_offen"]) - 1
        a["gratis_empfehlung"] = True
        store.ereignis(s, f"{name}: Dieses Thumbnail ist gratis (Dankeschön für eine Empfehlung). Es gibt keine Rechnung.", a["id"])


# ======================= Antworten auf die Liefer-Mail =======================
GALERIE_JA_RE = re.compile(r"(galerie|gallery)\s*[:=\-]?\s*(ja|yes|ok|okay|gerne|klar|sure)\b|"
                           r"darfst\s+(du\s+)?(es|das|ihn|sie|die)\s+(gerne\s+|ruhig\s+)?(zeigen|posten|nutzen)", re.I)
ZUFRIEDEN_RE = re.compile(r"^\W*(passt|perfekt|super|top|mega|klasse|geil|stark|nice|cool|sieht\s+(echt\s+|richtig\s+|sehr\s+)?"
                          r"(gut|super|top|mega|klasse)\s+aus|gefällt\s+mir|danke|vielen\s+dank|dankeschön|ok|okay|alles\s+gut|"
                          r"thanks|thank\s+you|perfect|looks\s+(great|good)|great|love\s+it)\b", re.I)
AENDERUNG_RE = re.compile(r"\b(aber|nur\s+noch|ändern|änder|anders|größer|grösser|kleiner|statt|könntest|kannst\s+du|"
                          r"farbe|schrift|text|bild|nochmal|noch\s+mal|change|could\s+you|can\s+you|but|instead|bigger|smaller)\b", re.I)


def galerie_erlaubt(text):
    return bool(GALERIE_JA_RE.search(text or ""))


def ist_zufrieden(text):
    """Kurze Freigabe wie „Passt, danke!“: kein Änderungswunsch, die KI soll nichts umbauen."""
    t = GALERIE_JA_RE.sub(" ", text or "").strip(" \n.,!-")
    if not t:
        return galerie_erlaubt(text)
    return len(t) <= 160 and bool(ZUFRIEDEN_RE.search(t)) and not AENDERUNG_RE.search(t)


# ======================= Ideen-Funk =======================
KATEGORIEN = [
    ("Thumbnails & Design", r"thumbnail|design|farbe|schrift|canva|bild|logo|banner|gesicht|emoji|vorlage"),
    ("Kunden & Akquise", r"kunde|creator|youtuber|dm|nachricht|insta|tiktok|kontakt|radar|akquise|abo|anschreiben|probe"),
    ("Website", r"website|webseite|seite|landing|preis|faq|galerie"),
    ("Zentrale", r"zentrale|app|knopf|button|funktion|dashboard|automat"),
    ("YouTube-Kanal", r"video|short|kanal|upload|youtube|clip"),
    ("Geld", r"geld|euro|€|rechnung|zahlung|einnahme|ausgabe|steuer|finanzamt|gewerbe"),
]


def kategorie(text):
    t = (text or "").lower()
    for name, muster in KATEGORIEN:
        if re.search(muster, t):
            return name
    return "Sonstiges"


# ======================= Kunden-Wetter & Pflege =======================
def kunden_wetter(s):
    """email -> {'wetter': '☀️'|'⛅'|'🌧️', 'grund', 'tage'}"""
    jetzt = heute()
    out = {}
    for k in s.get("kunden", []):
        email = k.get("email", "")
        auf = [a for a in s["auftraege"] if a.get("email") == email]
        letzte = max((_d(a.get("eingang") or "") for a in auf if _d(a.get("eingang") or "")), default=None)
        tage = (jetzt - letzte).days if letzte else None
        ueberfaellig = any(r.get("email") == email and not r.get("bezahlt") and not r.get("storniert") and r.get("faellig", "9") < jetzt.isoformat()
                           for r in s.get("rechnungen", []))
        korrektur = any(a.get("status") == "aenderung" for a in auf)
        if ueberfaellig or korrektur:
            w, grund = "🌧️", "Rechnung überfällig" if ueberfaellig else "Korrektur offen"
        elif tage is None or tage >= 20:
            w, grund = "⛅", "noch keine Bestellung" if tage is None else f"seit {tage} Tagen nichts bestellt"
        else:
            w, grund = "☀️", "zufrieden, zahlt pünktlich" if not any(r.get("email") == email and not r.get("bezahlt") and not r.get("storniert") for r in s.get("rechnungen", [])) else "läuft"
        out[email] = {"wetter": w, "grund": grund, "tage": tage}
    return out


def pflege_faellig(s, wetter=None):
    """Abo-Kunden, die 20 Tage nichts bestellt haben: freundlicher Nachfass-Entwurf (wird nie automatisch gesendet)."""
    wetter = wetter or kunden_wetter(s)
    e = s["einstellungen"]
    jetzt = heute()
    out = []
    for k in s.get("kunden", []):
        if k.get("abo_status") != "aktiv":
            continue
        w = wetter.get(k.get("email"), {})
        tage = w.get("tage")
        if tage is None:
            seit = _d(k.get("abo_seit") or k.get("angelegt") or "")
            tage = (jetzt - seit).days if seit else None
        if tage is None or tage < 20:
            continue
        gepflegt = _d(k.get("gepflegt") or "")
        if gepflegt and (jetzt - gepflegt).days < 20:
            continue
        vorname = (k.get("name") or "").split(" ")[0] or (k.get("kanal") or "")
        text = (e.get("kunden_pflege_text") or "").replace("{vorname}", vorname).replace("{kanal}", k.get("kanal") or "") \
            .replace("{dein_name}", e.get("dein_name") or "").replace("{tage}", str(tage))
        out.append({"email": k["email"], "kanal": k.get("kanal") or k.get("name") or k["email"], "tage": tage,
                    "betreff": "Kurze Frage zu deinem nächsten Video", "text": text})
    return out


# ======================= Vorlagen: Antwortquote =======================
VORLAGEN_KONTAKT = ("kontakt_email_en", "kontakt_dm_de", "kontakt_dm_en", "kontakt_nachfass_email", "kontakt_nachfass_dm_de",
                    "kontakt_nachfass_dm_en", "akquise_text", "nachfass_text")


def vorlage_von(l, nachfassen=False):
    """Welche Vorlage für diesen Kontakt benutzt wurde (gespeichert oder aus den Daten abgeleitet)."""
    if l.get("vorlage_nachfass" if nachfassen else "vorlage"):
        return l["vorlage_nachfass" if nachfassen else "vorlage"]
    k = l.get("nachfass" if nachfassen else "kontakt") or {}
    if k.get("art") == "email":
        return "kontakt_nachfass_email" if nachfassen else "kontakt_email_en"
    if k.get("art") == "dm":
        sp = k.get("sprache") or "de"
        return f"kontakt_nachfass_dm_{sp}" if nachfassen else f"kontakt_dm_{sp}"
    return "nachfass_text" if nachfassen else "akquise_text"


def vorlagen_quoten(s):
    out = {v: {"gesendet": 0, "antworten": 0, "quote": None} for v in VORLAGEN_KONTAKT}
    for l in s.get("leads", []):
        geantwortet = l.get("status") in ANTWORT_STATUS or bool(l.get("antwort_am"))
        if l.get("kontaktiert") or l.get("status") in ("gesendet", "nachgefasst") + ANTWORT_STATUS + ("kein_interesse",):
            v = vorlage_von(l)
            if v in out:
                out[v]["gesendet"] += 1
                out[v]["antworten"] += 1 if geantwortet and not l.get("nachgefasst_am") else 0
        if l.get("nachgefasst_am"):
            v = vorlage_von(l, True)
            if v in out:
                out[v]["gesendet"] += 1
                out[v]["antworten"] += 1 if geantwortet else 0
    for v in out.values():
        if v["gesendet"]:
            v["quote"] = round(100 * v["antworten"] / v["gesendet"])
    return out


# ======================= Paket für die Übersicht =======================
def bruecke(s, k):
    e = s["einstellungen"]
    wetter = kunden_wetter(s)
    erfolge = []
    for a in s["auftraege"]:
        if a.get("video_id"):
            er = erfolg(a)
            erfolge.append({"auftrag": a["id"], "kanal": a.get("kanal") or a.get("email"), "video_id": a["video_id"],
                            "titel": a.get("video_titel", ""), "aufrufe": a.get("aufrufe") or [], "erfolg": er,
                            "fallstudie": any(f["auftrag"] == a["id"] for f in s.get("fallstudien", []))})
    return {
        "logbuch": logbuch(s, k), "faellige": faellige(s)[:12], "serie": serie(s, k.get("kontakt_ziel")),
        "monatsziel": monatsziel(s, k.get("einnahmen_monat") or 0), "einnahmen": einnahmen(s),
        "wetter": wetter, "pflege": pflege_faellig(s, wetter), "erfolge": erfolge,
        "fallstudien": [dict(f, bild=bool(f.get("bild"))) for f in s.get("fallstudien", [])],
        "galerie": [dict(g, bild=bool(g.get("bild"))) for g in s.get("galerie", [])],
        "website_stats": stats_fuer_website(s),
        "ideen": s.get("ideen", [])[:200], "quoten": vorlagen_quoten(s),
        "radar_naechster": _naechster_scan(s),
        "geliefert_gesamt": sum(1 for a in s["auftraege"] if a.get("geliefert")),
        "animationen": e.get("animationen") or "voll", "sounds": bool(e.get("sounds")),
    }


def _naechster_scan(s):
    e = s["einstellungen"]
    if not (e.get("radar_aktiv") and e.get("youtube_schluessel")):
        return ""
    letzter = _dt((s.get("radar") or {}).get("letzter_lauf") or "")
    if not letzter:
        return store.jetzt()
    # Der Zeitplan prüft alle paar Minuten; das Radar läuft, sobald 55 Minuten seit dem letzten Lauf vorbei sind.
    return (letzter + dt.timedelta(minutes=55 + int(e.get("pruefen_minuten") or 5))).isoformat(timespec="seconds")
