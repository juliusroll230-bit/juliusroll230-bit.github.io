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
        "nachfassen_tage": 6,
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
            "hier ist dein fertiges Thumbnail{thema_satz}. Du kannst es direkt bei YouTube hochladen.\n\n"
            "{zahlung}"
            "Wenn du noch etwas geändert haben möchtest, antworte einfach auf diese Mail.\n\n"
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
}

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
