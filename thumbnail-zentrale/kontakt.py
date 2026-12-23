"""Kontakt-Station: aus Radar-Funden und Leads werden persönliche Nachrichten, die DU abschickst.

Regeln (fest eingebaut):
- DACH (DE/AT/CH) oder deutschsprachig ohne Land: nie E-Mail. Werbung per E-Mail ohne Einwilligung ist dort verboten
  (§ 7 Abs. 2 Nr. 2 UWG). Achtung: Das OLG Hamm (18 U 154/22) zählt auch Werbe-Nachrichten über soziale Netzwerke dazu.
  Eine kalte Werbe-DM ist also ebenfalls ein Risiko. Sicher ist: antworten, wenn jemand zuerst geschrieben hat.
- E-Mail nur an Kanäle aus USA, Kanada, Australien, und nur an eine Adresse, die der Creator selbst öffentlich angibt.
  Jede Mail hat eine Abmelde-Zeile und deine Postanschrift (US-Gesetz CAN-SPAM).
- Großbritannien: Werbe-Mails an Einzelpersonen brauchen dort eine Einwilligung (PECR), deshalb auch nur Direktnachricht.
- Die App sendet nichts. Sie öffnet Gmail mit fertigem Text oder kopiert die DM; du klickst selbst auf Senden
  und dann in der App auf „Gesendet ✓“.
- Pro Tag höchstens so viele Kontakte wie eingestellt (Standard 50). Genau eine Nachfrage nach ein paar Tagen.
"""
import datetime as dt
import re
import urllib.parse

import akquise
import extras
import radar
import store

KONTAKTIERT = ("gesendet", "nachgefasst", "antwort", "probe", "kunde", "abo", "kein_interesse")
WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
OPT_OUT = "Not interested? Just reply 'no' and I won't contact you again."
DM_REIHENFOLGE = ["instagram", "tiktok", "x", "twitch", "discord", "linktree"]
DM_NAMEN = {"instagram": "Instagram", "tiktok": "TikTok", "x": "X", "twitch": "Twitch", "discord": "Discord",
            "linktree": "Link-Seite", "youtube": "YouTube-Kanal"}

PREIS = re.compile(r"(\d+[.,]?\d*\s?(€|\$|euro|eur|usd|dollar))|([€$]\s?\d)", re.I)
VERSPRECHEN = re.compile(r"garantier|guarantee|\b(mehr|more|doppelt|double)\s+(views|aufrufe|klicks|clicks|abos|subs)\b|\bviral\b", re.I)
PLATZHALTER = re.compile(r"\{[^}]*\}|\[[^\]]*\]|\bXX+\b|<[^>]+>|TODO", re.I)


def heute():
    return dt.date.today().isoformat()


def _vorname(l):
    n = (l.get("ansprechpartner") or "").strip()
    return n.split(" ")[0] if n else ""


# ======================= Weg: E-Mail oder DM =======================
def weg_fuer(l):
    """('email' | 'dm', Begründung)."""
    land = (l.get("land") or "").upper()
    sprache = (l.get("sprache") or "").lower()
    if land in radar.DACH:
        return "dm", "DACH-Kanal: keine E-Mail-Werbung. Auch eine kalte Werbe-DM kann abgemahnt werden (OLG Hamm, 18 U 154/22). Sicher bist du, wenn der Creator zuerst schreibt."
    if not land and sprache != "en":
        return "dm", "Land unbekannt und (vermutlich) deutschsprachig: keine E-Mail. Auch bei DMs gilt: sicher nur, wenn der Creator zuerst schreibt."
    if land == "GB":
        return "dm", "Großbritannien: Werbe-Mails an Einzelpersonen brauchen eine Einwilligung, deshalb Direktnachricht."
    if land in radar.EMAIL_LAENDER or (not land and sprache == "en"):
        if land not in radar.EMAIL_LAENDER:
            return "dm", "Land unbekannt: ohne klares US/CA/AU-Land keine Werbe-Mail, deshalb Direktnachricht."
        if l.get("email"):
            return "email", f"{land}: öffentliche Geschäftsadresse vorhanden, Mail-Entwurf mit Abmelde-Zeile erlaubt."
        return "dm", f"{land}: keine öffentliche E-Mail-Adresse angegeben, deshalb Direktnachricht."
    return "dm", "Für dieses Land schlägt die App keine Werbe-Mails vor, nur Direktnachricht."


def dm_ziel(l):
    """Wohin die Direktnachricht geht: {'art', 'name', 'url'}."""
    wege = {w["art"]: w["url"] for w in (l.get("kontaktwege") or [])}
    for art in DM_REIHENFOLGE:
        if wege.get(art):
            return {"art": art, "name": DM_NAMEN[art], "url": wege[art]}
    return {"art": "youtube", "name": DM_NAMEN["youtube"], "url": (l.get("link") or "").rstrip("/") + ("/about" if l.get("link") else ""),
            "hinweis": "Kein DM-Weg in der Kanalbeschreibung. Schau auf der Kanalseite unter „Mehr“, ob dort Instagram oder TikTok verlinkt ist."}


# ======================= Texte =======================
def dm_sprache(l):
    sp, land = (l.get("sprache") or "").lower(), (l.get("land") or "").upper()
    if sp in ("de", "en"):
        return sp
    return "de" if (land in radar.DACH or not land) else "en"


def idee_fuer(titel, sprache):
    """Eine konkrete Verbesserungsidee, passend zum Videotitel."""
    titel = titel or ""
    zahl = re.search(r"[$€]?\d[\d.,]*\s?(€|\$|%|k\b|kg|tage|tagen|days|stunden|hours|minuten|minutes|min\b|wochen|weeks|jahre|years|monate|months|euro|dollar)?", titel, re.I)
    worte = len(titel.split())
    if sprache == "de":
        if zahl:
            return f"die {zahl.group(0).strip()} riesig ins Bild setzen, damit man sie sofort sieht"
        if worte >= 8:
            return "Text im Bild auf 3 Wörter kürzen, dann liest man ihn auch auf dem Handy"
        return "großes Gesicht mit klarer Reaktion plus ein einziger Gegenstand"
    if zahl:
        return f"make the {zahl.group(0).strip()} huge so it's the first thing people see"
    if worte >= 8:
        return "cut the text to 3 words so it still reads on a phone"
    return "a big close-up face with a clear reaction plus one single object"


def _kurz(t, n=60):
    t = (t or "").strip()
    return t if len(t) <= n else t[:n - 1].rsplit(" ", 1)[0] + "…"


def _betreffe(e):
    return [b.strip() for b in str(e.get("kontakt_betreffe") or "").splitlines() if b.strip()] or ["Quick thumbnail idea for \"{video}\""]


def _fuellen(vorlage, werte):
    try:
        return vorlage.format(**werte)
    except (KeyError, IndexError, ValueError):
        return vorlage


def adresse(e):
    teile = [x for x in (e.get("absender_name") or e.get("dein_name"), e.get("absender_strasse"), e.get("absender_ort")) if x]
    return ", ".join(teile) + (", Germany" if e.get("absender_ort") else "") if e.get("absender_strasse") else ""


def text_bauen(s, l, nachfassen=False):
    """{'art', 'betreff', 'text', 'betreff_vorlage'} für einen Lead."""
    e = s["einstellungen"]
    art, _ = weg_fuer(l)
    sprache = dm_sprache(l) if art == "dm" else "en"
    video = _kurz(l.get("videotitel") or "")
    werte = {"name": _vorname(l) or l.get("kanal", ""), "kanal": l.get("kanal", ""), "video": video,
             "idee": idee_fuer(l.get("videotitel"), sprache), "dein_name": e.get("dein_name", ""),
             "website": e.get("website_url", ""), "adresse": adresse(e), "opt_out": OPT_OUT}
    if art == "email":
        schluessel = "kontakt_nachfass_email" if nachfassen else "kontakt_email_en"
        text = _fuellen(e.get(schluessel) or "", werte)
        if nachfassen:
            vorher = (l.get("kontakt") or {}).get("betreff") or "Thumbnail idea"
            betreff, b_vorlage = ("Re: " + vorher) if not vorher.lower().startswith("re:") else vorher, (l.get("kontakt") or {}).get("betreff_vorlage", "")
        else:
            liste = _betreffe(e)
            # Betreffzeilen reihum verwenden, damit die Auswertung später die beste findet
            nr = sum(1 for x in s.get("leads", []) if (x.get("kontakt") or {}).get("art") == "email" and x.get("kontaktiert"))
            b_vorlage = liste[nr % len(liste)]
            betreff = _fuellen(b_vorlage, werte)
        return {"art": "email", "sprache": "en", "betreff": betreff, "betreff_vorlage": b_vorlage, "text": text.strip()}
    schluessel = ("kontakt_nachfass_dm_de" if sprache == "de" else "kontakt_nachfass_dm_en") if nachfassen else \
                 ("kontakt_dm_de" if sprache == "de" else "kontakt_dm_en")
    text = _fuellen(e.get(schluessel) or "", werte).strip()
    if not video:
        text = ohne_video(text)
    return {"art": "dm", "sprache": sprache, "betreff": "", "betreff_vorlage": "", "text": text}


OHNE_VIDEO = [  # ohne bekannten Videotitel: keine leeren „“, sondern über den Kanal reden
    ("dein Video „“ hat mir richtig gefallen!", "ich hab mir gerade deinen Kanal angeschaut, gefällt mir richtig!"),
    ("Idee fürs Thumbnail:", "Idee fürs nächste Thumbnail:"),
    ("würd dir das eine gratis neu bauen", "würd dir eins gratis bauen"),
    ("really liked \"\"!", "just checked out your channel, really like it!"),
    ("Idea for the thumbnail:", "Idea for your next thumbnail:"),
    ("would redo this one for free", "would make you one for free"),
]


def ohne_video(text):
    for a, b in OHNE_VIDEO:
        text = text.replace(a, b)
    return text.replace(" „“", "").replace("„“", "")


def _worte(text, ohne=()):
    zeilen = [z for z in text.splitlines() if z.strip() and not any(o and o in z for o in ohne)]
    return len(" ".join(zeilen).split())


def pruefen(s, l, k):
    """Liste von Problemen. Leer = darf raus."""
    e = s["einstellungen"]
    text, art = k.get("text") or "", k.get("art")
    fehler = []
    if radar.gesperrt(s, l.get("kanal_id"), l.get("email")):
        fehler.append("Dieser Kanal steht auf deiner Sperrliste (will keinen Kontakt).")
    if not text.strip():
        fehler.append("Der Text ist leer.")
    name_ok = [x for x in (l.get("kanal"), _vorname(l)) if x and x.lower() in text.lower()]
    if not name_ok:
        fehler.append("Der Kanalname (oder Vorname) fehlt im Text. Persönlich wirkt es nur mit Namen.")
    if PLATZHALTER.search(text + " " + (k.get("betreff") or "")):
        fehler.append("Im Text steht noch ein Platzhalter wie {…} oder [ … ].")
    # Videotitel und Idee dürfen Zahlen mit € enthalten, das ist kein Preis von dir
    rest = text
    for teil in (l.get("videotitel"), _kurz(l.get("videotitel") or ""), idee_fuer(l.get("videotitel"), "de"), idee_fuer(l.get("videotitel"), "en")):
        if teil:
            rest = rest.replace(teil, " ")
    if PREIS.search(rest):
        fehler.append("Keine Preise in der ersten Nachricht. Die kommen erst, wenn jemand fragt.")
    if VERSPRECHEN.search(rest):
        fehler.append("Keine Versprechen zu Views oder Klicks. Das kann niemand garantieren.")
    if art == "email":
        weg, grund = weg_fuer(l)
        if weg != "email":
            fehler.append("E-Mail ist hier nicht erlaubt: " + grund)
        if not l.get("email"):
            fehler.append("Keine öffentliche E-Mail-Adresse vorhanden.")
        if OPT_OUT.lower() not in text.lower():
            fehler.append("Die Abmelde-Zeile fehlt: „" + OPT_OUT + "“")
        adr = adresse(e)
        if not adr:
            fehler.append("Deine Postanschrift fehlt (Einstellungen → Bankverbindung & Rechnung). Das US-Gesetz CAN-SPAM verlangt sie in jeder Werbe-Mail.")
        elif (e.get("absender_strasse") or "").lower() not in text.lower():
            fehler.append("Deine Postanschrift muss unten in der Mail stehen (CAN-SPAM).")
        if _worte(text, (OPT_OUT, adr, e.get("absender_strasse"))) > 90:
            fehler.append(f"Zu lang: {_worte(text, (OPT_OUT, adr, e.get('absender_strasse')))} Wörter, höchstens 90.")
        if not (k.get("betreff") or "").strip():
            fehler.append("Der Betreff fehlt.")
    else:
        if _worte(text) > 60:
            fehler.append(f"Zu lang für eine DM: {_worte(text)} Wörter, höchstens 60.")
    return fehler


# ======================= Ablauf =======================
def tages_limit(e):
    return max(1, min(80, int(e.get("kontakt_tageslimit") or 50)))


def heute_gesendet(s):
    return int((s.get("kontakte_tage") or {}).get(heute()) or 0)


def vorbereiten(lead_id, nachfassen=False):
    """Text bauen und prüfen, im Lead speichern."""
    with store.aendern() as s:
        l = akquise.lead(s, lead_id)
        if not l:
            raise ValueError("Creator nicht gefunden.")
        k = text_bauen(s, l, nachfassen)
        if nachfassen:
            l["nachfass"] = dict(k, fehler=pruefen(s, l, k))
        else:
            l["kontakt"] = dict(k, fehler=pruefen(s, l, k))
        l["weg"], l["weg_grund"] = weg_fuer(l)
        return k


def speichern(lead_id, betreff=None, text=None, nachfassen=False):
    with store.aendern() as s:
        l = akquise.lead(s, lead_id)
        feld = "nachfass" if nachfassen else "kontakt"
        k = dict(l.get(feld) or text_bauen(s, l, nachfassen))
        if betreff is not None:
            k["betreff"] = str(betreff)
        if text is not None:
            k["text"] = str(text)
        k["fehler"] = pruefen(s, l, k)
        l[feld] = k


def gmail_link(l, k):
    """Öffnet in Gmail ein neues Fenster mit Empfänger, Betreff und Text. Senden klickst du selbst."""
    return "https://mail.google.com/mail/?view=cm&fs=1&" + urllib.parse.urlencode(
        {"to": l.get("email", ""), "su": k.get("betreff", ""), "body": k.get("text", "")}, quote_via=urllib.parse.quote)


def als_gesendet(lead_id, nachfassen=False):
    """Du hast die Nachricht selbst abgeschickt: Status setzen, Tageszähler hoch, Nachfrage planen."""
    with store.aendern() as s:
        l = akquise.lead(s, lead_id)
        if not l:
            raise ValueError("Creator nicht gefunden.")
        e = s["einstellungen"]
        if heute_gesendet(s) >= tages_limit(e):
            raise ValueError(f"Tageslimit erreicht ({tages_limit(e)} Kontakte). Morgen geht es weiter.")
        k = l.get("nachfass" if nachfassen else "kontakt") or {}
        if k.get("fehler"):
            raise ValueError("Erst die rot markierten Punkte beheben: " + k["fehler"][0])
        if nachfassen and l.get("status") != "gesendet":
            raise ValueError("Nachgefragt wird genau einmal, und nur wenn noch keine Antwort kam.")
        tage = s.setdefault("kontakte_tage", {})
        tage[heute()] = int(tage.get(heute()) or 0) + 1
        plan = s.setdefault("plan", {}).setdefault("nachrichten", {})
        plan[heute()] = int(plan.get(heute()) or 0) + 1
        jetzt = dt.date.today()
        if nachfassen:
            l["status"], l["followup"] = "nachgefasst", ""
            l["nachgefasst_am"] = jetzt.isoformat()
        else:
            l["status"] = "gesendet"
            l["kontaktiert"] = jetzt.isoformat()
            l["wochentag"] = jetzt.weekday()
            l["followup"] = (jetzt + dt.timedelta(days=int(e.get("nachfassen_tage") or 4))).isoformat()
        l["vorlage_nachfass" if nachfassen else "vorlage"] = extras.vorlage_von(l, nachfassen)  # für die Antwortquote je Vorlage
        wo = "per Mail" if k.get("art") == "email" else "per " + dm_ziel(l)["name"]
        l.setdefault("verlauf", []).append({"zeit": store.jetzt(), "text": ("Nachfrage" if nachfassen else "Erstkontakt") + " gesendet " + wo})
        store.ereignis(s, f"{'Nachgefragt bei' if nachfassen else 'Kontaktiert:'} {l.get('kanal', '')} ({wo})")


def kein_kontakt(lead_id):
    """„Will keinen Kontakt“: Status Abgelehnt und auf die Sperrliste, damit das Radar den Kanal nie wieder bringt."""
    with store.aendern() as s:
        l = akquise.lead(s, lead_id)
        l["status"], l["followup"] = "kein_interesse", ""
        radar.sperren(s, l.get("kanal_id", ""), l.get("email", ""), l.get("kanal", ""))
        l.setdefault("verlauf", []).append({"zeit": store.jetzt(), "text": "Will keinen Kontakt: gesperrt"})
        store.ereignis(s, f"{l.get('kanal', '')} will keinen Kontakt und steht jetzt auf der Sperrliste")


def aus_fund(fund_id):
    """Radar-Fund → Creator in der Kontakt-Station (mit fertigem, geprüftem Text)."""
    with store.aendern() as s:
        f = radar.fund(s, fund_id)
        if not f:
            raise ValueError("Fund nicht gefunden.")
        if radar.gesperrt(s, f["kanal_id"]):
            raise ValueError("Dieser Kanal steht auf deiner Sperrliste.")
        vorhanden = next((x for x in s.get("leads", []) if x.get("kanal_id") == f["kanal_id"]), None)
        if vorhanden:
            f["status"] = "uebernommen"
            return vorhanden["id"]
        v = (f.get("videos") or [{}])[0]
        l = dict(akquise._leer(), kanal=f["kanal"], link=f["link"], kanal_id=f["kanal_id"], abos=str(f.get("abos", "")),
                 land=f.get("land", ""), sprache=f.get("sprache", ""), nische=f.get("begriff", ""),
                 email=((f.get("kontakte") or {}).get("emails") or [""])[0], kontaktwege=(f.get("kontakte") or {}).get("links", []),
                 videotitel=v.get("titel", ""), video_link=f"https://www.youtube.com/watch?v={v['id']}" if v.get("id") else "",
                 punkte=f.get("punkte", 0), quelle="radar")
        s.setdefault("leads", []).insert(0, l)
        f["status"] = "uebernommen"
        store.ereignis(s, f"Radar → Kontakt-Station: {f['kanal']}")
        lead_id = l["id"]
    vorbereiten(lead_id)
    return lead_id


# ======================= Auswertung =======================
def _quote(teil, gesamt):
    return round(100 * teil / gesamt) if gesamt else 0


def _gruppe(leads, schluessel):
    out = {}
    for l in leads:
        g = schluessel(l) or "ohne Angabe"
        x = out.setdefault(g, {"n": 0, "antworten": 0, "kunden": 0})
        x["n"] += 1
        x["antworten"] += l.get("status") in ("antwort", "probe", "kunde", "abo")
        x["kunden"] += l.get("status") in ("kunde", "abo")
    return sorted(({"name": k, **v, "quote_antwort": _quote(v["antworten"], v["n"]), "quote_kunde": _quote(v["kunden"], v["n"])}
                   for k, v in out.items()), key=lambda x: (-x["quote_antwort"], -x["n"]))


def auswertung(s, mindestens=20):
    leads = [l for l in s.get("leads", []) if l.get("kontaktiert") and l.get("status") in KONTAKTIERT]
    n = len(leads)
    woche_start = (dt.date.today() - dt.timedelta(days=7)).isoformat()
    woche = [l for l in leads if l["kontaktiert"] >= woche_start]
    erg = {"n": n, "genug": n >= mindestens, "mindestens": mindestens,
           "woche": {"kontaktiert": len(woche), "antworten": sum(1 for l in woche if l["status"] in ("antwort", "probe", "kunde", "abo")),
                     "proben": sum(1 for l in woche if l["status"] in ("probe", "kunde", "abo")),
                     "kunden": sum(1 for l in woche if l["status"] in ("kunde", "abo"))}}
    if not erg["genug"]:
        return erg

    def land(l):
        la = (l.get("land") or "").upper()
        return "DACH" if la in radar.DACH or (not la and l.get("sprache") != "en") else (la or "International")
    erg["nischen"] = _gruppe(leads, lambda l: (l.get("nische") or "").strip().lower())
    erg["laender"] = _gruppe(leads, land)
    erg["wege"] = _gruppe(leads, lambda l: "E-Mail" if (l.get("kontakt") or {}).get("art") == "email" else "Direktnachricht")
    tage = [x for x in _gruppe(leads, lambda l: WOCHENTAGE[l["wochentag"]] if isinstance(l.get("wochentag"), int) else "") if x["n"] >= 3 and x["name"] != "ohne Angabe"]
    erg["bester_tag"] = tage[0] if tage else None
    mails = [l for l in leads if (l.get("kontakt") or {}).get("art") == "email" and (l.get("kontakt") or {}).get("betreff_vorlage")]
    betreffe = [x for x in _gruppe(mails, lambda l: l["kontakt"]["betreff_vorlage"]) if x["n"] >= 3]
    erg["bester_betreff"] = betreffe[0] if betreffe else None
    return erg


def trichter(s):
    """Gefunden → Kontaktiert → Geantwortet → Gratis-Probe → Kunde → Abo (mit Quote zur Stufe davor)."""
    leads = s.get("leads", [])
    st = [l.get("status") for l in leads]
    gefunden = len([f for f in s.get("radar_funde", []) if f.get("status") != "uebernommen"]) + len(leads)
    stufen = [
        ("Gefunden", gefunden),
        ("Kontaktiert", sum(1 for x in st if x in KONTAKTIERT)),
        ("Geantwortet", sum(1 for x in st if x in ("antwort", "probe", "kunde", "abo"))),
        ("Gratis-Probe", sum(1 for x in st if x in ("probe", "kunde", "abo"))),
        ("Kunde", sum(1 for x in st if x in ("kunde", "abo"))),
        ("Abo", sum(1 for x in st if x == "abo")),
    ]
    out, vorher = [], None
    for name, n in stufen:
        out.append({"name": name, "n": n, "quote": _quote(n, vorher) if vorher is not None else 100})
        vorher = n
    return out
