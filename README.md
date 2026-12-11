# ThumbForge

Website für mein Thumbnail-Angebot: https://juliusroll230-bit.github.io

- `index.html`: die ganze Seite (Deutsch und Englisch, Bestell-Assistent, Galerie, Preise, FAQ, Impressum).
  Preise, E-Mail und Impressum stehen oben im Block `EINSTELLUNGEN` (`const CONFIG`).
- `assets/`: Schrift Inter (selbst gehostet, OFL), Beispiel-Bilder (`assets/img/*.webp`) und das Vorschaubild für Links (`og.jpg`).
  Nichts wird von fremden Servern geladen.
- `robots.txt`, `sitemap.xml`: für Google.
- `thumbnail-zentrale/`: die Server-App, die Bestellungen verarbeitet und die Website über die GitHub-API pflegt
  (Galerie, Bewertungen, Ergebnisse, echte Zahlen). Galerie und Zahlen erscheinen erst, wenn es echte Kundenarbeiten gibt.
