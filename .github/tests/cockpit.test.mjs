// Test für das Cockpit: node --test .github/tests/cockpit.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { deflateRawSync } from "node:zlib";
import { readFileSync } from "node:fs";
const require = createRequire(import.meta.url);
const L = require("../../cockpit/logik.js");
const TAG = 864e5;

const EN = `Content,Video title,Video publish time,Duration,Views,Watch time (hours),Subscribers,Impressions,Impressions click-through rate (%)
Total,,,,9000,100,10,100000,5
aaaaaaaaaaa,"Titel mit ""Anführung"", Komma","Nov 3, 2026",600,500,10,1,10000,5.0
bbbbbbbbbbb,Zweites Video,"Oct 3, 2026",45,9000,10,1,200,1.1
`;
const DE = "\uFEFFContent;Videotitel;Veröffentlichungszeitpunkt des Videos;Dauer;Aufrufe;Impressionen;Klickrate der Impressionen (%)\r\n" +
  "Gesamt;;;;9000;100000;5\r\naaaaaaaaaaa;Ein Titel;03.11.2026;600;500;10.000;5,2\r\n";

test("liest den englischen und den deutschen Export", () => {
  const en = L.tabelle(EN).videos, de = L.tabelle(DE).videos;
  assert.equal(en.length, 2);
  assert.equal(en[0].titel, 'Titel mit "Anführung", Komma');
  assert.deepEqual([en[0].imp, en[0].ctr, en[0].raus], [10000, 5, Date.UTC(2026, 10, 3)]);
  assert.equal(de.length, 1);
  assert.deepEqual([de[0].imp, de[0].ctr, de[0].aufrufe, de[0].raus], [10000, 5.2, 500, Date.UTC(2026, 10, 3)]);
  assert.ok(L.istShort(en[1]) && !L.istShort(en[0]));
});

test("falsche oder unvollständige Tabellen", () => {
  assert.equal(L.tabelle("Date,Views\n2026-01-01,5\n"), null);
  assert.equal(L.tabelle(""), null);
  assert.equal(L.tabelle("Content,Video title,Views\naaaaaaaaaaa,X,5\n").fehlt, true);
});

test("Datum und Zeitraum", () => {
  for (const t of ["3. Nov. 2026", "03.11.2026", "Nov 3, 2026", "2026-11-03"]) assert.equal(L.datum(t), Date.UTC(2026, 10, 3), t);
  assert.equal(L.datum("Quatsch"), null);
  assert.equal(L.zeitraum("Content 2026-11-25_2026-12-23 Mein Kanal.zip").tage, 28);
  assert.equal(L.zeitraum("Tabellendaten.csv"), null);
});

function zip(dateien, packen) {
  const teile = [], verz = []; let ab = 0;
  for (const [name, text] of dateien) {
    const n = Buffer.from(name), roh = Buffer.from(text), d = packen ? deflateRawSync(roh) : roh;
    const k = Buffer.alloc(30); k.writeUInt32LE(0x04034b50, 0); k.writeUInt16LE(packen ? 8 : 0, 8);
    k.writeUInt32LE(d.length, 18); k.writeUInt32LE(roh.length, 22); k.writeUInt16LE(n.length, 26);
    const v = Buffer.alloc(46); v.writeUInt32LE(0x02014b50, 0); v.writeUInt16LE(packen ? 8 : 0, 10);
    v.writeUInt32LE(d.length, 20); v.writeUInt32LE(roh.length, 24); v.writeUInt16LE(n.length, 28); v.writeUInt32LE(ab, 42);
    teile.push(k, n, d); verz.push(v, n); ab += 30 + n.length + d.length;
  }
  const vz = Buffer.concat(verz), e = Buffer.alloc(22);
  e.writeUInt32LE(0x06054b50, 0); e.writeUInt16LE(dateien.length, 10); e.writeUInt32LE(vz.length, 12); e.writeUInt32LE(ab, 16);
  const b = Buffer.concat([...teile, vz, e]);
  return b.buffer.slice(b.byteOffset, b.byteOffset + b.length);
}
test("packt die ZIP-Datei aus Studio aus", async () => {
  for (const packen of [true, false]) {
    const d = await L.entzippen(zip([["Chart data.csv", "Date,Views\n1,2\n"], ["Table data.csv", EN]], packen));
    assert.deepEqual(d.map((x) => x.name), ["Chart data.csv", "Table data.csv"]);
    assert.equal(L.tabelle(d[1].text).videos.length, 2);
  }
  await assert.rejects(L.entzippen(new ArrayBuffer(40)));
});

const v = (titel, imp, ctr, mehr = {}) => ({ id: "", titel, imp, ctr, aufrufe: Math.round(imp * ctr / 100 * 1.3), dauer: 600, raus: null, ...mehr });
const kanal = [v("a", 9000, 5), v("b", 8000, 5.2), v("c", 12000, 4.8), v("d", 7000, 5.4), v("e", 10000, 5), v("f", 6000, 5.5),
  v("schwach", 14000, 2), v("kaum gezeigt", 130, 0.8), v("dein Hit", 90000, 3.9)];

test("empfiehlt das schwache Thumbnail, nicht den Hit und nicht das kaum gezeigte Video", () => {
  const r = L.auswerten(kanal);
  assert.equal(r.top[0].titel, "schwach");
  assert.ok(!r.top.some((x) => x.titel === "dein Hit" || x.titel === "kaum gezeigt"), r.top.map((x) => x.titel).join());
  assert.equal(r.videos.find((x) => x.titel === "dein Hit").status, "laeuft");
  assert.ok(r.plusTop > 250 && r.plusTop < 450, String(r.plusTop));
});
test("rechnet lange Zeiträume auf 28 Tage um und lässt neue Videos in Ruhe", () => {
  const a = L.auswerten(kanal, { tage: 28 }).plusTop, b = L.auswerten(kanal, { tage: 280 }).plusTop;
  assert.ok(Math.abs(a / 10 - b) <= 1);
  const jetzt = Date.UTC(2026, 11, 23), neu = kanal.map((x) => x.titel === "schwach" ? { ...x, raus: jetzt - 2 * TAG } : x);
  assert.equal(L.auswerten(neu, { bis: jetzt }).videos.find((x) => x.titel === "schwach").status, "neu");
});
test("zu wenig Videos: keine erfundene Empfehlung", () => {
  assert.equal(L.auswerten(kanal.slice(0, 3)).zuWenig, true);
  assert.equal(L.auswerten([]).zuWenig, true);
  assert.equal(L.auswerten(kanal.slice(0, 6)).top.length, 0);
});

test("Tausch-Logbuch: fair erst nach vollem Zeitraum, Zufall zählt nicht als Erfolg", () => {
  const am = Date.UTC(2026, 10, 1), e = { titel: "schwach", am, vor: { imp: 14000, ctr: 2 } };
  const raum = (tag) => ({ von: am + tag * TAG, bis: am + (tag + 28) * TAG, tage: 28 });
  assert.deepEqual(L.tauschStand(e, kanal, raum(-10)), { fertig: false, noch: 10 });
  assert.equal(L.tauschStand(e, [v("schwach", 12000, 4.6)], raum(0)).urteil, "besser");
  assert.equal(L.tauschStand(e, [v("schwach", 12000, 1.2)], raum(0)).urteil, "schlechter");
  assert.equal(L.tauschStand(e, [v("schwach", 250, 3)], raum(0)).urteil, "unklar");
  assert.equal(L.tauschStand(e, [], raum(0)).weg, true);
});

test("Demo-Kanal auf der Seite zeigt genau drei Empfehlungen", () => {
  const D = require("../../cockpit/demo.js");
  const r = L.auswerten(D.videos, { tage: 28, bis: D.bis });
  assert.equal(r.top.length, 3);
  assert.deepEqual(r.top.map((x) => !!x.vorher), [true, true, true]);
  assert.ok(readFileSync(new URL("../../cockpit/cockpit.js", import.meta.url), "utf8").includes("Demo mit erfundenen Zahlen"));
});
