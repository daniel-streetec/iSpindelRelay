# UI-Review iSpindel Relay – Arbeitsliste, Runde 4

Stand: 2026-11-28 · Commit `929002e`
Geprüft: `app/static/index.html` nach Umsetzung von `docs/ui-review-3.md` (Commits `37199c4..929002e`). Alle Punkte aus
Runde 1–3 gelten als erledigt und werden nicht wiederholt. Auf Wunsch kompakt: P1/P2 ausführlich, P3 als Kurzliste.

**Grundlage sind echte, gerenderte Screenshots** (headless Chrome 158 per CDP), 390×844, 1366×900 (Kontrolle),
1920×1080, 2560×1440, Light und Dark:

- **Leer** (frische DB, Port 8091): `empty-*`
- **Testdaten** (Port 8091, `gen.sh` + `seed.mjs`, inkl. 3 Kalibrierpunkte, Datensatz nur mit Winkel): `data-*`, `t8091\s4-*`
- **Realistische Gärung** (Port 8092, `realistic.py`: IPA #3 seit 5,2 Tagen, 15-min-Intervall): `real-*`, `i3-real-*`, `s4-*`
- Gezielt: Touch-Tipp aufs Diagramm (`t4-390-touch.png`), Server-Ausfall + Wiederverbindung
  (`i3-test-390-dark-server-down.png` / `-server-back.png`)

Screenshots: `C:\Users\seeda\AppData\Local\Temp\claude\C--Repositories-iSpindelRelay\b74083eb-f329-4272-8f2e-6b9762a44bde\scratchpad\shots\round4\`
Neue Werkzeuge in `…\scratchpad\tools\`: `side4.mjs` (Seitenspalte, Menü im Scroll-Container, Tabellenbreite),
`prev4*.mjs` / `net4*.mjs` (Formel-Vorschau und Verbindungs-Pool), `touch4.mjs`.

**Sanity-Checks:** `pytest` 39 passed, `node --check` OK. `scrollWidth == vw` bei allen Breiten/Themes/Datenständen,
keine überstehenden Kachel-Inhalte, keine Konsolenfehler in den Matrix-Läufen (einziger Fehler: `Failed to fetch`
während des absichtlichen Server-Ausfalls). Banner bei Ausfall, Wiederverbindung danach von selbst. Touch-Tipp zeigt
den Tooltip mit allen Werten.

**Zu den Vorab-Beobachtungen:**
1. Tabelle bei 2560 px in viel breiterer Karte → bestätigt: **UI4-02**.
2. „SW 1,061 · sVG 80 %“ → Abkürzungen sind unter deutschen Hobbybrauern gängig und haben einen `title`; auf dem
   Handy fehlt aber jede Erklärung, und der Umbruch trennt die Angaben → **UI4-P3-a**.
3. Sticky-Seitenspalte mit eigener Scrollfläche → grundsätzlich gut: Bei 1920×1080 passt die Spalte mit offener
   Kalibrierung ohne Punkte ganz (964 px), mit 3 Punkten scrollt sie nur ~50 px. Echtes Problem ist das Abschneiden
   von ⋯-Menüs: **UI4-01**. Kleiner Rest in **UI4-P3-b**.
4. Formel-Vorschau leer nach dem Laden → reproduziert, Ursache gefunden: Der Vorschau-Request hängt im
   Verbindungs-Pool (6 pro Host), wenn ältere Seiten per Navigation auf neue URLs (Test-Harness, bfcache) ihre
   SSE-Verbindung halten. Mit echten Reloads (`Page.reload`, 8×) immer gefüllt nach ~0,3 s. Kein Darstellungsfehler,
   aber die Zeile bleibt bei hängendem/fehlschlagendem Request dauerhaft leer → **UI4-P3-c**.

Nicht prüfbar: echtes iOS-Safari/Android (nur Chrome-Emulation `mobile: true` + Touch).

### Prioritäten

| Prio | Bedeutung |
|---|---|
| **P1** | Falsche oder verlorene Daten bzw. Anzeige, Risiko für Datenverlust, Bedienung blockiert |
| **P2** | Deutliche UX-, Layout- oder Barrierefreiheits-Probleme |
| **P3** | Feinschliff |

### Übersicht

| ID | Prio | Titel |
|---|---|---|
| UI4-01 | P2 | ⋯-Menü des letzten Sudes wird von der scrollenden Seitenspalte abgeschnitten |
| UI4-02 | P2 | 2560 px (und 1920 px): Datentabelle endet bei 1 100 px, rechter Teil der Karte leer |
| UI4-P3-a | P3 | SW/sVG: auf dem Handy unerklärt, Umbruch mitten in der Angabe |
| UI4-P3-b | P3 | Seitenspalte am Seitenende nach oben verschoben, Kopf der Grainfather-Karte nicht sichtbar |
| UI4-P3-c | P3 | Formel-Vorschau: kein Timeout, kein Fehlertext |
| UI4-P3-d | P3 | Legende „Lücke (24 verpasst)“ bei nur einem gezeichneten Band |
| UI4-P3-e | P3 | Empfangsquote 95 % mit Warn-Symbol |

Keine P1-Befunde.

---

## P2

### UI4-01 · P2 · ⋯-Menü des letzten Sudes wird von der scrollenden Seitenspalte abgeschnitten
**Ort:** `index.html:280` (`.col-side { … max-height: calc(100vh - 32px); overflow-y: auto }`), `:193`
(`.menu .actions { position: absolute; top: calc(100% + 4px) }`)
**Problem:** Ab 1600 px ist die Seitenspalte ein Scroll-Container. Das ⋯-Menü ist absolut positioniert und wird
deshalb an der Unterkante der Spalte abgeschnitten. Beim letzten Sud der Liste (typisch: der älteste, archivierte –
genau der, den man löschen oder umbenennen will) sind nur „als laufenden Sud setzen“ und „wiederherstellen“ zu sehen;
„umbenennen“, „auflösen“ und „mit Daten löschen“ liegen unsichtbar unterhalb. Gemessen 1920×1080: Menü-Unterkante
712 px, Spalten-Unterkante 610 px, die Spalte bekommt dafür eine innere Scrollfläche (scrollHeight 494 > 392), die man
erst finden muss (dünne Scrollbar, auf macOS/Touchpads unsichtbar). 2560×1440 identisch (733 vs. 632 px).
Unterhalb 1600 px (kein Scroll-Container) tritt das nicht auf.
**Reproduktion:** Realistische Daten, 1920×1080, Grainfather-Karte zu, beim untersten Sud (Pils #1) auf ⋯ klicken.
**Screenshot-Dateien:** `s4-1920-lastmenu.png` (Testdaten: `t8091\s4-1920-lastmenu.png`)
**Lösungsvorschlag:** Beim Öffnen eines Menüs dafür sorgen, dass es sichtbar ist:
```js
// in the toggle handler of details.menu
if (m.open) m.querySelector(".actions").scrollIntoView({ block: "nearest" });
```
Das scrollt die Spalte (bzw. auf dem Handy die Seite) gerade so weit, dass das ganze Menü sichtbar ist. Alternative:
Menü nach oben öffnen (`.menu.up .actions { top: auto; bottom: calc(100% + 4px) }`), wenn darunter weniger Platz als
seine Höhe bis zur Unterkante von `.col-side` ist.
**Test:** 1920 und 2560, letzter Sud → ⋯: alle fünf Einträge sichtbar, ohne manuelles Scrollen; Escape/Klick außerhalb
schließt weiterhin.

### UI4-02 · P2 · 2560 px (und 1920 px): Datentabelle endet bei 1 100 px, rechter Teil der Karte leer
**Ort:** `index.html:254` (`#secData table { max-width: 1100px; }`)
**Problem:** Die Kappung aus UI3-D03 hält die Zahlen beisammen, aber die Karte bleibt so breit wie das Diagramm.
Bei 2560 px: Tabelle 1 100 px in 1 648 px Karte → rechts ~550 px leere Kartenfläche, Zeilenlinien und Hover enden mitten
in der Karte, der Knopf „CSV-Export“ steht weit rechts, abgesetzt von der Tabelle. Wirkt unfertig, gerade auf der
Hauptbreite des Users. Bei 1920 px (1 100 von 1 232 px) kaum auffällig.
**Reproduktion:** Realistische Daten, 2560×1440, zur Tabelle scrollen.
**Screenshot-Dateien:** `real-2560-light.png`, `s4-2560-calib-scrolled.png`, `real-1920-dark.png`
**Lösungsvorschlag:** Kappung entfernen und den Überschuss gezielt in die letzte Spalte legen, statt ihn auf alle
Spalten zu verteilen:
```css
#secData table { max-width: none; }
#secData th:last-child, #secData td:last-child { width: 100%; }   /* Grainfather column absorbs the extra width */
```
Die Zahlen-Spalten bleiben so dicht wie jetzt, Linien/Hover laufen über die ganze Karte, CSV-Export steht über dem
Tabellenende. (Alternativ freier Platz für die Detail-Ansicht rechts – aufwendiger, nicht nötig.)
**Test:** 2560/1920: Zeilenlinien über volle Kartenbreite, Abstand Zeit → RSSI ≤ ~120 px; 390 px (Listenmodus)
unverändert.

---

## P3 (kurz)

- **UI4-P3-a · SW/sVG** (`index.html:1038-1039`): Die `title`-Texte erreichen Touch-Nutzer nicht; bei 390 px bricht die
  Zeile als „… · SW 1,061 ·“ / „sVG 80 %“ um (`real-390-light.png`). Vorschlag: jede Angabe `white-space: nowrap`,
  und sVG als Klartext „80 % vergoren“ (SW kann bleiben, ist geläufig); alternativ `title` mit gepunkteter
  Unterstreichung als Hinweis.
- **UI4-P3-b · Seitenspalte am Seitenende** (`:280`): Ist die Spalte höher als die linke Spalte am Ende (Kalibrierung
  mit Punkten, 1920×1080), schiebt `sticky` sie am Seitenende nach oben (top −16 px) und die innere Scrollfläche steht
  bei 50 px: Kopf und Statuszeile der Grainfather-Karte sind dann nicht sichtbar (`t8091\s4-1920-calib-sidescrolled.png`).
  Funktioniert, ist aber doppeltes Scrollen. Vorschlag: beim Öffnen der Kalibrierung
  `$("calib").scrollIntoView({ block: "nearest" })`; sonst so lassen. Niedrige Priorität.
- **UI4-P3-c · Formel-Vorschau ohne Timeout/Fehlertext** (`:1554-1567`): `fetch("/api/gravity/preview")` ohne
  `AbortSignal.timeout`, Fehler nur in `console.error`; hängt der Request (z. B. Verbindungs-Pool voll, Server
  langsam), bleibt `#gravInfo` dauerhaft leer (`data-1920-light.png`: Lücke unter der Syntax-Hilfe). Vorschlag:
  `getJSON`/Timeout wie bei den anderen Requests und im `catch` „Vorschau nicht verfügbar“ (muted) anzeigen.
- **UI4-P3-d · Lücken-Legende** (`real-2560-light.png`): „Lücke (24 verpasst)“, gezeichnet ist seit UI3-B02 nur der
  3-h-Ausfall. Vorschlag: Legende nur für gezeichnete Bänder zählen („Ausfall (11 verpasst)“) – die Gesamtzahl steht in
  der Kachel Empfangsquote.
- **UI4-P3-e · Empfangsquote 95 % mit „!“** (`real-1920-dark.png`): 3–5 % verpasste Sendungen sind bei einer iSpindel
  normal; das Warn-Symbol bei 95,2 % wirkt alarmierend. Vorschlag: Warnung erst unter ~90 % bzw. bei einer Lücke
  > 1 h, sonst neutral.

---

## Geprüft und in Ordnung

- **Leerer Zustand** (alle Breiten, Light/Dark): Einrichtungs-Hinweis mit Adresse/Port, Grainfather- und Sude-Karte
  sauber (`empty-1920-light.png`, `empty-390-dark-full.png`).
- **Zeitraum „Sud“**: Standard bei laufendem Sud, zeigt die ganze S-Kurve; in der Sud-Ansicht sind die Zeitraum-Knöpfe
  gesperrt und der Kopf zeigt „Laufender Sud: IPA #3“ (`i3-real-1920-light-sud-view.png`).
- **Diagramm**: ruhige Y-Achse 1,00–1,07, nur der 3-h-Ausfall als Band, Maus-Zoom mit eindeutigen Y-Beschriftungen
  (`i3-real-1920-light-zoomed.png`), Handy-Achse mit mehreren Daten (`real-390-light.png`), Touch-Tooltip mit
  gewählter Messgröße zuerst (`t4-390-touch.png`).
- **Grainfather-Karte**: Statuszeile in Klartext, Details eingeklappt, Formel/Vorschau/Kalibrierung aufgeräumt
  (`i3-real-1920-light-gf-calib.png`), „Jetzt senden“-Rückfrage (`i3-real-*-gf-sendnow-confirm.png`).
- **Sude**: ⋯-Menü (außer UI4-01), Umbenennen, Neuer Sud, Werkzeuge, Lösch-Bestätigung mit Anzahl-Eingabe
  (`i3-real-1920-light-sude-*.png`).
- **Handy**: zweispaltige Kacheln, Diagramm im ersten Bildschirm, Tabelle als Liste (`real-390-light-full.png`), kein
  Überlauf (die Messgrößen-Leiste scrollt absichtlich seitlich).
- **Server-Ausfall**: Banner „keine Verbindung zum Server · erneut versuchen“, Status „Fehler beim Laden“, nach dem
  Neustart ohne Zutun wieder „live“ (`i3-test-390-dark-server-*.png`).
- **Light/Dark** gleichwertig, 2560 px mit größerer Schrift gut lesbar.

## Gesamturteil

Das Dashboard ist reif: ruhig, klar, auf den Brau-Alltag ausgerichtet (Gärverlauf zuerst, Trend/SW/sVG in der Kachel),
robust bei Ausfall und auf allen Breiten ohne Überlauf. Offen sind zwei sichtbare Layout-Punkte auf den breiten
Hauptbildschirmen: das abgeschnittene ⋯-Menü in der scrollenden Seitenspalte (UI4-01) und die halb leere Tabellenkarte
bei 2560 px (UI4-02). Der Rest ist Feinschliff.

## Abschluss-Checkliste pro Befund

- [ ] Fix umgesetzt, Nachher-Shots (`side4.mjs`, gezielte Shots) nach `shots\round5\`
- [ ] Light und Dark, 390 / 1920 / 2560 (1366 als Kontrolle)
- [ ] `scrollWidth == vw`, keine Konsolenfehler
- [ ] `pytest` grün, `node --check` auf den Script-Block
- [ ] README angepasst, falls sichtbares Verhalten geändert
- [ ] Am Ende: Chrome (CDP-Instanz), Testserver 8091/8092 beendet
