/* Cockpit: liest den Export aus YouTube Studio und rechnet aus, welches Thumbnail zuerst neu soll.
   Reine Logik ohne Seite, damit sie sich testen lässt (.github/tests/cockpit.test.mjs). Alles läuft im Browser. */
(function (root) {
  "use strict";
  var TAG = 864e5;

  /* ---------- Datei lesen ---------- */
  function csv(text) {
    text = text.replace(/^﻿/, "");
    var kopf = text.slice(0, (text + "\n").indexOf("\n"));
    var trenner = (kopf.match(/;/g) || []).length > (kopf.match(/,/g) || []).length ? ";" : (kopf.indexOf("\t") >= 0 && kopf.indexOf(",") < 0 ? "\t" : ",");
    var zeilen = [], zeile = [], feld = "", inText = false;
    for (var i = 0; i < text.length; i++) {
      var c = text[i];
      if (inText) {
        if (c === '"' && text[i + 1] === '"') { feld += '"'; i++; }
        else if (c === '"') inText = false;
        else feld += c;
      } else if (c === '"') inText = true;
      else if (c === trenner) { zeile.push(feld); feld = ""; }
      else if (c === "\n" || c === "\r") {
        if (c === "\r" && text[i + 1] === "\n") i++;
        zeile.push(feld); feld = "";
        if (zeile.length > 1 || zeile[0]) zeilen.push(zeile);
        zeile = [];
      } else feld += c;
    }
    zeile.push(feld);
    if (zeile.length > 1 || zeile[0]) zeilen.push(zeile);
    return zeilen;
  }

  /* ZIP ohne Zusatz-Bibliothek: Inhaltsverzeichnis am Ende lesen, der Browser packt selbst aus. */
  async function entzippen(puffer) {
    var v = new DataView(puffer), b = new Uint8Array(puffer), ende = -1, aus = [];
    for (var i = b.length - 22; i >= 0 && i > b.length - 65558; i--) if (v.getUint32(i, true) === 0x06054b50) { ende = i; break; }
    if (ende < 0) throw new Error("zip");
    var anzahl = v.getUint16(ende + 10, true), p = v.getUint32(ende + 16, true);
    for (var n = 0; n < anzahl && n < 50; n++) {
      if (v.getUint32(p, true) !== 0x02014b50) throw new Error("zip");
      var art = v.getUint16(p + 10, true), gepackt = v.getUint32(p + 20, true), gross = v.getUint32(p + 24, true);
      var nl = v.getUint16(p + 28, true), xl = v.getUint16(p + 30, true), kl = v.getUint16(p + 32, true), ab = v.getUint32(p + 42, true);
      var name = new TextDecoder().decode(b.subarray(p + 46, p + 46 + nl));
      p += 46 + nl + xl + kl;
      if (!/\.csv$/i.test(name) || gross > 2e7) continue;
      var start = ab + 30 + v.getUint16(ab + 26, true) + v.getUint16(ab + 28, true), daten = b.subarray(start, start + gepackt);
      if (art === 8) daten = new Uint8Array(await new Response(new Blob([daten]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).arrayBuffer());
      else if (art !== 0) continue;
      aus.push({ name: name, text: new TextDecoder().decode(daten) });
    }
    return aus;
  }

  /* „1.234“, „1,234“ und „1234“ sind ganze Zahlen; „5,3“, „5.3“ und „5,3 %“ sind Prozent. */
  function ganz(t) { var s = String(t || "").replace(/[^\d]/g, ""); return s ? Number(s) : 0; }
  function prozent(t) { var n = parseFloat(String(t || "").replace(/\s|%/g, "").replace(",", ".")); return isFinite(n) && n >= 0 && n <= 100 ? n : null; }
  var MONATE = { jan: 0, feb: 1, "mär": 2, mar: 2, mrz: 2, apr: 3, mai: 4, may: 4, jun: 5, jul: 6, aug: 7, sep: 8, okt: 9, oct: 9, nov: 10, dez: 11, dec: 11 };
  function datum(t) {
    t = String(t || "").trim();
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(t);
    if (m) return Date.UTC(+m[1], +m[2] - 1, +m[3]);
    m = /^(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{4})/.exec(t);
    if (m) return Date.UTC(+m[3], +m[2] - 1, +m[1]);
    m = /^(\d{1,2})\.?\s+([a-zäöü]{3})[a-zäöü]*\.?\s+(\d{4})/i.exec(t);
    if (m && m[2].toLowerCase() in MONATE) return Date.UTC(+m[3], MONATE[m[2].toLowerCase()], +m[1]);
    m = /^([a-zäöü]{3})[a-zäöü]*\.?\s+(\d{1,2}),?\s+(\d{4})/i.exec(t);
    if (m && m[1].toLowerCase() in MONATE) return Date.UTC(+m[3], MONATE[m[1].toLowerCase()], +m[2]);
    return null;
  }

  var SPALTEN = {
    id: /^(content|inhalt|inhalte|video|video[- ]?id)$/i,
    titel: /^video ?tit(le|el)$|^titel( des videos)?$|^title$/i,
    raus: /publish|veröffentlich/i,
    dauer: /^(duration|dauer|videolänge)/i,
    aufrufe: /^(views|aufrufe)$/i,
    ctr: /click-through|klickrate|\bctr\b/i,
    imp: /^(thumbnail[- ]?)?(impressions|impressionen)$|^impressionen (von|der) (thumbnails|video)/i
  };

  /* Tabelle aus Studio in Videos übersetzen. Gibt null zurück, wenn es nicht die Video-Tabelle ist. */
  function tabelle(text) {
    var z = csv(text);
    if (z.length < 2) return null;
    var kopf = z[0].map(function (s) { return s.trim(); }), wo = {};
    Object.keys(SPALTEN).forEach(function (k) {
      wo[k] = kopf.findIndex(function (s) { return SPALTEN[k].test(s); });
    });
    if (wo.id < 0 && wo.titel < 0) return null;
    if (wo.imp < 0 || wo.ctr < 0) return { fehlt: true, videos: [] };
    var videos = [];
    z.slice(1).forEach(function (r) {
      var id = wo.id >= 0 ? (r[wo.id] || "").trim() : "", titel = wo.titel >= 0 ? (r[wo.titel] || "").trim() : "";
      if (/^(total|gesamt|summe|insgesamt)$/i.test(id) || (!titel && !/^[\w-]{11}$/.test(id))) return;
      var ctr = prozent(r[wo.ctr]), imp = ganz(r[wo.imp]);
      if (ctr === null || !imp) return;
      videos.push({
        id: /^[\w-]{11}$/.test(id) ? id : "", titel: (titel || id).slice(0, 200), imp: imp, ctr: ctr,
        aufrufe: wo.aufrufe >= 0 ? ganz(r[wo.aufrufe]) : 0, dauer: wo.dauer >= 0 ? ganz(r[wo.dauer]) : 0,
        raus: wo.raus >= 0 ? datum(r[wo.raus]) : null
      });
    });
    return { fehlt: false, videos: videos };
  }

  /* Studio schreibt den Zeitraum in den Dateinamen: „… 2026-11-25_2026-12-23 …“ */
  function zeitraum(name) {
    var m = /(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})/.exec(name || "");
    if (!m) return null;
    var von = datum(m[1]), bis = datum(m[2]), tage = Math.round((bis - von) / TAG);
    return tage > 0 ? { von: von, bis: bis, tage: tage } : null;
  }

  /* ---------- Rechnen ---------- */
  function median(a) {
    if (!a.length) return 0;
    var s = a.slice().sort(function (x, y) { return x - y; }), m = s.length >> 1;
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  }
  function istShort(v) {
    return (v.dauer > 0 && v.dauer <= 60) || /#shorts?\b/i.test(v.titel) || (v.dauer > 0 && v.dauer <= 180 && v.aufrufe > v.imp);
  }

  /* Je öfter YouTube ein Video zeigt, desto niedriger ist normalerweise die Klickrate. Deshalb wird jedes Video
     mit den eigenen Videos verglichen, die ähnlich oft gezeigt wurden (Theil-Sen-Gerade über log Impressionen). */
  function erwartung(videos) {
    var mitte = median(videos.map(function (v) { return v.ctr; }));
    var x = videos.map(function (v) { return Math.log10(v.imp); }), steig = [];
    if (videos.length >= 8) {
      for (var i = 0; i < videos.length; i++) for (var j = i + 1; j < videos.length; j++) {
        if (Math.abs(x[j] - x[i]) > 0.05) steig.push((videos[j].ctr - videos[i].ctr) / (x[j] - x[i]));
      }
    }
    var m = steig.length ? Math.min(0, median(steig)) : 0;
    var b = median(videos.map(function (v, i) { return v.ctr - m * x[i]; }));
    return {
      mitte: mitte,
      fuer: function (imp) { return Math.max(mitte * 0.6, Math.min(mitte * 1.3, m * Math.log10(imp) + b)); }
    };
  }

  /* videos: aus tabelle(); opt: {tage, bis}. Rückgabe sortiert nach „was bringt ein neues Thumbnail am meisten“. */
  function auswerten(videos, opt) {
    opt = opt || {};
    var tage = opt.tage || 28, bis = opt.bis || Date.now(), faktor = 28 / tage;
    var lang = videos.filter(function (v) { return !istShort(v); });
    var gut = lang.filter(function (v) { return v.imp >= 100; });
    if (gut.length < 4) return { zuWenig: true, geprueft: gut.length, shorts: videos.length - lang.length, videos: [], top: [] };
    var e = erwartung(gut), viel = median(gut.map(function (v) { return v.aufrufe; })) * 3;
    var liste = gut.map(function (v) {
      var soll = e.fuer(v.imp);
      // Wenige Impressionen sagen wenig aus: solche Werte vorsichtig zum Kanal-Normalwert ziehen.
      var ist = (v.ctr * v.imp + soll * 500) / (v.imp + 500);
      var plus = Math.max(0, (soll - ist) / 100 * v.imp * faktor);
      var status = "ok";
      if (v.raus !== null && bis - v.raus < 7 * TAG) status = "neu";
      else if (viel > 0 && v.aufrufe >= viel) status = "laeuft";
      else if (ist < soll * 0.85 && plus >= 5) status = "tauschen";
      return Object.assign({}, v, { soll: soll, plus: plus, status: status });
    });
    liste.sort(function (a, b) {
      return (b.status === "tauschen") - (a.status === "tauschen") || b.plus - a.plus || b.imp - a.imp;
    });
    var kandidaten = liste.filter(function (v) { return v.status === "tauschen"; }), top = kandidaten.slice(0, 3);
    var summe = function (l) { return Math.round(l.reduce(function (s, v) { return s + v.plus; }, 0)); };
    return {
      zuWenig: false, geprueft: gut.length, shorts: videos.length - lang.length, mitte: e.mitte, erwartet: e.fuer,
      videos: liste, top: top, kandidaten: kandidaten.length, plusTop: summe(top), plusAlle: summe(kandidaten)
    };
  }

  /* Hat der Tausch etwas gebracht? Zwei-Anteile-Test, damit Zufall nicht als Erfolg gilt. */
  function vergleich(vor, nach) {
    var k1 = vor.imp * vor.ctr / 100, k2 = nach.imp * nach.ctr / 100, p = (k1 + k2) / (vor.imp + nach.imp);
    var f = Math.sqrt(p * (1 - p) * (1 / vor.imp + 1 / nach.imp));
    var z = f > 0 ? (nach.ctr - vor.ctr) / 100 / f : 0;
    var sicher = Math.abs(z) >= 1.96 && Math.min(vor.imp, nach.imp) >= 300;
    return {
      punkte: nach.ctr - vor.ctr, klicks: Math.round((nach.ctr - vor.ctr) / 100 * nach.imp),
      urteil: !sicher ? "unklar" : z > 0 ? "besser" : "schlechter"
    };
  }

  /* Ein Eintrag im Tausch-Logbuch gegen den aktuellen Export. Fair ist es erst, wenn der ganze Zeitraum nach dem Tausch liegt. */
  function tauschStand(eintrag, videos, raum) {
    var vonTag = Math.floor(raum.von / TAG), tauschTag = Math.floor(eintrag.am / TAG);
    if (vonTag < tauschTag) {
      return { fertig: false, noch: tauschTag - vonTag };
    }
    var v = videos.find(function (x) { return eintrag.id ? x.id === eintrag.id : x.titel === eintrag.titel; });
    if (!v) return { fertig: false, weg: true };
    return Object.assign({ fertig: true, nach: { imp: v.imp, ctr: v.ctr } }, vergleich(eintrag.vor, v));
  }

  var api = { csv: csv, entzippen: entzippen, datum: datum, tabelle: tabelle, zeitraum: zeitraum, auswerten: auswerten, vergleich: vergleich, tauschStand: tauschStand, istShort: istShort };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.CockpitLogik = api;
})(typeof self !== "undefined" ? self : this);
