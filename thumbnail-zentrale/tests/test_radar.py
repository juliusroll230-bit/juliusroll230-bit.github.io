"""YouTuber-Radar + Kontakt-Station mit nachgebauter YouTube-API.

  python3 tests/test_radar.py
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
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="tz-radar-")
os.environ["PORT"] = "18093"

import akquise  # noqa: E402
import kontakt  # noqa: E402
import radar  # noqa: E402
import server  # noqa: E402
import store  # noqa: E402

JETZT = dt.datetime.now(dt.timezone.utc)


def vor(tage):
    return (JETZT - dt.timedelta(days=tage)).strftime("%Y-%m-%dT%H:%M:%SZ")


KANAELE = {
    "UCusa000000000000000000A": {"title": "Budget Ben", "country": "US", "subs": 12000, "customUrl": "@budgetben",
                                 "description": "Money tips every week.\nBusiness: ben@budgetben.com\nInstagram: instagram.com/budgetben",
                                 "uploads": [(1, "How I saved $10,000 in 6 months on a normal salary without side hustles"), (5, "Budget with me"), (9, "Index funds explained"), (16, "Q&A")],
                                 "views": 400},
    "UCdeu000000000000000000B": {"title": "Fit mit Lea", "country": "DE", "subs": 8000, "customUrl": "@fitmitlea",
                                 "description": "Fitness für Anfänger. Ich zeige euch, wie es geht. tiktok.com/@fitmitlea",
                                 "uploads": [(2, "Ich habe 30 Tage jeden Tag trainiert"), (6, "Mein Frühstück für mehr Energie"), (12, "Warum du nicht abnimmst")],
                                 "views": 900},
    "UCbig000000000000000000C": {"title": "Zu Groß", "country": "US", "subs": 200000, "customUrl": "@gross", "description": "",
                                 "uploads": [(1, "Big video")], "views": 90000},
    "UCold000000000000000000D": {"title": "Eingeschlafen", "country": "GB", "subs": 5000, "customUrl": "@schlaf", "description": "",
                                 "uploads": [(40, "Old"), (60, "Older")], "views": 100},
}
AUFRUFE = []


def fake_api(art, schluessel, **p):
    radar._buchen(radar.KOSTEN.get(art, 1))
    AUFRUFE.append(art)
    assert schluessel == "AIzaTEST"
    if art == "search":
        return {"items": [{"snippet": {"channelId": cid}} for cid in KANAELE]}
    if art == "channels":
        return {"items": [{"id": cid, "snippet": {"title": k["title"], "country": k["country"], "customUrl": k["customUrl"], "description": k["description"]},
                           "statistics": {"subscriberCount": str(k["subs"]), "hiddenSubscriberCount": False},
                           "contentDetails": {"relatedPlaylists": {"uploads": "UU" + cid[2:]}}}
                          for cid, k in KANAELE.items() if cid in p["id"].split(",")]}
    if art == "playlistItems":
        k = KANAELE["UC" + p["playlistId"][2:]]
        return {"items": [{"contentDetails": {"videoId": f"v{i}{k['customUrl'][1:5]}xxxxx"[:11], "videoPublishedAt": vor(t)}, "snippet": {"title": titel}}
                          for i, (t, titel) in enumerate(k["uploads"])]}
    if art == "videos":
        return {"items": [{"id": v, "statistics": {"viewCount": "500"}} for v in p["id"].split(",")]}
    raise AssertionError(art)


def post(pfad, daten, fehler_ok=False):
    req = urllib.request.Request(f"http://127.0.0.1:{server.PORT}{pfad}", data=json.dumps(daten).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as ex:
        if fehler_ok:
            return {"_fehler": json.loads(ex.read())["fehler"], "_code": ex.code}
        raise


def lead(d, kanal):
    return next(l for l in d["leads"] if l["kanal"] == kanal)


def main():
    threading.Thread(target=lambda: server.ThreadingHTTPServer(("127.0.0.1", server.PORT), server.Handler).serve_forever(), daemon=True).start()
    time.sleep(0.3)

    # 1. Ohne Schlüssel: Radar sagt Bescheid, Dashboard hat die neuen Bereiche
    r = post("/api/radar/suchen", {}, fehler_ok=True)
    assert r["_code"] == 400 and "Schlüssel" in r["_fehler"], r
    html = urllib.request.urlopen(f"http://127.0.0.1:{server.PORT}/").read().decode()
    assert "YouTuber-Radar" in html and 'id="serie"' in html and 'id="funnel"' in html
    assert store.lesen()["einstellungen"]["nachfassen_tage"] == 4

    # 2. Radar-Lauf mit nachgebauter API: nur aktive, kleine Kanäle kommen durch
    radar._api = fake_api
    post("/api/einstellungen", {"youtube_schluessel": "AIzaTEST", "radar_begriffe": "personal finance\nfitness deutsch"})
    d = post("/api/einstellungen", {"youtube_schluessel": "••••"})
    assert d["einstellungen"]["youtube_schluessel"] == "••••" and store.lesen()["einstellungen"]["youtube_schluessel"] == "AIzaTEST"
    n = radar.suchen(max_suchen=1)
    assert n == 2, n
    s = store.lesen()
    funde = {f["kanal"]: f for f in s["radar_funde"]}
    assert set(funde) == {"Budget Ben", "Fit mit Lea"}, funde.keys()
    ben, lea = funde["Budget Ben"], funde["Fit mit Lea"]
    assert ben["kontakte"]["emails"] == ["ben@budgetben.com"] and ben["kontakte"]["links"][0]["art"] == "instagram", ben["kontakte"]
    assert lea["sprache"] == "de" and lea["kontakte"]["links"][0]["art"] == "tiktok" and not lea["kontakte"]["emails"]
    assert 1 <= ben["punkte"] <= 10 and ben["gruende"], ben
    assert radar.verbraucht(s) >= 100 and AUFRUFE.count("search") == 1
    assert radar.suchen(max_suchen=1) == 0, "doppelte Funde"
    d = post("/api/einstellungen", {})
    assert d["kennzahlen"]["radar_neu"] == 2 and d["radar"]["verbraucht"] >= 200
    fd = {f["kanal"]: f for f in d["radar"]["funde"]}
    assert fd["Budget Ben"]["weg"] == "email" and fd["Fit mit Lea"]["weg"] == "dm", fd
    print("Radar ok:", {k: (v["punkte"], v["land"], v["sprache"]) for k, v in funde.items()}, "Einheiten:", radar.verbraucht(store.lesen()))

    # 3. Kontaktieren: US-Kanal bekommt E-Mail-Entwurf, aber erst mit Anschrift (CAN-SPAM)
    d = post(f"/api/radar/{ben['id']}/kontaktieren", {})
    b = next(l for l in d["leads"] if l["id"] == d["id"])
    assert b["weg"] == "email" and b["kontakt"]["art"] == "email" and b["email"] == "ben@budgetben.com"
    assert any("Postanschrift" in f for f in b["kontakt"]["fehler"]), b["kontakt"]["fehler"]
    r = post(f"/api/kontakt/{b['id']}/gesendet", {}, fehler_ok=True)
    assert r["_code"] == 400 and "beheben" in r["_fehler"]
    post("/api/einstellungen", {"absender_name": "Julius Roll", "absender_strasse": "Musterweg 1", "absender_ort": "12345 Musterstadt"})
    d = post(f"/api/kontakt/{b['id']}/vorbereiten", {})
    b = lead(d, "Budget Ben")
    k = b["kontakt"]
    assert not k["fehler"], k["fehler"]
    assert kontakt.OPT_OUT in k["text"] and "Musterweg 1" in k["text"] and "Budget Ben" in k["text"] and "{" not in k["text"]
    assert "$10,000" in k["text"] or "10,000" in k["text"], k["text"]  # Idee zur Zahl im Titel
    assert k["betreff"].startswith("Quick thumbnail idea"), k["betreff"]
    assert kontakt._worte(k["text"], (kontakt.OPT_OUT, kontakt.adresse(store.lesen()["einstellungen"]))) <= 90
    d = post(f"/api/kontakt/{b['id']}/gesendet", {"betreff": k["betreff"], "text": k["text"]})
    b = lead(d, "Budget Ben")
    heute = dt.date.today()
    assert b["status"] == "gesendet" and b["followup"] == (heute + dt.timedelta(days=4)).isoformat()
    assert d["kennzahlen"]["kontakte_heute"] == 1 and store.lesen()["plan"]["nachrichten"][heute.isoformat()] == 1
    print("E-Mail-Weg ok:", k["betreff"])

    # 4. DACH-Kanal: nur DM, deutscher Text, Preise und Versprechen werden angehalten
    d = post(f"/api/radar/{lea['id']}/kontaktieren", {})
    l = next(x for x in d["leads"] if x["id"] == d["id"])
    assert l["weg"] == "dm" and l["dm"]["art"] == "tiktok" and l["kontakt"]["sprache"] == "de", l
    assert not l["kontakt"]["fehler"] and "Fit mit Lea" in l["kontakt"]["text"] and "30" in l["kontakt"]["text"], l["kontakt"]
    d = post(f"/api/kontakt/{l['id']}/speichern", {"text": l["kontakt"]["text"] + " Kostet nur 5 € und bringt garantiert mehr Views!"})
    f = lead(d, "Fit mit Lea")["kontakt"]["fehler"]
    assert any("Preise" in x for x in f) and any("Versprechen" in x for x in f), f
    assert post(f"/api/kontakt/{l['id']}/gesendet", {}, fehler_ok=True)["_code"] == 400
    d = post(f"/api/kontakt/{l['id']}/gesendet", {"text": l["kontakt"]["text"]})
    assert lead(d, "Fit mit Lea")["status"] == "gesendet" and d["kennzahlen"]["kontakte_heute"] == 2
    print("DM-Weg ok:", l["kontakt"]["text"])

    # 5. Regeln für Länder und Adressen
    assert kontakt.weg_fuer({"land": "DE", "email": "a@b.de"})[0] == "dm"
    assert kontakt.weg_fuer({"land": "", "sprache": "de", "email": "a@b.de"})[0] == "dm"
    assert kontakt.weg_fuer({"land": "GB", "sprache": "en", "email": "a@b.uk"})[0] == "dm"
    assert kontakt.weg_fuer({"land": "US", "email": ""})[0] == "dm"
    assert kontakt.weg_fuer({"land": "CA", "email": "a@b.ca"})[0] == "email"
    assert kontakt.weg_fuer({"land": "", "sprache": "en", "email": "a@b.com"})[0] == "dm"
    assert radar.kontakte_aus("Kontakt: Hallo@Kanal.de | x.com/kanal | linktr.ee/kanal")["emails"] == ["hallo@kanal.de"]

    # 6. Tageslimit und genau eine Nachfrage
    post("/api/einstellungen", {"kontakt_tageslimit": 2})
    neu = akquise.anlegen({"kanal": "Dritter Kanal", "link": "https://www.youtube.com/@dritter", "videotitel": "Mein Setup"})
    post(f"/api/kontakt/{neu}/vorbereiten", {})
    r = post(f"/api/kontakt/{neu}/gesendet", {}, fehler_ok=True)
    assert r["_code"] == 400 and "Tageslimit" in r["_fehler"], r
    post("/api/einstellungen", {"kontakt_tageslimit": 50})
    with store.aendern() as s:
        akquise.lead(s, b["id"])["followup"] = (heute - dt.timedelta(days=1)).isoformat()
    d = post(f"/api/kontakt/{b['id']}/vorbereiten", {"nachfassen": True})
    nf = lead(d, "Budget Ben")["nachfass"]
    assert nf["betreff"].startswith("Re: ") and kontakt.OPT_OUT in nf["text"] and not nf["fehler"], nf
    d = post(f"/api/kontakt/{b['id']}/gesendet", {"nachfassen": True})
    assert lead(d, "Budget Ben")["status"] == "nachgefasst" and not lead(d, "Budget Ben")["followup"]
    r = post(f"/api/kontakt/{b['id']}/gesendet", {"nachfassen": True}, fehler_ok=True)
    assert r["_code"] == 400 and "genau einmal" in r["_fehler"], r
    print("Limit und Nachfrage ok")

    # 7. "No thanks" per Mail -> Sperrliste; "Will keinen Kontakt" -> Sperrliste
    with store.aendern() as s:
        assert akquise.antwort_gekommen(s, "ben@budgetben.com", "No thanks, not interested.", "Re: Quick thumbnail idea")
    d = post("/api/einstellungen", {})
    assert lead(d, "Budget Ben")["status"] == "kein_interesse" and lead(d, "Budget Ben")["gesperrt"]
    d = post(f"/api/kontakt/{l['id']}/kein_kontakt", {})
    assert lead(d, "Fit mit Lea")["gesperrt"] and len(d["sperrliste"]) == 2
    with store.aendern() as s:
        s["radar_funde"] = []
    assert radar.suchen(max_suchen=1) == 0, "gesperrte Kanäle kamen wieder"
    with store.aendern() as s:
        assert akquise.antwort_gekommen(s, "nope@x.de", "x", "y") is False
    print("Sperrliste ok")

    # 8. Trichter und Auswertung (ab 20 Kontakten)
    with store.aendern() as s:
        for i in range(22):
            st = "antwort" if i % 4 == 0 else "probe" if i % 7 == 0 else "kunde" if i == 5 else "abo" if i == 9 else "gesendet"
            x = dict(akquise._leer(), kanal=f"Test {i}", nische="gaming" if i % 2 else "finanzen", land="US" if i % 3 else "DE",
                     status=st, kontaktiert=(heute - dt.timedelta(days=i)).isoformat(), wochentag=i % 7,
                     kontakt={"art": "email" if i % 3 else "dm", "betreff_vorlage": "A" if i % 2 else "B", "text": "x"})
            s["leads"].append(x)
    d = post("/api/einstellungen", {})
    t = {x["name"]: x for x in d["kontakt"]["trichter"]}
    assert t["Kontaktiert"]["n"] >= 22 and t["Abo"]["n"] == 1 and t["Kunde"]["n"] == 2, t
    a = d["kontakt"]["auswertung"]
    assert a["genug"] and a["nischen"] and a["laender"] and a["bester_tag"], a
    assert a["woche"]["kontaktiert"] >= 7
    print("Trichter:", [(x["name"], x["n"], x["quote"]) for x in d["kontakt"]["trichter"]])

    # 9. Kontingent-Schutz
    with store.aendern() as s:
        s["radar"]["quota"] = {"tag": radar._quota_tag(), "einheiten": radar.TAGESKONTINGENT - radar.PUFFER - 50}
    try:
        radar.suchen(max_suchen=1)
        raise AssertionError("Kontingent nicht geschützt")
    except ValueError as ex:
        assert "Kontingent" in str(ex)
    assert "Kontingent" in store.lesen()["radar"]["fehler"]

    # 10. Import mit Instagram/TikTok-Spalten -> DM-Ziel
    csv_text = "Kanal;Link;Instagram;TikTok\nImportKanal;https://www.youtube.com/@importkanal;https://www.instagram.com/importkanal/;\n"
    akquise.importieren("leads.csv", csv_text.encode())
    l = next(x for x in store.lesen()["leads"] if x["kanal"] == "ImportKanal")
    assert kontakt.dm_ziel(l)["art"] == "instagram", l.get("kontaktwege")
    csv_text = "Kanal;Link;TikTok\nImportKanal;https://www.youtube.com/@importkanal;https://www.tiktok.com/@importkanal\n"
    akquise.importieren("leads.csv", csv_text.encode())
    l = next(x for x in store.lesen()["leads"] if x["kanal"] == "ImportKanal")
    assert {w["art"] for w in l["kontaktwege"]} == {"instagram", "tiktok"}, l["kontaktwege"]
    k = kontakt.text_bauen(store.lesen(), l)  # ohne Videotitel: kein leeres „“
    assert "„“" not in k["text"] and "Kanal" in k["text"] and not kontakt.pruefen(store.lesen(), l, k), k
    print("ALLES OK (Radar + Kontakt-Station), Daten in", store.DATA)


if __name__ == "__main__":
    main()
