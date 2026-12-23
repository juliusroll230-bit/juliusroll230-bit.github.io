"""Thumbnail-Zentrale: Website, Gmail-Abruf und Thumbnail-Baukasten in einem Prozess.

  python3 server.py        startet auf Port 8080 (änderbar mit PORT)

Umgebungsvariablen:
  DATA_DIR       Speicherort (Standard ./data, im Container /data)
  PASSWORD       optional: schützt die Website mit Benutzer "admin" und diesem Passwort
  CHROMIUM_PATH  optional: eigener Chromium (sonst der von Playwright)
"""
import base64
import datetime as dt
import json
import mimetypes
import os
import re
import threading
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import akquise
import extras
import melder
import freisteller
import ki
import kontakt
import radar
import rechnung
import mail
import planer
import render
import store
import website
import youtube

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
PORT = int(os.environ.get("PORT", "8080"))
PASSWORD = os.environ.get("PASSWORD", "")
VERSION = {"sha": os.environ.get("APP_VERSION", "dev")[:7], "built": os.environ.get("APP_BUILT", "")}
VARIANTEN = "abc"
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
OFFEN = ("neu", "freigabe", "bereit", "in_gmail", "aenderung")

mail_lock = threading.Lock()
status = {"mail_laeuft": False}
GEHEIM = ("app_passwort", "ki_schluessel", "github_token", "youtube_schluessel")
TEXT_EINSTELLUNGEN = ("antwort_text", "liefer_text", "abo_rechnung_text", "korrektur_text", "akquise_text", "nachfass_text",
                      "starter_text", "probe_text", "radar_begriffe", "kontakt_betreffe", "kontakt_email_en", "kontakt_dm_de",
                      "kontakt_dm_en", "kontakt_nachfass_email", "kontakt_nachfass_dm_de", "kontakt_nachfass_dm_en",
                      "kunden_pflege_text")


# ======================= Aufträge =======================
def fotos_von(a):
    return [f for f in a.get("fotos", [])]


def png_pfad(a_id, n):
    return os.path.join(store.ordner(a_id), f"{VARIANTEN[n]}.png")


def rendern(a_id, nummern=None):
    """Baut die PNGs eines Auftrags neu (alle oder nur die genannten Varianten)."""
    s = store.lesen()
    a = store.auftrag(s, a_id)
    if not a:
        return
    ordner = store.ordner(a_id)
    nummern = range(len(a["entwuerfe"])) if nummern is None else nummern
    render.als_png([(a["entwuerfe"][n]["entwurf"], ordner, png_pfad(a_id, n)) for n in nummern])
    with store.aendern() as s:
        a = store.auftrag(s, a_id)
        for n in nummern:
            a["entwuerfe"][n]["stand"] = int(time.time())
        if a["status"] == "neu":
            a["status"] = "freigabe"


def foto_speichern(a_id, name, daten):
    name = re.sub(r"[^\w.\-]", "_", os.path.basename(name or "foto.jpg"))[-60:]
    if not re.search(r"\.(png|jpe?g|webp|gif)$", name, re.I):
        name += ".jpg"
    ordner = store.ordner(a_id)
    basis, endung = os.path.splitext(name)
    i = 1
    while os.path.exists(os.path.join(ordner, name)):
        name = f"{basis}-{i}{endung}"
        i += 1
    with open(os.path.join(ordner, name), "wb") as f:
        f.write(daten)
    return name


EXTRA_FELDER = ("stil", "bildtext", "plattform", "slogan", "upload_tage")
BESTELL_FELDER = ("ref", "bestellnr", "sprache")  # kommen nur aus dem Website-Formular


def abo_im_monat(s, email, monat=None):
    """Wie viele Thumbnails ein Kunde in diesem Monat bestellt hat (fürs Abo-Limit)."""
    monat = monat or dt.date.today().strftime("%Y-%m")
    return sum(1 for a in s["auftraege"] if a.get("email") == email and (a.get("eingang") or "").startswith(monat)
               and a.get("paket") in ("Monats-Abo", "Einzel-Thumbnail") and a.get("status") != "archiv")


def abo_konditionen(k, e):
    """(Name, Preis, Limit) des Abos dieses Kunden: Mini-Abo oder normales Monats-Abo. Ein eigener Preis beim Kunden geht vor."""
    mini = k.get("abo_art") == "mini"
    return ("Mini-Abo" if mini else "Monats-Abo", float(k.get("abo_betrag") or e.get("preis_mini" if mini else "preis_abo") or 0),
            int(e.get("mini_limit" if mini else "abo_limit") or 0))


def anzahl_varianten(e):
    try:
        return max(1, min(3, int(e.get("varianten") or 2)))
    except (TypeError, ValueError):
        return 2


def auftrag_anlegen(b, quelle="manuell", mail_info=None, bilder=(), im_hintergrund=False):
    """Auftrag speichern, dann Material holen, planen und rendern (aufbereiten). Danach wartet er auf deine Freigabe."""
    a_id = store.neue_id()
    fotos = [foto_speichern(a_id, n, d) for n, d in bilder]
    paket = b.get("paket") if b.get("paket") in planer.PAKETE else "Einzel-Thumbnail"
    mini = paket == "Mini-Abo"  # läuft überall wie ein Abo, nur Preis und Limit sind kleiner (abo_konditionen)
    if mini:
        paket = "Monats-Abo"
    bundle = paket == "Kanal-Starter-Paket"
    entwuerfe = [] if bundle else planer.entwuerfe_planen(b, fotos[0] if fotos else "")
    with store.aendern() as s:
        a = {
            "id": a_id, "eingang": (mail_info or {}).get("datum") or store.jetzt(), "quelle": quelle,
            "name": b.get("name", ""), "kanal": b.get("kanal", ""), "email": b.get("email", ""),
            "paket": paket, "thema": b.get("thema", ""), "wuensche": b.get("wuensche", ""),
            **{k: b.get(k, "") for k in EXTRA_FELDER + BESTELL_FELDER},
            "mail": {k: (mail_info or {}).get(k, "") for k in ("message_id", "references", "betreff", "text")},
            "fotos": fotos, "entwuerfe": [{"entwurf": e, "stand": 0} for e in entwuerfe],
            "status": "neu", "bezahlt": False, "aenderungen": [], "gmail_entwurf": "", "geliefert": "",
        }
        s["auftraege"].insert(0, a)
        if a["email"]:
            k = store.kunde_fuer(s, a["email"], anlegen={"name": a["name"], "kanal": a["kanal"]})
            k["name"] = k["name"] or a["name"]
            k["kanal"] = k["kanal"] or a["kanal"]
            if a["paket"] == "Monats-Abo" and k.get("abo_status") not in ("aktiv",):
                k["paket"], k["abo_status"], k["abo_art"] = "Abo", "angefragt", "mini" if mini else ""
            if bundle:
                k["starter_rabatt"] = True  # erster Abo-Monat günstiger
            if k.get("abo_status") == "aktiv" and a["paket"] in ("Monats-Abo", "Einzel-Thumbnail"):
                a["paket"] = "Monats-Abo"
                n_monat = abo_im_monat(s, a["email"])
                limit = abo_konditionen(k, s["einstellungen"])[2]
                if limit and n_monat > limit:
                    a["ueber_limit"] = True
                    store.ereignis(s, f"Achtung: {a['kanal'] or a['email']} hat diesen Monat schon {n_monat} von {limit} Abo-Thumbnails bestellt.", a_id)
            extras.empfehlung_buchen(s, a)  # Empfehlungs-Link: Werber bekommt ein Gratis-Thumbnail, Bonus einlösen
        lead = next((l for l in s.get("leads", []) if a["email"] and l.get("email") == a["email"]), None)
        if lead:  # ein angeschriebener Creator bestellt: Akquise hat geklappt
            lead["status"] = "kunde"
            lead["followup"] = ""
        store.ereignis(s, f"Neue Bestellung: {a['kanal'] or a['name'] or a['email']} ({a['paket']})", a_id)
        if bundle:
            a["status"] = "freigabe"
            store.ereignis(s, "Kanal-Starter-Paket: Unter „Für KI kopieren“ liegt die Bestellung für den Bundle-Prompt. "
                              "Die fertigen Canva-Dateien hängst du beim Senden an.", a_id)
    if bundle:
        return a_id
    if im_hintergrund:
        threading.Thread(target=aufbereiten, args=(a_id,), daemon=True).start()
    else:
        aufbereiten(a_id)
    return a_id


def aufbereiten(a_id, mit_ki=True):
    """Holt echtes Material des Creators (Fotos aus der Mail, Original-Thumbnail per YouTube-Link), stellt die Person frei,
    lässt die KI drei Ideen planen (ohne Schlüssel: feste Regeln) und baut die PNGs."""
    try:
        s = store.lesen()
        a = store.auftrag(s, a_id)
        e = s["einstellungen"]
        if a.get("paket") == "Kanal-Starter-Paket":
            return  # Bundles baust du in Canva (Bundle-Prompt), hier wird nichts gerendert
        ordner = store.ordner(a_id)
        fotos = [f for f in a["fotos"] if not f.endswith("-frei.png")]
        text = " ".join([a.get("thema", ""), a.get("wuensche", ""), a.get("kanal", ""), a["mail"].get("text", "")])
        original = "original.jpg" if os.path.exists(os.path.join(ordner, "original.jpg")) else ""
        if not original and (youtube.video_id(text) or youtube.kanal_link_in(text)):
            try:
                m = youtube.material(text=text)
            except Exception:
                m = {}
            if m.get("bild"):
                with open(os.path.join(ordner, "original.jpg"), "wb") as f:
                    f.write(m["bild"])
                original = "original.jpg"
            if m:
                with store.aendern() as s2:
                    x = store.auftrag(s2, a_id)
                    x["material"] = {"video_id": m.get("video_id", ""), "titel": m.get("titel", "")}
                    if m.get("titel") and (not x.get("thema") or youtube.video_id(x["thema"])):
                        x["thema"] = m["titel"]
                    if original:
                        x["fotos"].append(original)
                a = store.auftrag(store.lesen(), a_id)
        person = next((f for f in a["fotos"] if f.endswith("-frei.png")), "")
        quelle = fotos[0] if fotos else original
        if not person and quelle and e.get("freisteller", True) and freisteller.verfuegbar():
            ziel = os.path.splitext(quelle)[0] + "-frei.png"
            try:
                if freisteller.freistellen(os.path.join(ordner, quelle), os.path.join(ordner, ziel)):
                    person = ziel
                    with store.aendern() as s2:
                        store.auftrag(s2, a_id)["fotos"].append(ziel)
            except Exception as ex:
                traceback.print_exc()
                with store.aendern() as s2:
                    store.ereignis(s2, f"Freistellen hat nicht geklappt, ich nehme das normale Foto: {ex}", a_id)
        b = {k: a.get(k, "") for k in ("name", "kanal", "thema", "wuensche")}
        foto = fotos[0] if fotos else ""
        hintergrund = original if original and not fotos else ""
        entwuerfe, planung = None, "regeln"
        if mit_ki and e.get("ki_schluessel"):
            try:
                konz = ki.konzepte(e["ki_schluessel"], b, os.path.join(ordner, quelle) if quelle else "", bool(person))
                entwuerfe = []
                for k in konz:
                    bild = (person or foto) if k.get("mit_bild") else ""
                    k = dict(k, foto=bild, hintergrund=hintergrund if k.get("vorlage") in ("person", "strahlen") else "")
                    if k.get("vorlage") == "person" and not person:
                        k["vorlage"] = "strahlen"
                    entwuerfe.append(planer.entwurf_pruefen(k))
                planung = "ki"
            except Exception as ex:
                traceback.print_exc()
                with store.aendern() as s2:
                    store.ereignis(s2, f"KI-Planung fehlgeschlagen, feste Regeln übernehmen: {ex}", a_id)
        if entwuerfe is None:
            entwuerfe = planer.entwuerfe_planen(b, foto, person, hintergrund)
        entwuerfe = entwuerfe[:anzahl_varianten(e)]
        with store.aendern() as s2:
            x = store.auftrag(s2, a_id)
            x["entwuerfe"] = [{"entwurf": en, "stand": 0} for en in entwuerfe]
            x["planung"] = planung
            x["status"] = "neu"
        rendern(a_id)
        with store.aendern() as s2:
            x = store.auftrag(s2, a_id)
            store.ereignis(s2, f"{len(x['entwuerfe'])} Varianten fertig für {x['kanal'] or x['email'] or 'Auftrag'}" +
                           (" (KI-Ideen" + (", Gesicht freigestellt)" if person else ")") if planung == "ki" else
                            (" (Gesicht freigestellt)" if person else "")) + ". Wartet auf deine Freigabe.", a_id)
    except Exception as e:
        traceback.print_exc()
        with store.aendern() as s:
            if store.auftrag(s, a_id):
                store.ereignis(s, f"Thumbnails konnten nicht gebaut werden: {e}", a_id)
                store.auftrag(s, a_id)["status"] = "freigabe"


def varianten_aus_text(text, anzahl=3):
    """'B gefällt mir' oder 'Entwurf b' -> [1]. Nichts erkannt -> []."""
    text = text or ""
    treffer = re.findall(r"\b([ABC])\b", text) + re.findall(r"(?:entwurf|variante|version|bild)\s+([abc])\b", text, re.I)
    return sorted({"abc".index(t.lower()) for t in treffer if "abc".index(t.lower()) < anzahl})


def aenderung_umsetzen(a_id, wunsch):
    """Änderungswunsch des Kunden mit KI umsetzen. Danach wartet der Auftrag wieder auf deine Freigabe."""
    s = store.lesen()
    a = store.auftrag(s, a_id)
    schluessel = s["einstellungen"].get("ki_schluessel")
    if not schluessel or not a:
        return False
    nummern = varianten_aus_text(wunsch, len(a["entwuerfe"])) or a.get("gesendete_varianten") or list(range(len(a["entwuerfe"])))
    for n in nummern:
        neu = ki.aenderung(schluessel, a["entwuerfe"][n]["entwurf"], wunsch, fotos_von(a), a.get("thema", ""))
        with store.aendern() as s2:
            store.auftrag(s2, a_id)["entwuerfe"][n]["entwurf"] = neu
    rendern(a_id, nummern)
    with store.aendern() as s2:
        x = store.auftrag(s2, a_id)
        x["status"] = "freigabe"
        x["aenderungen"].append({"zeit": store.jetzt(), "von": "du", "fotos": [],
                                 "text": "KI hat den Wunsch umgesetzt bei Entwurf " + ", ".join("ABC"[n] for n in nummern) + ". Bitte prüfen und freigeben."})
        store.ereignis(s2, f"Änderung per KI umgesetzt für {x['kanal'] or x['email']}. Wartet auf deine Freigabe.", a_id)
    return True


def _zahl(x):
    x = float(x or 0)
    return str(int(x)) if x == int(x) else f"{x:.2f}".replace(".", ",")


def antwort_text(s, a, vorlage=None):
    e = s["einstellungen"]
    vorlage = vorlage or e["antwort_text"]
    vorname = (a.get("name") or "").split(" ")[0] or "du"
    n = len(a.get("entwuerfe") or []) or anzahl_varianten(e)
    wort = {1: "einer", 2: "zwei", 3: "drei"}.get(n, str(n))
    buchst = ["A", "B", "C"][:n]
    satz = "deinen Entwurf" if n == 1 else f"{wort} Varianten ({', '.join(buchst[:-1])} und {buchst[-1]})"
    try:
        return vorlage.format(vorname=vorname, name=a.get("name", ""), kanal=a.get("kanal", ""),
                                        thema_satz=f" zu „{a['thema']}“" if a.get("thema") else "",
                                        dein_name=e.get("dein_name", ""), zahlung="{zahlung}",
                                        varianten_satz=satz, varianten_wort=wort,
                                        preis_einzel=_zahl(e.get("preis_einzel")), preis_abo=_zahl(e.get("preis_abo")),
                                        preis_starter=_zahl(e.get("preis_starter")), preis_abo_starter=_zahl(e.get("preis_abo_starter")),
                                        abo_limit=_zahl(e.get("abo_limit")),
                                        empfehlungslink=extras.empfehlungslink(s, a.get("email")) or e.get("website_url", ""),
                                        monat=MONATE[dt.date.today().month - 1] + " " + str(dt.date.today().year))
    except (KeyError, IndexError, ValueError):
        return vorlage


def liefer_vorlage(e, a):
    """Text für die fertige Lieferung, je nach Paket."""
    if a.get("paket") == "Kanal-Starter-Paket" and e.get("starter_text"):
        return e["starter_text"]
    if a.get("paket") == "Gratis-Probe" and e.get("probe_text"):
        return e["probe_text"]
    return e.get("liefer_text") or e["antwort_text"]


def paket_preis(e, paket):
    return {"Kanal-Starter-Paket": e.get("preis_starter"), "Gratis-Probe": 0,
            "Monats-Abo": 0}.get(paket, e.get("preis_einzel")) or 0


def liefer_text(s, a):
    return antwort_text(s, a, liefer_vorlage(s["einstellungen"], a))


def mail_raus(e, an, betreff, text, anhaenge, senden, antwort_auf="", references=""):
    """Baut die Mail (Text + HTML) und legt sie als Gmail-Entwurf an oder sendet sie. Gibt die Message-ID zurück."""
    if not (e["gmail"] and e["app_passwort"]):
        raise ValueError("Gmail ist noch nicht verbunden (Einstellungen).")
    if senden and not e.get("direkt_senden"):
        raise ValueError("Direktes Senden ist in den Einstellungen ausgeschaltet.")
    msg = mail.entwurf_bauen(e["gmail"], an, betreff, text, antwort_auf, references, anhaenge,
                             html_text=mail.html_mail(text, e.get("dein_name", "")), absender_name=e.get("dein_name", ""))
    if senden:
        mail.senden(e["gmail"], e["app_passwort"], msg)
    else:
        imap = mail.verbinden(e["gmail"], e["app_passwort"])
        try:
            mail.entwurf_anlegen(imap, msg)
        finally:
            try:
                imap.logout()
            except Exception:
                pass
    return msg["Message-ID"]


def impressum(e):
    return {"name": e.get("absender_name") or e.get("kontoinhaber") or e.get("dein_name", ""),
            "strasse": e.get("absender_strasse", ""), "ort": e.get("absender_ort", ""),
            "kleinunternehmer": e.get("kleinunternehmer", True)}


def rechnung_pdf(r_id):
    s = store.lesen()
    r = next(x for x in s["rechnungen"] if x["id"] == r_id)
    pfad = rechnung.pdf_bauen(s, r, impressum(s["einstellungen"]), store.RECHNUNGEN)
    with store.aendern() as s:
        next(x for x in s["rechnungen"] if x["id"] == r_id)["datei"] = os.path.basename(pfad)
    return pfad


def rechnung_fuer_auftrag(a_id):
    """Offene Rechnung zum Auftrag holen oder neu anlegen (Einzel-Thumbnail)."""
    with store.aendern() as s:
        a = store.auftrag(s, a_id)
        r = next((x for x in s["rechnungen"] if x["auftrag"] == a_id and not x.get("storniert")), None)
        if not r:
            if a["paket"] in ("Gratis-Probe", "Monats-Abo"):
                raise ValueError("Für eine Gratis-Probe oder ein Abo-Thumbnail gibt es keine Einzelrechnung.")
            if a.get("gratis_empfehlung"):
                raise ValueError("Dieses Thumbnail ist ein Gratis-Dankeschön für eine Empfehlung, dafür gibt es keine Rechnung.")
            if a["paket"] == "Kanal-Starter-Paket":
                posten = "Kanal-Starter-Paket (Profilbild, Banner, Thumbnail-Vorlage, Endcard)"
            else:
                posten = "Einzel-Thumbnail" + (f" „{a['thema']}“" if a.get("thema") else "")
            posten += f" für {a['kanal']}" if a.get("kanal") else ""
            r = rechnung.anlegen(s, a["email"], a.get("name", ""), a.get("kanal", ""), posten,
                                 paket_preis(s["einstellungen"], a["paket"]), a_id)
            store.ereignis(s, f"Rechnung {r['nr']} erstellt: {rechnung.euro(r['betrag'])} an {a['kanal'] or a['email']}", a_id)
        r = dict(r)
    rechnung_pdf(r["id"])
    return r


def gmail_entwurf(a_id, nummern=None, text=None, betreff=None, extra=(), senden=False, mit_rechnung=False, art="fertig"):
    """Antwort an den Kunden mit den angehakten PNGs (und optional Rechnung und weiteren Dateien).
    senden=False legt einen Gmail-Entwurf an, senden=True schickt die Mail sofort ab."""
    s = store.lesen()
    a = store.auftrag(s, a_id)
    e = s["einstellungen"]
    if not a.get("email"):
        raise ValueError("Bei diesem Auftrag fehlt die E-Mail-Adresse des Kunden.")
    if not (e["gmail"] and e["app_passwort"]):
        raise ValueError("Gmail ist noch nicht verbunden (Einstellungen).")
    nummern = list(range(len(a["entwuerfe"]))) if nummern is None else nummern
    slug = re.sub(r"[^a-z0-9]+", "-", (a.get("kanal") or a.get("name") or "thumbnail").lower()).strip("-") or "thumbnail"
    anhaenge = []
    for n in nummern:
        with open(png_pfad(a_id, n), "rb") as f:
            anhaenge.append((f"thumbnail-{slug}-{VARIANTEN[n]}.png", f.read()))
    r = None
    if mit_rechnung and a["paket"] not in ("Monats-Abo", "Gratis-Probe") and not a.get("gratis_empfehlung"):
        r = rechnung_fuer_auftrag(a_id)
        with open(os.path.join(store.RECHNUNGEN, f"{r['nr']}.pdf"), "rb") as f:
            anhaenge.append((f"Rechnung-{r['nr']}.pdf", f.read()))
    anhaenge += list(extra)
    if not anhaenge:
        raise ValueError("Die Mail hat keinen Anhang.")
    betreff = betreff or a["mail"].get("betreff") or f"Dein Thumbnail{(' für ' + a['kanal']) if a.get('kanal') else ''}"
    text = (text or antwort_text(s, a)).replace("{zahlung}", rechnung.zahlungs_hinweis(e, r))
    mid = mail_raus(e, a["email"], betreff, text, anhaenge, senden, a["mail"].get("message_id", ""), a["mail"].get("references", ""))
    with store.aendern() as s:
        a = store.auftrag(s, a_id)
        if r:
            next(x for x in s["rechnungen"] if x["id"] == r["id"])["verschickt"] = store.jetzt() if senden else ""
        a["gesendete_varianten"] = list(nummern)
        a["freigegeben"] = store.jetzt()
        if senden:
            a["gesendet"] = store.jetzt()
            a["mail"]["message_id"] = mid  # damit die Antwort des Kunden im selben Verlauf landet
            a["aenderungen"].append({"zeit": store.jetzt(), "von": "du", "fotos": [],
                                     "text": f"Mail gesendet mit {len(anhaenge)} Anhang/Anhängen: {betreff}"})
            if a["status"] != "archiv" and art == "fertig":
                a["status"] = "geliefert"
                a["geliefert"] = a.get("geliefert") or store.jetzt()
            elif a["status"] != "archiv":
                a["status"] = "beim_kunden"
            store.ereignis(s, f"Mail mit {len(anhaenge)} Anhang/Anhängen gesendet an {a['kanal'] or a['email']}", a_id)
        else:
            a["gmail_entwurf"] = store.jetzt()
            if a["status"] in ("neu", "freigabe", "bereit", "aenderung"):
                a["status"] = "in_gmail"
            store.ereignis(s, f"Antwort-Entwurf mit {len(anhaenge)} Anhang/Anhängen in Gmail angelegt: {a['kanal'] or a['email']}", a_id)


def abo_rechnung(email, senden=False, text=None):
    """Monatsrechnung für ein Abo erstellen und per Mail schicken (oder als Entwurf)."""
    with store.aendern() as s:
        k = store.kunde_fuer(s, email)
        if not k:
            raise ValueError("Kunde nicht gefunden")
        e = s["einstellungen"]
        von = rechnung._ab(k.get("bezahlt_bis"))
        bis = _monat_weiter(von) - dt.timedelta(days=1)
        art, betrag, limit = abo_konditionen(k, e)
        umfang = f"bis zu {limit} Thumbnails" if limit else "unbegrenzt"
        posten = f"{art} Thumbnails ({umfang}), {von.strftime('%d.%m.%Y')} bis {bis.strftime('%d.%m.%Y')}"
        erste = not any(x.get("abo") and x["email"] == k["email"] and not x.get("storniert") for x in s["rechnungen"])
        if k.get("starter_rabatt") and erste and art == "Monats-Abo" and not k.get("abo_betrag") and e.get("preis_abo_starter"):
            betrag = e["preis_abo_starter"]
            posten += " – Starter-Rabatt erster Monat"
            k["starter_rabatt"] = False
        r = rechnung.anlegen(s, k["email"], k.get("name", ""), k.get("kanal", ""), posten, betrag)
        r["abo"] = True
        store.ereignis(s, f"Abo-Rechnung {r['nr']} erstellt: {rechnung.euro(r['betrag'])} an {k['kanal'] or k['email']}")
        r, k = dict(r), dict(k)
    pfad = rechnung_pdf(r["id"])
    s = store.lesen()
    e = s["einstellungen"]
    if not (e["gmail"] and e["app_passwort"]):
        return r  # Rechnung liegt als PDF bereit, Mail geht ohne Gmail nicht
    a = {"name": k.get("name", ""), "kanal": k.get("kanal", ""), "thema": ""}
    text = (text or antwort_text(s, a, e.get("abo_rechnung_text"))).replace("{zahlung}", rechnung.zahlungs_hinweis(e, r))
    with open(pfad, "rb") as f:
        mail_raus(e, k["email"], f"Rechnung {r['nr']} – Thumbnail-Abo", text, [(f"Rechnung-{r['nr']}.pdf", f.read())], senden)
    with store.aendern() as s:
        x = next(x for x in s["rechnungen"] if x["id"] == r["id"])
        x["verschickt"] = store.jetzt() if senden else ""
        store.ereignis(s, f"Abo-Rechnung {r['nr']} " + ("gesendet" if senden else "als Gmail-Entwurf angelegt"))
    return r


def rechnung_bezahlt(s, r, bezahlt=True):
    """Rechnung als bezahlt markieren: Zahlung buchen, Auftrag bzw. Abo mitziehen."""
    if bezahlt and not r.get("bezahlt"):
        r["bezahlt"] = dt.date.today().isoformat()
        zahlung_buchen(s, r["betrag"], r["email"], f"{r['nr']} · {r['posten']}", r.get("auftrag", ""))
        s["zahlungen"][0]["rechnung"] = r["id"]
        a = store.auftrag(s, r.get("auftrag", ""))
        if a:
            a["bezahlt"] = True
        if r.get("abo"):
            k = store.kunde_fuer(s, r["email"])
            if k:
                k["bezahlt_bis"] = _monat_weiter(rechnung._ab(k.get("bezahlt_bis"))).isoformat()
                k["abo_status"], k["paket"] = "aktiv", "Abo"
                k["abo_seit"] = k.get("abo_seit") or dt.date.today().isoformat()
    elif not bezahlt and r.get("bezahlt"):
        r["bezahlt"] = ""
        s["zahlungen"] = [z for z in s["zahlungen"] if z.get("rechnung") != r["id"]]
        a = store.auftrag(s, r.get("auftrag", ""))
        if a:
            a["bezahlt"] = False


# ======================= Gmail abrufen =======================
def mail_pruefen():
    if not mail_lock.acquire(blocking=False):
        return "läuft schon"
    status["mail_laeuft"] = True
    try:
        s = store.lesen()
        e = s["einstellungen"]
        if not (e["gmail"] and e["app_passwort"]):
            return "nicht eingerichtet"
        bekannte = {a["email"] for a in s["auftraege"] if a["email"] and a["status"] != "archiv"}
        bekannte |= {k["email"] for k in s["kunden"] if k.get("abo_status") in ("aktiv", "angefragt")}
        bekannte |= {l["email"] for l in s.get("leads", []) if l.get("email") and l.get("status") not in ("neu", "redesign")}
        gesehen = set(s["mail"]["gesehen"])
        imap = mail.verbinden(e["gmail"], e["app_passwort"])
        try:
            mails = mail.neue_mails(imap, e["gmail"], lambda betreff, von: planer.ist_bestellung(betreff) or von in bekannte, gesehen)
        finally:
            try:
                imap.logout()
            except Exception:
                pass
        wuensche = []
        for m in sorted(mails, key=lambda m: m["datum"]):
            try:
                if planer.ist_bestellung(m["betreff"]) and not re.match(r"^\s*(re|aw)\s*:", m["betreff"], re.I):
                    b = planer.bestellung_lesen(m["betreff"], m["text"], m["von_name"], m["von_mail"])
                    auftrag_anlegen(b, "gmail", m, m["bilder"])
                else:
                    a_id, ist_wunsch = kunden_antwort(m)
                    if a_id and ist_wunsch:
                        wuensche.append((a_id, mail.ohne_zitat(m["text"])))
                    else:
                        with store.aendern() as s2:
                            akquise.antwort_gekommen(s2, m["von_mail"], m["text"], m["betreff"])
            except Exception as ex:
                traceback.print_exc()
                with store.aendern() as s2:
                    store.ereignis(s2, f"Mail „{m['betreff']}“ konnte nicht verarbeitet werden: {ex}")
            with store.aendern() as s2:
                s2["mail"]["gesehen"] = (s2["mail"]["gesehen"] + [m["message_id"]])[-3000:]
        # Nichts geht automatisch raus: neue Aufträge warten im Dashboard auf deine Freigabe.
        if e.get("ki_schluessel") and e.get("ki_aenderungen_auto", True):
            for a_id, wunsch in wuensche:
                if wunsch and len(wunsch) > 3:
                    try:
                        aenderung_umsetzen(a_id, wunsch)
                    except Exception as ex:
                        traceback.print_exc()
                        with store.aendern() as s2:
                            store.ereignis(s2, f"KI konnte die Änderung nicht umsetzen, bitte selbst im Editor: {ex}", a_id)
        with store.aendern() as s2:
            s2["mail"]["letzte_pruefung"] = store.jetzt()
            s2["mail"]["fehler"] = ""
        return f"{len(mails)} neue Mail(s)"
    except Exception as ex:
        traceback.print_exc()
        text = str(ex)
        if "AUTHENTICATIONFAILED" in text or "Invalid credentials" in text:
            text = "Anmeldung bei Gmail fehlgeschlagen. Prüfe Adresse und App-Passwort."
        with store.aendern() as s2:
            s2["mail"]["fehler"] = text
            s2["mail"]["letzte_pruefung"] = store.jetzt()
        return text
    finally:
        status["mail_laeuft"] = False
        mail_lock.release()


def kunden_antwort(m):
    """Antwort eines Kunden an seinen neuesten offenen Auftrag hängen.
    Gibt (auftrag_id, ist_aenderungswunsch) zurück, oder ("", False), wenn es keinen Auftrag gibt.
    „Passt, danke!“ ist kein Änderungswunsch, „Galerie: ja“ merkt sich die Erlaubnis für die Website."""
    with store.aendern() as s:
        kandidaten = [a for a in s["auftraege"] if a["email"] == m["von_mail"] and a["status"] != "archiv"]
        if not kandidaten:
            return "", False
        a = kandidaten[0]
        text = mail.ohne_zitat(m["text"]) or "(ohne Text)"
        neue_fotos = [foto_speichern(a["id"], n, d) for n, d in m["bilder"]]
        a["fotos"] += neue_fotos
        a["aenderungen"].append({"zeit": m["datum"], "von": "kunde", "text": text, "fotos": neue_fotos})
        a["mail"]["message_id"] = m["message_id"] or a["mail"].get("message_id", "")
        a["mail"]["references"] = m.get("references", "")
        wer = a["kanal"] or a["email"]
        if extras.galerie_erlaubt(text) and not a.get("galerie_ok"):
            a["galerie_ok"] = store.jetzt()
            store.ereignis(s, f"{wer} erlaubt, das Thumbnail auf deiner Website zu zeigen. Im Auftrag auf „In die Galerie“ tippen.", a["id"])
        geliefert = a.get("gesendet") or a.get("gmail_entwurf") or a.get("geliefert")
        if geliefert and not neue_fotos and extras.ist_zufrieden(text):
            a["zufrieden"] = store.jetzt()
            store.ereignis(s, f"{wer} ist zufrieden: „{text[:80]}“", a["id"])
            return a["id"], False
        a["status"] = "aenderung"
        store.ereignis(s, f"Antwort von {wer}: „{text[:80]}“", a["id"])
        return a["id"], True


def abos_aufraeumen():
    """Abos, deren Kündigungsdatum erreicht ist, auf "gekündigt" setzen."""
    heute = dt.date.today().isoformat()
    with store.aendern() as s:
        for k in s["kunden"]:
            if k.get("abo_status") == "aktiv" and k.get("kuendigt_zum") and k["kuendigt_zum"] <= heute:
                k["abo_status"] = "gekündigt"
                store.ereignis(s, f"Abo beendet: {k['kanal'] or k['email']}")


def zeitplan():
    while True:
        try:
            abos_aufraeumen()
            if not radar.lauf["aktiv"]:  # Radar läuft nebenher, damit der Mail-Abruf nicht wartet
                threading.Thread(target=radar.im_hintergrund, daemon=True).start()
            extras.im_hintergrund()  # Erfolgs-Beweis: einmal am Tag die Aufrufe gelieferter Videos messen
            mail_pruefen()
            melder.pruefen()  # schreibt dir, wenn du gebraucht wirst
        except Exception:
            traceback.print_exc()
        minuten = max(2, int(store.lesen()["einstellungen"].get("pruefen_minuten") or 5))
        time.sleep(minuten * 60)


# ======================= Zahlungen =======================
def zahlung_buchen(s, betrag, email, text, auftrag_id="", datum="", kategorie=""):
    zeit = f"{datum}T12:00:00" if re.fullmatch(r"\d{4}-\d{2}-\d{2}", datum or "") else store.jetzt()
    s.setdefault("zahlungen", []).insert(0, {"id": store.neue_id(), "zeit": zeit, "betrag": round(betrag, 2),
                                             "email": email, "text": text, "auftrag": auftrag_id,
                                             "kategorie": kategorie or ("Abo" if "abo" in text.lower() else "Thumbnails")})
    s["zahlungen"].sort(key=lambda z: z["zeit"], reverse=True)
    store.ereignis(s, f"Zahlung {betrag:.2f} €".replace(".", ",") + f": {text}", auftrag_id)


def _datum(t):
    try:
        return dt.date.fromisoformat(str(t)[:10])
    except ValueError:
        return None


def _monat_weiter(d):
    j, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    for tag in (d.day, 30, 29, 28):
        try:
            return dt.date(j, m, tag)
        except ValueError:
            continue


def finanzen_csv():
    """Alle Einnahmen und Ausgaben als CSV (öffnet sich in Excel, z. B. für die Steuer)."""
    import csv
    import io
    s = store.lesen()
    puffer = io.StringIO()
    w = csv.writer(puffer, delimiter=";")
    w.writerow(["Datum", "Art", "Kategorie", "Beschreibung", "Betrag (EUR)"])
    zeilen = [(z["zeit"][:10], "Einnahme", z.get("kategorie") or "Thumbnails", z["text"], z["betrag"]) for z in s.get("zahlungen", [])]
    zeilen += [(x["datum"], "Ausgabe", x.get("kategorie") or "Sonstiges", x["text"], -x["betrag"]) for x in s.get("ausgaben", [])]
    for z in sorted(zeilen, reverse=True):
        w.writerow([z[0], z[1], z[2], z[3], f"{z[4]:.2f}".replace(".", ",")])
    return "\ufeff" + puffer.getvalue()


# ======================= Übersicht =======================
def kennzahlen(s):
    e = s["einstellungen"]
    monat = dt.date.today().strftime("%Y-%m")
    auftraege = s["auftraege"]
    geliefert_monat = [a for a in auftraege if (a.get("geliefert") or "").startswith(monat)]
    abos_aktiv = [k for k in s["kunden"] if k.get("abo_status") == "aktiv"]
    einzel_monat = [a for a in geliefert_monat if a["paket"] not in ("Monats-Abo", "Gratis-Probe")]
    zahlungen = s.get("zahlungen", [])
    ausgaben = s.get("ausgaben", [])
    jahr = dt.date.today().strftime("%Y")
    monate = []
    d = dt.date.today().replace(day=1)
    for _ in range(12):
        m = d.strftime("%Y-%m")
        monate.insert(0, {"monat": m, "einnahmen": round(sum(z["betrag"] for z in zahlungen if z["zeit"].startswith(m)), 2),
                          "ausgaben": round(sum(x["betrag"] for x in ausgaben if x["datum"].startswith(m)), 2)})
        d = (d - dt.timedelta(days=1)).replace(day=1)
    kategorien = {}
    for x in ausgaben:
        if x["datum"].startswith(jahr):
            kategorien[x.get("kategorie") or "Sonstiges"] = round(kategorien.get(x.get("kategorie") or "Sonstiges", 0) + x["betrag"], 2)
    ein_gesamt = round(sum(z["betrag"] for z in zahlungen), 2)
    aus_gesamt = round(sum(x["betrag"] for x in ausgaben), 2)
    ein_monat = round(sum(z["betrag"] for z in zahlungen if z["zeit"].startswith(monat)), 2)
    aus_monat = round(sum(x["betrag"] for x in ausgaben if x["datum"].startswith(monat)), 2)
    ein_jahr = round(sum(z["betrag"] for z in zahlungen if z["zeit"].startswith(jahr)), 2)
    aus_jahr = round(sum(x["betrag"] for x in ausgaben if x["datum"].startswith(jahr)), 2)
    leads = s.get("leads", [])
    plan = s.get("plan") or {}
    heute = dt.date.today().isoformat()
    tage7 = [(dt.date.today() - dt.timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    nachrichten = plan.get("nachrichten") or {}
    zahlende = {z.get("email") for z in zahlungen if z.get("email")}
    return {
        "nachrichten_heute": int(nachrichten.get(heute) or 0),
        "nachrichten_woche": [{"tag": d, "anzahl": int(nachrichten.get(d) or 0)} for d in tage7],
        "nachrichten_gesamt": sum(int(v or 0) for v in nachrichten.values()),
        "zahlende_kunden": len(zahlende),
        "bewertungen": len(plan.get("bewertungen") or []),
        "proben": sum(1 for a in auftraege if a.get("paket") == "Gratis-Probe"),
        "bundles": sum(1 for a in auftraege if a.get("paket") == "Kanal-Starter-Paket"),
        "ausgaben_gesamt": aus_gesamt, "ausgaben_monat": aus_monat, "gewinn_gesamt": round(ein_gesamt - aus_gesamt, 2),
        "gewinn_monat": round(ein_monat - aus_monat, 2), "einnahmen_jahr": ein_jahr, "ausgaben_jahr": aus_jahr,
        "gewinn_jahr": round(ein_jahr - aus_jahr, 2), "monate": monate, "ausgaben_kategorien": kategorien,
        "freigabe": sum(1 for a in auftraege if a["status"] == "freigabe"),
        "wird_gebaut": sum(1 for a in auftraege if a["status"] == "neu"),
        "leads_neu": sum(1 for l in leads if l.get("status") == "neu"),
        "leads_entwurf": sum(1 for l in leads if l.get("status") == "entwurf"),
        "leads_gesendet": sum(1 for l in leads if l.get("status") in ("gesendet", "nachgefasst")),
        "leads_antwort": sum(1 for l in leads if l.get("status") == "antwort"),
        "leads_kunde": sum(1 for l in leads if l.get("status") == "kunde"),
        "leads_nachfassen": len(akquise.faellig(s)),
        "kontakte_heute": kontakt.heute_gesendet(s), "kontakt_limit": kontakt.tages_limit(e),
        "kontakt_ziel": max(1, min(kontakt.tages_limit(e), int(e.get("kontakt_ziel_tag") or 50))),
        "radar_neu": sum(1 for f in s.get("radar_funde", []) if f.get("status") == "neu"),
        "leads_probe": sum(1 for l in leads if l.get("status") == "probe"),
        "leads_abo": sum(1 for l in leads if l.get("status") == "abo"),
        "einnahmen_gesamt": round(sum(z["betrag"] for z in zahlungen), 2),
        "einnahmen_monat": ein_monat,
        "offen": sum(1 for a in auftraege if a["status"] in OFFEN),
        "aenderungen": sum(1 for a in auftraege if a["status"] == "aenderung"),
        "abos_aktiv": len(abos_aktiv),
        "abos_angefragt": sum(1 for k in s["kunden"] if k.get("abo_status") == "angefragt"),
        "abos_kuendigen": sum(1 for k in s["kunden"] if k.get("abo_status") == "aktiv" and k.get("kuendigt_zum")),
        "abo_umsatz": round(sum(abo_konditionen(k, e)[1] for k in abos_aktiv if not k.get("kuendigt_zum")), 2),
        "abo_umsatz_hinweis": "pro Monat",
        "geliefert_monat": len(geliefert_monat),
        "umsatz_monat": sum(abo_konditionen(k, e)[1] for k in abos_aktiv) + sum(float(paket_preis(e, a["paket"])) for a in einzel_monat),
        "offen_betrag": round(sum(r["betrag"] for r in s["rechnungen"] if not r.get("bezahlt") and not r.get("storniert")), 2),
        "offen_rechnungen": sum(1 for r in s["rechnungen"] if not r.get("bezahlt") and not r.get("storniert")),
        "ueberfaellig": sum(1 for r in s["rechnungen"] if not r.get("bezahlt") and not r.get("storniert") and r["faellig"] < dt.date.today().isoformat()),
        "abos_faellig": sum(1 for k in abos_aktiv if k.get("bezahlt_bis") and k["bezahlt_bis"] <= (dt.date.today() + dt.timedelta(days=3)).isoformat()),
        "unbezahlt": sum(1 for a in auftraege if a["status"] == "geliefert" and not a.get("bezahlt") and a["paket"] not in ("Monats-Abo", "Gratis-Probe")),
    }


def _fund_mit_weg(f):
    weg, grund = kontakt.weg_fuer({"land": f.get("land"), "sprache": f.get("sprache"), "email": ((f.get("kontakte") or {}).get("emails") or [""])[0]})
    return dict(f, weg=weg, weg_grund=grund)


def stand():
    s = store.lesen()
    k = kennzahlen(s)
    e = dict(s["einstellungen"])
    for g in GEHEIM:
        e[g] = "••••" if e.get(g) else ""
    return {
        "einstellungen": e, "auftraege": s["auftraege"], "kunden": [dict(k, ref_link=extras.empfehlungslink(s, k.get("email"))) for k in s["kunden"]], "verlauf": s["verlauf"][:60],
        "zahlungen": s.get("zahlungen", [])[:300],
        "ausgaben": s.get("ausgaben", [])[:300],
        "leads": [dict(l, weg=kontakt.weg_fuer(l)[0], weg_grund=kontakt.weg_fuer(l)[1], dm=kontakt.dm_ziel(l),
                       gesperrt=radar.gesperrt(s, l.get("kanal_id"), l.get("email"))) for l in s.get("leads", [])],
        "radar": {"funde": [_fund_mit_weg(f) for f in s.get("radar_funde", []) if f.get("status") == "neu"][:300],
                  "verbraucht": radar.verbraucht(s), "kontingent": radar.TAGESKONTINGENT, "puffer": radar.PUFFER,
                  "letzter_lauf": (s.get("radar") or {}).get("letzter_lauf", ""), "fehler": (s.get("radar") or {}).get("fehler", ""),
                  "funde_gesamt": (s.get("radar") or {}).get("funde_gesamt", 0), "lauf": dict(radar.lauf),
                  "ignoriert": sum(1 for f in s.get("radar_funde", []) if f.get("status") == "ignoriert")},
        "sperrliste": s.get("sperrliste", []),
        "kontakt": {"trichter": kontakt.trichter(s), "auswertung": kontakt.auswertung(s), "opt_out": kontakt.OPT_OUT,
                    "adresse": kontakt.adresse(s["einstellungen"])},
        "akquise": dict(akquise.lauf), "freisteller": freisteller.verfuegbar(),
        "rechnungen": s.get("rechnungen", [])[:300],
        "plan": s.get("plan") or {},
        "mail": {"letzte_pruefung": s["mail"]["letzte_pruefung"], "fehler": s["mail"]["fehler"],
                 "laeuft": status["mail_laeuft"]},
        "kennzahlen": k, "version": VERSION, "bruecke": extras.bruecke(s, k),
        "aufgaben": sorted(melder.anlaesse(s), key=lambda a: not a["wichtig"]),
        "melder": {"fehler": s.get("melder_fehler", ""), "offen": len(melder.anlaesse(s)),
                   "zuletzt": next((v["zeit"] for v in s["verlauf"] if v["text"].startswith("Benachrichtigt")), "")},
        "optionen": {"pakete": planer.PAKETE, "vorlagen": planer.VORLAGEN, "stile": planer.STILE, "schriften": planer.SCHRIFTEN,
                     "kategorien_ausgaben": ["Software & KI", "Werbung", "Technik", "Material", "Gebühren", "Sonstiges"],
                     "kategorien_einnahmen": ["Thumbnails", "Abo", "Extra-Wunsch", "Sonstiges"],
                     "emojis": sorted(f[:-4] for f in os.listdir(os.path.join(render.ASSETS, "emoji")) if f.endswith(".png"))},
    }


# ======================= Website-Editor =======================
website_cache = {}


def _gh_einstellungen():
    e = store.lesen()["einstellungen"]
    if not e.get("github_token"):
        raise ValueError("Für den Website-Editor fehlt der GitHub-Token (Einstellungen).")
    return e["github_token"], e["github_repo"], e["github_branch"], e["github_datei"]


def website_laden():
    inhalt, sha = website.laden(*_gh_einstellungen())
    website_cache.update(inhalt=inhalt, sha=sha)
    return inhalt, sha


def website_speichern(d):
    """Änderungen immer auf den frischesten Stand anwenden und committen. Bei einem Wettlauf einmal neu versuchen."""
    token, repo, branch, datei = _gh_einstellungen()
    config, texte, bilder = d.get("config") or {}, d.get("texte") or {}, d.get("bilder") or {}
    bewertungen = (store.lesen().get("plan") or {}).get("bewertungen") or [] if d.get("reviews") else None
    cases = extras.cases_fuer_website(store.lesen()) if d.get("cases") else None
    works = extras.works_fuer_website(store.lesen()) if d.get("works") else None
    stats = extras.stats_fuer_website(store.lesen()) if cases is not None or works is not None else None
    if not (config or texte or bilder or bewertungen is not None or cases is not None or works is not None):
        raise ValueError("Keine Änderungen.")
    teile = ([f"{len(config)} Einstellung(en)"] if config else []) + ([f"{len(texte)} Text(e)"] if texte else []) + \
            ([f"{len(bilder)} Bild(er)"] if bilder else []) + (["Bewertungen"] if bewertungen is not None else []) + \
            (["Ergebnisse"] if cases is not None else []) + (["Galerie"] if works is not None else [])
    for versuch in range(2):
        inhalt, sha = website.laden(token, repo, branch, datei)
        neu = website.config_setzen(inhalt, config) if config else inhalt
        neu = website.texte_setzen(neu, texte) if texte else neu
        for name, data_url in bilder.items():
            neu = website.bild_setzen(neu, name, data_url)
        if bewertungen is not None:
            neu = website.reviews_setzen(neu, bewertungen)
        if cases is not None:
            neu = website.cases_setzen(neu, cases)
        if works is not None:
            neu = website.works_setzen(neu, works)
        if stats is not None:
            neu = website.stats_setzen(neu, stats)
        try:
            commit = website.speichern(token, repo, branch, datei, neu, sha, "Website-Editor: " + ", ".join(teile) + " geändert")
            break
        except website.WebsiteFehler as ex:
            if versuch or "422" not in str(ex) and "409" not in str(ex):
                raise
    website_cache.update(inhalt=neu, sha=commit)
    with store.aendern() as s:  # Preise der App mitziehen, damit Zahlungen und Kennzahlen stimmen
        for web_key, app_key in (("preisEinzel", "preis_einzel"), ("preisAbo", "preis_abo"), ("preisStarter", "preis_starter"),
                                 ("preisAboStarter", "preis_abo_starter"), ("aboLimit", "abo_limit"),
                                 ("preisMini", "preis_mini"), ("miniLimit", "mini_limit")):
            if web_key in config:
                s["einstellungen"][app_key] = float(str(config[web_key]).replace(",", "."))
        if cases is not None:
            for f in s.get("fallstudien", []):
                f["online"] = bool(f.get("erlaubt"))
        if works is not None:
            online = {w["bild"] for w in works}
            for g in s.get("galerie", []):
                g["online"] = g.get("bild") in online
        store.ereignis(s, "Website geändert: " + ", ".join(teile))
    return dict(website.lesen(neu), sha=commit, url=store.lesen()["einstellungen"]["website_url"], stand=stand())


# ======================= Website =======================
class Handler(BaseHTTPRequestHandler):
    server_version = "ThumbnailZentrale"

    def log_message(self, *a):
        pass

    def _auth(self):
        if not PASSWORD:
            return True
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                if base64.b64decode(h[6:]).decode().split(":", 1)[1] == PASSWORD:
                    return True
            except Exception:
                pass
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Thumbnail-Zentrale"')
        self.end_headers()
        return False

    def _senden(self, code, body, typ="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _datei(self, pfad, download=False):
        if not os.path.isfile(pfad):
            return self._senden(404, {"fehler": "nicht gefunden"})
        typ = mimetypes.guess_type(pfad)[0] or "application/octet-stream"
        with open(pfad, "rb") as f:
            daten = f.read()
        extra = {"Content-Disposition": f'attachment; filename="{os.path.basename(pfad)}"'} if download else {}
        self._senden(200, daten, typ, extra)

    def _json(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def do_GET(self):
        if not self._auth():
            return
        url = urllib.parse.urlparse(self.path)
        p = urllib.parse.unquote(url.path)
        q = urllib.parse.parse_qs(url.query)
        if p in ("/", "/index.html"):
            return self._datei(os.path.join(WEB, "index.html"))
        if p.startswith("/web/") and ".." not in p:
            return self._datei(os.path.join(WEB, p[5:]))
        if p.startswith("/assets/") and ".." not in p:
            return self._datei(os.path.join(render.ASSETS, p[8:]))
        m = re.match(r"^/rechnungen/(RE-[\d\-]+\.pdf)$", p)
        if m:
            return self._datei(os.path.join(store.RECHNUNGEN, m.group(1)), download="download" in q)
        m = re.match(r"^/dateien/([\w\-]+)/([\w.\-]+)$", p)
        if m:
            return self._datei(os.path.join(store.AUFTRAEGE, m.group(1), m.group(2)), download="download" in q)
        m = re.match(r"^/leads/([\w\-]+)/([\w.\-]+)$", p)
        if m:
            return self._datei(os.path.join(store.DATA, "leads", m.group(1), m.group(2)), download="download" in q)
        if p == "/api/finanzen.csv":
            return self._senden(200, finanzen_csv(), "text/csv; charset=utf-8",
                                {"Content-Disposition": f'attachment; filename="finanzen-{dt.date.today().isoformat()}.csv"'})
        if p == "/api/stand":
            return self._senden(200, stand())
        if p in ("/api/einnahmen.csv", "/einnahmen/druck", "/api/einnahmen.pdf"):
            jahr = (q.get("jahr") or [""])[0] or str(dt.date.today().year)
            monat = (q.get("monat") or [""])[0]
            if not re.fullmatch(r"\d{4}", jahr) or (monat and not re.fullmatch(r"\d{1,2}", monat)):
                return self._senden(400, {"fehler": "Zeitraum stimmt nicht"})
            name = f"einnahmen-{jahr}" + (f"-{int(monat):02d}" if monat else "")
            s = store.lesen()
            if p.endswith(".csv"):
                return self._senden(200, extras.einnahmen_csv(s, jahr, monat), "text/csv; charset=utf-8",
                                    {"Content-Disposition": f'attachment; filename="{name}.csv"'})
            if p.endswith(".pdf"):
                ziel = os.path.join(store.DATA, name + ".pdf")
                try:
                    render.als_pdf(extras.einnahmen_html(s, jahr, monat), ziel)
                    return self._datei(ziel, download=True)
                except Exception:
                    traceback.print_exc()  # ohne Chromium: druckbare Seite, im Browser „Als PDF speichern“
            return self._senden(200, extras.einnahmen_html(s, jahr, monat, drucken=True), "text/html; charset=utf-8")
        m = re.match(r"^/api/website/bild/([\w\-]+)$", p)
        if m:
            src = website.bild_daten(website_cache.get("inhalt", ""), m.group(1))
            if re.fullmatch(r"[\w\-/]+\.(webp|jpe?g|png)", src or ""):  # Bild liegt als Datei auf der Website
                basis = (store.lesen()["einstellungen"].get("website_url") or "").rstrip("/")
                self.send_response(302)
                self.send_header("Location", basis + "/" + src)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if not src.startswith("data:"):
                return self._senden(404, {"fehler": "nicht gefunden"})
            kopf, daten = src.split(",", 1)
            return self._senden(200, base64.b64decode(daten), kopf[5:].split(";")[0], {"Cache-Control": "max-age=60"})
        self._senden(404, {"fehler": "nicht gefunden"})

    def do_POST(self):
        if not self._auth():
            return
        p = urllib.parse.urlparse(self.path).path
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        try:
            return self._post(p, q)
        except Exception as ex:
            traceback.print_exc()
            self._senden(400, {"fehler": str(ex)})

    def _post(self, p, q):
        if p == "/api/vorschau":
            d = self._json()
            e = planer.entwurf_pruefen(d.get("entwurf") or {})
            foto_url = f"/dateien/{d['auftrag']}/" if re.fullmatch(r"[\w\-]+", d.get("auftrag", "")) else ""
            if re.fullmatch(r"[\w\-]+", d.get("lead", "")):
                foto_url = f"/leads/{d['lead']}/"
            return self._senden(200, render.thumbnail_html(e, "/assets/", foto_url), "text/html; charset=utf-8")

        if p == "/api/auftrag":  # Auftrag von Hand anlegen
            d = self._json()
            b = {k: str(d.get(k, "")).strip() for k in ("name", "kanal", "email", "thema", "wuensche") + EXTRA_FELDER}
            b["email"] = b["email"].lower()
            if b["bildtext"] and "text:" not in b["wuensche"].lower():
                b["wuensche"] = (b["wuensche"] + "\n" if b["wuensche"] else "") + "Text: " + b["bildtext"]
            b["paket"] = d.get("paket") if d.get("paket") in planer.PAKETE else "Einzel-Thumbnail"
            return self._senden(200, {"id": auftrag_anlegen(b, im_hintergrund=True)})

        m = re.match(r"^/api/auftrag/([\w\-]+)/(\w+)(?:/(\d))?$", p)
        if m:
            return self._auftrag_aktion(m.group(1), m.group(2), int(m.group(3)) if m.group(3) else None, q)

        if p == "/api/kunde":
            d = self._json()
            with store.aendern() as s:
                k = store.kunde_fuer(s, d.get("email"), anlegen={})
                for feld in ("name", "kanal", "paket", "abo_status", "abo_seit", "bezahlt_bis", "notiz", "kuendigt_zum", "abo_betrag", "abo_art", "gepflegt"):
                    if feld in d:
                        k[feld] = str(d[feld])
                if d.get("loeschen"):
                    s["kunden"].remove(k)
            return self._senden(200, stand())

        if p == "/api/abo-zahlung":  # ein Abo-Monat ist bezahlt: Zahlung buchen, "bezahlt bis" einen Monat weiter
            d = self._json()
            with store.aendern() as s:
                k = store.kunde_fuer(s, d.get("email"))
                if not k:
                    raise ValueError("Kunde nicht gefunden")
                r = next((r for r in reversed(s["rechnungen"]) if r["email"] == k["email"] and r.get("abo")
                          and not r.get("bezahlt") and not r.get("storniert")), None)
                if r:  # offene Abo-Rechnung vorhanden: die gilt als bezahlt
                    rechnung_bezahlt(s, r)
                    return self._senden(200, stand())
                betrag = float(d.get("betrag") or abo_konditionen(k, s["einstellungen"])[1])
                zahlung_buchen(s, betrag, k["email"], f"Abo {k['kanal'] or k['name'] or k['email']}")
                start = max(dt.date.today(), _datum(k.get("bezahlt_bis")) or dt.date.today())
                k["bezahlt_bis"] = _monat_weiter(start).isoformat()
                k["abo_status"] = "aktiv"
                k["paket"] = "Abo"
                k["abo_seit"] = k.get("abo_seit") or dt.date.today().isoformat()
            return self._senden(200, stand())

        if p == "/api/zahlung":  # sonstige Zahlung von Hand, oder löschen
            d = self._json()
            with store.aendern() as s:
                if d.get("loeschen"):
                    s["zahlungen"] = [z for z in s["zahlungen"] if z["id"] != d["loeschen"]]
                else:
                    betrag = float(str(d.get("betrag") or 0).replace(",", "."))
                    if betrag <= 0:
                        raise ValueError("Bitte einen Betrag über 0 eintragen.")
                    zahlung_buchen(s, betrag, d.get("email", ""), str(d.get("text") or "Einnahme"),
                                   datum=str(d.get("datum") or ""), kategorie=str(d.get("kategorie") or "Sonstiges"))
            return self._senden(200, stand())

        if p == "/api/ausgabe":  # Ausgabe eintragen oder löschen
            d = self._json()
            with store.aendern() as s:
                if d.get("loeschen"):
                    s["ausgaben"] = [x for x in s["ausgaben"] if x["id"] != d["loeschen"]]
                else:
                    betrag = float(str(d.get("betrag") or 0).replace(",", "."))
                    if betrag <= 0:
                        raise ValueError("Bitte einen Betrag über 0 eintragen.")
                    datum = str(d.get("datum") or "") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(d.get("datum") or "")) else dt.date.today().isoformat()
                    s["ausgaben"].append({"id": store.neue_id(), "datum": datum, "betrag": round(betrag, 2),
                                          "text": str(d.get("text") or "Ausgabe")[:120], "kategorie": str(d.get("kategorie") or "Sonstiges")[:40]})
                    s["ausgaben"].sort(key=lambda x: x["datum"], reverse=True)
                    store.ereignis(s, f"Ausgabe {rechnung.euro(betrag)}: {d.get('text') or 'Ausgabe'}")
            return self._senden(200, stand())

        if p == "/api/leads/import":
            n_bytes = int(self.headers.get("Content-Length") or 0)
            if not 0 < n_bytes < 10_000_000:
                raise ValueError("Datei fehlt oder ist zu groß.")
            neu, ergaenzt = akquise.importieren((q.get("name") or ["liste.xlsx"])[0], self.rfile.read(n_bytes))
            return self._senden(200, dict(stand(), ergebnis=f"{neu} neue Creator, {ergaenzt} ergänzt"))

        if p == "/api/lead":
            neu_id = akquise.anlegen(self._json())
            return self._senden(200, dict(stand(), id=neu_id))

        if p == "/api/akquise/stapel":
            d = self._json()
            n = akquise.stapel(max(1, min(20, int(d.get("anzahl") or 5))), d.get("ids") or None)
            return self._senden(200, dict(stand(), ergebnis=n))

        m = re.match(r"^/api/lead/([\w\-]+)/(\w+)$", p)
        if m:
            return self._lead_aktion(m.group(1), m.group(2), q)

        if p == "/api/radar/suchen":  # Radar jetzt laufen lassen (im Hintergrund)
            d = self._json()
            if radar.lauf["aktiv"]:
                raise ValueError("Das Radar sucht gerade schon.")
            if not store.lesen()["einstellungen"].get("youtube_schluessel"):
                raise ValueError("Für das Radar fehlt der YouTube-API-Schlüssel (Einstellungen → YouTuber-Radar).")
            begriff = str(d.get("begriff") or "").strip()[:60] or None

            def los():
                try:
                    radar.suchen(begriff=begriff)
                except Exception:
                    traceback.print_exc()
            radar.lauf.update(aktiv=True, text="startet")
            threading.Thread(target=los, daemon=True).start()
            return self._senden(200, stand())

        if p == "/api/radar/test":  # Schlüssel prüfen (kostet 1 Einheit)
            d = self._json()
            schluessel = str(d.get("schluessel") or "").strip()
            if not schluessel or schluessel == "••••":
                schluessel = store.lesen()["einstellungen"].get("youtube_schluessel")
            if not schluessel:
                raise ValueError("Trag zuerst den YouTube-API-Schlüssel ein.")
            radar._api("channels", schluessel, part="id", id="UC_x5XG1OV2P6uZZ5FSM9Ttw")
            return self._senden(200, dict(stand(), ergebnis="Schlüssel funktioniert."))

        m = re.match(r"^/api/radar/([\w\-]+)/(kontaktieren|ignorieren|sperren)$", p)
        if m:
            f_id, aktion = m.groups()
            if aktion == "kontaktieren":
                neu_id = kontakt.aus_fund(f_id)
                return self._senden(200, dict(stand(), id=neu_id))
            if aktion == "ignorieren":
                radar.ignorieren(f_id)
            else:
                with store.aendern() as s:
                    f = radar.fund(s, f_id)
                    if f:
                        radar.sperren(s, f["kanal_id"], kanal=f["kanal"], grund="Von dir gesperrt")
            return self._senden(200, stand())

        if p == "/api/radar/alle_ignorieren":
            bis = int(self._json().get("bis_punkte") or 4)
            with store.aendern() as s:
                for f in s.get("radar_funde", []):
                    if f.get("status") == "neu" and f.get("punkte", 0) <= bis:
                        f["status"] = "ignoriert"
            return self._senden(200, stand())

        m = re.match(r"^/api/kontakt/([\w\-]+)/(vorbereiten|speichern|gesendet|kein_kontakt)$", p)
        if m:
            l_id, aktion = m.groups()
            d = self._json()
            nach = bool(d.get("nachfassen"))
            if not akquise.lead(store.lesen(), l_id):
                return self._senden(404, {"fehler": "Creator nicht gefunden"})
            if aktion == "vorbereiten":
                kontakt.vorbereiten(l_id, nach)
            elif aktion == "speichern":
                kontakt.speichern(l_id, d.get("betreff"), d.get("text"), nach)
            elif aktion == "gesendet":
                if "text" in d or "betreff" in d:
                    kontakt.speichern(l_id, d.get("betreff"), d.get("text"), nach)
                kontakt.als_gesendet(l_id, nach)
            else:
                kontakt.kein_kontakt(l_id)
            return self._senden(200, stand())

        if p == "/api/erfolg/messen":
            n = extras.erfolge_messen()
            return self._senden(200, dict(stand(), ergebnis=f"{n} Video(s) gemessen" if n else "Heute schon gemessen, nichts Neues."))
        if p == "/api/fallstudie":
            d = self._json()
            if d.get("loeschen"):
                with store.aendern() as s:
                    s["fallstudien"] = [f for f in s.get("fallstudien", []) if f["id"] != d["loeschen"]]
                return self._senden(200, stand())
            a_id = str(d.get("auftrag") or "")
            a = store.auftrag(store.lesen(), a_id)
            if not a:
                raise ValueError("Auftrag nicht gefunden.")
            n = max(0, min(2, int(d.get("variante") or 0)))
            bild = png_pfad(a_id, n)
            extras.fallstudie_anlegen(a_id, n, bool(d.get("erlaubt")), bild if os.path.isfile(bild) else "")
            return self._senden(200, stand())
        if p == "/api/galerie":  # echtes Kunden-Thumbnail in die Website-Galerie (nur mit Erlaubnis)
            d = self._json()
            if d.get("loeschen"):
                with store.aendern() as s:
                    s["galerie"] = [g for g in s.get("galerie", []) if g["id"] != d["loeschen"]]
                return self._senden(200, stand())
            a_id = str(d.get("auftrag") or "")
            if not store.auftrag(store.lesen(), a_id):
                raise ValueError("Auftrag nicht gefunden.")
            n = max(0, min(2, int(d.get("variante") or 0)))
            bild = png_pfad(a_id, n)
            extras.galerie_anlegen(a_id, n, bool(d.get("erlaubt")), bild if os.path.isfile(bild) else "")
            return self._senden(200, stand())
        if p == "/api/melder/test":  # Test-Meldung aufs Handy / in die Mail
            melder.testen()
            return self._senden(200, dict(stand(), ok="Test geschickt. Schau aufs Handy bzw. in dein Postfach."))

        if p == "/api/idee":  # Ideen-Funk
            d = self._json()
            with store.aendern() as s:
                ideen = s.setdefault("ideen", [])
                if d.get("text"):
                    text = str(d["text"]).strip()[:1000]
                    ideen.insert(0, {"id": store.neue_id(), "zeit": store.jetzt(), "text": text, "kategorie": extras.kategorie(text)})
                if d.get("loeschen"):
                    ideen[:] = [i for i in ideen if i["id"] != d["loeschen"]]
                if d.get("sortieren"):
                    for i in ideen:
                        i["kategorie"] = extras.kategorie(i["text"])
                del ideen[500:]
            return self._senden(200, stand())

        if p == "/api/sperrliste/entfernen":
            d = self._json()
            with store.aendern() as s:
                s["sperrliste"] = [x for x in s.get("sperrliste", []) if not (
                    (d.get("kanal_id") and x.get("kanal_id") == d["kanal_id"]) or (d.get("email") and x.get("email") == d["email"]) or
                    (d.get("kanal") and not x.get("kanal_id") and not x.get("email") and x.get("kanal") == d["kanal"]))]
            return self._senden(200, stand())

        if p == "/api/einstellungen":
            d = self._json()
            with store.aendern() as s:
                e = s["einstellungen"]
                for k, v in d.items():
                    if k not in e or (k in GEHEIM and v in ("", "••••")):  # leer = unverändert
                        continue
                    if isinstance(e[k], bool):
                        v = bool(v)
                    elif isinstance(e[k], (int, float)) and not isinstance(e[k], bool):
                        v = float(v) if "." in str(v) else int(v or 0)
                    else:
                        v = str(v).strip() if k not in TEXT_EINSTELLUNGEN else str(v)
                    if k == "app_passwort":
                        v = mail.passwort_pruefen(v)
                    if k == "iban" and v:
                        if not rechnung.iban_gueltig(v):
                            raise ValueError("Die IBAN stimmt nicht. Bitte nochmal prüfen.")
                        v = rechnung.iban_schoen(v)
                    e[k] = v
            return self._senden(200, stand())

        if p == "/api/plan":  # Fahrplan abhaken, Nachrichten zählen, Bewertungen sammeln
            d = self._json()
            with store.aendern() as s:
                plan = s.setdefault("plan", {"schritte": {}, "nachrichten": {}, "bewertungen": []})
                if "schritt" in d:
                    plan["schritte"][str(d["schritt"])[:40]] = bool(d.get("fertig"))
                if "nachrichten" in d:
                    tag = str(d.get("tag") or dt.date.today().isoformat())[:10]
                    plan["nachrichten"][tag] = max(0, int(plan["nachrichten"].get(tag) or 0) + int(d["nachrichten"]))
                if d.get("bewertung"):
                    b = d["bewertung"]
                    text = str(b.get("text") or "").strip()[:600]
                    if not text:
                        raise ValueError("Bitte den Text der Bewertung eintragen.")
                    plan["bewertungen"].insert(0, {"id": store.neue_id(), "datum": dt.date.today().isoformat(), "text": text,
                                                   "name": str(b.get("name") or "").strip()[:80],
                                                   "kanal": str(b.get("kanal") or "").strip()[:80],
                                                   "sterne": max(1, min(5, int(b.get("sterne") or 5))),
                                                   "erlaubt": bool(b.get("erlaubt"))})
                    store.ereignis(s, f"Neue Bewertung von {b.get('kanal') or b.get('name') or 'einem Kunden'}")
                if d.get("bewertung_loeschen"):
                    plan["bewertungen"] = [x for x in plan["bewertungen"] if x["id"] != d["bewertung_loeschen"]]
            return self._senden(200, stand())

        if p == "/api/mail/pruefen":
            ergebnis = mail_pruefen()
            return self._senden(200, dict(stand(), ergebnis=ergebnis))

        if p == "/api/rechnung":
            d = self._json()
            if d.get("abo_email"):  # Monatsrechnung fürs Abo
                abo_rechnung(d["abo_email"], senden=d.get("modus") == "senden")
                return self._senden(200, stand())
            if d.get("auftrag"):  # nur Rechnung erstellen, ohne Mail
                rechnung_fuer_auftrag(d["auftrag"])
                return self._senden(200, stand())
            with store.aendern() as s:
                r = next((r for r in s["rechnungen"] if r["id"] == d.get("id")), None)
                if not r:
                    raise ValueError("Rechnung nicht gefunden")
                if "bezahlt" in d:
                    rechnung_bezahlt(s, r, bool(d["bezahlt"]))
                if d.get("storniert") and not r.get("bezahlt"):
                    r["storniert"] = dt.date.today().isoformat()
                    store.ereignis(s, f"Rechnung {r['nr']} storniert", r.get("auftrag", ""))
            if d.get("neu_bauen"):
                rechnung_pdf(d["id"])
            return self._senden(200, stand())

        if p == "/api/website":  # Website frisch von GitHub laden
            inhalt, sha = website_laden()
            return self._senden(200, dict(website.lesen(inhalt), sha=sha, url=store.lesen()["einstellungen"]["website_url"]))

        if p == "/api/website/speichern":
            return self._senden(200, website_speichern(self._json()))

        if p == "/api/mail/test":
            e = store.lesen()["einstellungen"]
            imap = mail.verbinden(e["gmail"], e["app_passwort"])
            ordner = mail.entwuerfe_ordner(imap)
            imap.logout()
            return self._senden(200, {"ok": True, "entwuerfe": ordner})

        self._senden(404, {"fehler": "unbekannt"})

    def _lead_aktion(self, l_id, aktion, q):
        if not akquise.lead(store.lesen(), l_id):
            return self._senden(404, {"fehler": "Creator nicht gefunden"})
        if aktion == "redesign":
            akquise.redesign(l_id)
        elif aktion == "original":  # eigenes Original-Bild hochladen (wenn YouTube nicht erreichbar ist)
            n_bytes = int(self.headers.get("Content-Length") or 0)
            if not 0 < n_bytes < 20_000_000:
                raise ValueError("Bild fehlt oder ist größer als 20 MB.")
            akquise.redesign(l_id, original=self.rfile.read(n_bytes))
        elif aktion == "video":
            akquise.neuestes_video(l_id)
        elif aktion == "mail":
            akquise.mail_schreiben(l_id, mit_ki=self._json().get("ki", True))
        elif aktion == "speichern":  # Felder, Mail-Text oder Status ändern
            d = self._json()
            with store.aendern() as s:
                x = akquise.lead(s, l_id)
                for feld in ("kanal", "link", "nische", "email", "ansprechpartner", "videotitel", "video_link", "notiz", "followup", "prioritaet",
                             "land", "sprache"):
                    if feld in d:
                        x[feld] = str(d[feld]).strip().lower() if feld in ("email", "sprache") else str(d[feld]).strip().upper() if feld == "land" else str(d[feld]).strip()
                if "betreff" in d or "text" in d:
                    x["mail"] = dict(x.get("mail") or {}, betreff=str(d.get("betreff", (x.get("mail") or {}).get("betreff", ""))),
                                     text=str(d.get("text", (x.get("mail") or {}).get("text", ""))))
            if d.get("status"):
                akquise.status_setzen(l_id, d["status"])
            if any(k in d for k in ("land", "sprache", "email", "kanal", "ansprechpartner", "videotitel")) and \
                    (akquise.lead(store.lesen(), l_id) or {}).get("kontakt"):
                kontakt.vorbereiten(l_id)  # Angaben geändert: Text und Prüfung neu
        elif aktion == "entwurf":  # Gmail-Entwurf (nie senden)
            d = self._json()
            akquise.gmail_entwurf(l_id, d.get("betreff") or None, d.get("text") or None)
        elif aktion == "nachfassen":
            akquise.gmail_entwurf(l_id, nachfassen=True)
            akquise.status_setzen(l_id, "nachgefasst")
        elif aktion == "design":  # im Editor geändertes Redesign speichern
            akquise.entwurf_aendern(l_id, self._json().get("entwurf") or {})
        elif aktion == "ki":
            s = store.lesen()
            schluessel = s["einstellungen"].get("ki_schluessel")
            if not schluessel:
                raise ValueError("Dafür fehlt der KI-Schlüssel (Einstellungen).")
            x = akquise.lead(s, l_id)
            fotos = [f for f in ("person-frei.png", "original.jpg") if os.path.exists(os.path.join(akquise.ordner(l_id), f))]
            neu = ki.aenderung(schluessel, (x.get("redesign") or {}).get("entwurf") or {}, self._json().get("wunsch", ""), fotos, x.get("videotitel", ""))
            akquise.entwurf_aendern(l_id, neu)
        elif aktion == "loeschen":
            akquise.loeschen(l_id)
        else:
            return self._senden(404, {"fehler": "unbekannte Aktion"})
        self._senden(200, stand())

    def _auftrag_aktion(self, a_id, aktion, n, q):
        s = store.lesen()
        a = store.auftrag(s, a_id)
        if not a:
            return self._senden(404, {"fehler": "Auftrag nicht gefunden"})

        if aktion == "entwurf":  # Entwurf aus dem Editor speichern und neu rendern
            e = planer.entwurf_pruefen(self._json().get("entwurf") or {})
            with store.aendern() as s:
                x = store.auftrag(s, a_id)
                x["entwuerfe"][n]["entwurf"] = e
                x["geoeffnet"] = True
                if x["status"] == "in_gmail":  # der Gmail-Entwurf ist jetzt veraltet
                    x["status"] = "bereit"
            rendern(a_id, [n])
        elif aktion == "ki":
            d = self._json()
            schluessel = s["einstellungen"].get("ki_schluessel")
            if not schluessel:
                raise ValueError("Für Änderungen in eigenen Worten fehlt der KI-Schlüssel (Einstellungen).")
            neu = ki.aenderung(schluessel, a["entwuerfe"][n]["entwurf"], d.get("wunsch", ""), fotos_von(a), a.get("thema", ""))
            with store.aendern() as s:
                store.auftrag(s, a_id)["entwuerfe"][n]["entwurf"] = neu
            rendern(a_id, [n])
        elif aktion == "neuplanen":  # alle drei Entwürfe neu (mit KI, wenn Schlüssel da)
            d = self._json()
            with store.aendern() as s:
                x = store.auftrag(s, a_id)
                x.update({k: str(d[k]) for k in ("name", "kanal", "thema", "wuensche") if k in d})
            aufbereiten(a_id, mit_ki=d.get("ki", True))
        elif aktion == "gmail":
            d = self._json()
            nummern = [int(x) for x in d.get("varianten", [])] or None
            gmail_entwurf(a_id, nummern, d.get("text") or None)
        elif aktion == "versand":  # Fenster "Per Mail senden": Text, Betreff, Bilder, eigene Anhänge
            d = self._json()
            extra = []
            for x in d.get("extra", [])[:10]:
                daten = base64.b64decode(str(x.get("daten", "")).split(",")[-1])
                if len(daten) > 20_000_000:
                    raise ValueError("Ein Anhang ist größer als 20 MB.")
                extra.append((re.sub(r"[^\w.\- ]", "_", os.path.basename(str(x.get("name") or "anhang")))[-80:], daten))
            gmail_entwurf(a_id, [int(x) for x in d.get("varianten", [])], str(d.get("text") or "") or None,
                          str(d.get("betreff") or "") or None, extra, senden=d.get("modus") == "senden",
                          mit_rechnung=bool(d.get("rechnung")), art=str(d.get("art") or "fertig"))
        elif aktion == "mailvorschlag":
            e = s["einstellungen"]
            offen = next((r for r in s["rechnungen"] if r["auftrag"] == a_id and not r.get("storniert")), None)
            fertig = a["status"] in ("in_gmail", "geliefert") or bool(a.get("geoeffnet"))
            return self._senden(200, {
                "betreff": a["mail"].get("betreff") or f"Dein Thumbnail{(' für ' + a['kanal']) if a.get('kanal') else ''}",
                "text": antwort_text(s, a, liefer_vorlage(e, a) if fertig or a["paket"] == "Kanal-Starter-Paket" else e["antwort_text"]),
                "rechnung": a["paket"] not in ("Monats-Abo", "Gratis-Probe") and not a.get("bezahlt"),
                "rechnung_moeglich": a["paket"] not in ("Monats-Abo", "Gratis-Probe"),
                "paket": a["paket"],
                "rechnung_nr": offen["nr"] if offen else rechnung.naechste_nummer(s),
                "rechnung_betrag": offen["betrag"] if offen else float(paket_preis(e, a["paket"])),
                "rechnung_vorhanden": bool(offen),
                "iban": bool(e.get("iban")), "direkt": bool(e.get("direkt_senden")),
                "vorlagen": {"erste": antwort_text(s, a, e["antwort_text"]), "fertig": antwort_text(s, a, liefer_vorlage(e, a)),
                             "korrektur": antwort_text(s, a, e.get("korrektur_text") or e["antwort_text"])},
                "vorschlag_art": "fertig" if a["status"] in ("geliefert",) or a["paket"] == "Kanal-Starter-Paket" else
                                 ("korrektur" if a.get("gesendet") or a.get("gmail_entwurf") or any(c["von"] == "kunde" for c in a["aenderungen"]) else "erste"),
            })
        elif aktion == "status":
            d = self._json()
            with store.aendern() as s:
                x = store.auftrag(s, a_id)
                if d.get("status") in ("neu", "freigabe", "bereit", "in_gmail", "beim_kunden", "aenderung", "geliefert", "archiv"):
                    x["status"] = d["status"]
                    if d["status"] == "geliefert" and not x.get("geliefert"):
                        x["geliefert"] = store.jetzt()
                        store.ereignis(s, f"Geliefert: {x['kanal'] or x['email']}", a_id)
                r = next((r for r in s["rechnungen"] if r["auftrag"] == a_id and not r.get("storniert")), None)
                if "bezahlt" in d and r:
                    rechnung_bezahlt(s, r, bool(d["bezahlt"]))
                elif "bezahlt" in d and bool(d["bezahlt"]) != bool(x.get("bezahlt")):
                    x["bezahlt"] = bool(d["bezahlt"])
                    if x["paket"] != "Monats-Abo":  # Einzel-Thumbnail: Zahlung verbuchen bzw. zurücknehmen
                        if x["bezahlt"]:
                            zahlung_buchen(s, float(s["einstellungen"].get("preis_einzel") or 0), x["email"],
                                           f"Einzel-Thumbnail {x['kanal'] or x['name']}", a_id)
                        else:
                            s["zahlungen"] = [z for z in s["zahlungen"] if z.get("auftrag") != a_id]
                if "email" in d:
                    x["email"] = str(d["email"]).strip().lower()
                if "geoeffnet" in d:
                    x["geoeffnet"] = bool(d["geoeffnet"])
        elif aktion == "notiz":
            text = str(self._json().get("text", "")).strip()
            if text:
                with store.aendern() as s:
                    store.auftrag(s, a_id)["aenderungen"].append({"zeit": store.jetzt(), "von": "du", "text": text, "fotos": []})
        elif aktion == "foto":
            n_bytes = int(self.headers.get("Content-Length") or 0)
            if not 0 < n_bytes < 20_000_000:
                raise ValueError("Bild fehlt oder ist größer als 20 MB.")
            name = foto_speichern(a_id, (q.get("name") or ["foto.jpg"])[0], self.rfile.read(n_bytes))
            with store.aendern() as s:
                store.auftrag(s, a_id)["fotos"].append(name)
        elif aktion == "video":  # Erfolgs-Beweis: Video-Link zum gelieferten Thumbnail
            extras.video_setzen(a_id, str(self._json().get("url") or "").strip())
        elif aktion == "loeschen":
            with store.aendern() as s:
                s["auftraege"] = [x for x in s["auftraege"] if x["id"] != a_id]
        else:
            return self._senden(404, {"fehler": "unbekannte Aktion"})
        self._senden(200, stand())


def main():
    store.lesen()
    melder.thema_sichern()
    threading.Thread(target=zeitplan, daemon=True).start()
    print(f"Thumbnail-Zentrale läuft auf Port {PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
