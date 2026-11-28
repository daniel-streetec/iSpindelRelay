# iSpindel Relay – Hinweise für Agenten

FastAPI-Dienst, der iSpindel-POSTs loggt (SQLite), ein Live-Dashboard ausliefert und an Grainfather weiterleitet.
Überblick, Konfiguration und Deployment stehen in `README.md`, Aufbau und Datenfluss in `docs/architecture.md`.
Diese Datei beschreibt, wie man hier arbeitet und testet.

## Aufbau

| Pfad | Inhalt |
|---|---|
| `app/main.py` | FastAPI-App (`create_app` als Factory), alle Endpunkte, SSE-Broker |
| `app/db.py` | SQLite-Zugriff (Readings, Sude, Settings) |
| `app/gravity.py` | Formel-Parser (`compile_formula`), Kalibrier-Fit, SG/Plato |
| `app/forwarder.py` | Weiterleitung an Grainfather |
| `app/config.py` | Umgebungsvariablen (liest **keine** `.env`, nur echte Env-Variablen) |
| `app/static/index.html` | gesamte UI: eine Datei, Vanilla JS + SVG, kein Build-Schritt; Script in markierte Abschnitte gegliedert |
| `scripts/fake_ispindel.py` | simulierte iSpindel (siehe unten) |
| `tests/test_app.py` | Backend-Tests (pytest, `TestClient`) |
| `docs/architecture.md` | Komponenten, Datenfluss, DB-Schema, UI-Struktur |
| `docs/ui-review*.md` | abgearbeitete Review-Arbeitslisten (Historie, nicht mehr aktuell zu halten) |

## Regeln

- **Nie gegen die Produktivinstanz `192.168.10.2:8080` testen.** Dort wird echt an Grainfather gesendet, und Löschen
  ist endgültig. Das gilt auch für `--url` des Fake-Device.
- Für Tests **nicht** die VS-Code-Launch-Konfiguration verwenden: Sie lädt `.env`, und dort kann die echte
  `GRAINFATHER_URL` stehen. Stattdessen den Testserver unten starten (eigene DB, unerreichbares Grainfather-Ziel).
- `pytest` muss nach jeder Änderung grün sein.
- Code-Stil: UI bleibt eine Datei ohne Build-Schritt und ohne Frameworks. UI-Texte auf Deutsch, Code-Kommentare auf
  Englisch. Kommentardichte und Benennung wie im umgebenden Code.
- Neue Dev-Dependencies (z. B. Playwright) nur nach Rückfrage beim User.
- Neuen JS-Code in den passenden Abschnitt von `index.html` einsortieren; keine Review-IDs in Code-Kommentaren
  (die gehören in die Commit-Message).
- README anpassen, wenn sich sichtbares Verhalten ändert, `docs/architecture.md`, wenn sich Aufbau oder Datenfluss ändern.

## Testumgebung

Das Venv liegt in `.venv` (`.\.venv\Scripts\pip install -r requirements-dev.txt`, falls es fehlt).
Testserver und Fake-Device laufen dauerhaft, also als Hintergrundprozess starten und am Ende wieder beenden.

**Testserver** (Port 8091, Wegwerf-DB, Grainfather-Ziel nicht erreichbar → erzeugt Fehler-Status, sendet nichts nach außen):

```bash
# Bash (Git Bash) – Datenbank im Scratchpad bzw. Temp-Ordner, vorher löschen für einen frischen Start
DB_PATH="$TEMP/review.db" GRAINFATHER_URL=http://127.0.0.1:9/iot/test/ispindel FORWARD_MIN_INTERVAL=30 \
  .venv/Scripts/python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8091
```

```powershell
# PowerShell
$env:DB_PATH = "$env:TEMP\review.db"
$env:GRAINFATHER_URL = "http://127.0.0.1:9/iot/test/ispindel"
$env:FORWARD_MIN_INTERVAL = "30"
.\.venv\Scripts\python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8091
```

Bereit, sobald `curl -s localhost:8091/healthz` `{"status":"ok"}` liefert.

**Tests:** `.venv/Scripts/python -m pytest -q`

## Fake-Device (`scripts/fake_ispindel.py`)

Schickt im festen Takt erfundene iSpindel-JSONs per POST: RSSI um −70 dBm mit Rauschen und gelegentlichen
Einbrüchen, Gravity sinkt langsam ab 1,050, Winkel passend dazu, Temperatur um 19,5 °C (`temp_units: "C"`),
Batterie fällt langsam. Nur Standardbibliothek.

| Option | Default | Bedeutung |
|---|---|---|
| `--url` | `http://127.0.0.1:8080/ispindel` | Ziel. Für den Testserver **immer** `http://127.0.0.1:8091/ispindel` |
| `--name` | `iSpindel-Test` | Gerätename |
| `--interval` | `10` | Sekunden zwischen Sendungen |
| `--count` | `0` | nach N Sendungen aufhören (`0` = endlos) |
| `--drop` | `0` | Wahrscheinlichkeit, eine Sendung auszulassen (erzeugt Lücken) |

Szenarien:

```bash
F="--url http://127.0.0.1:8091/ispindel"
.venv/Scripts/python scripts/fake_ispindel.py $F --interval 1 --count 40 --drop 0.15   # Lücken im Diagramm
.venv/Scripts/python scripts/fake_ispindel.py $F --interval 0.05 --count 350           # > 300 Tabellenzeilen
.venv/Scripts/python scripts/fake_ispindel.py $F --interval 5                          # Dauerbetrieb, Live-Updates
.venv/Scripts/python scripts/fake_ispindel.py $F --interval 5 --name iSpindel-B        # zweites Gerät, parallel
```

Stolpersteine:
- Das Skript meldet `interval` gerundet. Unter 1 s ist das `0`, dann gibt es **keine Lückenerkennung**.
  Für Lücken-Tests mindestens `--interval 1` nehmen.
- Fällt der Server weg (Reconnect-Tests), bricht das Fake-Device mit einem Verbindungsfehler ab und muss neu
  gestartet werden.
- Einzelner Datensatz mit fehlenden Feldern:
  `curl -XPOST localhost:8091/ispindel -d '{"name":"iSpindel-Test","angle":30}'`

## UI prüfen

- **Schlank halten:** pro Änderung ein gezielter Screenshot bzw. eine Messung der betroffenen Stelle; die volle Matrix
  (Breiten × Light/Dark) nur einmal am Ende einer Arbeitsliste.
- **Browser:** Die Chrome-Erweiterung (claude-in-chrome) erreicht den lokalen Testserver in dieser Umgebung
  **nicht** (Stand 2026-11-28: Navigation zu `127.0.0.1:8091`/`localhost:8091` endet auf einer Fehlerseite, beim
  Server kommt kein Request an). Nicht lange debuggen: Wenn es nach 1–2 Versuchen nicht geht, die UI-Prüfung als
  „nicht im Browser verifiziert“ melden und den User bitten, die Test-Schritte selbst durchzugehen.
- **Headless-Chrome (funktioniert):** `"C:\Program Files\Google\Chrome\Application\chrome.exe" --headless=new`
  mit `--screenshot` oder `--remote-debugging-port=9222` plus kleinem Node-Skript (Node hat eingebautes WebSocket)
  für das Chrome DevTools Protocol: Viewport setzen, klicken, Konsolenfehler lesen, Screenshots. Keine neue
  Abhängigkeit nötig. Tabs schließen, sonst hängt das Limit von 6 Verbindungen pro Host (SSE) neue Requests auf.
- **Ohne Browser:**
  - JS-Syntax: den `<script>`-Block aus `app/static/index.html` in eine Datei im Scratchpad extrahieren und
    `node --check` darauf laufen lassen.
  - Datenstand per API gegenprüfen (was das Dashboard zeigen müsste): `GET /api/config`, `/api/devices`,
    `/api/batches`, `/api/readings?hours=24&view=active&device=…`, `POST /api/selection/count`.
  - Server-Log beobachten (Readings, Weiterleitungen, Settings-Änderungen).
- **Was im Browser zu prüfen ist** (wenn möglich): keine Konsolenfehler, Light und Dark
  (`document.documentElement.dataset.theme = "dark"`), Breiten 390 px (Handy), 1920 px und 2560 px (Desktop-Hauptziele,
  breite Bildschirme sinnvoll nutzen, kein verschwendeter Rand) sowie 1366 px nur als Gegenprobe für kleine Laptops.
- UI-Tests als Code gibt es noch nicht. Playwright (`pytest-playwright`) wäre der naheliegende Weg, aber nur nach
  Rückfrage beim User.

## Workflow für Review-Arbeitslisten (`docs/*.md`)

1. Liste lesen. Befunde mit **[verifizieren]** zuerst reproduzieren (bzw. melden, dass es ohne Browser nicht ging).
2. Pro Befund oder eng zusammenhängender Gruppe: Fix umsetzen, `pytest` laufen lassen, JS-Syntax prüfen,
   README bei sichtbaren Änderungen anpassen.
3. Ein Commit pro Befund/Gruppe. Die IDs stehen am Anfang der Commit-Message, z. B.
   `UI-A02, UI-A03: Live updates patch cells instead of re-rendering`. Body auf Englisch: was und warum.
4. Am Ende: Testserver und Fake-Device beenden, Browser-Tabs schließen.
5. Bericht an den User: Was ist umgesetzt, was ist wie verifiziert (pytest, Syntax, API, Browser), was nicht.
   Abweichungen vom Lösungsvorschlag und zusätzliche Änderungen ausdrücklich nennen.
