# Kommandobrücke: wo du was umstellst

Alles findest du in der Zentrale unter **Einstellungen**.

| Was | Wo |
|---|---|
| Animationen (Voll / Reduziert / Aus) | Einstellungen → Kommandobrücke → Animationen. Ist am Gerät „Weniger Bewegung“ an, gilt automatisch „Reduziert“. |
| Sounds (Sonar-Ping bei neuen Radar-Funden) | Einstellungen → Kommandobrücke → Sounds. Standard ist aus. Der Ton kommt erst, nachdem du einmal in die Seite getippt hast (Browser-Regel). |
| Monatsziel (Druckanzeige + Prognose) | Einstellungen → Kommandobrücke → Monatsziel (€). Standard 100 €. |
| Tagesziel (Tauchtiefe, Serie in Folge) | Einstellungen → Kontakt-Station → Tagesziel. 1 Kontakt = 1 Meter. |
| Alle Texte (Mails, DMs, Nachfragen, Kunden-Pflege) | Vorlagen-Werkstatt: Einstellungen → „Vorlagen-Werkstatt öffnen“ oder Taste **V**. |

## Was die neuen Teile machen

- **Logbuch**: Von 7 bis 12 Uhr oben in der Übersicht, max. 4 Sätze. Mit × für heute ausblenden.
- **Sonar**: Funde der letzten 24 Stunden. Abstand zur Mitte = Abos, Sektor = Suchbegriff, Punktgröße = Punkte. Antippen zeigt Kanal und „Kontaktieren“.
- **Tauchtiefe**: Kontakte heute. Darunter die Serie (Tage in Folge mit geschafftem Ziel). Ein verpasster Tag pro Woche zählt als freier Tag.
- **Periskop**: der dringendste offene Auftrag. Wischen oder Pfeile zeigen den nächsten. Unter 6 Stunden pulsiert der Rand, überfällig steht dort ALARM.
- **Tauchgang** (Taste **T**): 25 Minuten Fokus, dann 5 Minuten Pause und eine Bilanz.
- **Ideen-Funk** (Mikrofon unten rechts, Taste **I**): Notiz tippen oder sprechen.
- **Erfolgs-Beweis**: Im Auftrag den Video-Link eintragen. Die Zentrale misst 7 Tage lang einmal am Tag die Aufrufe (braucht den YouTube-Schlüssel). Mit Haken „Kunde hat erlaubt“ wird daraus eine Fallstudie, die du unter Plan → Ergebnisse auf die Website bringst.
- **Einnahmen-Buch**: Finanzen → Einnahmen-Buch, als CSV, PDF oder Druckansicht.
- **Kunden-Wetter**: ☀️ läuft, ⛅ lange nichts bestellt, 🌧️ Korrektur offen oder Rechnung überfällig. Abo-Kunden nach 20 Tagen ohne Bestellung erscheinen in der Übersicht unter „Kunden-Pflege“ mit fertigem Gmail-Entwurf.

## Tastenkürzel (Computer)

G Übersicht · R Radar · F Freigaben · K Kontakte · T Tauchgang · I Idee · V Vorlagen · ? alle Kürzel

## Benachrichtigungen (🔔)

Einstellungen → „🔔 Benachrichtigungen“. Die Zentrale meldet sich bei: neuer Bestellung (wartet auf Freigabe), Änderungswunsch, Lieferung bald fällig oder überfällig, Antwort von einem Creator, fälliger Erinnerung bei einem Lead (Feld „Follow-up am“, Text aus der letzten Notiz-Zeile, die mit „TODO“ beginnt), überfälliger Rechnung, stillem Abo-Kunden, Gmail- oder Radar-Problemen. Jede Sache nur einmal.

- **Mail:** geht an deine eigene Gmail-Adresse, ist standardmäßig an.
- **Push aufs Handy:** App „ntfy“ installieren (gratis), auf „+“ tippen, dein Thema aus den Einstellungen eintragen, Push einschalten, „Test schicken“.
- **Ruhezeit:** Standard 22 bis 8 Uhr. Was nachts anfällt, kommt morgens.

## Jetzt dran + Drehbuch

- **Jetzt dran** (oben in der Übersicht): alles, was dich gerade braucht, Wichtiges (rot) zuerst, mit Knopf direkt zur richtigen Stelle. Dieselbe Liste schickt dir der Melder.
- **Drehbuch** (eigener Reiter, am Handy „Antworten“): für jede Situation mit Kunden, vom „Ja, gern“ bis zur Kündigung, was du tust und eine fertige Antwort zum Kopieren. Oben den Namen des Kunden eintragen, dann steht er in den Texten. Preise kommen aus den Einstellungen. Die Texte stehen in `web/index.html` im Block `var DB = [`.

## Neue Website: Galerie, Empfehlungen, Englisch

- **Bestell-Mails von der Website** haben jetzt eine Bestell-Nr. (TF-…). Englische Kunden schicken „Request: …“; die Zentrale liest das genauso und zeigt im Auftrag „Sprache: Englisch“. Antworte dann auf Englisch (Drehbuch-Texte übersetzen lassen).
- **„Passt“**: Die Liefer-Mail erklärt in 3 Schritten „Testen & Vergleichen“. Antwortet der Kunde nur „Passt, danke!“, gilt das als zufrieden, nicht als Änderungswunsch. Die KI baut dann nichts um.
- **Galerie**: Die Liefer-Mail fragt, ob du das Thumbnail zeigen darfst. Antwort „Galerie: ja“ merkt sich die Zentrale und meldet sich bei dir. Im Auftrag auf **In die Galerie**, dann unter **Plan → Galerie → Galerie auf die Website**. Ab 3 echten Arbeiten stehen sie ganz oben, ab 4 ersetzen sie die Beispiel-Designs.
- **Empfehlungen**: Jeder Kunde hat einen festen Link (steht im Auftrag und automatisch in der Liefer-Mail). Bestellt ein neuer Kunde über den Link, bekommt der Werber sein nächstes Einzel-Thumbnail gratis, höchstens 3-mal. Das zieht die Zentrale selbst ab, für das Gratis-Thumbnail gibt es keine Rechnung.
- **Echte Zahlen**: Mit jedem „Auf die Website“ (Galerie oder Ergebnisse) schreibt die Zentrale die Zahl der Lieferungen und die durchschnittliche Lieferzeit mit. Die Website zeigt die Leiste erst ab 10 Lieferungen.
- Hast du die Liefer-Vorlage nie geändert, ist die neue schon drin. Eigene Texte bleiben. Neue Platzhalter: `{empfehlungslink}`, `{varianten_satz}`.
