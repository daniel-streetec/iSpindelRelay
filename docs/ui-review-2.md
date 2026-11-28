# UI-Review iSpindel Relay – Arbeitsliste, Runde 2

Stand: 2026-11-28 · Version 0.2.0 · Commit `a17f47c`
Geprüft: `app/static/index.html` (gesamte UI), die zugehörigen Endpunkte in `app/main.py` / `app/db.py`, alle Punkte aus
`docs/ui-review.md` gelten als erledigt und werden hier nicht wiederholt.

**Grundlage sind echte, gerenderte Screenshots** (headless Chrome 158 per CDP, siehe unten) mit Demo-Daten bei
390×844 (Handy), 1366×900 (kleiner Laptop), 1920×1080 und 2560×1440, jeweils Light und Dark, dazu Layout-Messungen
(horizontaler Überlauf, Überstand aus Kacheln, Touch-Zielgrößen), Konsolenfehler und API-Checks.
Screenshots liegen unter `…\scratchpad\shots\round1\` (voller Pfad siehe Hinweise), die Dateinamen stehen bei jedem Befund.
Befunde mit **[verifizieren]** stammen aus dem Code-Review und wurden nicht im Browser reproduziert.
Nicht geprüft werden konnte: echtes iOS-Safari/Android-Verhalten (nur Chrome-Emulation mit `mobile: true` + Touch).

---

## Hinweise für den abarbeitenden Agent

### Testumgebung

```bash
# Server: Wegwerf-DB, Grainfather-Ziel nicht erreichbar (erzeugt Fehler-Status, sendet nichts nach außen)
rm -f "$TEMP"/review2.db*
DB_PATH="$TEMP/review2.db" GRAINFATHER_URL=http://127.0.0.1:9/iot/test/ispindel FORWARD_MIN_INTERVAL=30 \
  .venv/Scripts/python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8091
```

- **Nie** gegen `192.168.10.2:8080` testen, nie die VS-Code-Launch-Konfiguration (`.env`) verwenden.
- `.venv/Scripts/python -m pytest -q` muss nach jedem Befund grün sein; JS-Syntax per `node --check` auf den extrahierten `<script>`-Block.
- Code-Stil: eine Datei, kein Build-Schritt, keine Frameworks, keine neuen Dependencies, UI-Texte Deutsch, Kommentare Englisch.
- Ein Commit pro Befund bzw. eng zusammenhängender Gruppe, IDs vorne in der Commit-Message (z. B. `UI2-A01: …`).
- README anpassen, wenn sich sichtbares Verhalten ändert (v. a. A02, A03, B01, D01, D02, D04).

### Screenshot-Werkzeuge (wiederverwendbar, ohne neue Dependencies)

Alles liegt im Scratchpad
`C:\Users\seeda\AppData\Local\Temp\claude\C--Repositories-iSpindelRelay\b74083eb-f329-4272-8f2e-6b9762a44bde\scratchpad\tools\`
(im Folgenden `$T`). Benötigt: Node ≥ 22 (eingebautes `fetch` + `WebSocket`), Chrome unter
`C:\Program Files\Google\Chrome\Application\chrome.exe`. Alle Skripte brechen ab, wenn `BASE` auf `192.168.10.2` zeigt.

| Datei | Zweck |
|---|---|
| `chrome.sh` | startet headless Chrome mit CDP auf Port 9222 und Wegwerf-Profil (`scratchpad\chrome-profile`). Im Hintergrund starten. |
| `cdp.mjs` | Mini-CDP-Client: `connect()`, `viewport(w,h)`, `goto()`, `theme("light"\|"dark")`, `shot(file, full)`, `eval(js)`, sammelt Konsolenfehler. `MEASURE` = Layout-Messung. |
| `seed.mjs` | Demo-Daten über die UI-API: archivierter Sud „Pils #1“, laufender Sud „IPA #3 (läuft)“, leerer Sud „Weizen (geplant)“, Formel + 3 Kalibrierpunkte, ein Nicht-JSON-POST und ein Datensatz nur mit Winkel. |
| `shoot.mjs` | Matrix 390/1366/1920/2560 × Light/Dark, Viewport- und Ganzseiten-Shot, schreibt `<prefix>measure.json` (scrollWidth, Überstand, kleine Touch-Ziele, Abschnittshöhen, Konsolenfehler). |
| `interact.mjs` | Element-Shots in Zuständen: Kopf, Kacheln, Diagramm (Gravity), Tooltip, Tabelle mit 2 offenen Detailzeilen, Gravity-Karte offen, Sude mit offenem ⋯-Menü, Lösch-Bestätigung. |
| `probe*.mjs` | Einzelprüfungen dieser Runde (z. B. `probe3.mjs`: `[hidden]`-Elemente, die trotzdem angezeigt werden; `probe4.mjs`: stummes Gerät bei 6 h). |

Ablauf (Git Bash, `T=…\scratchpad\tools`, `O=…\scratchpad\shots\round2`):

```bash
sh "$T/chrome.sh" &                                                   # Chrome mit CDP
node "$T/shoot.mjs" "$O" empty- 390,1920                              # leerer Zustand (frische DB!)
F="--url http://127.0.0.1:8091/ispindel"
.venv/Scripts/python scripts/fake_ispindel.py $F --interval 0.05 --count 350          # > 300 Zeilen (ältester Block)
.venv/Scripts/python scripts/fake_ispindel.py $F --interval 1 --count 60 --drop 0.15 --name iSpindel-B &
.venv/Scripts/python scripts/fake_ispindel.py $F --interval 1 --count 70 --drop 0.15  # Lücken
node "$T/seed.mjs"                                                    # Sude, Formel, Kalibrierung, Sonderfälle
node "$T/shoot.mjs" "$O" data-                                        # volle Matrix
node "$T/interact.mjs" "$O" 390 light; node "$T/interact.mjs" "$O" 1920 dark
```

Stolperstein: Jede offene Dashboard-Seite hält eine SSE-Verbindung, Chrome erlaubt 6 Verbindungen pro Host.
`cdp.mjs` schließt seine Tabs deshalb am Ende (`await page.close()`); hängt eine Seite bei „verbinde…“, alle Tabs über
`http://127.0.0.1:9222/json` schließen. Am Ende Chrome (`taskkill //F //IM chrome.exe` nur, wenn kein eigener Chrome
offen ist, sonst den Prozess mit dem `--user-data-dir` des Scratchpads beenden), Server und Fake-Geräte stoppen.

Prüfen pro Befund: Shots ansehen (Read-Tool zeigt PNGs), `measure.json`: `scrollWidth == vw` bei allen Breiten,
`spill` leer, `small` ohne Bedienelemente < 24 px, `consoleErrors` leer.

### Prioritäten

| Prio | Bedeutung |
|---|---|
| **P1** | Falsche oder verlorene Daten bzw. Anzeige, Risiko für Datenverlust, Bedienung blockiert |
| **P2** | Deutliche UX-, Layout- oder Barrierefreiheits-Probleme |
| **P3** | Feinschliff |

### Übersicht

| ID | Prio | Titel |
|---|---|---|
| A01 | P1 | `hidden` wirkt nicht: Lösch-Bestätigung dauerhaft sichtbar, Grainfather-Steuerung ohne URL sichtbar |
| A02 | P1 | Gerät „(ohne Namen)“ = alle Geräte: ein Nicht-JSON-POST mischt die Standardansicht |
| A03 | P1 | Stummes Gerät wird nicht gemeldet, wenn der letzte Empfang außerhalb des Zeitraums liegt |
| A04 | P2 | Kacheln nutzen den allerletzten Datensatz, auch wenn ihm Felder fehlen |
| A05 | P2 | Lösch-Bestätigung kann eine veraltete Anzahl bestätigen |
| A06 | P2 | Ladefehler und Wettläufe bei Ansicht/Gerät/Zeitraum werden nicht behandelt [verifizieren] |
| A07 | P2 | SSE: tote Verbindung wird nicht erkannt, Dashboard zeigt „live“ und falsches „überfällig“ [verifizieren] |
| A08 | P2 | Kalibrierung: Wasser = 0 °P wird abgelehnt, Server-Fehlertexte gehen verloren |
| A09 | P3 | Diagramm rendert bei Breite 0 (Konsolenfehler „negative width“) |
| A10 | P3 | Start ohne Timeout: Seite bleibt bei „verbinde…“ ohne Hinweis |
| A11 | P3 | Backend-Kleinigkeiten: Catch-all nimmt `/api/…`-Tippfehler an, `limit ≤ 0`, „von > bis“ |
| B01 | P2 | Leerer Zustand ohne Anleitung |
| B02 | P2 | Datentabelle ist 10 500 px hoch, Einstellungen erst nach 11 000 px erreichbar |
| B03 | P3 | Diagramm: kurze Datenlage wird im 24-h-Fenster auf wenige Pixel gestaucht, kein Zoom |
| B04 | P3 | Gravity: doppelte Reihen bei „Wert der iSpindel“, keine °P-Anzeige |
| B05 | P3 | Diagramm-Tooltip auf Touch nur beim Ziehen sichtbar [verifizieren] |
| C01 | P2 | Messgrößen-Umschalter sprengt 390 px: ganze Seite scrollt horizontal |
| C02 | P2 | Tabellen auf dem Handy: nur 2 Spalten sichtbar, Detailzeile abgeschnitten, Sud-Aktionen außerhalb |
| C03 | P2 | Touch-Ziele unter 24 px |
| C04 | P2 | iOS zoomt beim Fokus in Eingabefelder (Schrift < 16 px) [verifizieren] |
| C05 | P3 | Dark-Mode: rote Texte und Light-Mode: orange Icons unter Kontrast-Soll |
| D01 | P2 | Breite Bildschirme: 1200-px-Spalte lässt bei 1920/2560 px 37–53 % leer |
| D02 | P2 | Kachelreihe: Grainfather-Kachel überladen und läuft über, aktuelle Messwerte fehlen |
| D03 | P2 | Handy: Diagramm erst nach 1 070 px, Kopf und Kacheln zu hoch |
| D04 | P3 | „Sude & Archiv“ zeigt alle Werkzeuge gleichzeitig |
| D05 | P3 | Kopfzeile und Seitenrahmen: Sprungmarken, CSV-Platz, `theme-color`, Status im Tab-Titel |

---

## A – Logik & Robustheit

### UI2-A01 · P1 · `hidden` wirkt nicht: Lösch-Bestätigung dauerhaft sichtbar, Grainfather-Steuerung ohne URL sichtbar
**Ort:** `index.html:138` (`.confirm { display: flex }`), `:99` (`.gf-ctl { display: flex }`), `:132` (`.batch-row label { display: inline-flex }`)
**Problem:** Eine CSS-`display`-Regel schlägt das UA-Stylesheet `[hidden] { display: none }`. Gemessen (`probe3.mjs`):
`#delConfirm`, `#gfCtl` und das Label von `#assignArchive` haben trotz `hidden` `display: flex`.
- Die rote Box „zur Bestätigung die Anzahl eintippen · endgültig löschen · abbrechen“ steht **immer** im Sude-Bereich,
  auch im leeren Zustand. Das wirkt wie eine offene Lösch-Abfrage und lädt zum Klicken ein.
- Ohne `GRAINFATHER_URL` bleiben Schalter, Intervall und „Jetzt senden“ sichtbar (Klick → 409).
- „archivieren“ bleibt bei „Zuordnung entfernen“ sichtbar.

**Screenshots:** `empty-390-light-full.png` (rote Box unter „Zuordnen“, ohne Daten), `i-390-light-sude.png`, `i-390-dark-sude.png`.
**Reproduktion:** Seite laden, zu „Sude & Archiv“ scrollen: die rote Box ist da, ohne dass „Auswahl löschen…“ geklickt wurde.
**Lösungsvorschlag:** Global `[hidden] { display: none !important; }` an den Anfang des Stylesheets. Danach alle
`hidden`-Stellen gegenprüfen (`probe3.mjs` muss für jedes `[hidden]`-Element `none` liefern).
**Test:** `probe3.mjs` → alle `none`. Server ohne `GRAINFATHER_URL` starten: Grainfather-Kachel zeigt nur „aus“ + Hinweis.

### UI2-A02 · P1 · Gerät „(ohne Namen)“ = alle Geräte: ein Nicht-JSON-POST mischt die Standardansicht
**Ort:** `index.html:503-513` (`loadDevices`, Option-Wert `""`), `:423` (Default `device: ""`), `:564-567`, `:1377`; `main.py:341-344`, `db.py:154`
**Problem:** Ein Datensatz ohne `name` (Nicht-JSON-POST, Portscanner, falsch konfiguriertes Gerät) erzeugt das Gerät
`null`, dessen Option den Wert `""` bekommt. `""` bedeutet für die API aber „kein Gerätefilter“. Folgen, im Browser gesehen:
- Ein frischer Browser (kein `localStorage`) startet mit `state.device = ""`, das ist jetzt ein „gültiges“ Gerät →
  Dropdown zeigt „(ohne Namen) (1)“, Tabelle und Diagramm **mischen iSpindel-Test und iSpindel-B**, Empfangsquote und
  Lücken werden über beide Geräte berechnet (falsch).
- Live-Updates passen nicht dazu: `name !== state.device` verwirft alle benannten Readings, obwohl die geladene Liste sie enthält.
- „Jetzt senden“ schickt mit `device: null` den neuesten Datensatz irgendeines Geräts.

**Screenshots:** `data-1366-light.png`, `data-1920-light.png` (Dropdown „(ohne Namen) (1)“, erste Tabellenzeile „– · IPA #3“),
`data-2560-dark.png` (Tabelle wechselt zwischen iSpindel-Test und iSpindel-B).
**Reproduktion:** `curl -XPOST localhost:8091/ispindel -d 'kein json'`, danach Seite in einem privaten Fenster öffnen.
**Lösungsvorschlag:**
1. Eigener Sentinel für das namenlose Gerät, z. B. Option-Wert `"\u0000"` bzw. API-Parameter `device=__none__`, der in
   `Database._where` zu `device_name IS NULL` wird (`readings`, `count_readings`, `latest_reading`, Selection).
2. Default-Auswahl: das zuletzt gesehene **benannte** Gerät (`names.find(Boolean)`), `""` nie als Gerät behandeln.
3. Optional eine echte Option „Alle Geräte“ mit eigenem Wert (`__all__`), dann aber Live-Filter (`:1377`) und Gap-Berechnung
   pro Gerät anpassen. Ohne diese Option ist es einfacher: weglassen.
4. Im SSE-Handler denselben Vergleich wie beim Laden verwenden (Helfer `matchesDevice(r)`).

**Test:** Nach dem Nicht-JSON-POST im frischen Profil ist „iSpindel-Test“ gewählt, die Tabelle enthält nur dieses Gerät.
„(ohne Namen)“ wählen: genau 1 Zeile. `pytest` um Tests für `device=__none__` ergänzen.

### UI2-A03 · P1 · Stummes Gerät wird nicht gemeldet, wenn der letzte Empfang außerhalb des Zeitraums liegt
**Ort:** `index.html:611-621` (`renderTiles`, Zweig `!last`), `:721-742` (`renderLastSeen`), `:664-676` (`renderForward`)
**Problem:** Alle Kacheln rechnen nur mit den Readings im gewählten Zeitraum. Ist die Spindel länger still als der
Zeitraum (leerer Akku, WLAN weg), zeigt „Letzter Empfang“ nur „–“, **kein** „überfällig“. Genau der wichtigste Alarm
fehlt. Die Grainfather-Kachel behauptet zusätzlich „noch nichts gesendet“, obwohl früher gesendet wurde.
Gemessen (`probe4.mjs`, iSpindel-B um 8 h zurückdatiert, Zeitraum 6 h): `LETZTER EMPFANG | –`, `GRAINFATHER | noch nichts gesendet`.
**Screenshot:** `stale-device-6h-1366.png`
**Lösungsvorschlag:** „Letzter Empfang“ und „RSSI aktuell“ zeitraumunabhängig machen: `/api/devices` liefert pro Gerät
zusätzlich den letzten Datensatz (mind. `received_at`, `rssi`, `interval`, `battery`, `gravity_corr`, `temperature`,
`temp_units`) bzw. ein neuer Endpunkt `/api/devices/{name}/latest`. Die SSE-`reading`-Events aktualisieren diesen
Stand immer (auch wenn das Reading nicht im View liegt). Die Grainfather-Kachel zeigt „letzte Sendung vor X“ aus
`config.last_forward_at` statt „noch nichts gesendet“, wenn es eine Sendung gab.
**Test:** `probe4.mjs`: „Letzter Empfang 8 h her“ + rotes „überfällig“, RSSI aktuell mit Wert. Die Zeitraum-Kacheln
(„RSSI im Zeitraum“, „Empfangsquote“) dürfen „–“ zeigen.

### UI2-A04 · P2 · Kacheln nutzen den allerletzten Datensatz, auch wenn ihm Felder fehlen
**Ort:** `index.html:613`, `:622-624`, `:722-741`
**Problem:** Ein Datensatz ohne RSSI bzw. ohne `interval` (Teil-Payload, Firmware-Eigenheit) macht „RSSI aktuell“ zu
„– / –“ und schaltet „Letzter Empfang“ auf die bloße Uhrzeit ohne „nächste in …“.
**Screenshot:** `data-1920-light.png`, `data-1366-light.png` (RSSI AKTUELL „–“, darunter „–“).
**Reproduktion:** `curl -XPOST localhost:8091/ispindel -d '{"name":"iSpindel-Test","angle":30}'`
**Lösungsvorschlag:** Für RSSI den letzten Datensatz mit `rssi != null` nehmen (Sub-Text dann „vor X“, falls er nicht der
letzte ist). Für die Fälligkeit das letzte bekannte `interval` (`findLast(r => r.interval)`). Passt mit A03 zusammen.
**Test:** Nach dem curl zeigt RSSI aktuell den vorherigen Wert mit Hinweis „von 18:03:54“, „Letzter Empfang“ weiterhin „nächste in ~…“.

### UI2-A05 · P2 · Lösch-Bestätigung kann eine veraltete Anzahl bestätigen
**Ort:** `index.html:1104-1120` (`updateSelection`), `:1138-1146` (`showDeleteConfirm`), `:1282-1289` (`delGo`)
**Problem:** Der Bestätigungstext kombiniert den **aktuellen** Umfang (`selectionScope()`, aus den Eingaben) mit der
**zuletzt erfolgreich geladenen** Anzahl `selCount`. Solange der Count-Request läuft oder fehlschlägt, passt beides nicht
zusammen. Gesehen in Runde 1 (Count-Request hing wegen ausgeschöpfter Verbindungen, siehe A10): Nach „nur iSpindel-Test“
abwählen stand dort „273 Datensätze · alle Geräte · ohne Zeitgrenze endgültig löschen?“, richtig wären 324 gewesen. Getippt
wird die alte Zahl, gelöscht wird mit der neuen Auswahl, also **mehr als bestätigt**. Fehlerfall: `selInfo` zeigt den
Fehler, die Buttons bleiben aber mit der alten Zahl aktiv.
**Screenshot:** sauberer Zustand `i-1920-dark-sude-delete.png` (324, korrekt). Die fehlerhafte Variante wurde nur während
des Verbindungsengpasses gesehen; zum Reproduzieren Count per DevTools verzögern **[verifizieren]**.
**Lösungsvorschlag:** In `updateSelection` vor dem Request `assignBtn`/`deleteSel` deaktivieren und `selCount = null`
setzen, im `catch` deaktiviert lassen. Zusätzlich serverseitig absichern: `POST /api/selection/delete` nimmt
`expected_count` und antwortet 409, wenn die Anzahl (mit `until = selLast`) abweicht. UI zeigt dann „Auswahl hat sich
geändert – bitte erneut bestätigen“.
**Test:** Count-Endpunkt per DevTools-Throttling verlangsamen, Gerätefilter umschalten, sofort „Auswahl löschen…“: Button
ist bis zur Antwort deaktiviert. `pytest`: delete mit falschem `expected_count` → 409, nichts gelöscht.

### UI2-A06 · P2 · Ladefehler und Wettläufe bei Ansicht/Gerät/Zeitraum werden nicht behandelt [verifizieren]
**Ort:** `index.html:564-575` (`loadReadings`), Aufrufer `:1231-1237`, `:1407-1419`, `:1383-1387`
**Problem:**
- Kein Sequenzschutz: „Alles“ klicken (großer Request) und gleich „6 h“: Kommt die „Alles“-Antwort zuletzt, zeigen
  Diagramm/Tabelle alle Daten, während „6 h“ gedrückt ist.
- Fehler sind unbehandelte Promise-Rejections: Der Button zeigt den neuen Zustand, die Daten bleiben alt, keine Meldung.
- Readings, die per SSE während eines laufenden `loadReadings` eintreffen, werden in das alte Array gelegt und dann
  vom Ergebnis überschrieben (fehlen bis zum nächsten Laden, wenn der Query sie nicht mehr erfasst hat).

**Lösungsvorschlag:** `let loadSeq = 0`; in `loadReadings` `const seq = ++loadSeq`, vorigen Request per `AbortController`
abbrechen, Ergebnis nur bei `seq === loadSeq` übernehmen. SSE-Readings, die währenddessen kommen, puffern und nach dem
Laden per `id` deduplizieren und anhängen. Fehler in einem kleinen Banner unter dem Header anzeigen
(`<div id="banner" role="alert" hidden>` mit „erneut versuchen“), der Status-Punkt wird gelb.
**Test:** DevTools „Slow 3G“: „Alles“ → sofort „6 h“: Anzeige passt zu „6 h“. Server stoppen, Zeitraum wechseln: Banner sichtbar.

### UI2-A07 · P2 · SSE: tote Verbindung wird nicht erkannt, Dashboard zeigt „live“ und falsches „überfällig“ [verifizieren]
**Ort:** `main.py:424-440` (Keepalive als Kommentar `: keepalive`), `index.html:1346-1364`
**Problem:**
- Nach WLAN-Wechsel, Standby des Handys oder NAT-Timeout kann die Verbindung „halb offen“ bleiben. Kommentare lösen im
  Browser kein Event aus, der Client merkt also nichts: Status „live“, keine neuen Daten, und nach einer Weile meldet
  „Letzter Empfang“ **„überfällig“, obwohl die Spindel sendet**. Das schiebt den Fehler der Spindel zu.
- Antwortet der Server mit einem HTTP-Fehler (z. B. Reverse Proxy beim Redeploy), geht `EventSource` in `CLOSED` und
  verbindet nie wieder. Der Text bleibt bei „getrennt – verbinde neu…“.

**Lösungsvorschlag:** Server: statt Kommentar `event: ping\ndata: {"t": <server_time>}\n\n` alle 15 s. Client: Watchdog
(z. B. alle 10 s prüfen; 40 s ohne Event → `es.close()`, neu verbinden, Status „keine Verbindung“). In `onerror` bei
`es.readyState === EventSource.CLOSED` mit Backoff (5 s, 10 s, 30 s) `connectEvents()` erneut aufrufen.
`visibilitychange`: nach > 60 s im Hintergrund `reloadAll()`. Optional: `server_time` nutzen, um die Uhrzeitdifferenz
Client/Server für „her“/„überfällig“ auszugleichen.
**Test:** Dashboard offen, Netzwerk in den DevTools 60 s „Offline“ und zurück: Status wechselt auf getrennt und wieder auf
live, fehlende Readings sind da. Server mit Reverse-Proxy-Fehler simulieren (z. B. `/api/events` kurz 502): verbindet erneut.

### UI2-A08 · P2 · Kalibrierung: Wasser = 0 °P wird abgelehnt, Server-Fehlertexte gehen verloren
**Ort:** `index.html:1452` (`value > 0`), `main.py:127` (`value: float = Field(gt=0)`), `index.html:1086-1091` (`postJSON`)
**Problem:** Mit Einheit „°P / Brix“ ist Wasser = 0,0 der häufigste Referenzpunkt, wird aber im Client („Referenzwert
größer als 0“) und im Server abgelehnt. Per API geprüft: `PUT /api/gravity/calibration` mit `{"tilt":25,"value":0,"unit":"P"}` → 422.
Pydantic-Fehler (`detail` ist eine Liste) zeigt `postJSON` nur als „HTTP 422“.
Es gibt keine Plausibilitätsprüfung: „1050“ als SG oder „1,050“ mit Einheit °P wird klaglos übernommen und verbiegt den Fit.
**Screenshot:** `i-390-light-gravity.png` (Kalibrierbereich mit SG- und °P-Punkt).
**Lösungsvorschlag:** Server: `model_validator` – SG: 0,95–1,20; °P: 0–40. Client analog mit klaren Meldungen
(„SG zwischen 0,950 und 1,200“, „°P zwischen 0 und 40 – meintest du SG?“, wenn bei °P ein Wert um 1,0 steht).
`postJSON`: bei Array-`detail` die `msg`-Texte verbinden.
**Test:** Punkt 25° / 0 °P wird angenommen, 25° / 1050 SG zeigt eine Meldung. `pytest` für die Grenzen.

### UI2-A09 · P3 · Diagramm rendert bei Breite 0 (Konsolenfehler „negative width“)
**Ort:** `index.html:773-791` (`renderChart`), `:1431` (`ResizeObserver`)
**Problem:** In den CDP-Läufen erschien wiederholt `Error: <rect> attribute width: A negative value is not valid. ("-56")`:
`renderChart` läuft mit `clientWidth = 0` (vor dem Layout bzw. während eines Resize), `iw = 0 − 44 − 12`.
**Lösungsvorschlag:** Am Anfang von `renderChart` nach der Größenmessung: `if (W < m.l + m.r + 40 || H < 60) return;`
(Margins vorher definieren).
**Test:** `shoot.mjs`/`interact.mjs`: `consoleErrors` leer.

### UI2-A10 · P3 · Start ohne Timeout: Seite bleibt bei „verbinde…“ ohne Hinweis
**Ort:** `index.html:497-501` (`getJSON`), `:1487-1499` (`init`)
**Problem:** Gesehen: Mit mehreren offenen Dashboard-Tabs im selben Browser (jeder hält eine SSE-Verbindung; Chrome erlaubt
6 pro Host über HTTP/1.1) hängen neue Tabs dauerhaft bei „verbinde…“: leere Kacheln, kein Fehler, kein Hinweis
(`probe2.mjs`: nach 6 s `liveText = verbinde…`, 0 Readings). Ebenso bei einem hängenden Server.
**Lösungsvorschlag:** `fetch(url, { signal: AbortSignal.timeout(10000) })` in `getJSON`/`postJSON`; bei Timeout der Banner
aus A06 („Server antwortet nicht – erneut versuchen“). SSE-Verbindung schließen, wenn der Tab > 5 min im Hintergrund ist,
und bei Rückkehr neu verbinden + `reloadAll()` (passt zu A07) – das gibt Verbindungen für andere Tabs frei.
**Test:** 7 Tabs öffnen: Der 7. zeigt nach 10 s eine Meldung statt leerer Seite.

### UI2-A11 · P3 · Backend-Kleinigkeiten: Catch-all nimmt `/api/…`-Tippfehler an, `limit ≤ 0`, „von > bis“
**Ort:** `main.py:444` (`@app.post("/{path:path}")`), `main.py:341-344`, `main.py:72-78` (`Broker.publish`), `index.html:1250`
**Problem:**
- Jeder POST auf einen unbekannten `/api/…`-Pfad (alte, gecachte UI nach einem Update, Tippfehler) wird als Messwert
  gespeichert und erzeugt das namenlose Gerät aus A02.
- `GET /api/readings?limit=0` bzw. `-1` liefert **alle** Zeilen (SQLite `LIMIT -1`).
- Volle SSE-Queue (100) verwirft Events still; der Client merkt nichts.
- „von“ später als „bis“ ergibt still „keine Datensätze“.

**Lösungsvorschlag:** Catch-all: Pfade mit Präfix `api/` → 404. `limit: int = Query(20000, ge=1, le=100000)`.
Bei `QueueFull` die Queue leeren und ein einzelnes `reload`-Event einstellen (Client lädt neu). In der UI
`fieldError("selTo", "„bis“ liegt vor „von“")` (Fehler-Span ergänzen).
**Test:** `pytest`: POST `/api/foo` → 404 und kein Reading; `limit=0` → 422.

---

## B – Workflow & Bedienung

### UI2-B01 · P2 · Leerer Zustand ohne Anleitung
**Ort:** `index.html:209-242`, `:281`, `:340-393`
**Problem:** Beim ersten Start sieht man fünf Kacheln mit „–“, ein leeres Diagramm, „keine Geräte“, eine Checkbox
„nur (ohne Namen)“ und den kompletten Sude-Bereich (inkl. der roten Box aus A01). Es fehlt jeder Hinweis, was zu tun ist.
**Screenshots:** `empty-390-light-full.png`, `empty-1920-dark.png`
**Lösungsvorschlag:** Solange `state.devices.length === 0`: statt Kacheln/Diagramm eine Einstiegs-Karte
„Noch keine iSpindel gemeldet“ mit den Werten zum Abtippen (Service Type HTTP · Server `location.hostname` ·
Port `location.port || 80` · URL `/ispindel`), Hinweis „Die Seite aktualisiert sich automatisch“. Tabelle, Gravity und
Sude bleiben darunter, die Zeile „Zeitraum wählen / Mit Auswahl“ wird ausgeblendet. Sobald das erste Reading kommt
(SSE), normal rendern.
**Test:** Frische DB: Einstiegs-Karte sichtbar, keine „(ohne Namen)“-Checkbox. Fake-Device starten: Dashboard erscheint ohne Reload.

### UI2-B02 · P2 · Datentabelle ist 10 500 px hoch, Einstellungen erst nach 11 000 px erreichbar
**Ort:** `index.html:400` (`TABLE_LIMIT = 300`), `:931-946`, Seitenreihenfolge `:244-393`
**Problem:** Gemessen: Karte „Empfangene Daten“ 10 533 px (Desktop) bzw. 10 575 px (390 px) hoch, die Gravity-Karte
beginnt auf dem Handy bei y = 11 071. Wer Sude verwalten will, scrollt durch 300 Zeilen. Kein fixierter Tabellenkopf.
**Screenshots:** `data-390-light-full.png`, `data-1920-light-full.png`, `i-1920-dark-table-detail.png`
**Lösungsvorschlag:** Standardmäßig die neuesten **25** Zeilen, darunter „weitere 100 anzeigen“ (bis `TABLE_LIMIT`, Rest
per CSV-Hinweis wie bisher). Alternativ/zusätzlich ab 1600 px: Tabelle in einem Scroll-Container
`max-height: min(70vh, 900px); overflow: auto` mit `thead th { position: sticky; top: 0; background: var(--surface) }`.
Die Zahl der angezeigten Zeilen merkt sich nicht (immer 25 beim Laden).
**Test:** Mit 400 Readings ist die Karte < 1 200 px hoch, „weitere anzeigen“ lädt nach, Live-Readings erscheinen oben.

### UI2-B03 · P3 · Diagramm: kurze Datenlage wird im 24-h-Fenster auf wenige Pixel gestaucht, kein Zoom
**Ort:** `index.html:793-796`
**Problem:** Das Zeitfenster ist immer „jetzt − Zeitraum“. Nach einem Sud-Start oder Gerätewechsel liegen alle Werte
am rechten Rand, der Rest des Diagramms ist leer. „Zeitraum aus Diagramm“ übernimmt nur das ganze Fenster.
**Screenshots:** `data-1920-light.png`, `data-1366-light.png`, `i-390-light-chart.png` (ein senkrechter Strich ganz rechts).
**Lösungsvorschlag:** (1) Wenn die Daten weniger als 20 % des Fensters belegen, `t0 = erster Punkt − 5 %` und im
Kartenkopf ein kleiner Hinweis „gezoomt auf Daten · ganzes Fenster“ (Button). (2) Ziehen mit der Maus (ohne Touch)
markiert einen Bereich → zoomt und füllt optional „von/bis“ der Auswahl; Doppelklick setzt zurück.
**Test:** Frischer Sud mit 10 min Daten bei „24 h“: Linie füllt die Breite, Hinweis sichtbar.

### UI2-B04 · P3 · Gravity: doppelte Reihen bei „Wert der iSpindel“, keine °P-Anzeige
**Ort:** `index.html:403-410` (`METRICS`), `:247-254`, Tabelle `:274-275`
**Problem:** Im Modus „Wert der iSpindel“ sind „Gravity korr.“ und „Gravity iSpindel“ identisch (Button, Tabellenspalte,
Tooltip doppelt). Wer an Grainfather °Plato sendet, sieht im Dashboard trotzdem nur SG.
**Lösungsvorschlag:** Im Modus „device“ (und wenn `gravity_corr === gravity`) nur eine Reihe „Gravity“ anzeigen.
Anzeige-Einheit folgt `grainfather_unit` (°P mit 1 Nachkommastelle), im Tooltip der jeweils andere Wert in Klammern.
**Test:** Modus „Wert der iSpindel“ + SG: ein Gravity-Button, eine Spalte. Einheit °P: Diagramm-Achse in °P.

### UI2-B05 · P3 · Diagramm-Tooltip auf Touch nur beim Ziehen sichtbar [verifizieren]
**Ort:** `index.html:1428-1430`, `:875-907`
**Problem:** Ein Tippen löst kein `pointermove` aus; beim Loslassen feuert `pointerleave` und blendet den Tooltip aus.
Auf dem Handy lässt sich ein Wert praktisch nicht ablesen. (Synthetische Events im headless Chrome sind dafür nicht
aussagekräftig, daher nicht im Bild bestätigt.)
**Lösungsvorschlag:** `pointerdown` ebenfalls an `onChartMove` binden; bei `ev.pointerType === "touch"` `pointerleave`
ignorieren und den Tooltip erst bei einem Tipp außerhalb des Diagramms bzw. nach 4 s ausblenden.
**Test:** Echtes Handy oder DevTools-Touch: Tippen auf das Diagramm zeigt den Tooltip und er bleibt stehen.

---

## C – Barrierefreiheit & Mobil

### UI2-C01 · P2 · Messgrößen-Umschalter sprengt 390 px: ganze Seite scrollt horizontal
**Ort:** `index.html:81` (`.seg { display: inline-flex }` ohne Umbruch), `:247-254`
**Problem:** Die sechs Buttons „RSSI · Gravity korr. · Gravity iSpindel · Temperatur · Winkel · Batterie“ sind ~490 px
breit, verfügbar sind ~328 px. Gemessen `scrollWidth 438` bei `vw 390` (light und dark, leer und mit Daten): Die ganze
Seite lässt sich seitlich verschieben, „Batterie“ ragt aus der Karte.
**Screenshots:** `empty-390-light-full.png` (Umschalter ragt rechts aus der Karte), `data-measure.json`.
**Lösungsvorschlag:** Für `#metric` unter 600 px eine horizontal scrollbare Chip-Leiste statt Umbruch:
```css
@media (max-width: 600px) {
  #metric { max-width: 100%; overflow-x: auto; scrollbar-width: none; }
  #metric button { white-space: nowrap; }
}
```
oder kürzere Beschriftungen („SG korr.“, „SG iSp.“, „Temp.“, „Akku“) plus `flex-wrap: wrap` mit eigener Rahmenlogik.
Zusätzlich global als Sicherheitsnetz `main { overflow-x: clip; }` erst **nach** dem Fix (sonst verdeckt es Fehler).
**Test:** `shoot.mjs`: `scrollWidth == 390` bei allen 390-px-Läufen, alle Messgrößen erreichbar.

### UI2-C02 · P2 · Tabellen auf dem Handy: nur 2 Spalten sichtbar, Detailzeile abgeschnitten, Sud-Aktionen außerhalb
**Ort:** `index.html:167-178`, `:909-930`, `:1164-1180`
**Problem:** Gemessen bei 390 px: Datentabelle 929 px breit, Sud-Tabelle 649 px. Sichtbar sind nur „Zeit“ und „Gerät“,
RSSI/Gravity/Temp. erst nach seitlichem Wischen. Die aufgeklappte Detailzeile (`minmax(280px,1fr)`) ist breiter als der
Bildschirm, „An Grainfather“ ist abgeschnitten. In der Sud-Tabelle liegen „anzeigen / archivieren / ⋯“ außerhalb des
Bildschirms, die Zeilen sind 90–117 px hoch.
**Screenshots:** `i-390-light-table-detail.png`, `i-390-light-sude.png`, `i-390-dark-sude.png`
**Lösungsvorschlag:** Unter 600 px Tabellen als Listen darstellen (CSS-only möglich):
```css
@media (max-width: 600px) {
  #rows tr.row { display: grid; grid-template-columns: 1fr auto; gap: 2px 8px; padding: 8px 0; }
  #rows td { border: 0; padding: 0; }
  #rows td.opt { display: none; }          /* Gravity iSpindel, Intervall, Batterie */
  .detail-grid { grid-template-columns: minmax(0, 1fr); }
  #batchRows tr { display: grid; grid-template-columns: 1fr auto; }
}
```
Zeile 1: Zeit (Link) · RSSI-Badge; Zeile 2: SG korr. · Temp. · Grainfather-Status. Optionale Spalten im HTML mit
Klasse `opt` markieren; `thead` mobil ausblenden. Sud-Liste: Name + Status oben, Zeitraum/Anzahl darunter, Aktionen
in einer Zeile (`anzeigen`, `⋯`).
**Test:** 390 px: keine horizontale Scrollleiste in den Tabellen, Detailzeile vollständig lesbar, Sud-Aktionen ohne Wischen erreichbar.

### UI2-C03 · P2 · Touch-Ziele unter 24 px
**Ort:** `index.html:102-105` (Switch 30×18), `:144` (`.actions button`), `:146` (`.menu summary`, 22 px), `:323`/`:325` (Kalibrier-Felder 21 px), Checkboxen (13×13), `:173` (`button.link` 20 px)
**Problem:** Gemessen (`measure.json`, `small`): `gfOn 30x18`, `calTilt/calValue 100x21`, `selDevice`/`assignArchive 13x13`,
Zeit-Links in der Tabelle `94x20`, `.actions`-Buttons der Sud-Tabelle ~21 px. WCAG 2.5.8 verlangt ≥ 24 px, für Daumen sind
~44 px üblich. Die Checkboxen haben ein Label (größere Fläche), die Sud-Aktionen und Kalibrier-Felder nicht.
**Lösungsvorschlag:**
```css
input[type=checkbox] { width: 18px; height: 18px; }
.actions button, .menu summary { min-height: 28px; padding: 4px 10px; }
.batch-row input, .formula input, .gf-ctl input[type=number] { min-height: 32px; }
@media (pointer: coarse) {
  button, select, .btn, .menu summary, input:not([type=checkbox]) { min-height: 44px; }
  .switch input { width: 44px; height: 26px; } .switch input::after { width: 22px; height: 22px; }
  .switch input:checked::after { left: 20px; }
}
```
**Test:** `measure.json`: `small` enthält keine Bedienelemente mehr (Tabellen-Links ausgenommen, wenn die ganze Zeile klickbar bleibt).

### UI2-C04 · P2 · iOS zoomt beim Fokus in Eingabefelder (Schrift < 16 px) [verifizieren]
**Ort:** `index.html:64` (Basis 14 px), `:109` (Formel 13 px), `:130`, `:140`
**Problem:** Gemessen: `#newBatchName` hat `font-size: 13px`. iOS Safari zoomt bei Feldern unter 16 px beim Antippen
hinein und bleibt gezoomt; das Layout ist danach seitlich verschoben. (Nur auf echtem iPhone prüfbar.)
**Lösungsvorschlag:** `@media (max-width: 600px) { input, select, textarea { font-size: 16px; } }` (die Formel-Monospace
darf dort 15–16 px haben).
**Test:** iPhone: Antippen von „Name, z. B. IPA #3“ zoomt nicht. Chrome-Emulation: computed `font-size` = 16px.

### UI2-C05 · P3 · Dark-Mode: rote Texte und Light-Mode: orange Icons unter Kontrast-Soll
**Ort:** `index.html:9-57`, `:141-142`, `:137`, `:641`
**Gemessen:**

| Farbe | auf | Kontrast | Soll |
|---|---|---|---|
| `--critical` #d03b3b (Text „Auswahl löschen…“, „auflösen“, `.field-err`) | Dark `--surface` #1a1a19 | 3,62 | 4,5 |
| `--surface` auf `--critical` (scharfer Lösch-Button) | Dark | 3,62 | 4,5 |
| `--serious` #ec835a (Icon „9 verpasst in 3 Lücken“, Band) | Light `--surface` | 2,57 | 3,0 |

**Screenshot:** `i-1920-dark-sude-delete.png` (rote Texte im Dark-Mode).
**Lösungsvorschlag:** Im Dark-Theme `--critical: #ef6b6b` (5,8:1 auf Surface, 6,3:1 als Hintergrund für #111110-Text;
für `button.danger[data-armed]` im Dark `color: var(--bg)`). Light: Icon-Variante `--serious-ink: #c4562c` (4,3:1) für
`statusBadge`, `--serious` bleibt für Flächen.
**Test:** Kontrastskript für alle Paare ≥ Soll, Sichtprüfung `i-1920-dark-sude-delete.png` neu.

---

## D – Design & Übersichtlichkeit

### UI2-D01 · P2 · Breite Bildschirme: 1200-px-Spalte lässt bei 1920/2560 px 37–53 % leer
**Ort:** `index.html:66` (`main { max-width: 1200px }`), `:153` (`#chart { height: 320px }`), Seitenreihenfolge `:209-393`
**Problem:** Gemessen: Inhalt immer 1 200 px breit. Bei 1920 px bleiben links/rechts je 360 px leer, bei 2560 px je
680 px (53 % der Breite). Das Diagramm ist fest 320 px hoch, auch auf 1440 px Bildhöhe. Alles steht in einer Spalte,
die Einstellungen (Gravity, Sude) liegen unter der 10 000-px-Tabelle (B02), obwohl rechts Platz wäre.
**Screenshots:** `data-1920-light.png`, `data-1920-dark.png`, `data-2560-light.png`, `data-2560-dark.png`, `empty-1920-dark.png`
**Lösungsvorschlag:** Zweispaltiges Raster ab 1600 px, Hauptspalte für Monitoring, Seitenspalte für Steuerung.
HTML: Kacheln bleiben oben über die volle Breite; darunter `<div class="layout"><div class="col-main">` (Diagramm,
Tabelle) `</div><aside class="col-side">` (Grainfather-Steuerung aus D02, Gravity, Sude) `</aside></div>`.
```css
main { max-width: 2400px; padding: 20px clamp(16px, 2.5vw, 48px) 48px; }
.layout { display: block; }
@media (min-width: 1600px) {
  .layout { display: grid; grid-template-columns: minmax(0, 1fr) clamp(420px, 28vw, 640px); gap: 16px; align-items: start; }
  .col-side { position: sticky; top: 16px; max-height: calc(100vh - 32px); overflow: auto; }
  #chart { height: clamp(320px, 38vh, 560px); }
  .tiles { grid-template-columns: repeat(5, minmax(0, 1fr)); }
}
@media (min-width: 2200px) {
  .layout { grid-template-columns: minmax(0, 1fr) 640px; }
}
.formula-help, .calib p, .card-head .hint { max-width: 75ch; }   /* readable line length */
```
Die Tabelle bekommt in der Hauptspalte den Scroll-Container aus B02, damit Diagramm und neueste Werte gemeinsam
sichtbar sind. Unter 1600 px bleibt das heutige einspaltige Layout (Reihenfolge: Kacheln → Diagramm → Tabelle → Grainfather/Gravity → Sude).
**Test:** `shoot.mjs`: bei 1920 und 2560 `mainWidth` ≥ 1 800 bzw. ≥ 2 300, Seitenspalte sichtbar ohne Scrollen, Diagramm
≥ 400 px hoch, keine Textzeile > 75ch; bei 1366 unverändert einspaltig, bei 390 keine Änderung.

### UI2-D02 · P2 · Kachelreihe: Grainfather-Kachel überladen und läuft über, aktuelle Messwerte fehlen
**Ort:** `index.html:89-97`, `:209-242`, `:651-707`
**Problem:**
- Die Grainfather-Kachel enthält Status, Erklärsatz, Schalter, Intervallfeld, Dauer, Warn-Badge und „Jetzt senden“.
  Sie ist 255 px hoch und streckt alle anderen Kacheln mit (viel Leerraum darunter). Das Warn-Badge
  „Grainfather verwirft evtl. Daten unter 15 min“ ist `white-space: nowrap` und ragt 63 px aus der Kachel (gemessen bei 1366–2560 px).
- Drei von vier Monitoring-Kacheln drehen sich um RSSI. Was beim Gären interessiert – aktuelle Gravity (SG/°P),
  Temperatur, Akku – steht nur in Tabelle oder Diagramm.
- `.tile .value` von „Grainfather“ ist per Inline-Style 20 px, enthält aber ein 13-px-Badge: uneinheitlich.

**Screenshots:** `i-2560-light-tiles.png`, `data-1366-light.png`, `data-1920-light.png`, `empty-1920-dark.png`
**Lösungsvorschlag:**
- Kacheln neu: **Messwert** (SG korr. groß, darunter °P · Temp. · Akku mit Badge „Akku schwach“ unter 3,5 V),
  **Empfang** (vor X, nächste fällig/überfällig, RSSI aktuell mit Band), **Funk** (Empfangsquote groß, darunter
  RSSI min/Ø/max), **Grainfather** (nur Status + „letzte Sendung vor X · nächste in Y“).
- Schalter, Intervall, Dauer/Warnung und „Jetzt senden“ in die bisherige Karte „Gravity an Grainfather“, umbenannt in
  **„Grainfather“** (Abschnitte „Weiterleitung“ und „Gravity“). In der Kachel ein Link „Einstellungen“, der die Karte aufklappt.
- `.tiles { align-items: start; }`, `.status` nur für kurze Badges `nowrap`; Meldungs-Badges mit Klasse `.status.wrap { white-space: normal; }`.
- Inline-`style="font-size:20px"` entfernen, Kachelwerte einheitlich.

**Test:** `measure.json`: `spill` leer bei allen Breiten; Kacheln bei 1920 px ≤ 130 px hoch; Messwert-Kachel zeigt die
Werte der obersten Tabellenzeile (mit A04: letzte nicht-leere Werte).

### UI2-D03 · P2 · Handy: Diagramm erst nach 1 070 px, Kopf und Kacheln zu hoch
**Ort:** `index.html:67`, `:75`, `:89-95`
**Problem:** Gemessen bei 390×844: Kopf 155 px (Titel, zwei Selects untereinander, Zeitraum), fünf Kacheln je volle
Breite = 714 px, das Diagramm beginnt bei y = 1 069 – also nicht auf dem ersten Bildschirm. Die Kacheln sind halb leer
(großer Wert, eine Zeile Text).
**Screenshots:** `data-390-light.png`, `data-390-dark.png`, `empty-390-light-full.png`
**Lösungsvorschlag:**
```css
@media (max-width: 600px) {
  main { padding: 12px 12px 40px; }
  .controls { width: 100%; display: grid; grid-template-columns: 1fr 1fr; }
  .controls #range { grid-column: 1 / -1; }  .controls #range button { flex: 1; }
  .tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
  .tile { padding: 10px; } .tile .value { font-size: 22px; white-space: normal; }
  .tile.wide { grid-column: 1 / -1; }          /* Grainfather-Status */
  #chart { height: 240px; }
}
```
CSV wandert in den Tabellenkopf (D05), damit der Kopf zwei Zeilen hat.
**Test:** 390×844: Kacheln in 2 Spalten, Diagramm beginnt oberhalb von y = 700, `scrollWidth == 390`.

### UI2-D04 · P3 · „Sude & Archiv“ zeigt alle Werkzeuge gleichzeitig
**Ort:** `index.html:340-393`
**Problem:** Laufender Sud, neuer Sud, Zeitraum-Auswahl (von/bis, zwei Buttons, Checkbox, Info), Zuordnen-Formular,
Lösch-Box und Tabelle stehen immer offen untereinander – auf dem Handy ~1 000 px, auf dem Desktop 400 px mit fünf
Zeilen Formularen vor der eigentlichen Liste. Häufig gebraucht wird nur „Sud starten“ und die Liste; Zeiträume
zuordnen/löschen ist selten und riskant.
**Screenshots:** `i-390-light-sude.png`, `i-1920-dark-sude-delete.png`
**Lösungsvorschlag:** Reihenfolge: Kopf mit „Laufender Sud: <Select>“ und Button „Neuer Sud…“ (öffnet Inline-Feld),
dann die Sud-Liste, darunter ein eingeklapptes `<details class="tools">` „Daten zuordnen oder löschen“ mit der
Zeitraum-Auswahl, Zuordnen und Löschen (Zustand nicht merken, immer eingeklappt). Hinweis „archivierte Sude: in
‚Aktuell‘ ausgeblendet“ als Tooltip am Status „archiviert“.
**Test:** Sude-Karte bei 1920 px ≤ 250 px hoch (3 Sude, Werkzeuge eingeklappt), alle Funktionen per Tastatur erreichbar.

### UI2-D05 · P3 · Kopfzeile und Seitenrahmen: Sprungmarken, CSV-Platz, `theme-color`, Status im Tab-Titel
**Ort:** `index.html:4-7`, `:190-207`
**Problem/Vorschlag (Feinschliff, einzeln umsetzbar):**
- CSV-Export steht zwischen den Filtern, gehört zur Tabelle → als Link in den Kopf von „Empfangene Daten“.
- Auf Mobil fehlen Sprungmarken: kleine Navigationszeile „Diagramm · Daten · Grainfather · Sude“ (Anker) unter dem Kopf,
  nur < 1600 px (darüber übernimmt die Seitenspalte aus D01).
- `<meta name="theme-color" content="#f4f4f2" media="(prefers-color-scheme: light)">` und `#111110` für Dark, damit die
  Browserleiste auf dem Handy zum Theme passt.
- `document.title` mit Status, z. B. „⚠ überfällig · iSpindel Relay“ bzw. „1,0224 · iSpindel Relay“ – hilft bei angepinnten Tabs.

**Screenshots:** `i-390-light-header.png`, `data-1920-light.png`
**Test:** Sichtprüfung 390/1920, Tab-Titel ändert sich bei „überfällig“.

---

## Abschluss-Checkliste pro Befund

- [ ] Vorher-Shot vorhanden (Runde 1), Fix umgesetzt, Nachher-Shots mit `shoot.mjs`/`interact.mjs` nach `shots\round2\`
- [ ] Light **und** Dark, Breiten 390, 1366, 1920, 2560
- [ ] `measure.json`: `scrollWidth == vw`, `spill` leer, keine Bedienelemente in `small`, `consoleErrors` leer
- [ ] `pytest` grün, `node --check` auf den Script-Block
- [ ] README angepasst, falls sichtbares Verhalten geändert
- [ ] Am Ende: Chrome (CDP-Instanz), Testserver und Fake-Devices beendet
