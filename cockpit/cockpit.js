/* Cockpit: Anzeige und Bedienung. Gerechnet wird in logik.js. Titel aus der Datei kommen nur als Text auf die Seite. */
(function () {
  "use strict";
  var L = window.CockpitLogik, DEMO = window.CockpitDemo, TAG = 864e5, KEY = "tf_cockpit";
  var $ = function (s) { return document.querySelector(s); };
  var kopf = $("#kopf"), inhalt = $("#inhalt"), fehler = $("#fehler"), datei = $("#datei");
  var preis = { preisEinzel: 5, preisAbo: 35, aboLimit: 10, preisMini: 9, miniLimit: 2 };
  var bilderAn = false, daten = null; // daten: {demo, name, videos, raum, log}

  /* ---------- Helfer ---------- */
  function el(tag, attr) {
    var e = document.createElement(tag);
    Object.keys(attr || {}).forEach(function (k) {
      if (k === "text") e.textContent = attr[k];
      else if (k === "klick") e.addEventListener("click", attr[k]);
      else if (attr[k] !== null && attr[k] !== false) e.setAttribute(k, attr[k] === true ? "" : attr[k]);
    });
    for (var i = 2; i < arguments.length; i++) if (arguments[i]) e.append(arguments[i]);
    return e;
  }
  function svg(tag, attr) {
    var e = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.keys(attr || {}).forEach(function (k) { if (k === "text") e.textContent = attr[k]; else e.setAttribute(k, attr[k]); });
    return e;
  }
  var ganz = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 0 });
  var eins = new Intl.NumberFormat("de-DE", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  function rund(n) { return ganz.format(n < 100 ? Math.round(n / 5) * 5 : n < 1000 ? Math.round(n / 10) * 10 : Math.round(n / 100) * 100); }
  function pz(n) { return eins.format(n) + " %"; }
  function tagText(ms) { return new Date(ms).toLocaleDateString("de-DE", { day: "numeric", month: "short", timeZone: "UTC" }); }
  function heute() { var d = new Date(); return Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()); }
  function euro(n) { return String(n).replace(".", ",") + " €"; }

  function merken() {
    if (daten.demo) return;
    try { localStorage.setItem(KEY, JSON.stringify({ name: daten.name, videos: daten.videos, raum: daten.raum, fest: daten.fest, log: daten.log })); } catch (e) {}
  }
  function erinnern() {
    try {
      var d = JSON.parse(localStorage.getItem(KEY));
      return d && Array.isArray(d.videos) && d.raum && d.raum.tage > 0 ? { demo: false, name: String(d.name || ""), videos: d.videos, raum: d.raum, fest: !!d.fest, log: Array.isArray(d.log) ? d.log : [] } : null;
    } catch (e) { return null; }
  }
  function demo() { return { demo: true, name: DEMO.name, videos: DEMO.videos, raum: DEMO.raum, fest: true, log: DEMO.log.slice() }; }

  /* ---------- Datei annehmen ---------- */
  function melden(text) { fehler.textContent = text; fehler.hidden = !text; if (text) fehler.scrollIntoView({ block: "center" }); }
  async function laden(f) {
    melden("");
    if (!f) return;
    if (f.size > 2e7) return melden("Die Datei ist zu groß. Ein Export aus YouTube Studio hat normalerweise unter 1 MB.");
    var teile;
    try {
      var puffer = await f.arrayBuffer(), b = new Uint8Array(puffer, 0, Math.min(2, puffer.byteLength));
      if (b[0] === 0x50 && b[1] === 0x4b) {
        if (!window.DecompressionStream) return melden("Dein Browser kann die ZIP-Datei nicht öffnen. Entpack sie bitte kurz und zieh die Datei „Tabellendaten.csv“ (oder „Table data.csv“) hierher.");
        teile = await L.entzippen(puffer);
      } else teile = [{ name: f.name, text: new TextDecoder().decode(puffer) }];
    } catch (e) { return melden("Die Datei lässt sich nicht öffnen. Lade sie in YouTube Studio bitte noch einmal herunter."); }
    var gelesen = teile.map(function (t) { return L.tabelle(t.text); }).filter(Boolean);
    var t = gelesen.find(function (x) { return x.videos.length; });
    if (!t) {
      return melden(gelesen.some(function (x) { return x.fehlt; })
        ? "In der Datei fehlen „Impressionen“ und „Klickrate der Impressionen“. Klick in Studio über der Tabelle auf das Plus, füg beide hinzu und lade die Datei neu herunter."
        : "Das ist nicht die Video-Tabelle aus YouTube Studio. Wichtig ist: Analytics, „Erweiterter Modus“, dann der Pfeil nach unten und „CSV“.");
    }
    var raum = L.zeitraum(f.name), alt = erinnern();
    daten = { demo: false, name: f.name, videos: t.videos, raum: raum || { von: heute() - 28 * TAG, bis: heute(), tage: 28 }, fest: !!raum, log: alt ? alt.log : [] };
    merken(); zeichnen();
    $("#cockpit").scrollIntoView({ block: "start" });
    $("#cockpit").focus({ preventScroll: true });
  }

  /* ---------- Bestellen: füllt den Bestell-Assistenten der Website vor ---------- */
  function bestellLink(paket, v) {
    var q = new URLSearchParams({ lang: "de", paket: paket, titel: v.titel.slice(0, 120) });
    if (v.id) q.set("video", v.id);
    return "../?" + q.toString() + "#bestellen";
  }

  /* ---------- Bausteine ---------- */
  function kopfzeile(r) {
    kopf.textContent = "";
    kopf.append(daten.demo ? el("span", { class: "marke", text: "Demo mit erfundenen Zahlen" }) : el("b", { text: "Dein Kanal" }));
    kopf.append(el("span", { text: daten.fest ? tagText(daten.raum.von) + " bis " + tagText(daten.raum.bis) : "" }));
    kopf.append(el("span", { text: r.geprueft + " Videos geprüft" + (r.shorts ? ", " + r.shorts + (r.shorts === 1 ? " Short" : " Shorts") + " ausgelassen" : "") }));
    var rechts = el("div", { class: "rechts" });
    if (!daten.fest) {
      var wahl = el("select", { id: "zeitraum" });
      [[7, "7 Tage"], [28, "28 Tage"], [90, "90 Tage"], [365, "365 Tage"]].forEach(function (o) { wahl.append(el("option", { value: o[0], text: o[1], selected: o[0] === daten.raum.tage })); });
      wahl.addEventListener("change", function () { var t = Number(wahl.value); daten.raum = { von: daten.raum.bis - t * TAG, bis: daten.raum.bis, tage: t }; merken(); zeichnen(); $("#zeitraum").focus(); });
      rechts.append(el("label", { for: "zeitraum", text: "Zeitraum der Datei" }), wahl);
    }
    if (!daten.demo) {
      if (!bilderAn && r.top.some(function (v) { return v.id; })) rechts.append(el("button", { class: "textlink", type: "button", text: "Vorschaubilder von YouTube laden", klick: function () { bilderAn = true; zeichnen(); } }));
      rechts.append(el("button", { class: "textlink", type: "button", text: "Alles löschen", klick: function () {
        try { localStorage.removeItem(KEY); } catch (e) {}
        bilderAn = false; daten = demo(); zeichnen();
      } }));
    }
    kopf.append(rechts);
  }

  function karte(v, i) {
    var bild = el("div", { class: "bild" }), knopf = null;
    if (v.vorher) {
      bild.append(el("img", { src: v.vorher, alt: "Altes Thumbnail (Beispiel)", width: 480, height: 270, loading: "lazy" }), el("img", { class: "neu", src: v.nachher, alt: "", width: 480, height: 270, loading: "lazy" }));
      knopf = el("button", { class: "textlink", type: "button", "aria-pressed": "false", text: "Neue Version", klick: function () {
        var an = bild.classList.toggle("an"); knopf.setAttribute("aria-pressed", String(an)); knopf.textContent = an ? "Altes Bild" : "Neue Version";
      } });
    } else if (bilderAn && v.id) {
      bild.append(el("img", { src: "https://i.ytimg.com/vi/" + v.id + "/mqdefault.jpg", alt: "Aktuelles Thumbnail", width: 480, height: 270, referrerpolicy: "no-referrer" }));
    } else bild.append(el("div", { class: "leer", text: "Vorschaubild noch nicht geladen" }));

    var max = Math.max(v.soll, v.ctr) * 1.25, spur = el("div", { class: "spur", "aria-hidden": "true" }), ist = el("i"), soll = el("u");
    ist.style.width = v.ctr / max * 100 + "%"; soll.style.left = v.soll / max * 100 + "%"; spur.append(ist, soll);
    var probe = i === 0, tat = el("div", { class: "tat" });
    tat.append(el("a", { class: "btn btn-s " + (probe ? "btn-1" : "btn-2"), href: bestellLink(probe ? "probe" : "einzel", v), text: probe ? "Gratis neu machen lassen" : "Neu machen für " + euro(preis.preisEinzel) }));
    tat.append(el("button", { class: "btn btn-s btn-2", type: "button", text: "Schon getauscht", klick: function () { tauschen(v); } }));
    return el("article", { class: "karte" }, bild, el("div", { class: "in" },
      el("p", { class: "rang" }, el("i", { text: i + 1, "aria-hidden": "true" }), ["Zuerst", "Danach", "Dann"][i], knopf),
      el("h3", { text: v.titel, title: v.titel }),
      el("div", { class: "mess" }, spur, el("div", {}, el("span", {}, "Klickrate ", el("b", { class: "num", text: pz(v.ctr) })), el("span", {}, "üblich bei dir ", el("b", { class: "num", text: pz(v.soll) })))),
      el("p", { class: "plus num" }, "+" + rund(v.plus) + " Klicks", el("small", { text: "im Monat möglich, bei " + ganz.format(Math.round(v.imp * 28 / daten.raum.tage)) + " Impressionen" })),
      tat));
  }

  function tauschen(v) {
    daten.log = daten.log.filter(function (e) { return e.id !== v.id || e.titel !== v.titel; });
    daten.log.unshift({ id: v.id, titel: v.titel, am: daten.demo ? DEMO.bis : heute(), vor: { imp: v.imp, ctr: v.ctr } });
    merken(); zeichnen();
    var l = $("#logbuch"); l.scrollIntoView({ block: "center" }); l.focus({ preventScroll: true });
  }

  var ZEICHEN = { besser: "M4 16l6-6 4 4 6-7M15 7h5v5", schlechter: "M4 8l6 6 4-4 6 7M15 17h5v-5", unklar: "M5 12h14" };
  function logbuch() {
    var feld = el("section", { class: "feld", id: "logbuch", tabindex: "-1", "aria-label": "Tausch-Logbuch" }, el("h3", { text: "Tausch-Logbuch" }), el("p", { text: "Hat das neue Thumbnail wirklich etwas gebracht?" }));
    if (!daten.log.length) { feld.append(el("p", { class: "klein", text: "Noch leer. Klick bei einem Video auf „Schon getauscht“. Wenn du 28 Tage später eine neue Datei lädst, steht hier das Ergebnis." })); return feld; }
    var liste = el("ul", { class: "log" });
    daten.log.slice(0, 8).forEach(function (e) {
      var s = L.tauschStand(e, daten.videos, daten.raum), li = el("li", {}, el("b", { text: e.titel }));
      if (s.fertig) {
        var z = svg("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }); z.append(svg("path", { d: ZEICHEN[s.urteil] }));
        li.append(el("span", { class: "urteil " + s.urteil }, z, { besser: "Klar besser", schlechter: "Schlechter, altes Bild zurückholen", unklar: "Noch kein klarer Unterschied" }[s.urteil]));
        li.append(el("span", { class: "klein num", text: "Klickrate " + pz(e.vor.ctr) + " vorher, " + pz(s.nach.ctr) + " nachher" + (s.urteil === "besser" ? ". Das sind rund " + rund(s.klicks) + " Klicks mehr." : ".") }));
      } else {
        li.append(el("span", { class: "klein", text: "Getauscht am " + tagText(e.am).replace(/\.$/, "") + ". " + (s.weg ? "Das Video fehlt in dieser Datei." : "Fair vergleichen kann man in " + s.noch + (s.noch === 1 ? " Tag" : " Tagen") + ". Lade dann eine neue Datei.") }));
      }
      if (!daten.demo) li.append(el("button", { class: "textlink klein", type: "button", style: "justify-self:start", text: "Eintrag entfernen", klick: function () { daten.log = daten.log.filter(function (x) { return x !== e; }); merken(); zeichnen(); } }));
      liste.append(li);
    });
    feld.append(liste);
    return feld;
  }

  /* Karte: rechts oft gezeigt, oben oft geklickt. Unter der Linie liegen die Videos, die unter Wert laufen. */
  function kanalKarte(r) {
    var feld = el("section", { class: "feld", "aria-label": "Kanal-Karte" }, el("h3", { text: "Deine Kanal-Karte" }), el("p", { text: "Jeder Punkt ist ein Video. Unter der Linie klicken weniger Leute, als bei dir üblich ist." }));
    var halter = el("div", { id: "karte-svg" }), tip = el("div", { class: "tip", role: "status" });
    feld.append(halter);
    requestAnimationFrame(function () {
      var B = Math.max(300, halter.clientWidth), H = B < 460 ? 300 : 340, l = 44, u = 44, o = 12, re = 16;
      var imps = r.videos.map(function (v) { return v.imp; }), lo = Math.log10(Math.min.apply(0, imps)) - 0.12, hi = Math.log10(Math.max.apply(0, imps)) + 0.12;
      var yMax = Math.ceil(Math.max.apply(0, r.videos.map(function (v) { return v.ctr; })) * 1.12 / 2) * 2;
      var X = function (imp) { return l + (Math.log10(imp) - lo) / (hi - lo) * (B - l - re); }, Y = function (c) { return H - u - c / yMax * (H - u - o); };
      var s = svg("svg", { viewBox: "0 0 " + B + " " + H, role: "img", "aria-label": "Punkte-Karte mit " + r.videos.length + " Videos. Alle Werte stehen in der Tabelle darunter." });
      var stufe = yMax > 12 ? 4 : 2;
      for (var c = 0; c <= yMax; c += stufe) {
        s.append(svg("line", { x1: l, x2: B - re, y1: Y(c), y2: Y(c), stroke: "rgba(255,255,255,.07)" }), svg("text", { x: l - 8, y: Y(c) + 4, "text-anchor": "end", text: c + " %" }));
      }
      var letzte = -99;
      [100, 300, 1000, 3000, 10000, 30000, 100000, 300000, 1000000, 3000000, 10000000].forEach(function (i) {
        var lg = Math.log10(i); if (lg < lo || lg > hi || X(i) - letzte < 52 || X(i) > B - 30) return;
        letzte = X(i); s.append(svg("text", { x: X(i), y: H - u + 20, "text-anchor": "middle", text: i >= 1e6 ? i / 1e6 + " Mio." : ganz.format(i) }));
      });
      s.append(svg("text", { x: l, y: H - 4, text: "so oft wurde das Thumbnail gezeigt (Impressionen)" }));
      var pfad = "";
      for (var k = 0; k <= 40; k++) { var im = Math.pow(10, lo + (hi - lo) * k / 40); pfad += (k ? "L" : "M") + X(im).toFixed(1) + " " + Y(r.erwartet(im)).toFixed(1); }
      s.append(svg("path", { d: pfad, fill: "none", stroke: "rgba(245,245,247,.55)", "stroke-width": 2, "stroke-dasharray": "2 6", "stroke-linecap": "round" }));
      s.append(svg("text", { x: B - re, y: Y(0) - 10, "text-anchor": "end", text: "oft gezeigt, selten geklickt" }));
      r.videos.slice().reverse().forEach(function (v) {
        var n = r.top.indexOf(v), g = svg("g", {});
        g.append(svg("circle", { cx: X(v.imp), cy: Y(v.ctr), r: n >= 0 ? 11 : 5.5, fill: n >= 0 ? "var(--accent)" : "var(--punkt)", stroke: "var(--surface)", "stroke-width": 2 }));
        if (n >= 0) g.append(svg("text", { class: "nr", x: X(v.imp), y: Y(v.ctr) + 4, "text-anchor": "middle", text: n + 1 }));
        var treffer = svg("circle", { cx: X(v.imp), cy: Y(v.ctr), r: 17, fill: "transparent" });
        function zeigen() {
          tip.textContent = "";
          tip.append(el("b", { text: v.titel }), el("span", { class: "num", text: "Klickrate " + pz(v.ctr) + ", üblich " + pz(v.soll) }), el("span", { class: "num", text: ganz.format(v.imp) + " Impressionen" }), el("span", { text: STATUS[v.status] }));
          var skala = halter.clientWidth / B, x = X(v.imp) * skala, y = Y(v.ctr) * skala;
          tip.style.left = Math.max(0, Math.min(x - tip.offsetWidth / 2, halter.clientWidth - tip.offsetWidth)) + "px";
          tip.style.top = (y - tip.offsetHeight - 16 < -40 ? y + 18 : y - tip.offsetHeight - 16) + "px";
          tip.classList.add("an");
        }
        treffer.addEventListener("pointerenter", zeigen); treffer.addEventListener("pointerdown", zeigen);
        treffer.addEventListener("pointerleave", function () { tip.classList.remove("an"); });
        g.append(treffer); s.append(g);
      });
      halter.append(s, tip);
    });
    return feld;
  }

  var STATUS = { tauschen: "Neues Thumbnail lohnt sich", laeuft: "Läuft stark, nicht anfassen", neu: "Noch zu neu, erst mal abwarten", ok: "Passt" };
  function tabelle(r) {
    var tb = el("tbody");
    r.videos.forEach(function (v) {
      tb.append(el("tr", {}, el("td", { text: v.titel }), el("td", { class: "z", text: ganz.format(v.imp) }), el("td", { class: "z", text: pz(v.ctr) }), el("td", { class: "z", text: pz(v.soll) }),
        el("td", { class: "z", text: v.status === "tauschen" ? "+" + rund(v.plus) : "0" }), el("td", { text: STATUS[v.status] })));
    });
    return el("details", { class: "alle" }, el("summary", { text: "Alle Videos als Tabelle" }), el("div", { class: "tab", tabindex: "0", role: "region", "aria-label": "Alle Videos" }, el("table", {},
      el("thead", {}, el("tr", {}, el("th", { text: "Video" }), el("th", { class: "z", text: "Impressionen" }), el("th", { class: "z", text: "Klickrate" }), el("th", { class: "z", text: "Üblich" }), el("th", { class: "z", text: "Klicks/Monat" }), el("th", { text: "Einschätzung" }))), tb)));
  }

  /* ---------- Alles zeichnen ---------- */
  function zeichnen() {
    var r = L.auswerten(daten.videos, { tage: daten.raum.tage, bis: daten.raum.bis });
    kopfzeile(r); inhalt.textContent = "";
    if (r.zuWenig) {
      inhalt.append(el("div", { class: "leerfeld" }, el("h2", { text: "Dafür sind es noch zu wenig Zahlen" }),
        el("p", { class: "muted", style: "margin-top:12px", text: "Das Cockpit braucht mindestens 4 normale Videos mit je 100 Impressionen, hier sind es " + r.geprueft + ". Stell in Studio „Letzte 90 Tage“ oder „365 Tage“ ein und lade die Datei noch einmal." })), logbuch());
      return;
    }
    var n = r.top.length;
    inhalt.append(el("div", { class: "fazit" },
      el("p", { class: "zahl num", style: "color:var(--text)", text: n ? "Rund " + rund(r.plusTop) + " Klicks im Monat bleiben liegen." : "Sauber. Kein Thumbnail fällt aus der Reihe." }),
      el("p", { text: n ? (n === 1 ? "Ein Video wird" : ["", "", "Zwei", "Drei"][n] + " Videos werden") + " oft gezeigt, aber selten angeklickt. " + (n === 1 ? "Tausch dieses Thumbnail und schau nach 28 Tagen, was es gebracht hat." : "Tausch sie nacheinander, dann weißt du bei jedem, ob es geholfen hat.")
        : "Alle Videos klicken so gut, wie es bei dir üblich ist. Schau in 28 Tagen mit einer neuen Datei wieder rein." })));
    if (n) {
      var karten = el("div", { class: "karten" });
      r.top.forEach(function (v, i) { karten.append(karte(v, i)); });
      inhalt.append(karten);
      if (n > 1) inhalt.append(el("div", { class: "mini" }, el("p", {}, el("b", { text: "Keine Lust, das jeden Monat selbst zu machen? " }), "Im Mini-Abo baue ich dir " + preis.miniLimit + " Thumbnails im Monat für " + euro(preis.preisMini) + "."),
        el("a", { class: "btn btn-s btn-2", href: bestellLink("mini", r.top[0]), text: "Mini-Abo starten" })));
    }
    inhalt.append(el("div", { class: "zwei" }, kanalKarte(r), logbuch()), tabelle(r));
  }

  /* ---------- Start ---------- */
  datei.addEventListener("change", function () { laden(datei.files[0]); datei.value = ""; });
  document.querySelectorAll('label[for="datei"]').forEach(function (l) { // Knöpfe auch mit der Tastatur
    l.tabIndex = 0; l.setAttribute("role", "button");
    l.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); datei.click(); } });
  });
  datei.tabIndex = -1;
  var tiefe = 0, hatDatei = function (e) { return e.dataTransfer && Array.from(e.dataTransfer.types).indexOf("Files") >= 0; };
  addEventListener("dragenter", function (e) { if (hatDatei(e)) { tiefe++; document.body.classList.add("zieht"); } });
  addEventListener("dragleave", function () { if (--tiefe <= 0) { tiefe = 0; document.body.classList.remove("zieht"); } });
  addEventListener("dragover", function (e) { if (hatDatei(e)) e.preventDefault(); });
  addEventListener("drop", function (e) { if (!hatDatei(e)) return; e.preventDefault(); tiefe = 0; document.body.classList.remove("zieht"); laden(e.dataTransfer.files[0]); });
  var warte, breite = innerWidth;
  addEventListener("resize", function () { if (innerWidth === breite) return; breite = innerWidth; clearTimeout(warte); warte = setTimeout(zeichnen, 150); });

  daten = erinnern() || demo();
  zeichnen();
  /* Preise stehen nur einmal, im CONFIG-Block der Startseite. Klappt das Lesen nicht, gelten die Werte oben. */
  fetch("../index.html").then(function (a) { return a.ok ? a.text() : ""; }).then(function (t) {
    var neu = false;
    Object.keys(preis).forEach(function (k) {
      var m = new RegExp("^\\s*" + k + ":\\s*(\\d+(?:\\.\\d+)?)", "m").exec(t);
      if (m && Number(m[1]) !== preis[k]) { preis[k] = Number(m[1]); neu = true; }
    });
    if (!neu) return;
    document.querySelectorAll("[data-preis]").forEach(function (e) { e.textContent = String(preis[e.dataset.preis]).replace(".", ","); });
    zeichnen();
  }).catch(function () {});
})();
