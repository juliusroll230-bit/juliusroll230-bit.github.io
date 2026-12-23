"""Speichert alles als JSON im Datenordner (im Container /data, auf ZimaOS /DATA/AppData/thumbnail-zentrale)."""
import copy
import datetime as dt
import json
import os
import secrets
import threading

DATA = os.environ.get("DATA_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"))
DATEI = os.path.join(DATA, "zentrale.json")
AUFTRAEGE = os.path.join(DATA, "auftraege")
RECHNUNGEN = os.path.join(DATA, "rechnungen")

STANDARD = {
    "einstellungen": {
        "gmail": "",                  # deine Gmail-Adresse
        "app_passwort": "",           # Google-App-Passwort (16 Zeichen), NICHT dein normales Passwort
        "pruefen_minuten": 5,
        "entwurf_automatisch": True,  # Antwort-Entwurf mit Bildern sofort in Gmail anlegen
        "dein_name": "Julius",
        "preis_einzel": 5,
        "preis_abo": 35,
        "preis_starter": 19,          # Kanal-Starter-Paket (Logo, Banner, Thumbnail-Vorlage, Endcard)
        "preis_abo_starter": 29,      # erster Abo-Monat nach einem Starter-Paket
        "abo_limit": 10,              # Thumbnails pro Monat im Abo
        "preis_mini": 9,              # Mini-Abo pro Monat
        "mini_limit": 2,              # Thumbnails pro Monat im Mini-Abo
        "varianten": 2,               # Varianten pro Thumbnail (für YouTube "Testen & Vergleichen")
        "korrekturen_einzel": 1,
        "korrekturen_abo": 2,
        "lieferzeit_stunden": 24,
        "tagesziel_nachrichten": 5,
        "ziel_abos": 3,
        "preis_erhoehen_ab": 10,      # nach so vielen Kunden/Bewertungen Preis erhöhen
        "ki_schluessel": "",          # optional: Anthropic-API-Schlüssel (KI plant Thumbnails, setzt Änderungen um, schreibt Akquise-Mails)
        "ki_aenderungen_auto": True,  # Änderungswunsch des Kunden per KI umsetzen, danach wieder zur Freigabe
        "freisteller": True,          # Personen auf Fotos automatisch freistellen
        # Akquise (nur Gmail-Entwürfe, nie automatisch senden)
        "akquise_text": (
            "{anrede},\n\n"
            "ich hab dein Video „{videotitel}“ gesehen und aus Spaß mal ein neues Thumbnail dafür gebaut. "
            "Vorher und nachher hängen an, du darfst es gern kostenlos nutzen.\n\n"
            "Ich mache Thumbnails für kleinere Kanäle: einzeln für {preis_einzel} € oder im Monats-Abo für {preis_abo} € unbegrenzt. "
            "Mehr Beispiele: {website}\n\n"
            "Wenn du kein Interesse hast, reicht ein kurzes „nein danke“, dann melde ich mich nicht mehr.\n\n"
            "Viele Grüße\n{dein_name}"
        ),
        "nachfass_text": (
            "{anrede},\n\n"
            "kurze Nachfrage zu meiner Mail mit der Thumbnail-Idee für „{videotitel}“: Hat sie dir gefallen? "
            "Wenn du magst, baue ich dir für dein nächstes Video eins zum Testen.\n\n"
            "Falls nicht, alles gut, dann war das meine letzte Mail.\n\n"
            "Viele Grüße\n{dein_name}"
        ),
        "nachfassen_tage": 4,
        # YouTuber-Radar (YouTube Data API v3, Schlüssel aus der Google Cloud Console)
        "youtube_schluessel": "",
        "radar_aktiv": False,         # stündlich im Hintergrund suchen
        "radar_begriffe": "gaming\nminecraft\ntech review\npersonal finance\nfitness\ncooking\nstudy with me\nvlog\nfinanzen\nfitness deutsch\ngaming deutsch\nkochen",
        "radar_suchen_pro_lauf": 2,   # 2 Suchen pro Stunde = höchstens ~4.800 von 10.000 Einheiten am Tag
        "radar_min_abos": 1000,
        "radar_max_abos": 50000,
        "radar_max_tage": 14,         # letztes Video höchstens so alt
        "radar_min_uploads": 2,       # Uploads in den letzten 30 Tagen
        "radar_sprachen": "de,en",
        # Kontakt-Station (nichts wird automatisch gesendet)
        "kontakt_tageslimit": 50,
        "kontakt_ziel_tag": 50,
        "kontakt_betreffe": "Quick thumbnail idea for \"{video}\"\nFree thumbnail redo for {kanal}?\nIdea for your latest video",
        "kontakt_email_en": (
            "Hi {name},\n\n"
            "I just watched \"{video}\" and really liked it. One idea for the thumbnail: {idee}.\n\n"
            "I make thumbnails for smaller channels and would redo this one for you for free, no strings attached. "
            "Want me to send it over?\n\n"
            "Best,\n{dein_name}\n{website}\n\n"
            "{opt_out}\n{adresse}"
        ),
        "kontakt_dm_de": (
            "Hey {name}, dein Video „{video}“ hat mir richtig gefallen! Idee fürs Thumbnail: {idee}. "
            "Ich mach Thumbnails für kleinere Kanäle und würd dir das eine gratis neu bauen. Interesse? – {dein_name}"
        ),
        "kontakt_dm_en": (
            "Hey {name}, really liked \"{video}\"! Idea for the thumbnail: {idee}. "
            "I make thumbnails for smaller channels and would redo this one for free. Interested? – {dein_name}"
        ),
        "kontakt_nachfass_email": (
            "Hi {name},\n\n"
            "just bumping this in case it got buried: happy to redo the thumbnail for \"{video}\" for free. Should I send it?\n\n"
            "Best,\n{dein_name}\n\n"
            "{opt_out}\n{adresse}"
        ),
        "kontakt_nachfass_dm_de": (
            "Hey {name}, kurze Nachfrage: Soll ich dir das Thumbnail für „{video}“ gratis neu bauen? "
            "Wenn nicht, alles gut, dann meld ich mich nicht mehr. – {dein_name}"
        ),
        "kontakt_nachfass_dm_en": (
            "Hey {name}, quick follow-up: want me to redo the thumbnail for \"{video}\" for free? "
            "If not, no worries, I won't message again. – {dein_name}"
        ),
        "antwort_text": (
            "Hallo {vorname},\n\n"
            "danke für deine Bestellung{thema_satz}! Im Anhang findest du {varianten_satz}.\n\n"
            "Die Varianten sind bewusst unterschiedlich. Du kannst sie bei YouTube mit „Testen & Vergleichen“ gegeneinander laufen lassen "
            "und siehst dann, welche mehr Klicks holt. Wenn du vorher noch etwas geändert haben willst, zum Beispiel Text, Farben oder Bild, sag einfach Bescheid. "
            "Fotos von dir oder Screenshots aus dem Video kannst du direkt an deine Antwort hängen.\n\n"
            "Viele Grüße\n{dein_name}"
        ),
        "korrektur_text": (
            "Hallo {vorname},\n\n"
            "danke für dein Feedback! Ich hab es umgesetzt, die neue Version hängt an.\n\n"
            "Passt es so, oder soll ich noch etwas ändern?\n\n"
            "Viele Grüße\n{dein_name}"
        ),
        # Lieferung per Mail
        "direkt_senden": True,        # Knopf "Jetzt senden" zeigen (sonst nur Gmail-Entwurf)
        "liefer_text": (
            "Hallo {vorname},\n\n"
            "hier ist dein fertiges Thumbnail{thema_satz}. Im Anhang findest du {varianten_satz}.\n\n"
            "So testest du sie bei YouTube:\n"
            "1. YouTube Studio öffnen und dein Video anklicken.\n"
            "2. Beim Thumbnail auf „Testen & Vergleichen“ gehen und beide Varianten hochladen.\n"
            "3. Nach ein paar Tagen zeigt dir YouTube den Gewinner. Der bleibt drin.\n\n"
            "Passt alles? Dann antworte einfach mit „Passt“. Wenn du noch etwas geändert haben möchtest, schreib mir kurz, was.\n\n"
            "{zahlung}"
            "Darf ich das Thumbnail auf meiner Website als Beispiel zeigen? Dann schreib „Galerie: ja“ in deine Antwort. "
            "Wenn nicht, ist das völlig okay.\n\n"
            "Kleines Dankeschön: Für jeden neuen Kunden, der über deinen Link bestellt, bekommst du ein Thumbnail gratis (bis zu 3). "
            "Dein Link: {empfehlungslink}\n\n"
            "Viele Grüße\n{dein_name}"
        ),
        "starter_text": (
            "Hallo {vorname},\n\n"
            "hier ist dein neuer Kanal-Look: Profilbild, Banner, Thumbnail-Vorlage und Endcard. "
            "Alles passt farblich zusammen, damit man deinen Kanal sofort wiedererkennt.\n\n"
            "{zahlung}"
            "Wenn du willst, mach ich dir ab jetzt auch die Thumbnails im neuen Look. "
            "Der erste Monat Abo kostet für dich nur {preis_abo_starter} € statt {preis_abo} €.\n\n"
            "Viele Grüße\n{dein_name}"
        ),
        "probe_text": (
            "Hallo {vorname},\n\n"
            "hier ist dein Gratis-Thumbnail{thema_satz}, du kannst es einfach benutzen. "
            "Wie immer in {varianten_wort} Varianten, damit du sie bei YouTube mit „Testen & Vergleichen“ ausprobieren kannst.\n\n"
            "Wenn's dir gefällt: einzeln kostet ein Thumbnail {preis_einzel} €, im Abo {preis_abo} € für bis zu {abo_limit} Stück im Monat.\n\n"
            "Viele Grüße\n{dein_name}"
        ),
        # Zahlung per Überweisung
        "kontoinhaber": "",
        "iban": "",
        "bic": "",
        "zahlungsziel_tage": 7,
        "rechnung_start": 1,          # erste Rechnungsnummer im Jahr
        "absender_name": "",          # steht auf der Rechnung (wie im Impressum)
        "absender_strasse": "",
        "absender_ort": "",
        "kleinunternehmer": True,     # Hinweis § 19 UStG auf der Rechnung
        "abo_rechnung_text": (
            "Hallo {vorname},\n\n"
            "anbei die Rechnung für dein Thumbnail-Abo ({monat}).\n\n"
            "{zahlung}"
            "Viele Grüße\n{dein_name}"
        ),
        # Website-Editor
        "github_token": "",           # Fine-grained Token mit Contents: Read and write für das Website-Repo
        "github_repo": "juliusroll230-bit/juliusroll230-bit.github.io",
        "github_branch": "main",
        "github_datei": "index.html",
        "website_url": "https://juliusroll230-bit.github.io",
        # Kommandobrücke
        "monatsziel": 100,            # Geldziel pro Monat (Druckanzeige + Prognose)
        "animationen": "voll",        # voll | reduziert | aus
        "sounds": False,              # leiser Sonar-Ping bei neuen Radar-Funden
        # Melder: schreibt dir, wenn du gebraucht wirst
        "melden_aktiv": True,
        "melden_push": False,         # Push aufs Handy über die kostenlose App ntfy
        "melden_mail": True,          # Mail an deine eigene Gmail-Adresse
        "ntfy_thema": "",             # wird beim ersten Start zufällig angelegt
        "zentrale_url": "http://zimaos.local:8091",
        "ruhe_von": 22,               # keine Meldungen von … Uhr
        "ruhe_bis": 8,                # … bis … Uhr (kommt danach gesammelt)
        "kunden_pflege_text": (
            "Hallo {vorname},\n\n"
            "ich hab gesehen, dass du in letzter Zeit kein Thumbnail bestellt hast, und wollte kurz nachfragen, ob alles passt. "
            "Steht bald ein neues Video an? Schick mir einfach Titel und Idee, dann leg ich los. "
            "Und wenn dir an den letzten Thumbnails etwas nicht gefallen hat, sag es mir gern ehrlich.\n\n"
            "Viele Grüße\n{dein_name}"
        ),
    },
    "auftraege": [],
    "kunden": [],
    "verlauf": [],
    "zahlungen": [],
    "mail": {"letzte_pruefung": "", "fehler": "", "gesehen": []},
    "rechnungen": [],
    "ausgaben": [],
    "leads": [],
    "plan": {"schritte": {}, "nachrichten": {}, "bewertungen": []},
    "radar": {"quota": {}, "index": 0, "letzter_lauf": "", "fehler": "", "funde_gesamt": 0},
    "radar_funde": [],
    "sperrliste": [],
    "kontakte_tage": {},
    "fallstudien": [],
    "ideen": [],
    "migration": {},
}

ALTER_LIEFER_TEXT = (
    "Hallo {vorname},\n\n"
    "hier ist dein fertiges Thumbnail{thema_satz}. Du kannst es direkt bei YouTube hochladen.\n\n"
    "{zahlung}"
    "Wenn du noch etwas geändert haben möchtest, antworte einfach auf diese Mail.\n\n"
    "Viele Grüße\n{dein_name}"
)
ALTE_ANTWORT = ("danke für deine Bestellung{thema_satz}! Im Anhang findest du drei erste Entwürfe (A, B und C).")

_lock = threading.RLock()
_state = None


def jetzt():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _laden():
    global _state
    if _state is None:
        os.makedirs(AUFTRAEGE, exist_ok=True)
        os.makedirs(RECHNUNGEN, exist_ok=True)
        try:
            with open(DATEI, encoding="utf-8") as f:
                _state = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            _state = {}
        for k, v in STANDARD.items():
            if k not in _state:
                _state[k] = copy.deepcopy(v)
            elif isinstance(v, dict):
                for k2, v2 in v.items():
                    _state[k].setdefault(k2, copy.deepcopy(v2))
        e = _state["einstellungen"]
        if ALTE_ANTWORT in e.get("antwort_text", ""):  # alte Standard-Vorlage (3 Entwürfe) auf neue umstellen
            e["antwort_text"] = STANDARD["einstellungen"]["antwort_text"]
        mig = _state.setdefault("migration", {})
        if not mig.get("liefer_v2"):  # neue Liefer-Mail: YouTube-Anleitung, „Passt“, Galerie-Frage, Empfehlungs-Link
            if (e.get("liefer_text") or "").strip() == ALTER_LIEFER_TEXT.strip():
                e["liefer_text"] = STANDARD["einstellungen"]["liefer_text"]
            mig["liefer_v2"] = True
        if not mig.get("nachfassen_4"):  # neuer Plan: genau eine Nachfrage nach 4 Tagen (alter Standard war 6)
            if e.get("nachfassen_tage") == 6:
                e["nachfassen_tage"] = 4
            mig["nachfassen_4"] = True
    return _state


def _speichern():
    tmp = DATEI + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_state, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DATEI)


class aendern:
    """with store.aendern() as s: ...  -> speichert danach automatisch."""
    def __enter__(self):
        _lock.acquire()
        return _laden()

    def __exit__(self, typ, wert, tb):
        try:
            if typ is None:
                _speichern()
        finally:
            _lock.release()


def lesen():
    with _lock:
        return copy.deepcopy(_laden())


def neue_id():
    return dt.datetime.now().strftime("%y%m%d-%H%M%S-") + secrets.token_hex(2)


def ordner(auftrag_id):
    p = os.path.join(AUFTRAEGE, auftrag_id)
    os.makedirs(p, exist_ok=True)
    return p


def ereignis(s, text, auftrag_id=""):
    s["verlauf"].insert(0, {"zeit": jetzt(), "text": text, "auftrag": auftrag_id})
    del s["verlauf"][300:]


def auftrag(s, auftrag_id):
    return next((a for a in s["auftraege"] if a["id"] == auftrag_id), None)


def kunde_fuer(s, email, anlegen=None):
    email = (email or "").lower()
    k = next((k for k in s["kunden"] if k["email"] == email), None)
    if k is None and anlegen:
        k = dict({"email": email, "name": "", "kanal": "", "paket": "Einzel", "abo_status": "", "abo_seit": "",
                  "bezahlt_bis": "", "notiz": "", "angelegt": jetzt()}, **anlegen)
        s["kunden"].append(k)
    return k
