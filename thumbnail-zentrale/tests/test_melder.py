"""Melder: meldet Anlässe genau einmal, hält die Ruhezeit ein, Test-Route.

  python3 tests/test_melder.py
"""
import datetime as dt
import json
import os
import sys
import tempfile
import threading
import time
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER))
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="tz-melder-")
os.environ["PORT"] = "18096"

import mail  # noqa: E402
import melder  # noqa: E402
import server  # noqa: E402
import store  # noqa: E402

PUSH, MAILS = [], []
melder._ntfy = lambda thema, titel, text, wichtig, klick: PUSH.append((thema, titel, text, wichtig, klick))
mail.senden = lambda adresse, pw, msg: MAILS.append(msg)

HEUTE = dt.date.today()
MITTAG = dt.datetime.combine(HEUTE, dt.time(12, 0))
NACHT = dt.datetime.combine(HEUTE, dt.time(23, 30))


def post(pfad, daten):
    req = urllib.request.Request(f"http://127.0.0.1:18096{pfad}", data=json.dumps(daten).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=20))


def main():
    thema = melder.thema_sichern()
    assert thema.startswith("thumbforge-") and len(thema) > 15 and melder.thema_sichern() == thema
    with store.aendern() as s:
        e = s["einstellungen"]
        e.update(gmail="ich@example.com", app_passwort="abcdabcdabcdabcd", melden_push=True, melden_mail=True)
        s["auftraege"].append({"id": "a1", "status": "freigabe", "kanal": "TestKanal", "email": "k@example.com",
                               "eingang": store.jetzt(), "aenderungen": []})
        s.setdefault("leads", []).append({"id": "l1", "kanal": "Finanzgräfin", "status": "neu", "followup": HEUTE.isoformat(),
                                          "notiz": "alt\nTODO (10.12.): Bei Finanzgräfin nachfragen wegen Website und Produkten"})
        s.setdefault("leads", []).append({"id": "l2", "kanal": "Später", "status": "neu",
                                          "followup": (HEUTE + dt.timedelta(days=3)).isoformat()})
        s.setdefault("rechnungen", []).append({"id": "r1", "nummer": "RE-2026-001", "email": "k@example.com", "bezahlt": False, "betrag": 5.0, "datum": HEUTE.isoformat(),
                                               "faellig": (HEUTE - dt.timedelta(days=2)).isoformat()})

    keys = {a["key"] for a in melder.anlaesse(store.lesen())}
    assert "freigabe-a1" in keys and f"followup-l1-{HEUTE.isoformat()}" in keys and "rechnung-RE-2026-001" in keys, keys
    assert not any(k.startswith("followup-l2") for k in keys), keys
    erinnerung = next(a for a in melder.anlaesse(store.lesen()) if a["key"].startswith("followup-l1"))
    assert "Website" in erinnerung["text"] and "TODO" not in erinnerung["text"], erinnerung

    # Nachts: nichts
    assert melder.pruefen(NACHT) == 0 and not PUSH and not MAILS
    # Mittags: alles einmal, Wichtiges zuerst
    n = melder.pruefen(MITTAG)
    assert n == 3, n
    assert len(PUSH) == 3 and PUSH[0][1] == "Neue Bestellung" and PUSH[0][3] is True and PUSH[0][0] == thema, PUSH
    assert len(MAILS) == 1 and "3 Sachen" in MAILS[0]["Subject"] and MAILS[0]["To"] == "ich@example.com"
    # Nochmal: nichts Neues
    assert melder.pruefen(MITTAG) == 0 and len(PUSH) == 3
    # Neuer Anlass: nur der
    with store.aendern() as s:
        s["leads"][0]["status"] = "antwort"
    assert melder.pruefen(MITTAG) == 1 and PUSH[-1][1] == "Ein Creator hat geantwortet"
    # Aus = nichts
    with store.aendern() as s:
        s["einstellungen"]["melden_aktiv"] = False
        s["auftraege"].append({"id": "a2", "status": "freigabe", "kanal": "Zwei", "eingang": store.jetzt()})
    assert melder.pruefen(MITTAG) == 0
    # Fehler beim Senden: nicht als gemeldet merken
    with store.aendern() as s:
        s["einstellungen"]["melden_aktiv"] = True
    alt = melder._ntfy
    melder._ntfy = lambda *a: (_ for _ in ()).throw(OSError("kein Netz"))
    assert melder.pruefen(MITTAG) == 0 and "kein Netz" in store.lesen()["melder_fehler"]
    melder._ntfy = alt
    assert melder.pruefen(MITTAG) == 1 and store.lesen()["melder_fehler"] == ""
    print("Melder ok:", [p[1] for p in PUSH])

    # Server: Test-Route + Stand
    threading.Thread(target=server.ThreadingHTTPServer(("127.0.0.1", 18096), server.Handler).serve_forever, daemon=True).start()
    time.sleep(0.5)
    d = post("/api/melder/test", {})
    assert "Test geschickt" in d["ok"] and PUSH[-1][1] == "Test von deiner Zentrale"
    assert "offen" in d["melder"] and d["einstellungen"]["ntfy_thema"] == thema
    d = post("/api/einstellungen", {"ruhe_von": "21", "melden_push": False})
    assert d["einstellungen"]["ruhe_von"] == 21 and d["einstellungen"]["melden_push"] is False
    print("ALLES OK (Melder), Daten in", store.DATA)


if __name__ == "__main__":
    main()
