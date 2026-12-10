"""Kommandobrücke + Extras (Serie, Logbuch, Monatsziel, Einnahmen-Buch, Erfolgs-Beweis, Ideen, Kunden-Wetter, Vorlagen-Quoten).

  python3 tests/test_bruecke.py
"""
import datetime as dt
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER))
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="tz-bruecke-")
os.environ["PORT"] = "18094"

import extras  # noqa: E402
import radar  # noqa: E402
import server  # noqa: E402
import store  # noqa: E402

HEUTE = dt.date.today()
VIEWS = {"dQw4w9WgXcQ": 1000}
aufrufe_api = []


def fake_api(art, schluessel, **p):
    assert art == "videos" and "statistics" in p["part"], (art, p)
    aufrufe_api.append(p["id"])
    radar._buchen(1)
    return {"items": [{"id": i, "statistics": {"viewCount": str(VIEWS[i])}, "snippet": {"title": "Mein Test-Video"}}
                      for i in p["id"].split(",") if i in VIEWS]}


def post(pfad, daten, fehler_ok=False):
    req = urllib.request.Request(f"http://127.0.0.1:18094{pfad}", data=json.dumps(daten).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as ex:
        body = json.loads(ex.read())
        if fehler_ok:
            return body
        raise AssertionError(f"{pfad}: {body}")


def get(pfad):
    with urllib.request.urlopen(f"http://127.0.0.1:18094{pfad}", timeout=60) as r:
        return r.read(), r.headers.get("Content-Type", "")


def tag(n):
    return (HEUTE - dt.timedelta(days=n)).isoformat()


def main():
    radar._api = fake_api
    threading.Thread(target=server.ThreadingHTTPServer(("127.0.0.1", 18094), server.Handler).serve_forever, daemon=True).start()
    time.sleep(0.3)

    # ---------- Serie: freier Tag pro Woche, zweiter verpasster Tag bricht ----------
    with store.aendern() as s:
        s["einstellungen"]["kontakt_ziel_tag"] = 10
        s["kontakte_tage"] = {tag(i): 10 for i in range(1, 6)}
        s["kontakte_tage"][tag(3)] = 2  # ein verpasster Tag
    st = extras.serie(store.lesen(), 10)
    assert st["tage"] == 4, st  # 5 Tage, einer davon frei
    assert not st["heute_geschafft"]
    assert len(st["woche"]) == 7 and st["woche"][HEUTE.weekday()]["status"] == "heute", st["woche"]
    with store.aendern() as s:
        s["kontakte_tage"][tag(0)] = 12
    assert extras.serie(store.lesen(), 10)["tage"] == 5
    with store.aendern() as s:  # zwei verpasste Tage in derselben Woche
        s["kontakte_tage"] = {tag(i): 10 for i in range(0, 15)}
        montag = HEUTE - dt.timedelta(days=HEUTE.weekday() + 7)  # Montag letzter Woche
        s["kontakte_tage"][montag.isoformat()] = 0
        s["kontakte_tage"][(montag + dt.timedelta(days=1)).isoformat()] = 0
    st = extras.serie(store.lesen(), 10)
    erwartet = (HEUTE - (montag + dt.timedelta(days=2))).days + 1  # heute bis Mittwoch letzter Woche; Di frei, Mo bricht
    assert st["tage"] == erwartet, (st["tage"], erwartet)
    print("Serie ok:", st["tage"], "Tage")

    # ---------- Aufträge, Fristen, Logbuch ----------
    jetzt = dt.datetime.now().astimezone()
    with store.aendern() as s:
        s["einstellungen"]["lieferzeit_stunden"] = 24
        s["kunden"] = [
            {"email": "abo@test.de", "name": "Mia Abo", "kanal": "Mia Kocht", "abo_status": "aktiv", "abo_seit": tag(60), "angelegt": tag(60)},
            {"email": "neu@test.de", "name": "Tom", "kanal": "Tom Tech", "abo_status": "", "angelegt": tag(2)},
            {"email": "spaet@test.de", "name": "Lu", "kanal": "Lu Games", "abo_status": "", "angelegt": tag(40)},
        ]
        s["auftraege"] = [
            {"id": "a-alt", "email": "abo@test.de", "kanal": "Mia Kocht", "status": "geliefert", "paket": "Monats-Abo",
             "eingang": (jetzt - dt.timedelta(days=25)).isoformat(timespec="seconds"), "geliefert": tag(24), "entwuerfe": [], "aenderungen": [], "fotos": []},
            {"id": "a-ueber", "email": "neu@test.de", "kanal": "Tom Tech", "thema": "Setup", "status": "freigabe", "paket": "Einzel-Thumbnail",
             "eingang": (jetzt - dt.timedelta(hours=30)).isoformat(timespec="seconds"), "entwuerfe": [], "aenderungen": [], "fotos": []},
            {"id": "a-knapp", "email": "spaet@test.de", "kanal": "Lu Games", "thema": "Boss", "status": "aenderung", "paket": "Einzel-Thumbnail",
             "eingang": (jetzt - dt.timedelta(hours=20)).isoformat(timespec="seconds"), "entwuerfe": [], "aenderungen": [], "fotos": []},
        ]
        s["zahlungen"] = []
        server.zahlung_buchen(s, 35, "abo@test.de", "Abo Mia", datum=HEUTE.replace(day=1).isoformat())
        server.zahlung_buchen(s, 5, "neu@test.de", "Einzel Tom", datum=HEUTE.isoformat())
        server.zahlung_buchen(s, 120, "abo@test.de", "Abo Vorjahr", datum=f"{HEUTE.year - 1}-06-01")
    s = store.lesen()
    f = extras.faellige(s)
    assert [x["id"] for x in f] == ["a-ueber", "a-knapp"], f
    assert f[0]["stufe"] == "alarm" and f[1]["stufe"] == "knapp", f
    k = server.kennzahlen(s)
    lb = extras.logbuch(s, k)
    assert 1 <= len(lb["saetze"]) <= 4 and lb["saetze"][0].startswith("Heute: ") and "fällig" in lb["saetze"][0], lb
    assert "Tom Tech" in lb["saetze"][1] and "überfällig" in lb["saetze"][1], lb
    print("Logbuch:", " ".join(lb["saetze"]))

    # ---------- Monatsziel + Einnahmen-Buch ----------
    mz = extras.monatsziel(s, k["einnahmen_monat"])
    assert mz["ist"] == 40 and mz["ziel"] == 100, mz
    assert mz["prognose"] >= 40, mz
    b = extras.einnahmen(s)
    assert b["summe"] == 40 and len(b["zeilen"]) == 2 and b["vorjahr"] == 120 and b["laufend"] == 40, b
    assert b["zeilen"][0]["kunde"] == "Mia Kocht" and b["zeilen"][0]["zahlungsart"] == "Überweisung", b
    csv, typ = get(f"/api/einnahmen.csv?jahr={HEUTE.year}&monat={HEUTE.month}")
    assert "text/csv" in typ and "Tom Tech" in csv.decode("utf-8-sig") and "40,00" in csv.decode("utf-8-sig"), csv
    seite, typ = get(f"/einnahmen/druck?jahr={HEUTE.year}")
    assert "text/html" in typ and b"Kleinunternehmer" in seite and "25.000,00 €".encode() in seite, seite[:300]
    print("Einnahmen-Buch ok")

    # ---------- Kunden-Wetter + Pflege ----------
    w = extras.kunden_wetter(s)
    assert w["abo@test.de"]["wetter"] == "⛅" and w["abo@test.de"]["tage"] == 25, w
    assert w["spaet@test.de"]["wetter"] == "🌧️", w  # Korrektur offen
    assert w["neu@test.de"]["wetter"] == "☀️", w
    pf = extras.pflege_faellig(s, w)
    assert len(pf) == 1 and pf[0]["email"] == "abo@test.de" and "Mia" in pf[0]["text"] and "{" not in pf[0]["text"], pf
    d = post("/api/kunde", {"email": "abo@test.de", "gepflegt": HEUTE.isoformat()})
    assert d["bruecke"]["pflege"] == [], d["bruecke"]["pflege"]
    print("Kunden-Wetter ok")

    # ---------- Erfolgs-Beweis ----------
    d = post("/api/auftrag/a-alt/video", {"url": "kein link"}, fehler_ok=True)
    assert "kein YouTube-Video-Link" in d["fehler"], d
    d = post("/api/auftrag/a-alt/video", {"url": "https://youtu.be/dQw4w9WgXcQ"})
    a = store.auftrag(store.lesen(), "a-alt")
    assert a["video_id"] == "dQw4w9WgXcQ" and a["aufrufe"] == [], a  # ohne Schlüssel keine Messung
    with store.aendern() as s:
        s["einstellungen"]["youtube_schluessel"] = "test"
    post("/api/auftrag/a-alt/video", {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=3"})
    assert len(store.auftrag(store.lesen(), "a-alt")["aufrufe"]) == 1, "erste Messung gleich beim Speichern"
    assert extras.erfolge_messen() == 0, "pro Tag nur einmal"
    d = post("/api/fallstudie", {"auftrag": "a-alt", "erlaubt": True}, fehler_ok=True)
    assert "zwei Messungen" in d["fehler"], d
    with store.aendern() as s:  # 7 Tage später so tun
        x = store.auftrag(s, "a-alt")
        x["aufrufe"][0]["datum"] = tag(7)
    VIEWS["dQw4w9WgXcQ"] = 4321
    assert extras.erfolge_messen() == 1
    er = extras.erfolg(store.auftrag(store.lesen(), "a-alt"))
    assert er["plus"] == 3321 and er["tage"] == 7 and er["fertig"], er
    assert extras.erfolge_messen() == 0, "nach 7 Tagen Schluss"
    d = post("/api/fallstudie", {"auftrag": "a-alt", "erlaubt": False}, fehler_ok=True)
    assert "erlaubt" in d["fehler"], d
    d = post("/api/fallstudie", {"auftrag": "a-alt", "erlaubt": True})
    fs = d["bruecke"]["fallstudien"]
    assert len(fs) == 1 and fs[0]["plus"] == 3321 and fs[0]["bild"] is False, fs
    cases = extras.cases_fuer_website(store.lesen())
    assert cases == [{"kanal": "Mia Kocht", "thema": "Mein Test-Video", "plus": 3321, "tage": 7, "bild": ""}], cases
    import website
    neu = website.cases_setzen("<script>window.CASES = [];</script>", cases)
    assert '"plus": 3321' in neu, neu
    assert any("Erfolgs-Beweis fertig" in v["text"] for v in store.lesen()["verlauf"])
    print("Erfolgs-Beweis ok:", er)

    # ---------- Ideen-Funk ----------
    post("/api/idee", {"text": "Neue Thumbnail-Vorlage für Gaming in Canva"})
    d = post("/api/idee", {"text": "Mehr DMs an Fitness-Creator"})
    ideen = d["bruecke"]["ideen"]
    assert [i["kategorie"] for i in ideen] == ["Kunden & Akquise", "Thumbnails & Design"], ideen
    d = post("/api/idee", {"loeschen": ideen[0]["id"]})
    assert len(d["bruecke"]["ideen"]) == 1
    print("Ideen ok")

    # ---------- Vorlagen-Quoten ----------
    with store.aendern() as s:
        s["leads"] = [
            {"id": "l1", "status": "antwort", "kontaktiert": tag(5), "kontakt": {"art": "dm", "sprache": "de"}},
            {"id": "l2", "status": "gesendet", "kontaktiert": tag(5), "kontakt": {"art": "dm", "sprache": "de"}},
            {"id": "l3", "status": "kunde", "kontaktiert": tag(9), "nachgefasst_am": tag(4), "kontakt": {"art": "email", "sprache": "en"},
             "nachfass": {"art": "email"}},
        ]
    q = extras.vorlagen_quoten(store.lesen())
    assert q["kontakt_dm_de"] == {"gesendet": 2, "antworten": 1, "quote": 50}, q["kontakt_dm_de"]
    assert q["kontakt_email_en"]["gesendet"] == 1 and q["kontakt_email_en"]["antworten"] == 0, q["kontakt_email_en"]
    assert q["kontakt_nachfass_email"] == {"gesendet": 1, "antworten": 1, "quote": 100}, q["kontakt_nachfass_email"]
    print("Vorlagen-Quoten ok")

    # ---------- Einstellungen der Brücke ----------
    d = post("/api/einstellungen", {"animationen": "reduziert", "sounds": True, "monatsziel": "150"})
    assert d["bruecke"]["animationen"] == "reduziert" and d["bruecke"]["sounds"] is True and d["bruecke"]["monatsziel"]["ziel"] == 150
    st = server.stand()
    json.dumps(st)
    print("ALLES OK (Kommandobrücke + Extras), Daten in", store.DATA)


if __name__ == "__main__":
    main()
