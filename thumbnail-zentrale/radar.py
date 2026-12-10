"""YouTuber-Radar: findet aktive, kleinere Kanäle über die offizielle YouTube Data API v3.

- Braucht einen YouTube-API-Schlüssel (Einstellungen). Ohne Schlüssel passiert nichts.
- Läuft stündlich im Hintergrund, wenn eingeschaltet. Pro Lauf nur wenige Suchen, damit das Tageskontingent
  (10.000 Einheiten, eine Suche kostet 100) nie überschritten wird.
- Kontaktwege kommen NUR aus der öffentlichen Kanalbeschreibung. Keine Adressen raten, nichts von Webseiten abgreifen.
- Gesendet wird hier nichts. Funde landen in einer Liste, du entscheidest "Kontaktieren" oder "Ignorieren".
"""
import datetime as dt
import json
import re
import threading
import traceback
import urllib.error
import urllib.parse
import urllib.request

import store

API = "https://www.googleapis.com/youtube/v3/"
KOSTEN = {"search": 100, "channels": 1, "playlistItems": 1, "videos": 1}
TAGESKONTINGENT = 10000
PUFFER = 1000                 # so viel bleibt immer übrig, falls du die API noch anders nutzt
DACH = {"DE", "AT", "CH", "LI"}
EMAIL_LAENDER = {"US", "CA", "AU"}   # nur dort darf die App einen Mail-Entwurf vorschlagen (siehe kontakt.weg)
STANDARD_BEGRIFFE = ["gaming", "minecraft", "tech review", "personal finance", "fitness", "cooking", "study with me", "vlog",
                     "finanzen", "fitness deutsch", "gaming deutsch", "kochen"]

_lock = threading.Lock()
lauf = {"aktiv": False, "text": ""}

# Wörter, an denen man deutsche Titel/Beschreibungen erkennt (grob, reicht für die Vorsortierung)
DEUTSCH = re.compile(r"\b(und|der|die|das|ich|nicht|mit|für|ist|wie|ein|eine|mein|meine|auf|zu|dem|den|warum|so|was|heute|euch|wir)\b", re.I)
ENGLISCH = re.compile(r"\b(the|and|i|my|you|with|for|is|how|this|why|what|to|of|in|your|we|it)\b", re.I)

LINK_ARTEN = [
    ("instagram", r"(?:https?://)?(?:www\.)?instagram\.com/[\w.\-]+/?"),
    ("tiktok", r"(?:https?://)?(?:www\.)?tiktok\.com/@[\w.\-]+/?"),
    ("x", r"(?:https?://)?(?:www\.)?(?:twitter|x)\.com/[\w]+/?"),
    ("discord", r"(?:https?://)?(?:www\.)?discord(?:\.gg|\.com/invite)/[\w\-]+/?"),
    ("twitch", r"(?:https?://)?(?:www\.)?twitch\.tv/[\w]+/?"),
    ("linktree", r"(?:https?://)?(?:www\.)?(?:linktr\.ee|beacons\.ai|lnk\.bio|campsite\.bio)/[\w.\-]+/?"),
]
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


# ======================= Kontingent =======================
def _quota_tag():
    """YouTube setzt das Kontingent um Mitternacht pazifischer Zeit zurück (UTC-8, im Sommer UTC-7)."""
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=8)).date().isoformat()


def verbraucht(s):
    q = (s.get("radar") or {}).get("quota") or {}
    return int(q.get("einheiten") or 0) if q.get("tag") == _quota_tag() else 0


def _buchen(einheiten):
    with store.aendern() as s:
        r = s.setdefault("radar", {})
        q = r.get("quota") or {}
        if q.get("tag") != _quota_tag():
            q = {"tag": _quota_tag(), "einheiten": 0}
        q["einheiten"] = int(q.get("einheiten") or 0) + einheiten
        r["quota"] = q


def _frei(s):
    return TAGESKONTINGENT - PUFFER - verbraucht(s)


# ======================= API =======================
def _api(art, schluessel, **params):
    params["key"] = schluessel
    url = API + art + "?" + urllib.parse.urlencode(params)
    _buchen(KOSTEN.get(art, 1))
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=25) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as ex:
        try:
            info = json.loads(ex.read().decode("utf-8")).get("error", {})
            grund = (info.get("errors") or [{}])[0].get("reason", "") or info.get("message", "")
        except Exception:
            grund = str(ex)
        if "quota" in grund.lower():
            raise ValueError("Das YouTube-Tageskontingent ist aufgebraucht. Morgen geht es weiter.")
        if ex.code in (400, 403):
            raise ValueError(f"YouTube lehnt den Schlüssel ab ({grund}). Ist die „YouTube Data API v3“ aktiviert?")
        raise ValueError(f"YouTube-Fehler {ex.code}: {grund}")


# ======================= Auswertung eines Kanals =======================
def kontakte_aus(text):
    """Nur, was der Creator selbst öffentlich in die Beschreibung geschrieben hat."""
    text = text or ""
    mails = []
    for m in EMAIL.findall(text):
        m = m.strip(".").lower()
        if m not in mails and not m.endswith((".png", ".jpg")):
            mails.append(m)
    links = []
    for art, muster in LINK_ARTEN:
        for m in re.findall(muster, text, re.I):
            url = m if m.startswith("http") else "https://" + m
            if not any(l["url"].rstrip("/").lower() == url.rstrip("/").lower() for l in links):
                links.append({"art": art, "url": url.rstrip("/")})
    return {"emails": mails[:3], "links": links[:6]}


def sprache_von(kanal, titel):
    """'de', 'en' oder ''. Kanal-Angabe zuerst, sonst grob an den Titeln erkennen."""
    sp = (kanal.get("defaultLanguage") or "").lower()[:2]
    if sp in ("de", "en"):
        return sp
    text = " ".join(titel) + " " + (kanal.get("description") or "")[:400]
    de, en = len(DEUTSCH.findall(text)), len(ENGLISCH.findall(text))
    if re.search(r"[äöüß]", text):
        de += 3
    if de > en and de >= 2:
        return "de"
    if en > de and en >= 2:
        return "en"
    return ""


def _datum(iso):
    try:
        return dt.datetime.fromisoformat((iso or "").replace("Z", "+00:00"))
    except ValueError:
        return None


def bewerten(abos, uploads_30, tage_seit, aufrufe, titel):
    """Punkte 1-10: wie lohnend ist der Kanal für dich? Mit Gründen, damit du es nachvollziehen kannst.
    Kleiner, aktiver Kanal mit wenig Aufrufen pro Abo = Thumbnails haben am meisten Luft nach oben."""
    p, gruende = 5.0, []
    if 3000 <= abos <= 25000:
        p += 1
        gruende.append("gute Größe")
    if uploads_30 >= 4:
        p += 1.5
        gruende.append(f"{uploads_30} Uploads in 30 Tagen")
    elif uploads_30 >= 2:
        p += 0.5
    if tage_seit <= 3:
        p += 0.5
        gruende.append("gerade erst hochgeladen")
    if aufrufe and abos:
        quote = sum(aufrufe) / len(aufrufe) / abos
        if quote < 0.05:
            p += 2
            gruende.append("wenig Aufrufe pro Abo (Thumbnail bremst?)")
        elif quote < 0.15:
            p += 1
            gruende.append("Aufrufe unter dem Schnitt")
        elif quote > 0.6:
            p -= 1.5
            gruende.append("läuft schon sehr gut")
    lang = [t for t in titel if len(t.split()) >= 10]
    if lang:
        p += 0.5
        gruende.append("lange Titel (oft auch zu viel Text im Bild)")
    return max(1, min(10, round(p))), gruende


def _kanaele_pruefen(schluessel, ids, e, begriff, bekannte):
    """channels.list + playlistItems.list + videos.list -> fertige Funde, gefiltert nach deinen Kriterien."""
    if not ids:
        return []
    min_abos, max_abos = int(e.get("radar_min_abos") or 1000), int(e.get("radar_max_abos") or 50000)
    max_tage, min_uploads = int(e.get("radar_max_tage") or 14), int(e.get("radar_min_uploads") or 2)
    sprachen = [x.strip().lower() for x in str(e.get("radar_sprachen") or "de,en").split(",") if x.strip()]
    d = _api("channels", schluessel, part="snippet,statistics,contentDetails,brandingSettings", id=",".join(ids[:50]), maxResults=50)
    jetzt = dt.datetime.now(dt.timezone.utc)
    funde = []
    for k in d.get("items", []):
        st, sn = k.get("statistics", {}), k.get("snippet", {})
        if st.get("hiddenSubscriberCount"):
            continue
        abos = int(st.get("subscriberCount") or 0)
        if not (min_abos <= abos <= max_abos) or k["id"] in bekannte:
            continue
        uploads = (k.get("contentDetails", {}).get("relatedPlaylists", {}) or {}).get("uploads")
        if not uploads:
            continue
        pl = _api("playlistItems", schluessel, part="contentDetails,snippet", playlistId=uploads, maxResults=15)
        videos = []
        for it in pl.get("items", []):
            zeit = _datum(it.get("contentDetails", {}).get("videoPublishedAt") or it.get("snippet", {}).get("publishedAt"))
            if zeit:
                videos.append({"id": it["contentDetails"]["videoId"], "titel": it["snippet"].get("title", ""), "zeit": zeit})
        if not videos:
            continue
        videos.sort(key=lambda v: v["zeit"], reverse=True)
        tage_seit = (jetzt - videos[0]["zeit"]).days
        uploads_30 = sum(1 for v in videos if (jetzt - v["zeit"]).days <= 30)
        if tage_seit > max_tage or uploads_30 < min_uploads:
            continue
        titel = [v["titel"] for v in videos[:6]]
        snip = dict(sn, defaultLanguage=sn.get("defaultLanguage") or (k.get("brandingSettings", {}).get("channel", {}) or {}).get("defaultLanguage", ""))
        sprache = sprache_von(snip, titel)
        if sprachen and sprache and sprache not in sprachen:
            continue
        neueste = videos[:3]
        aufrufe = []
        try:
            vd = _api("videos", schluessel, part="statistics", id=",".join(v["id"] for v in neueste))
            stats = {x["id"]: int(x.get("statistics", {}).get("viewCount") or 0) for x in vd.get("items", [])}
            for v in neueste:
                v["aufrufe"] = stats.get(v["id"], 0)
            aufrufe = [v["aufrufe"] for v in neueste if (jetzt - v["zeit"]).days >= 2]  # ganz neue Videos verzerren
        except ValueError:
            pass
        punkte, gruende = bewerten(abos, uploads_30, tage_seit, aufrufe, titel)
        land = (sn.get("country") or "").upper()
        funde.append({
            "id": store.neue_id(), "kanal_id": k["id"], "kanal": sn.get("title", ""),
            "link": "https://www.youtube.com/" + (sn.get("customUrl") or "channel/" + k["id"]),
            "abos": abos, "land": land, "sprache": sprache, "beschreibung": (sn.get("description") or "")[:600],
            "kontakte": kontakte_aus(sn.get("description") or ""),
            "videos": [{"id": v["id"], "titel": v["titel"], "datum": v["zeit"].date().isoformat(), "aufrufe": v.get("aufrufe", 0)} for v in neueste],
            "uploads_30": uploads_30, "letzter_upload": videos[0]["zeit"].date().isoformat(),
            "punkte": punkte, "gruende": gruende, "begriff": begriff, "gefunden": store.jetzt(), "status": "neu",
        })
    return funde


def bekannte_ids(s):
    ids = {f["kanal_id"] for f in s.get("radar_funde", [])}
    ids |= {x.get("kanal_id") for x in s.get("sperrliste", []) if x.get("kanal_id")}
    ids |= {l.get("kanal_id") for l in s.get("leads", []) if l.get("kanal_id")}
    return ids


def suchen(schluessel=None, begriff=None, max_suchen=None):
    """Ein Radar-Lauf. Gibt die Zahl neuer Funde zurück."""
    if not _lock.acquire(blocking=False):
        raise ValueError("Das Radar sucht gerade schon.")
    lauf.update(aktiv=True, text="startet")
    try:
        s = store.lesen()
        e = s["einstellungen"]
        schluessel = schluessel or e.get("youtube_schluessel")
        if not schluessel:
            raise ValueError("Für das Radar fehlt der YouTube-API-Schlüssel (Einstellungen).")
        begriffe = [b.strip() for b in str(e.get("radar_begriffe") or "").splitlines() if b.strip()] or STANDARD_BEGRIFFE
        n = max(1, min(6, int(max_suchen or e.get("radar_suchen_pro_lauf") or 2)))
        r = s.get("radar") or {}
        start = int(r.get("index") or 0)
        neu_gesamt = 0
        max_tage = int(e.get("radar_max_tage") or 14)
        seit = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=max_tage)).strftime("%Y-%m-%dT%H:%M:%SZ")
        for i in range(n if not begriff else 1):
            if _frei(store.lesen()) < KOSTEN["search"] + 60:
                raise ValueError("Für heute ist das YouTube-Kontingent fast aufgebraucht. Morgen geht es weiter.")
            b = begriff or begriffe[(start + i) % len(begriffe)]
            lauf["text"] = f"sucht „{b}“"
            deutsch = bool(DEUTSCH.search(b)) or b.lower().endswith(("deutsch", "german")) or b.lower() in ("finanzen", "kochen")
            params = dict(part="snippet", q=b, type="video", order="date", publishedAfter=seit, maxResults=50,
                          relevanceLanguage="de" if deutsch else "en")
            if deutsch:
                params["regionCode"] = "DE"
            d = _api("search", schluessel, **params)
            bekannte = bekannte_ids(store.lesen())
            ids = []
            for it in d.get("items", []):
                cid = it.get("snippet", {}).get("channelId")
                if cid and cid not in bekannte and cid not in ids:
                    ids.append(cid)
            lauf["text"] = f"prüft {len(ids)} Kanäle zu „{b}“"
            funde = _kanaele_pruefen(schluessel, ids, e, b, bekannte)
            with store.aendern() as s2:
                liste = s2.setdefault("radar_funde", [])
                schon = {f["kanal_id"] for f in liste}
                neu = [f for f in funde if f["kanal_id"] not in schon]
                liste[:0] = sorted(neu, key=lambda f: -f["punkte"])
                # alte ignorierte Funde wegräumen, aber Kanal-ID merken (damit sie nicht wiederkommen)
                del liste[800:]
                neu_gesamt += len(neu)
        with store.aendern() as s2:
            r2 = s2.setdefault("radar", {})
            r2["index"] = (start + (0 if begriff else n)) % max(1, len(begriffe))
            r2["letzter_lauf"] = store.jetzt()
            r2["fehler"] = ""
            r2["funde_gesamt"] = int(r2.get("funde_gesamt") or 0) + neu_gesamt
            if neu_gesamt:
                store.ereignis(s2, f"Radar: {neu_gesamt} neue{'r' if neu_gesamt == 1 else ''} {'Kanal' if neu_gesamt == 1 else 'Kanäle'} gefunden")
        return neu_gesamt
    except Exception as ex:
        with store.aendern() as s2:
            s2.setdefault("radar", {}).update(fehler=str(ex), letzter_lauf=store.jetzt())
        raise
    finally:
        lauf.update(aktiv=False, text="")
        _lock.release()


def im_hintergrund():
    """Für den Zeitplan: einmal pro Stunde, wenn eingeschaltet und ein Schlüssel da ist."""
    s = store.lesen()
    e = s["einstellungen"]
    if not (e.get("radar_aktiv") and e.get("youtube_schluessel")) or lauf["aktiv"]:
        return
    letzter = (s.get("radar") or {}).get("letzter_lauf") or ""
    if letzter:
        try:
            if dt.datetime.now().astimezone() - dt.datetime.fromisoformat(letzter) < dt.timedelta(minutes=55):
                return
        except ValueError:
            pass
    try:
        suchen()
    except Exception:
        traceback.print_exc()


def fund(s, fund_id):
    return next((f for f in s.get("radar_funde", []) if f["id"] == fund_id), None)


def ignorieren(fund_id):
    with store.aendern() as s:
        f = fund(s, fund_id)
        if f:
            f["status"] = "ignoriert"


def sperren(s, kanal_id="", email="", kanal="", grund="Will keinen Kontakt"):
    """Sperrliste: diese Kanäle/Adressen schlägt die App nie wieder vor."""
    liste = s.setdefault("sperrliste", [])
    if any((kanal_id and x.get("kanal_id") == kanal_id) or (email and x.get("email") == email) for x in liste):
        return
    liste.append({"kanal_id": kanal_id, "email": (email or "").lower(), "kanal": kanal, "grund": grund, "zeit": store.jetzt()})
    for f in s.get("radar_funde", []):
        if kanal_id and f["kanal_id"] == kanal_id:
            f["status"] = "gesperrt"


def gesperrt(s, kanal_id="", email=""):
    return any((kanal_id and x.get("kanal_id") == kanal_id) or (email and x.get("email") == (email or "").lower())
               for x in s.get("sperrliste", []))
