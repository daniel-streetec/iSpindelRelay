# UI-Review iSpindel Relay – Arbeitsliste, Runde 3

Stand: 2026-11-28 · Version 0.2.0 · Commit `476367b`
Geprüft: `app/static/index.html` nach Umsetzung von `docs/ui-review-2.md` (Commits `dd6d503..476367b`). Alle Punkte aus
Runde 1 und 2 gelten als erledigt und werden nicht wiederholt.

**Grundlage sind echte, gerenderte Screenshots** (headless Chrome 158 per CDP) bei 390×844, 1366×900 (nur Kontrolle),
1920×1080 und 2560×1440, Light und Dark, mit zwei Datenständen:

- **Testdaten** (Port 8091, `review3.db`): Fake-Devices wie in Runde 2 (`gen.sh` + `seed.mjs`): zwei Geräte mit
  Lücken, laufender + archivierter + geplanter Sud, Formel + 3 Kalibrierpunkte, Datensatz nur mit Winkel, Nicht-JSON-POST
  (Gerät „(ohne Namen)“). Dazu der leere Zustand mit frischer DB.
- **Realistische Gärung** (Port 8092, `review3real.db`, neu: `tools\realistic.py` schreibt direkt in eine Wegwerf-DB):
  `iSpindel000`, 15-min-Intervall, „IPA #3“ seit 5,2 Tagen (1,062 → 1,012, S-Kurve, Rauschen ±0,0003, ~3 % verpasste
  Sendungen, ein 3-h-Ausfall), archivierter „Pils #1“ vor 30 Tagen, Formel aktiv, Weiterleitung alle 15 min.
  Die Fake-Devices senden im Sekundentakt, das verzerrt Diagramm, Lücken und Quote; für Urteile über das Aussehen im
  Alltag ist dieser Datenstand maßgeblich.

Screenshots: `C:\Users\seeda\AppData\Local\Temp\claude\C--Repositories-iSpindelRelay\b74083eb-f329-4272-8f2e-6b9762a44bde\scratchpad\shots\round3\`
(im Folgenden `round3\`). Präfixe: `empty-*` leer, `data-*` Testdaten, `real-*` realistische Gärung, `i3-real-*` /
`i3-test-*` Interaktionszustände, `i3-tooltip-*` Hover.

**Sanity-Checks:** `pytest` 37 passed, `node --check` auf den Script-Block OK. Layout-Messung (`*measure.json`):
`scrollWidth == vw` bei allen Breiten und Themes, keine überstehenden Kachel-Inhalte, keine Konsolenfehler in den
Matrix-Läufen. Server-Ausfall: Banner „Daten konnten nicht geladen werden … erneut versuchen“ erscheint, nach dem
Neustart verbindet das Dashboard von selbst und lädt nach (`i3-test-1920-light-server-down.png`, `…-390-dark-server-*`).

**Zu den Vorab-Beobachtungen:**
1. Auto-Zoom „gezoomt auf die Daten“ lässt Daten nur rechts erscheinen → bestätigt, Ursache gefunden: **UI3-A02**.
2. „Aktuell (ohne Archiv)“ bei 390 px abgeschnitten → **bereits erledigt** durch `476367b` (Label jetzt „Aktuell“,
   `data-390-light.png`, `real-390-light.png`). Kein Befund.
3. Rechte Spalte (Grainfather/Gravity/Kalibrierung) dicht und technisch → bestätigt: **UI3-D01**.

Nicht prüfbar: echtes iOS-Safari/Android (nur Chrome-Emulation `mobile: true` + Touch).

---

## Hinweise für den abarbeitenden Agent

### Testumgebung

Wie in `docs/ui-review-2.md` (Server auf 8091 mit Wegwerf-DB, nie `192.168.10.2:8080`, nie `.env`/VS-Code-Launch).
Für Befunde, die realistische Daten brauchen (B01, B02, C01, D03, D04), zusätzlich:

```bash
T=…/scratchpad/tools
.venv/Scripts/python -I "$(cygpath -w $T/realistic.py)" "$(cygpath -w $TEMP)\\review3real.db"
.venv/Scripts/python -I -c "import sqlite3,os;c=sqlite3.connect(os.environ['TEMP']+'/review3real.db');c.execute(\"update settings set value='True' where key='forward_enabled'\");c.commit()"
DB_PATH="$TEMP/review3real.db" GRAINFATHER_URL=http://127.0.0.1:9/iot/test/ispindel FORWARD_MIN_INTERVAL=900 \
  .venv/Scripts/python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8092
```

### Werkzeuge (neu in dieser Runde, alle in `$T`)

| Datei | Zweck |
|---|---|
| `realistic.py` | Wegwerf-DB mit realistischer Gärung (siehe oben). Bricht ab, wenn der Pfad nicht in `%TEMP%` liegt. |
| `interact3.mjs` | `BASE=… node interact3.mjs <out> <breite> <theme> [namen]`: Gravity 24 h/7 T/Alles, Sud-Ansicht, Tooltip, Maus-Zoom, Grainfather offen/Kalibrierung/„Jetzt senden“-Rückfrage, Sude (⋯-Menü, umbenennen, neuer Sud, Werkzeuge, Lösch-Bestätigung), Tabellen-Detail. Wartet vor jedem Schritt, bis die Seite „live“ ist. |
| `tip3.mjs` | Hover-Tooltip als Viewport-Shot (ohne Scrollen nach dem Hover). |
| `dev3.mjs` | Geräteliste, Gerät „(ohne Namen)“, zweites Gerät. |
| `down3.mjs` + `restart3.sh` | Server 8091 stoppen → Banner, Neustart (`review3`) → Wiederverbindung. |
| `zoom3.mjs` | Misst `chartGeom.t0/t1` gegen ersten/letzten Punkt (Befund A02). |
| `closetabs.sh` | Schließt alle CDP-Tabs. Nach jedem abgebrochenen Skript aufrufen. |

Stolperstein (Test-Harness, kein UI-Befund): Abgebrochene Skripte hinterlassen Tabs mit offener SSE-Verbindung; schon
4 davon plus schnelle Reloads führen zu hängenden Requests (`TimeoutError: signal timed out`). Vor jedem Lauf
`closetabs.sh`.

### Prioritäten

| Prio | Bedeutung |
|---|---|
| **P1** | Falsche oder verlorene Daten bzw. Anzeige, Risiko für Datenverlust, Bedienung blockiert |
| **P2** | Deutliche UX-, Layout- oder Barrierefreiheits-Probleme |
| **P3** | Feinschliff |

### Übersicht

| ID | Prio | Titel |
|---|---|---|
| A01 | P2 | Y-Achse beim Zoomen: doppelte Beschriftungen (zu wenig Nachkommastellen) |
| A02 | P3 | Auto-Zoom: das 10-min-Mindestfenster wächst nur nach links, Daten kleben rechts |
| A03 | P3 | Diagramm: „Noch keine Daten im Zeitraum“ trotz Datensätzen, veralteter Zoom-Hinweis |
| A04 | P3 | Vor dem ersten Laden: „GRAINFATHER_URL ist nicht gesetzt“, „Jetzt senden“ ohne 15-min-Rückfrage |
| A05 | P3 | Namenlose POSTs werden dem laufenden Sud zugeordnet |
| B01 | P2 | Gärverlauf nicht auf einen Blick: Start mit RSSI über 24 h, kein Trend in der Gravity-Kachel |
| B02 | P3 | Gravity-Diagramm wirkt unruhiger als die Gärung (Autoskalierung, Lückenbänder, Tooltip-Reihenfolge) |
| C01 | P3 | Handy: Zeitachse bei „7 T“ mit nur einer Beschriftung |
| D01 | P2 | Grainfather-Karte: zu technisch und zu dicht für Hobbybrauer |
| D02 | P3 | Begriffe für Gravity uneinheitlich |
| D03 | P3 | Datentabelle: redundante Gerät/Sud-Spalte, Spalten auf breiten Schirmen weit gestreut |
| D04 | P3 | 2560 px: kleine Schrift, Seitenspalte unten leer |

Keine P1-Befunde. Horizontaler Überlauf, Touch-Ziele (bis auf Tabellen-Links, siehe Runde 2), Konsolenfehler,
Banner/Wiederverbindung, Lösch-Bestätigung, ⋯-Menüs, Neuer-Sud-Formular, Tabellen-Listenmodus auf dem Handy und der
Dark-Mode sind sauber.

---

## A – Logik & Robustheit

### UI3-A01 · P2 · Y-Achse beim Zoomen: doppelte Beschriftungen (zu wenig Nachkommastellen)
**Ort:** `index.html:1150-1153` (Gitter/Y-Beschriftung in `renderChart`)
**Problem:** Die Nachkommastellen der Y-Achse hängen nur grob an `ystep` (`< 0.01 → 3 Stellen`). Bei Gravity im
Zoom (Maus-Zoom auf einige Stunden) ist `ystep = 0,0005`, beschriftet wird aber mit 3 Stellen: Die Achse zeigt
„1,015 · 1,015 · 1,014 · 1,014 · 1,014 · 1,014 · 1,013 · 1,013 · 1,013“. Die Achse ist damit nicht mehr ablesbar und
wirkt fehlerhaft. Gleiches gilt für °P bei `ystep = 0,05` nicht (2 Stellen), aber z. B. für Temperatur/Batterie bei
`ystep = 0,025`.
**Screenshot:** `i3-real-1920-light-zoomed.png` (Maus-Zoom 02:00–09:00, realistische Daten).
**Reproduktion:** Realistische Daten, Messgröße „Gravity korr.“, 24 h, im Diagramm einen Bereich von ~15 % der
Breite aufziehen.
**Lösungsvorschlag:** Nachkommastellen aus der Schrittweite ableiten:
`const digits = Math.max(0, -Math.floor(Math.log10(ystep) + 1e-9));` und mit `fmtNum(v, digits)` beschriften
(0,0005 → 4, 0,002 → 3, 0,05 → 2, 0,25 → 1 … bei 0,25/0,025 eine Stelle mehr: `ystep * 10 ** digits % 1 ? digits + 1 : digits`).
Alternativ `niceStep` für Gravity auf 1/2/5er-Schritte beschränken (ohne 2,5), dann reicht die erste Formel.
**Test:** Zoom wie oben: alle Y-Beschriftungen verschieden. 24 h/7 T unverändert.

### UI3-A02 · P3 · Auto-Zoom: das 10-min-Mindestfenster wächst nur nach links, Daten kleben rechts
**Ort:** `index.html:1101-1110`
**Problem:** Der Auto-Zoom setzt `t0 = first − pad`, `t1 = min(now, last + pad)` mit `pad ≥ 120 s`. Ist das Ergebnis
kürzer als 10 min, greift `if (t1 - t0 < 600) t0 = t1 - 600` und verlängert **nur nach links**. Gemessen (`zoom3.mjs`,
Testdaten, 2560 px): Fenster 18:54:41–19:04:41, Daten 19:01:19–19:02:41 → Daten belegen 14 % der Breite und beginnen
erst bei 66 %. Der Hinweis „gezoomt auf die Daten“ verspricht das Gegenteil. Gleiches Bild bei 390 px und für
iSpindel-B (`i3-test-390-light-devB.png`).
Im Alltag (15-min-Intervall) betrifft das nur die ersten 1–2 Messwerte eines neuen Sudes/Geräts, mit dem
Fake-Device (Sekundentakt) aber jeden Test – daher P3.
**Screenshots:** `data-2560-light.png`, `data-1920-dark.png`, `data-390-light.png`, `i3-test-390-light-devB.png`
**Lösungsvorschlag:** Mindestfenster um die Daten zentrieren und erst dann an „jetzt“ begrenzen:
```js
if (t1 - t0 < 600 && zoom !== "manual") {
  const c = zoom === "auto" ? (first + last) / 2 : t1 - 300;   // first/last aus dem Auto-Zoom-Zweig hochziehen
  t1 = Math.min(now, c + 300); t0 = t1 - 600;
}
```
(bei `batchView()` oder ohne Auto-Zoom bleibt das bisherige Verhalten). Alternativ das Mindestfenster an die Datenlage
koppeln: `max(600, 3 * interval)`.
**Test:** `zoom3.mjs`: `dataStartsAt` ≈ 0,3–0,45 statt 0,66; mit einem einzigen Messwert liegt der Punkt mittig bzw.
rechts mit „jetzt“ am rechten Rand.

### UI3-A03 · P3 · Diagramm: „Noch keine Daten im Zeitraum“ trotz Datensätzen, veralteter Zoom-Hinweis
**Ort:** `index.html:1082-1087` (früher `return` in `renderChart`)
**Problem:** Gerät „(ohne Namen)“ (ein Nicht-JSON-POST) bzw. jeder Zeitraum, in dem der gewählten Messgröße alle Werte
fehlen: Das Diagramm meldet „Noch keine Daten im Zeitraum“, die Tabelle darunter zeigt aber den Datensatz. Außerdem
bleibt „gezoomt auf die Daten · ganzes Fenster“ vom vorherigen Render stehen, weil der frühe `return` `#chartZoom`
nicht zurücksetzt.
**Screenshot:** `i3-test-2560-dark-nameless.png`
**Lösungsvorschlag:** Im leeren Zweig `$("chartZoom").hidden = true;` und den Text abhängig machen:
`state.readings.length ? \`Keine ${metricLabel}-Werte im Zeitraum\` : "Noch keine Daten im Zeitraum"`.
**Test:** Gerät „(ohne Namen)“ wählen: Text „Keine RSSI-Werte im Zeitraum“, kein Zoom-Hinweis.

### UI3-A04 · P3 · Vor dem ersten Laden: „GRAINFATHER_URL ist nicht gesetzt“, „Jetzt senden“ ohne 15-min-Rückfrage
**Ort:** `index.html:616-625` (`state.config = {}`), `:941-950` (`renderForward`), `:978-981` (`sendNow`)
**Problem:** Solange `/api/config` noch nicht geantwortet hat (langsamer Server, bis zu 10 s Timeout), behandelt die UI
die leere Konfiguration als „keine URL“: Die Grainfather-Karte zeigt „GRAINFATHER_URL ist nicht gesetzt – es wird nur
geloggt“ (gesehen, als Requests im Test hingen: frühe Fassung von `i3-real-1920-light-gf-calib.png`). `sendNow` rechnet
mit `last_forward_at = undefined` → `since = Infinity` → **keine** Rückfrage „letzte Sendung vor X – trotzdem?“. Im Test
ging dadurch tatsächlich eine Sendung raus (Tabelle zeigt danach „Fehler · keine Verbindung“ an der obersten Zeile,
`i3-real-1920-light-table-detail.png`, „93 / 94 erfolgreich“).
**Lösungsvorschlag:** `state.config = null` als „noch nicht geladen“; `renderForward` zeigt dann „lädt…“ und lässt
`#gfCtl`/`#gfOff` versteckt; `gfNow` bis zum ersten erfolgreichen `reloadAll()` `disabled`.
**Test:** `/api/config` im DevTools blockieren: Karte zeigt „lädt…“, „Jetzt senden“ deaktiviert, nach Freigabe normal.

### UI3-A05 · P3 · Namenlose POSTs werden dem laufenden Sud zugeordnet
**Ort:** `main.py:~506` (`batch_id=current_batch_id()` beim Speichern jedes Readings)
**Problem:** Ein Nicht-JSON-POST bzw. ein Datensatz ohne Gerätenamen (Portscanner, falsch konfiguriertes Gerät) landet
im laufenden Sud: Tabellenzeile „– · IPA #3 (läuft)“, der Sud zählt ihn mit und sein Zeitraum verlängert sich.
**Screenshot:** `i3-test-2560-dark-nameless.png` (Zeile „– · IPA #3 (läuft)“).
**Lösungsvorschlag:** Readings ohne `device_name` nicht dem laufenden Sud zuordnen (`batch_id=None`). Optional:
nur Readings des Geräts zuordnen, das beim Start des Sudes ausgewählt war (falls später zwei Spindeln parallel laufen).
**Test:** `pytest`: Nicht-JSON-POST bei laufendem Sud → `batch_id IS NULL`, Sud-Anzahl unverändert.

---

## B – Workflow & Bedienung

### UI3-B01 · P2 · Gärverlauf nicht auf einen Blick: Start mit RSSI über 24 h, kein Trend in der Gravity-Kachel
**Ort:** `index.html:616-625` (Default `metric: "rssi"`, `hours: 24`), `:382-391`, Kachel `:340-344` / `renderTiles`
**Problem:** Für den Hobbybrauer sind die wichtigsten Fragen „Wo steht die Gärung, läuft sie noch, ist sie fertig?“.
Beim ersten Öffnen (frisches Profil) zeigt das Dashboard aber:
- das **RSSI**-Diagramm (`real-1920-dark.png`, `real-2560-light.png`): ein Funk-Rauschband, das über die Gärung nichts sagt;
- über **24 h**: Bei laufender Gärung sieht man von der S-Kurve nur ein flaches Stück (`i3-real-1920-light-grav-24h.png`),
  die Kurve erschließt sich erst bei „7 T“ oder in der Sud-Ansicht (`i3-real-1920-light-grav-7d.png`,
  `i3-real-1920-light-sud-view.png`);
- in der Gravity-Kachel nur den aktuellen Wert „1,0124“. Kein Trend (Änderung in 24 h), keine Stammwürze des Sudes,
  kein scheinbarer Vergärungsgrad, kein Hinweis „seit 2 Tagen stabil“ – genau daran entscheidet man, ob abgefüllt wird.

Die Einstellung bleibt danach per `localStorage` erhalten, der erste Eindruck und jedes neue Gerät/jeder Browser
starten aber so.
**Lösungsvorschlag:**
1. Default-Messgröße `gravity_corr` (RSSI bleibt eine Taste weiter). README-Satz „zeigt RSSI live…“ entsprechend anpassen.
2. Neuer Zeitraum-Button **„Sud“** (vor „6 h“): zeigt den laufenden Sud ab seinem ersten Messwert; Default, wenn ein
   laufender Sud existiert, sonst 24 h. (Technisch: `hours = (now − batch.first)/3600` aufrunden, Button bleibt markiert.)
3. Gravity-Kachel, Unterzeile 1 unverändert (°P · Temp. · Akku), dazu eine Trendzeile:
   `−0,004 in 24 h` (Vergleich mit dem Median der Werte 23–25 h zurück) bzw. `stabil seit 2 Tagen` (Änderung
   < 0,001 SG in 48 h) und, wenn ein laufender Sud mit ≥ 2 h Daten existiert, `SW 1,062 · sVG 80 %`
   (SW = Median der ersten 2 h des Sudes; sVG = (SW − aktuell)/(SW − 1)). Einheiten folgen `gravUnit()`.
**Test:** Frisches Profil, realistische Daten: Diagramm zeigt „Gravity korrigiert“ über den ganzen Sud (S-Kurve),
Kachel z. B. „1,0124 · −0,0018 in 24 h · SW 1,062 · sVG 80 %“. Ohne laufenden Sud: 24 h, keine SW/sVG-Angabe.

### UI3-B02 · P3 · Gravity-Diagramm wirkt unruhiger als die Gärung (Autoskalierung, Lückenbänder, Tooltip-Reihenfolge)
**Ort:** `index.html:1125-1126` (Y-Padding), `:1158-1162` (Lückenbänder), `:1204-1211` (Tooltip)
**Problem:**
- Die Y-Achse skaliert auf min…max ±10 %. Am Gärende (Rauschen ±0,0005) füllt das Rauschen die ganze Höhe: 1,011 bis
  1,017 über 410 px, die Linie zackt wild, obwohl die Gärung praktisch steht (`i3-tooltip-1920-dark.png`,
  `i3-real-1920-light-grav-24h.png`). Das widerspricht der Aussage „stabil“, die man ablesen möchte.
- Jede einzelne verpasste Sendung erzeugt ein rotes Band über die volle Höhe. Bei 7 T sind es 13 Bänder
  (`i3-real-1920-light-grav-7d.png`, `i3-real-390-light-grav-7d.png`); bei Gravity/Temperatur sind sie Lärm, die
  Information steht schon in der Kachel „Empfangsquote“.
- Der Tooltip beginnt immer mit RSSI, auch wenn Gravity gezeigt wird (`i3-tooltip-1920-dark.png`).

**Lösungsvorschlag:** Mindest-Spanne der Y-Achse für Gravity 0,006 SG bzw. 1,5 °P, für Temperatur 2 °C (symmetrisch um
die Mitte erweitern). Lückenbänder bei Nicht-RSSI-Messgrößen nur für Lücken ab 3 verpassten Sendungen bzw. ab
2 % des Fensters, kleinere nur als Linienunterbrechung. Im Tooltip die gewählte Messgröße als erste, fett formatierte
Zeile.
**Test:** Realistische Daten, 24 h, Gravity: Linie im mittleren Drittel, sanft fallend. 7 T: nur der 3-h-Ausfall als Band.

---

## C – Barrierefreiheit & Mobil

### UI3-C01 · P3 · Handy: Zeitachse bei „7 T“ mit nur einer Beschriftung
**Ort:** `index.html:1048-1054` (`TIME_STEPS`, `timeTicks`)
**Problem:** Bei 390 px ist `maxTicks = 3`. Für 7 Tage passt 2 Tage (3,5 Ticks) nicht, der nächste Schritt ist
eine Woche → genau **ein** Tick, und der ist auf Unix-Wochen (Donnerstag) ausgerichtet: Die Achse zeigt nur „26.11.“
(`i3-real-390-light-grav-7d.png`). Gleiches bei 30 T (Schritt 1 Woche ist ok, 2 Wochen fehlen).
**Lösungsvorschlag:** `TIME_STEPS` um `259200` (3 Tage) und `1209600` (2 Wochen) ergänzen; Schritte ≥ 1 Tag an lokaler
Mitternacht ausrichten (`offset` gilt schon), Wochen-Schritt auf Montag (`+ 4 * 86400` Versatz zur Unix-Epoche).
**Test:** 390 px, 7 T: 2–3 Datumsbeschriftungen; 30 T: 2–4.

Sonst ist die Handy-Ansicht in Ordnung: kein horizontaler Überlauf, Tabelle als Liste mit lesbarer Detailansicht
(`i3-real-390-light-table-detail.png`), Sude und Werkzeuge ohne Wischen bedienbar (`i3-real-390-light-sude-delete.png`),
Diagramm beginnt bei y = 561. Die Messgrößen-Leiste scrollt seitlich („Temperatu“ angeschnitten), das reicht als
Hinweis; kürzere Labels (siehe D02) würden sie fast passend machen.

---

## D – Design & Übersichtlichkeit

### UI3-D01 · P2 · Grainfather-Karte: zu technisch und zu dicht für Hobbybrauer
**Ort:** `index.html:428-497` (`#gravCard`), `renderForward`, `renderGravity`
**Problem:** Aufgeklappt (`i3-real-1920-light-gf-calib.png`, 390 px: `i3-real-390-light-gf-calib.png`, 2 270 px hoch;
Testdaten: `data-2560-light.png`, rechte Spalte) zeigt die Karte gleichzeitig:
- `Ziel http://…/iot/…/ispindel · letzte Sendung vor 7 min: ✗ Fehler · keine Verbindung · 93 / 94 erfolgreich im Zeitraum`
  – eine Zeile mit URL, Status, Alter und Statistik, umbrochen über 2–3 Zeilen;
- das Formelfeld samt Syntax-Hilfe **auch im Modus „Wert der iSpindel“**, in dem es keine Rolle spielt
  (`empty-1920-light.png`: Platzhalter-Formel + zwei Zeilen Syntax-Hilfe ohne Formel);
- „Letzter Winkel 32,15° → 1,0124 SG (3,17 °P) · iSpindel meldete 1,0165 · Grainfather bekommt SG (Name mit „SG“)“;
- die Kalibrierung mit 4 Zeilen Fließtext, leerer Tabelle, 5 Eingaben und einem Monospace-Fitergebnis mit
  Exponentialschreibweise (`3.1704436e-06*tilt^2`);
- zwei Speichermodelle nebeneinander: Schalter und Intervall speichern sofort, Quelle/Einheit/Formel erst mit „Speichern“.

Für einen Hobbybrauer sind davon im Alltag nur zwei Dinge relevant: „Kommt bei Grainfather an?“ und „Stimmt die Gravity?“.
Der Rest (URL, Name mit „,SG“, Syntax, Fit) ist Einrichtungswissen.
**Lösungsvorschlag (progressive Offenlegung, keine Funktion entfällt):**
1. **Weiterleitung:** eine Statuszeile in Klartext oben („✓ Zuletzt vor 7 min an Grainfather gesendet · nächste in
   8 min“ bzw. „✗ Letzte Sendung fehlgeschlagen: keine Verbindung“), darunter Schalter + Intervall + „Jetzt senden“.
   Ziel-URL und „93 / 94 erfolgreich“ in ein `<details>` „Details“ (eingeklappt).
2. **Gravity:** Formelfeld, Syntax-Hilfe und Vorschau nur im Modus „eigene Formel“ (`hidden` umschalten). Im Modus
   „Wert der iSpindel“ steht nur „Grainfather bekommt den Wert der iSpindel als SG“. Der Satz „(Name mit „SG“)“ in den
   `title` bzw. in „Details“.
3. **Ein Speichermodell:** Quelle und Einheit wie der Schalter sofort speichern (mit kurzem „gespeichert“), nur die
   Formel (Freitext) behält „Speichern“ und zeigt bei ungespeicherter Änderung „nicht gespeichert“.
4. **Kalibrierung:** Erklärtext auf einen Satz kürzen („Spindel in Flüssigkeit mit bekanntem Wert legen, Winkel und
   Wert eintragen – ab 3 Punkten wird eine Formel berechnet.“), Rest in `title`/README. Fitergebnis menschenlesbar:
   „passt auf ±0,001 SG · Formel übernehmen“, das Polynom selbst erst im Formelfeld; dort Exponenten als Dezimalzahl
   (`toFixed(10)` mit abgeschnittenen Nullen) ausgeben.

Die Karte bleibt standardmäßig eingeklappt (wie jetzt, gut: `real-1920-dark.png`); ihr Kurztext „max. alle 15 min ·
eigene Formel · als SG“ reicht als Übersicht.
**Test:** 1920 px, aufgeklappt, Modus „Wert der iSpindel“, Kalibrierung zu: Karte ≤ 300 px hoch. Modus „eigene
Formel“ + Kalibrierung offen: ≤ 700 px. Alle Funktionen per Tastatur erreichbar.

### UI3-D02 · P3 · Begriffe für Gravity uneinheitlich
**Ort:** `index.html:386-391` (Messgrößen-Buttons), `:414-416` (Tabellenkopf), `metricTitle`, Kachel `#tGravLabel`
**Problem:** Derselbe Wert heißt „Gravity korr.“ (Button), „Gravity korrigiert (SG)“ (Diagrammtitel), „korr. (SG)“
(Tabelle), „Gravity“ (Kachel); der andere „Gravity iSpindel“ / „iSpindel (SG)“. „korr.“ ist für den Nutzer unklar
(korrigiert wodurch?), und im Formel-Modus ist der „korrigierte“ Wert der, den Grainfather bekommt.
**Screenshots:** `i3-real-1920-light-grav-24h.png`, `i3-real-1920-light-table-detail.png`
**Lösungsvorschlag:** Einheitlich „Gravity“ für den Wert, der angezeigt und gesendet wird, und „Gravity (iSpindel)“ für
den Rohwert – in Button, Titel, Tabelle und Tooltip. Auf dem Handy reicht „Gravity“ / „iSpindel“.
**Test:** Sichtprüfung: überall dieselben zwei Begriffe.

### UI3-D03 · P3 · Datentabelle: redundante Gerät/Sud-Spalte, Spalten auf breiten Schirmen weit gestreut
**Ort:** `index.html:406-425`, `renderTable`
**Problem:** Mit gewähltem Gerät steht in jeder Zeile „iSpindel000 · IPA #3“ – 25-mal dieselbe Information, die schon
im Kopf (Gerät) bzw. in der Sud-Liste steht. Bei 2560 px ist die Tabelle 1 290 px breit, „Gerät“ belegt ~300 px,
RSSI steht weit rechts davon (`real-2560-light.png`). Im Testbetrieb (Drosselung) ist die Grainfather-Spalte fast nur
„übersprungen“ (`data-2560-light.png`).
**Lösungsvorschlag:** Spalte „Gerät“ ausblenden, wenn ein einzelnes Gerät gewählt ist; den Sud nur zeigen, wenn
er wechselt (Zwischenzeile „IPA #3“ beim Wechsel) oder als kleine Marke. „übersprungen“ als gedämpftes „–“ mit
`title="gedrosselt"`, nur Sendungen/Fehler hervorheben. Tabelle mit `max-width` (≈ 1 100 px) bzw. `table-layout`
mit kompakten Spalten.
**Test:** 2560 px: Zeilen ohne Gerät/Sud, Zahlen-Spalten dicht beieinander; „Alle Geräte“/Sud-Wechsel weiterhin erkennbar.

### UI3-D04 · P3 · 2560 px: kleine Schrift, Seitenspalte unten leer
**Ort:** `index.html` Basis-Schrift (14 px), Kachel-Untertexte 12 px, Media-Query `min-width: 1600px` (`:263`)
**Problem:** Bei 2560×1440 (Skalierung 100 %) bleibt alles bei 12–14 px, die Kachelwerte bei 28 px. Das Raster nutzt
die Breite (Diagramm 547 px hoch, gut), Texte wirken aber winzig, die Kopfzeile verliert sich am Rand. Rechts endet die
Seitenspalte bei eingeklappter Grainfather-Karte nach ~470 px, darunter ~950 px leer, während links die Tabelle
weiterläuft (`real-2560-light.png`, `real-2560-dark.png`).
**Lösungsvorschlag:** Ab 2200 px `html { font-size: 15px }` bzw. Basis 15 px und Kachelwerte 32 px. Seitenspalte
`position: sticky; top: 16px`, damit Sude/Grainfather beim Scrollen der Tabelle sichtbar bleiben (Höhe passt, auch
aufgeklappt mit `max-height: calc(100vh - 32px); overflow: auto` – dann ⋯-Menüs auf Abschneiden prüfen). Die
Trendinformationen aus B01 könnten optional als kleine Sud-Zusammenfassung oben in die Seitenspalte.
**Test:** 2560×1440: Fließtext ≥ 15 px; beim Scrollen der Tabelle bleibt die Seitenspalte sichtbar; 1920 unverändert.

---

## Gesamturteil

Das Dashboard ist nach Runde 2 robust und aufgeräumt: kein Überlauf, keine Konsolenfehler, Fehler- und Wiederverbindungs-
Fälle sind sauber, Lösch-Flows bestätigen genau, das Handy-Layout ist durchdacht (2-spaltige Kacheln, Tabelle als Liste,
Sprungmarken). Die Kachelreihe gibt Gravity, letzten Empfang (mit „überfällig“), Empfangsquote und Grainfather-Status
sofort preis; Light und Dark sind gleichwertig, die Optik ist ruhig.

Was fehlt, ist die Ausrichtung auf den Brau-Alltag: Der Gärverlauf und der Trend sind nicht der erste Blick (B01), und
die Grainfather-Karte spricht Entwickler statt Brauer an (D01). Dazu ein echter Darstellungsfehler der Y-Achse beim
Zoomen (A01). Der Rest ist Feinschliff.

## Abschluss-Checkliste pro Befund

- [ ] Fix umgesetzt, Nachher-Shots mit `shoot.mjs`/`interact3.mjs` (Testdaten **und** realistische Daten) nach `shots\round4\`
- [ ] Light **und** Dark, Breiten 390, 1920, 2560 (1366 als Kontrolle)
- [ ] `measure.json`: `scrollWidth == vw`, `spill` leer, `consoleErrors` leer
- [ ] `pytest` grün, `node --check` auf den Script-Block
- [ ] README angepasst, falls sichtbares Verhalten geändert (v. a. B01, D01, D02)
- [ ] Am Ende: Chrome (CDP-Instanz), Testserver 8091/8092 und Fake-Devices beendet
