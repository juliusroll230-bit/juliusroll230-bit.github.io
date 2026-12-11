"""Melder: schreibt Julius, wenn er gebraucht wird.

Zwei Wege, beide kostenlos:
- Push aufs Handy über ntfy.sh (App „ntfy“, Thema abonnieren, kein Konto nötig)
- Mail an die eigene Gmail-Adresse (nutzt das App-Passwort, das schon eingetragen ist)

Jeder Anlass hat einen festen Schlüssel und wird nur einmal gemeldet. In der Ruhezeit (Standard 22–8 Uhr)
wird nichts geschickt; was dann ansteht, kommt am Morgen.
"""
import datetime as dt
import json
import secrets
import threading
import urllib.request

import extras
import mail
import store

NTFY = "https://ntfy.sh/"
_lock = threading.Lock()


def thema_sichern():
    """Legt beim ersten Start ein zufälliges, schwer zu erratendes ntfy-Thema an."""
    s = store.lesen()
    if s["einstellungen"].get("ntfy_thema"):
        return s["einstellungen"]["ntfy_thema"]
    with store.aendern() as s:
        if not s["einstellungen"].get("ntfy_thema"):
            s["einstellungen"]["ntfy_thema"] = "thumbforge-" + secrets.token_hex(6)
        return s["einstellungen"]["ntfy_thema"]


def ruhezeit(e, jetzt=None):
    h = (jetzt or dt.datetime.now()).hour
    von, bis = int(e.get("ruhe_von", 22)), int(e.get("ruhe_bis", 8))
    if von == bis:
        return False
    return (h >= von or h < bis) if von > bis else (von <= h < bis)


def _name(a):
    return a.get("kanal") or a.get("name") or a.get("email") or "ein Kunde"


def anlaesse(s, heute=None):
    """Alles, wofür Julius gerade gebraucht wird: [{'key', 'titel', 'text', 'wichtig'}]."""
    heute = heute or dt.date.today()
    out = []
    # 1. Neue Bestellung wartet auf Freigabe
    for a in s.get("auftraege", []):
        if a.get("status") == "freigabe":
            out.append({"tab": "auftraege", "key": f"freigabe-{a['id']}", "wichtig": True, "titel": "Neue Bestellung",
                        "text": f"{_name(a)} hat bestellt. Die Entwürfe warten auf dein OK in der Zentrale."})
        if a.get("status") == "aenderung":
            out.append({"tab": "auftraege", "key": f"aenderung-{a['id']}-{len(a.get('aenderungen') or [])}", "wichtig": True, "titel": "Änderungswunsch",
                        "text": f"{_name(a)} möchte etwas am Thumbnail geändert haben."})
        if a.get("galerie_ok") and a.get("status") != "archiv" and not any(g.get("auftrag") == a["id"] for g in s.get("galerie", [])):
            out.append({"tab": "auftraege", "key": f"galerie-{a['id']}", "wichtig": False, "titel": "Galerie-Erlaubnis",
                        "text": f"{_name(a)} hat „Galerie: ja“ gesagt. Im Auftrag auf „In die Galerie“ tippen, dann unter Plan → Galerie auf die Website."})
    # 2. Fristen
    for f in extras.faellige(s):
        if f["stufe"] == "alarm":
            out.append({"tab": "auftraege", "key": f"frist-alarm-{f['id']}", "wichtig": True, "titel": "Lieferung überfällig",
                        "text": f"Der Auftrag von {f['kanal']} ist über der Lieferzeit. Bitte heute fertig machen."})
        elif f["stufe"] == "knapp":
            out.append({"tab": "auftraege", "key": f"frist-knapp-{f['id']}", "wichtig": False, "titel": "Lieferung bald fällig",
                        "text": f"Noch etwa {max(1, round(f['stunden']))} Std. für den Auftrag von {f['kanal']}."})
    # 3. Überfällige Rechnungen
    for r in s.get("rechnungen", []):
        if not r.get("bezahlt") and not r.get("storniert") and r.get("faellig") and r["faellig"] < heute.isoformat():
            out.append({"tab": "finanzen", "key": f"rechnung-{r.get('nummer') or r.get('id')}", "wichtig": False, "titel": "Rechnung offen",
                        "text": f"Rechnung {r.get('nummer', '')} ({r.get('email', '')}) ist seit {r['faellig']} fällig. "
                                f"Schau aufs Konto oder schick eine freundliche Erinnerung."})
    # 4. Leads: Antwort bekommen, Nachfrage oder eigene Erinnerung fällig
    for l in s.get("leads", []):
        if l.get("status") == "antwort":
            out.append({"tab": "akquise", "key": f"antwort-{l['id']}", "wichtig": True, "titel": "Ein Creator hat geantwortet",
                        "text": f"{l.get('kanal', 'Ein Kanal')} hat geantwortet. Schnell zurückschreiben lohnt sich."})
        fu = l.get("followup") or ""
        if fu and fu <= heute.isoformat() and l.get("status") not in ("kunde", "abo", "kein_interesse"):
            notiz = (l.get("notiz") or "").strip().splitlines()
            todo = next((z for z in reversed(notiz) if z.strip().upper().startswith("TODO")), "")
            text = todo.split(":", 1)[-1].strip() if todo else "Heute ist die Nachfrage dran."
            out.append({"tab": "akquise", "key": f"followup-{l['id']}-{fu}", "wichtig": False, "titel": f"Erinnerung: {l.get('kanal', '')}",
                        "text": text})
    # 5. Abo-Kunden, die länger nichts bestellt haben
    for p in extras.pflege_faellig(s):
        out.append({"tab": "uebersicht", "key": f"pflege-{p.get('email')}-{heute.isoformat()[:7]}", "wichtig": False, "titel": "Abo-Kunde ist still",
                    "text": f"{p.get('kanal') or p.get('email')} hat seit {p.get('tage')} Tagen nichts bestellt. Ein Entwurf liegt in der Zentrale."})
    # 6. Technik-Probleme
    mf = (s.get("mail") or {}).get("fehler")
    if mf:
        out.append({"tab": "einstellungen", "key": "fehler-mail-" + str(abs(hash(mf)) % 10 ** 8), "wichtig": True, "titel": "Gmail klappt nicht",
                    "text": f"Die Zentrale kommt nicht an dein Postfach: {mf[:160]}"})
    rf = (s.get("radar") or {}).get("fehler")
    if rf:
        out.append({"tab": "radar", "key": "fehler-radar-" + str(abs(hash(rf)) % 10 ** 8), "wichtig": False, "titel": "Radar hat ein Problem",
                    "text": rf[:200]})
    return out


def _ntfy(thema, titel, text, wichtig, klick):
    daten = {"topic": thema, "title": titel, "message": text, "priority": 4 if wichtig else 3,
             "tags": ["rotating_light" if wichtig else "bell"]}
    if klick:
        daten["click"] = klick
    req = urllib.request.Request(NTFY, data=json.dumps(daten).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        r.read()


def _mail(e, titel, texte, klick):
    if not (e.get("gmail") and e.get("app_passwort")):
        return
    text = "\n\n".join(f"• {t}" for t in texte) + (f"\n\nZur Zentrale: {klick}" if klick else "")
    msg = mail.entwurf_bauen(e["gmail"], e["gmail"], f"🔔 Zentrale: {titel}", text, als_antwort=False,
                             absender_name="Thumbnail-Zentrale")
    mail.senden(e["gmail"], e["app_passwort"], msg)


def senden(e, liste):
    """Schickt eine Liste von Anlässen über die eingestellten Wege. Wirft bei Fehler."""
    klick = (e.get("zentrale_url") or "").strip()
    if e.get("melden_push") and e.get("ntfy_thema"):
        for a in liste[:5]:
            _ntfy(e["ntfy_thema"], a["titel"], a["text"], a["wichtig"], klick)
        if len(liste) > 5:
            _ntfy(e["ntfy_thema"], "Noch mehr wartet", f"Dazu {len(liste) - 5} weitere Punkte in der Zentrale.", False, klick)
    if e.get("melden_mail"):
        titel = liste[0]["titel"] if len(liste) == 1 else f"{len(liste)} Sachen brauchen dich"
        _mail(e, titel, [f"{a['titel']}: {a['text']}" for a in liste], klick)


def pruefen(jetzt=None):
    """Einmal pro Zeitplan-Runde: neue Anlässe melden. Gibt die Zahl gemeldeter Anlässe zurück."""
    with _lock:
        s = store.lesen()
        e = s["einstellungen"]
        if not e.get("melden_aktiv") or not (e.get("melden_push") or e.get("melden_mail")):
            return 0
        if ruhezeit(e, jetzt):
            return 0
        gemeldet = s.get("gemeldet") or {}
        aktuell = anlaesse(s)
        neu = [a for a in aktuell if a["key"] not in gemeldet]
        if not neu:
            return 0
        neu.sort(key=lambda a: not a["wichtig"])
        try:
            senden(e, neu)
            fehler = ""
        except Exception as ex:  # Netz weg o. Ä.: nächste Runde nochmal
            fehler = f"Benachrichtigung ging nicht raus: {ex}"
        with store.aendern() as s2:
            if fehler:
                s2["melder_fehler"] = fehler
                return 0
            s2["melder_fehler"] = ""
            g = s2.setdefault("gemeldet", {})
            for a in neu:
                g[a["key"]] = store.jetzt()
            # alte Einträge nach 60 Tagen vergessen
            grenze = (dt.datetime.now() - dt.timedelta(days=60)).isoformat()
            for k in [k for k, t in g.items() if t < grenze]:
                del g[k]
            store.ereignis(s2, f"Benachrichtigt: {', '.join(a['titel'] for a in neu[:3])}" + (" …" if len(neu) > 3 else ""))
        return len(neu)


def testen():
    s = store.lesen()
    e = s["einstellungen"]
    if not (e.get("melden_push") or e.get("melden_mail")):
        raise ValueError("Schalte zuerst Push oder Mail ein.")
    senden(e, [{"key": "test", "wichtig": False, "titel": "Test von deiner Zentrale",
                "text": "Klappt! Ab jetzt melde ich mich, wenn du gebraucht wirst."}])
