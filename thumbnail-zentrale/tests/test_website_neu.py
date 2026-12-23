"""Neue Website: englische Bestellungen, Bestell-Nr., Empfehlungen, „Passt“-Antworten, Galerie, echte Zahlen.

  python3 tests/test_website_neu.py
"""
import io
import json
import os
import sys
import tempfile

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER))
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="tz-website-")
os.environ["PORT"] = "18097"

import extras  # noqa: E402
import melder  # noqa: E402
import planer  # noqa: E402
import server  # noqa: E402
import store  # noqa: E402
import website  # noqa: E402

server.aufbereiten = lambda *a, **k: None  # Rendern ist hier egal

# So schreibt das Bestellformular der neuen Website die Mails (Deutsch, Englisch, Starter-Paket)
MAIL_DE = ("Anfrage: Einzel-Thumbnail für youtube.com/@maxmuster",
           "Hi Julius,\n\nich möchte gerne ein Einzel-Thumbnail (5 €) bestellen.\n\nName: Max Muster\nKanal: youtube.com/@maxmuster\n"
           "Videotitel: Ich habe 30 Tage nur Reis gegessen\nThema: [worum geht's, ein Satz]\nText aufs Bild: 30 TAGE REIS\nStil: Vlog\n"
           "Wunschfarben: [optional]\nBeispiele: [optional]\n\nBestell-Nr.: TF-261210-YGQU\nEmpfohlen von: ab12cd\n\n"
           "Meine Fotos und Screenshots hänge ich an diese Mail an.\n\nViele Grüße\nMax Muster")
MAIL_EN = ("Request: Free Sample for youtube.com/@janedoe",
           "Hi Julius,\n\nI’d like to order a free sample.\n\nName: Jane Doe\nChannel: youtube.com/@janedoe\n"
           "Video link: https://www.youtube.com/watch?v=abcdefghijk\nVideo title: My first vlog\nTopic: [what it’s about, one sentence]\n"
           "Text on image: FIRST VLOG\nStyle: Gaming\nColors: blue and yellow\nExamples: [optional]\n\nOrder no.: TF-261210-SU8U\n"
           "Language: English\n\nBest regards\nJane Doe")
MAIL_STARTER = ("Anfrage: Kanal-Starter-Paket für TomPlays",
                "Hi Julius,\n\nich möchte gerne das Kanal-Starter-Paket (19 €) bestellen.\n\nName: Tom\nKanal: twitch.tv/tom\n"
                "Kanalname: TomPlays\nPlattform: Twitch\nThema des Kanals: Minecraft\nStimmung: Witzig\nWunschfarben: [optional]\n"
                "Logo-Idee: [optional]\nUpload-Tage: Mo und Do\n\nBestell-Nr.: TF-261210-YKXN\n\nViele Grüße\nTom")

# Kleine Website mit denselben Plätzen wie die echte index.html (im Docker-Bild liegt die echte Seite nicht)
MINI = """<head><script>
const CONFIG = {
  marke: "ThumbForge",                // Name im Logo
  preisEinzel: 5,                     // Euro pro Thumbnail
  kleinunternehmer: false,            // erst nach der Anmeldung
  impressum: {                        // Pflicht
    name: "Julius Roll",
    ort: "86343 Königsbrunn"
  },
};
document.documentElement.classList.add("js");
</script></head><body><section id="hero"><h1 class="rv" data-t="h_title">Thumbnails, die geklickt werden.</h1></section>
<script>
window.REVIEWS = [];
window.CASES = [];
window.WORKS = [];
window.STATS = {"geliefert": 0, "lieferzeit_h": 0};
</script>
<script>
window.IMAGES = {
  "finance_after": "assets/img/finance_after.webp",
  "gaming_after": "assets/img/gaming_after.webp"
};
</script></body>"""


def png(farbe=(255, 77, 46)):
    from PIL import Image
    pfad = os.path.join(os.environ["DATA_DIR"], f"bild-{farbe[0]}.png")
    Image.new("RGB", (1280, 720), farbe).save(pfad)
    return pfad


def schritt(nr, text):
    print(f"{nr}. {text}")


def main():
    # 1) Bestell-Mails der neuen Website lesen
    schritt(1, "Bestell-Mails (Deutsch, Englisch, Starter)")
    for betreff, _ in (MAIL_DE, MAIL_EN, MAIL_STARTER):
        assert planer.ist_bestellung(betreff), betreff
    assert not planer.ist_bestellung("Re: Request for collaboration")
    de = planer.bestellung_lesen(*MAIL_DE, "Max", "max@example.com")
    assert de["paket"] == "Einzel-Thumbnail" and de["kanal"] == "youtube.com/@maxmuster" and de["thema"].startswith("Ich habe 30 Tage"), de
    assert de["bildtext"] == "30 TAGE REIS" and de["stil"] == "Vlog" and de["bestellnr"] == "TF-261210-YGQU", de
    assert de["ref"] == "ab12cd" and de["sprache"] == "de", de
    en = planer.bestellung_lesen(*MAIL_EN, "Jane", "jane@example.com")
    assert en["paket"] == "Gratis-Probe" and en["kanal"] == "youtube.com/@janedoe" and en["thema"] == "My first vlog", en
    assert en["bildtext"] == "FIRST VLOG" and en["stil"] == "Gaming" and en["sprache"] == "en" and en["bestellnr"] == "TF-261210-SU8U", en
    assert "Video-Link: https://www.youtube.com/watch?v=abcdefghijk" in en["wuensche"] and "Farben: blue and yellow" in en["wuensche"], en
    assert en["ref"] == "", en
    st = planer.bestellung_lesen(*MAIL_STARTER, "Tom", "tom@example.com")
    assert st["paket"] == "Kanal-Starter-Paket" and st["kanal"] == "TomPlays" and st["plattform"] == "Twitch", st
    assert st["upload_tage"] == "Mo und Do" and "Stimmung: Witzig" in st["wuensche"], st
    assert planer.paket_aus_text("Request: Monthly Plan for x") == "Monats-Abo"
    assert planer.paket_aus_text("Request: Channel Starter Pack for x") == "Kanal-Starter-Paket"
    kaputt = planer.bestellung_lesen("Anfrage: Einzel-Thumbnail", "Empfohlen von: <script>\nName: X", "", "x@example.com")
    assert kaputt["ref"] == "", kaputt

    # 2) Website-Plätze: Galerie, Zahlen, alte Funktionen des Website-Editors
    schritt(2, "Website-Editor kennt Galerie und echte Zahlen")
    echte = os.path.join(os.path.dirname(os.path.dirname(HIER)), "index.html")
    seiten = [("Mini", MINI)] + ([("index.html", open(echte, encoding="utf-8").read())] if os.path.exists(echte) else [])
    bild = "data:image/jpeg;base64," + "QUJD" * 10
    for name, inhalt in seiten:
        info = website.lesen(inhalt)
        felder = {f["schluessel"] for f in info["config"]}
        assert {"marke", "preisEinzel", "kleinunternehmer", "impressum.name"} <= felder, (name, felder)
        assert "finance_after" in info["bilder"] and info["texte"], name
        neu = website.config_setzen(inhalt, {"preisEinzel": "6"})
        assert "preisEinzel: 6," in neu, name
        neu = website.works_setzen(neu, [{"bild": bild, "titel": "Tag 1 vs. Tag 30 ];</script>", "kanal": "FitMax", "nische": "Fitness"},
                                         {"bild": "javascript:alert(1)", "titel": "böse"}])
        roh = website.WORKS_RE.search(neu).group(0)
        assert roh.startswith("window.WORKS = [") and "</script>" not in roh and "böse" not in roh, roh[:200]
        works = json.loads(roh[len("window.WORKS = "):-1])
        assert len(works) == 1 and works[0]["titel"] == "Tag 1 vs. Tag 30 ];</script>", works
        neu = website.stats_setzen(neu, {"geliefert": 12, "lieferzeit_h": 19.4})
        assert 'window.STATS = {"geliefert": 12, "lieferzeit_h": 19.4};' in neu, name
        neu = website.cases_setzen(neu, [{"kanal": "A", "thema": "B", "plus": 100, "tage": 7, "bild": ""}])
        neu = website.reviews_setzen(neu, [{"text": "Top!", "name": "Max", "kanal": "@max", "erlaubt": True}])
        neu = website.bild_setzen(neu, "finance_after", bild)
        assert website.bild_daten(neu, "finance_after") == bild and website.bild_daten(neu, "gaming_after").endswith(".webp"), name
        assert website.lesen(neu)["config"], name  # nach allen Änderungen weiterhin lesbar
    try:
        website.works_setzen("<html></html>", [])
        raise AssertionError("Alte Website ohne WORKS hätte einen Fehler geben müssen")
    except website.WebsiteFehler:
        pass
    assert website.stats_setzen("<html></html>", {"geliefert": 3}) == "<html></html>"

    # 3) Empfehlungen
    schritt(3, "Empfehlungs-Link: Werber bekommt ein Gratis-Thumbnail, höchstens 3")
    with store.aendern() as s:
        s["einstellungen"]["website_url"] = "https://juliusroll230-bit.github.io"
    code = extras.ref_code("werber@example.com")
    assert code == extras.ref_code(" Werber@Example.com ") and len(code) == 6 and code.isalnum()
    werber_a = server.auftrag_anlegen({"name": "Wera", "kanal": "WeraWerbt", "email": "werber@example.com", "paket": "Einzel-Thumbnail", "thema": "Erstes Video"})
    neu1 = server.auftrag_anlegen({"name": "Nora", "kanal": "NoraNeu", "email": "neu1@example.com", "paket": "Einzel-Thumbnail", "thema": "X", "ref": code})
    s = store.lesen()
    k = store.kunde_fuer(s, "werber@example.com")
    assert k["gratis_offen"] == 1 and [x["email"] for x in k["empfehlungen"]] == ["neu1@example.com"], k
    assert store.auftrag(s, neu1)["empfohlen_von"] == "werber@example.com"
    server.auftrag_anlegen({"name": "Nora", "kanal": "NoraNeu", "email": "neu1@example.com", "paket": "Einzel-Thumbnail", "thema": "Y", "ref": code})
    assert store.kunde_fuer(store.lesen(), "werber@example.com")["gratis_offen"] == 1, "Zweite Bestellung desselben Kunden zählt nicht"
    selbst = server.auftrag_anlegen({"name": "Wera", "kanal": "WeraWerbt", "email": "werber@example.com", "paket": "Einzel-Thumbnail", "thema": "Z", "ref": code})
    s = store.lesen()
    a = store.auftrag(s, selbst)
    assert a["gratis_empfehlung"] and store.kunde_fuer(s, "werber@example.com")["gratis_offen"] == 0, a
    try:
        server.rechnung_fuer_auftrag(selbst)
        raise AssertionError("Gratis-Thumbnail darf keine Rechnung bekommen")
    except ValueError as ex:
        assert "Empfehlung" in str(ex)
    for i in range(2, 6):
        server.auftrag_anlegen({"name": f"N{i}", "kanal": f"Neu{i}", "email": f"neu{i}@example.com", "paket": "Einzel-Thumbnail", "thema": "X", "ref": code})
    k = store.kunde_fuer(store.lesen(), "werber@example.com")
    assert len(k["empfehlungen"]) == 3 and k["gratis_offen"] == 2, k
    assert any("schon 3 Empfehlungen" in v["text"] for v in store.lesen()["verlauf"])
    text = server.liefer_text(store.lesen(), store.auftrag(store.lesen(), werber_a))
    assert f"https://juliusroll230-bit.github.io/?ref={code}" in text and "Testen & Vergleichen" in text and "Galerie: ja" in text, text
    assert "{" not in text.replace("{zahlung}", ""), text
    kd = next(x for x in server.stand()["kunden"] if x["email"] == "werber@example.com")
    assert kd["ref_link"].endswith("?ref=" + code), kd

    # 4) Antworten auf die Liefer-Mail
    schritt(4, "„Passt“ ist kein Änderungswunsch, „Galerie: ja“ wird gemerkt")
    for t, zufrieden, galerie in [("Passt, danke!", True, False), ("Galerie: ja", True, True), ("Mega! Galerie: ja gerne", True, True),
                                  ("Super, aber mach den Text größer", False, False), ("Kannst du die Farbe ändern?", False, False),
                                  ("Looks great, thanks! Gallery: yes", True, True), ("Das Gesicht ist abgeschnitten", False, False)]:
        assert extras.ist_zufrieden(t) == zufrieden and extras.galerie_erlaubt(t) == galerie, t
    with store.aendern() as s:
        x = store.auftrag(s, werber_a)
        x["gesendet"], x["status"] = store.jetzt(), "geliefert"
        x["entwuerfe"] = [{"entwurf": {}, "stand": 1}, {"entwurf": {}, "stand": 1}]
        store.auftrag(s, selbst)["status"] = "archiv"  # die Antwort soll beim gelieferten Auftrag landen
    m = {"von_mail": "werber@example.com", "text": "Passt, danke! Galerie: ja", "bilder": [], "datum": store.jetzt(),
         "message_id": "<m1@example.com>", "references": ""}
    a_id, wunsch = server.kunden_antwort(m)
    a = store.auftrag(store.lesen(), a_id)
    assert a_id == werber_a and wunsch is False and a["status"] == "geliefert" and a["galerie_ok"] and a["zufrieden"], a
    keys = {x["key"] for x in melder.anlaesse(store.lesen())}
    assert f"galerie-{werber_a}" in keys, keys
    a_id, wunsch = server.kunden_antwort(dict(m, text="Kannst du den Text noch größer machen?", message_id="<m2@example.com>"))
    assert wunsch is True and store.auftrag(store.lesen(), a_id)["status"] == "aenderung"
    assert server.kunden_antwort(dict(m, von_mail="fremd@example.com")) == ("", False)

    # Mini-Abo: läuft wie ein Abo, aber mit eigenem Preis und Limit
    schritt("4b", "Bestellung aus dem Cockpit: Mini-Abo mit Video-Link, 9 € und 2 Stück im Monat")
    mail_mini = ("Anfrage: Mini-Abo für youtube.com/@mini",
                 "Hi Julius,\n\nich möchte gerne das Mini-Abo (9 € pro Monat) bestellen.\n\nName: Mia\nKanal: youtube.com/@mini\n"
                 "Video-Link: https://www.youtube.com/watch?v=abcdefghijk\nVideotitel: 24 Stunden im Baumhaus\nThema: [worum geht's, ein Satz]")
    assert planer.ist_bestellung(mail_mini[0]) and planer.ist_bestellung("Request: Mini Plan for x")
    b = planer.bestellung_lesen(*mail_mini, "Mia", "mia@example.com")
    assert b["paket"] == "Mini-Abo" and "watch?v=abcdefghijk" in b["wuensche"] and b["thema"] == "24 Stunden im Baumhaus", b
    vorher = server.kennzahlen(store.lesen())["abo_umsatz"]
    a1 = server.auftrag_anlegen(b)
    s = store.lesen()
    k = store.kunde_fuer(s, "mia@example.com")
    assert store.auftrag(s, a1)["paket"] == "Monats-Abo" and k["abo_art"] == "mini" and k["abo_status"] == "angefragt", k
    assert server.abo_konditionen(k, s["einstellungen"]) == ("Mini-Abo", 9.0, 2)
    assert server.abo_konditionen({}, s["einstellungen"]) == ("Monats-Abo", 35.0, 10)
    r = server.abo_rechnung("mia@example.com")
    assert r["betrag"] == 9 and "Mini-Abo" in r["posten"] and "bis zu 2" in r["posten"], r
    with store.aendern() as s:
        store.kunde_fuer(s, "mia@example.com")["abo_status"] = "aktiv"
    assert server.kennzahlen(store.lesen())["abo_umsatz"] == vorher + 9
    a2 = server.auftrag_anlegen(dict(b, paket="Einzel-Thumbnail", thema="Zweites"))
    a3 = server.auftrag_anlegen(dict(b, paket="Einzel-Thumbnail", thema="Drittes"))
    s = store.lesen()
    assert not store.auftrag(s, a2).get("ueber_limit") and store.auftrag(s, a3)["ueber_limit"], "Limit im Mini-Abo ist 2"

    # 5) Galerie + echte Zahlen
    schritt(5, "Galerie nur mit Erlaubnis, Zahlen echt")
    try:
        extras.galerie_anlegen(werber_a, 0, False, png())
        raise AssertionError("Ohne Erlaubnis darf nichts in die Galerie")
    except ValueError:
        pass
    extras.galerie_anlegen(werber_a, 1, True, png((40, 200, 90)))
    w = extras.works_fuer_website(store.lesen())
    assert len(w) == 1 and w[0]["bild"].startswith("data:image/jpeg;base64,") and w[0]["kanal"] == "WeraWerbt", w
    assert f"galerie-{werber_a}" not in {x["key"] for x in melder.anlaesse(store.lesen())}
    extras.galerie_anlegen(werber_a, 0, True, png())
    assert len(store.lesen()["galerie"]) == 1, "Derselbe Auftrag ersetzt sein Galerie-Bild"
    with store.aendern() as s:
        for i, y in enumerate(s["auftraege"][:3]):
            y["eingang"], y["geliefert"] = "2026-12-01T10:00:00+01:00", f"2026-12-0{2 + i}T10:00:00+01:00"
    zahlen = extras.stats_fuer_website(store.lesen())
    assert zahlen["geliefert"] >= 3 and zahlen["lieferzeit_h"] == 48.0, zahlen
    br = extras.bruecke(store.lesen(), {})
    assert br["galerie"][0]["bild"] is True and "website_stats" in br

    # 6) Alte Liefer-Vorlage wird auf die neue umgestellt, eigene Texte bleiben
    schritt(6, "Liefer-Mail: alte Vorlage wird ersetzt, eigene bleibt")
    for alt, erwartet in [(store.ALTER_LIEFER_TEXT, store.STANDARD["einstellungen"]["liefer_text"]), ("Mein eigener Text", "Mein eigener Text")]:
        with store.aendern() as s:
            s["einstellungen"]["liefer_text"] = alt
            s.get("migration", {}).pop("liefer_v2", None)
        store._state = None
        assert store.lesen()["einstellungen"]["liefer_text"] == erwartet

    print("ALLES OK")


if __name__ == "__main__":
    main()
