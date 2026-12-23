/* Demo-Kanal fürs Cockpit: erfundene Zahlen, die Bilder sind eigene Beispiele. */
(function (root) {
  "use strict";
  var bis = Date.UTC(2026, 11, 22), TAG = 864e5, img = "../assets/img/";
  function v(titel, imp, ctr, alter, mehr) {
    return Object.assign({ id: "", titel: titel, imp: imp, ctr: ctr, aufrufe: Math.round(imp * ctr / 100 * 1.35), dauer: 640, raus: bis - alter * TAG }, mehr);
  }
  var videos = [
    v("24h Stream ohne Pause!!! Tag 1 | Gaming Marathon mit Chat (Teil 1)", 21400, 2.1, 74, { vorher: img + "gaming_before.webp", nachher: img + "gaming_after.webp" }),
    v("Meine 30 Tage Liegestütz Challenge (Tag 1 bis Tag 30) | Ergebnis + Tipps", 15800, 2.4, 120, { vorher: img + "fitness_before.webp", nachher: img + "fitness_after.webp" }),
    v("Wie man mit ETFs Geld anlegt und langfristig Vermögen aufbaut - Teil 3 (Zinseszins erklärt)", 9600, 2.6, 201, { vorher: img + "finance_before.webp", nachher: img + "finance_after.webp" }),
    v("1.000 € nebenbei in 30 Tagen?", 61200, 5.4, 45),
    v("99 € Handy gegen 999 € Handy", 24100, 5.6, 96),
    v("Dieser Fehler killt deine Gains", 9100, 5.8, 160),
    v("10 Kilo weg ohne Hungern", 7300, 4.9, 180),
    v("ETF-Fehler: So verlierst du 50.000 €", 18300, 5.1, 66),
    v("Ich teste 5 KI-Tools für die Schule", 12700, 5.5, 38),
    v("Mein Setup für unter 300 €", 6900, 6.3, 230),
    v("Eine Woche ohne Handy", 5400, 6.6, 140),
    v("Früh aufstehen: 14 Tage Test", 3800, 5.2, 260),
    v("Fragen und Antworten, Folge 2", 2100, 5.9, 300),
    v("Was ich mit 50 € Startgeld gemacht habe", 4600, 7.1, 4),
    v("Kurzer Kanal-Trailer", 900, 6.8, 340)
  ];
  var demo = {
    name: "Demo-Kanal", videos: videos, bis: bis, raum: { von: bis - 28 * TAG, bis: bis, tage: 28 },
    log: [
      { id: "", titel: "Dieser Fehler killt deine Gains", am: bis - 29 * TAG, vor: { imp: 8800, ctr: 3.2 } },
      { id: "", titel: "10 Kilo weg ohne Hungern", am: bis - 12 * TAG, vor: { imp: 7600, ctr: 3.4 } }
    ]
  };
  if (typeof module !== "undefined" && module.exports) module.exports = demo; else root.CockpitDemo = demo;
})(typeof self !== "undefined" ? self : this);
