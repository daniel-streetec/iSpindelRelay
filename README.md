# iSpindel Relay

Kleiner Relay-Dienst für die iSpindel:

- **empfängt** die HTTP-Posts der iSpindel und **loggt** jeden Datensatz (SQLite),
- zeigt den **Gärverlauf** (Gravity, Trend, Stammwürze, Vergärungsgrad, geschätzter Alkohol), **RSSI**, Temperatur, Winkel und Batterie
  live im Browser, inkl. Erkennung ausgebliebener Sendungen (Lücken),
- **leitet** den Datensatz an **Grainfather** weiter, mit **Master-Switch** und **Drosselung** („max. alle X
  Sekunden“), und protokolliert die Antwort,
- reicht die Gravity der iSpindel durch **oder** rechnet sie mit einer **eigenen Formel** aus dem Winkel (im Dashboard
  umschaltbar, ohne die iSpindel neu zu konfigurieren), optional mit **Kalibrierhilfe**,
- ordnet Messwerte **Suden** zu, **archiviert** und **löscht** historische Daten.

```
iSpindel ──HTTP POST──▶ iSpindel Relay ──(gedrosselt)──▶ Grainfather
                            │
                            └── SQLite-Log + Dashboard (http://<server>:8080)
```

Wie es intern aufgebaut ist, steht in [docs/architecture.md](docs/architecture.md).

## Installation

### Deployment mit Portainer (Ubuntu-Host)

**Variante A – Stack aus Git-Repository (empfohlen)**

1. Repo auf GitHub/Gitea/… pushen.
2. Portainer → *Stacks* → *Add stack* → *Repository*, Repo-URL eintragen, Compose path `docker-compose.yml`.
3. Unter *Environment variables* `GRAINFATHER_URL` setzen (optional weitere, siehe [Konfiguration](#konfiguration)).
4. *Deploy the stack*. Portainer baut das Image auf dem Host. Für Updates *Pull and redeploy* verwenden: Das Image
   wird dabei immer neu gebaut (`pull_policy: build`), nie aus einer Registry geholt.

**Variante B – ohne Git-Remote**

```bash
# auf dem Ubuntu-Host, im Projektordner (z. B. per scp kopiert)
docker build -t ispindel-relay:latest .
```

Danach in Portainer einen Stack per *Web editor* anlegen, den Inhalt von `docker-compose.yml` einfügen und die Zeilen
`build: .` und `pull_policy: build` entfernen. Das lokal gebaute Image `ispindel-relay:latest` wird dann verwendet.

Die Daten liegen im Volume `ispindel-data` und überleben damit Updates.

### iSpindel einrichten

Im Konfigurationsportal der iSpindel:

- **Service Type:** HTTP
- **Server Address:** IP des Docker-Hosts
- **Server Port:** `8080` (bzw. `HOST_PORT`)
- **Server URL:** `/ispindel` (der Pfad ist egal, jeder POST wird angenommen, außer auf `/api/…`)

Solange noch keine iSpindel gesendet hat, zeigt das Dashboard genau diese Werte (mit der Adresse und dem Port, unter
denen es gerade aufgerufen wird) und schaltet beim ersten Messwert von selbst um.

Die Grainfather-URL steht im Grainfather-Account unter den *Fermentation Devices* beim iSpindel-Gerät (Server
`community.grainfather.com`, Port 80, Pfad `/iot/<id>/ispindel`).

## Konfiguration

Umgebungsvariablen (lokal ohne Docker werden sie **nicht** aus `.env` gelesen, nur VS Code und docker compose tun das):

| Variable | Default | Bedeutung |
|---|---|---|
| `GRAINFATHER_URL` | *(leer)* | Komplette Grainfather-URL, z. B. `http://community.grainfather.com/iot/<deine-id>/ispindel`. Leer = nur loggen. |
| `FORWARD_ENABLED` | `true` | Startwert des Master-Switch |
| `FORWARD_MIN_INTERVAL` | `900` | Startwert: höchstens alle X Sekunden an Grainfather senden (`0` = jede Sendung) |
| `GRAVITY_FORMULA` | *(leer)* | Startwert: eigene Formel Winkel → SG, z. B. `0.959105+0.00160272*tilt+0.0000017256799*tilt^2`. Gesetzt = Modus „eigene Formel“ |
| `GRAINFATHER_UNIT` | `SG` | Startwert: `SG` oder `P` (°Plato), siehe unten |
| `FORWARD_TIMEOUT` | `10` | Timeout der Weiterleitung in Sekunden |
| `RETENTION_DAYS` | `0` | Messwerte ohne Sud löschen, die älter als X Tage sind (`0` = alles behalten) |
| `DB_PATH` | `data/ispindel.db` (Container: `/data/ispindel.db`) | Pfad zur SQLite-Datei |
| `HOST_PORT` | `8080` | nur docker compose: Port auf dem Host |

Master-Switch, Intervall, Gravity-Quelle, Formel und Einheit lassen sich **im Dashboard live ändern**. Der geänderte
Wert wird in der Datenbank gespeichert und gilt auch nach einem Neustart; die Umgebungsvariablen sind nur die
Startwerte für eine frische Datenbank.

## Weiterleitung an Grainfather

- Jeder Datensatz wird geloggt. Weitergeleitet wird nur, wenn der Master-Switch an ist und seit dem letzten
  *Sendeversuch* (auch einem fehlgeschlagenen oder manuellen) mindestens das eingestellte Intervall vergangen ist.
  Alle anderen erscheinen als „übersprungen“ mit Grund.
- Datensätze ohne Gerätenamen (kein JSON, Portscanner, falsch eingerichtetes Gerät) werden nur geloggt: kein Sud,
  keine Weiterleitung, damit sie weder einen Sud verfälschen noch die Drosselung verbrauchen.
- **Jetzt senden** schickt den letzten Datensatz des gewählten Geräts sofort, mit aktueller Formel und Einheit,
  unabhängig von Schalter und Drosselung (zählt aber als Sendung). Liegt die letzte Sendung unter 15 min zurück, wird
  nachgefragt, weil Grainfather häufigere Daten verwerfen kann.

**Tipp:** Zum Testen mit kurzem iSpindel-Intervall den Master-Switch ausschalten oder das Intervall hochsetzen.

### Gravity und Einheit

Grainfather interpretiert das Feld `gravity` als **°Plato**, außer der Gerätename endet auf **`,SG`**. Der Relay
erledigt das automatisch:

- **SG** (Standard): `gravity` wird als SG (4 Nachkommastellen) gesendet und `,SG` an den Namen angehängt
  (`iSpindel000` → `iSpindel000,SG`). In der iSpindel muss dafür nichts umbenannt werden.
- **°Plato**: Der SG-Wert wird nach Plato umgerechnet, der Name bleibt ohne `,SG`.

Woher die Gravity kommt, ist ein Schalter im Dashboard:

- **Wert der iSpindel**: wird durchgereicht (nur Einheit bzw. `,SG` werden angepasst).
- **Eigene Formel**: Der Relay rechnet die Gravity selbst aus dem Winkel, die Formel in der iSpindel spielt dann keine
  Rolle mehr. Syntax wie in der iSpindel: Zahlen, `tilt`, `temp`, `+ - * / ^` und Klammern; die Formel muss SG
  liefern. Ohne Winkel im Datensatz oder bei einem Rechenfehler wird der Wert der iSpindel verwendet.

Änderungen gelten ab dem nächsten Empfang, bereits geloggte Werte bleiben unverändert (siehe *Gravity neu berechnen*).
Geloggt werden beide Werte (`gravity` = iSpindel, roh; `gravity_corr` = verwendet) sowie der tatsächlich gesendete
JSON-Body.

**Temperaturausgleich @20 °C** (Schalter „Temperatur“ in der Grainfather-Karte, Standard an): Die Hydrometer-Kennlinie
bringt jeden Wert auf 20 °C (Standard-Hydrometer-Korrektur, Temperatur aus dem Datensatz). Eine andere Gärtemperatur
ändert die Gravity dadurch nicht. Der Ausgleich passiert genau einmal beim Empfang; `gravity_corr` ist dann „SG @20 °C“
und gilt überall gleich: Kachel, Diagramm, Tabelle, CSV, Grainfather, SW, Vergärungsgrad, Alkohol und Ausreißer-Suche.
Das gilt für die eigene Formel wie für den Wert der iSpindel (`gravity` bleibt roh gespeichert). Wo ein Wert
ausgeglichen ist, steht „@20 °C“ dabei, der Rohwert heißt „iSpindel, roh“. Ohne Temperatur im Datensatz bleibt der
Wert unkorrigiert. Ausgeschaltet bleiben alle Werte unkorrigiert; bestehende Datensätze folgen einem Umschalten erst
mit *Gravity neu berechnen*. Beim ersten Start einer neueren Version werden bestehende Werte einmalig auf @20 °C
gebracht (manuelle Korrekturen bleiben, wie eingegeben). Ob Grainfather selbst zusätzlich ausgleicht, ist nicht
dokumentiert; falls ja, den Schalter ausschalten.

**Kalibrieren (optional):** Referenzmessungen eintragen (Winkel + Hydrometer-/Refraktometer-Wert in SG oder °P, z. B.
Wasser = 1,000 SG; den Winkel gibt es per Klick auf eine Tabellenzeile). Angenommen werden 0,950–1,200 SG bzw.
0–40 °P, typische Verwechslungen (1050 statt 1,050, SG-Wert als °P) werden gemeldet. Der Relay berechnet daraus ein
Polynom 1. bis 3. Grades (kleinste Quadrate) und zeigt, wie gut es passt („passt auf ±0,0006 SG“). *Formel
übernehmen* setzt es nur ins Formelfeld; aktiv wird es erst mit *Speichern*. Die Punkte bleiben gespeichert.

**Temperatur beim Kalibrieren:** Der Referenzwert wird so eingetragen, wie er an der Spindel abgelesen wird (z. B.
4 °P bei 27 °C). Winkel und Temperatur kommen per *letzter Winkel* bzw. Button in der Datenzeile von der iSpindel
(leer = 20 °C); die Tabelle zeigt den Wert @20 °C (z. B. 4,3 °P). Weil Hydrometer und iSpindel in derselben Flüssigkeit
bei derselben Temperatur messen, wird die Formel auf den abgelesenen Wert gefittet; der Temperaturausgleich (s. o.)
macht daraus beim Empfang den Wert @20 °C. So stimmt die Kurve bei jeder Gärtemperatur.

## Dashboard

**Kacheln** (aktueller Stand des gewählten Geräts):

- **Gravity** in der Anzeige-Einheit, darunter die andere Einheit, Temperatur und Akku (Warnung unter 3,5 V). Der
  Umschalter **SG | °P** in der Kachel wählt die Einheit für das ganze Dashboard (Kachel, Diagramm, Tooltip,
  Tabelle). Sie wird auf dem Server gespeichert (gilt auf Handy und Desktop gleich, Standard SG) und ist unabhängig
  von der Einheit, die Grainfather bekommt. Dazu, ob die Gärung noch läuft: Änderung in 24 h bzw. „stabil seit …“
  (mindestens 24 h weniger als 0,001 SG Bewegung). Trend und „stabil“ beziehen sich auf den gewählten Zeitraum.
- Für den Sud des neuesten Messwerts: **SW** (Stammwürze), scheinbarer Vergärungsgrad und **≈ % vol** (geschätzter
  Alkohol). Alle Werte gelten @20 °C (Temperaturausgleich, siehe oben). SW ist je Sud wählbar (Klick auf „SW“ oder Sud-Menü „⋯“ → *Stammwürze …*):
  **automatisch** (Standard) = Median der Werte aus den ersten 2 h des Sudes – spätere Werte zählen nicht, weil
  CO₂-Bläschen und Kräusen die iSpindel zu Gärbeginn anheben; solange der Sud noch keine 2 h Daten hat, steht
  „vorläufig“ dabei. **manuell** = gemessener Wert (Refraktometer, Spindel), eingegeben in der Anzeige-Einheit
  (0,950–1,200 SG bzw. 0–40 °P). „Aktuell“ ist der neueste, mit einem gleitenden Median über 5 Messwerte geglättete
  Wert; Alkohol = 76,08 · (SW − SG) / (1,775 − SW) · SG / 0,794. In einer archivierten Sud-Ansicht: Werte am
  Sud-Ende.
- **Letzter Empfang**, wann der nächste fällig bzw. wie lange er überfällig ist, und **RSSI aktuell** (gut ≥ −67,
  ok ≥ −75, schwach ≥ −85, darunter kritisch). Beides gilt unabhängig vom Zeitraum; ein Datensatz mit fehlenden
  Feldern überschreibt nicht den zuletzt bekannten RSSI bzw. das Intervall.
- **Empfangsquote** im Zeitraum: empfangene vs. laut Intervall erwartete Sendungen, Lücken, RSSI Ø (min … max).
  Gewarnt wird unter 90 % oder bei einer Lücke über 1 h.
- **Grainfather**: Status der letzten Sendung und wann die nächste frühestens geht.

**Zeitraum**: „Sud“ (Standard, solange ein laufender Sud Messwerte hat) zeigt den laufenden Sud ab seinem ersten
Messwert, sonst 6 h, 24 h, 7 T, 30 T oder alles. Die **Ansicht** wählt „Aktuell“ (ohne archivierte Sude), „Alle
Daten“ oder einen einzelnen Sud.

**Diagramm** für Gravity, RSSI, Temperatur, Winkel und Batterie. Längere Ausfälle sind markiert, einzelne verpasste
Sendungen unterbrechen nur die Linie. Belegen die Daten weniger als 20 % des Zeitraums, zoomt es auf die Daten
(„ganzes Fenster“ hebt das auf). Mit der Maus lässt sich ein Bereich aufziehen, Doppelklick setzt zurück. Auf
Touch-Geräten zeigt ein Tippen den Wert. Im aufgezogenen Bereich löscht **Ausschnitt löschen (N Messpunkte)** alle
Datensätze dieses Zeitraums (Gerät und Ansicht wie angezeigt) nach einem zweiten Klick; hat sich die Anzahl
inzwischen geändert, lehnt der Server ab.

**Mehrere Kurven**: Die Schaltflächen über dem Diagramm sind Umschalter, mindestens eine bleibt an (Standard:
Gravity). Bis zu zwei Einheiten gleichzeitig: die zuerst gewählte links, die zweite rechts (beide Gravity-Werte
teilen sich eine Achse); eine dritte Einheit ist so lange gesperrt. Jede Kurve hat eine eigene Farbe, die
Achsenbeschriftung ist in der Farbe ihrer Kurve, der Tooltip zeigt alle gewählten Werte. Die Auswahl merkt sich der
Browser.

**geglättet** (Standard an, merkt sich der Browser): Jede Kurve wird als gleitender Median über 5 Messwerte (wie
beim aktuellen Wert der Kachel) in voller Farbe gezeichnet, die Rohdaten bleiben als dünne, blasse Linie darunter
sichtbar. Der Tooltip zeigt den Rohwert und daneben gedämpft den geglätteten. Aus = nur Rohdaten.

**Ausreißer finden** (rechts über dem Diagramm) prüft Gravity im gezeigten Bereich (Gerät, Ansicht, Zeitraum bzw.
Zoom) mit einem Hampel-Filter: Ein Wert ist auffällig, wenn er weiter als 3 MAD (mindestens
0,0015 SG) vom Median der 7 umliegenden Messwerte abweicht. Die Kandidaten sind im Diagramm rot umkreist und unter
dem Diagramm aufgelistet (Zeit, Wert, erwarteter Wert, Abweichung; Klick auf die Zeit zoomt hin). Je Kandidat oder
für alle: *ignorieren*, *korrigieren* (vorbelegt mit dem erwarteten Wert) oder *löschen*. Das Panel lässt sich
schließen.

**Markierungen** statt Löschen: Ein *ignorierter* Messpunkt bleibt gespeichert, zählt aber nicht für Linie,
Glättung, SW, Alkohol, Vergärungsgrad und Trend (die Empfangsquote zählt ihn weiter); im Diagramm ist er ein hohler,
blasser Punkt. Ein *korrigierter* zählt überall mit dem eingegebenen Wert, der gemessene bleibt gespeichert und steht
in der Detailzeile. Beides geht auch einzeln in der Detailzeile der Tabelle, dort auch *Markierung entfernen*. Was
schon an Grainfather gesendet wurde, ändert sich dadurch nicht.

**Tabelle**: die neuesten 25 Datensätze, „weitere 100 anzeigen“ lädt nach (bis 1 000, alles per **CSV-Export**).
Ein Klick auf eine Zeile zeigt Roh-JSON, gesendeten Body und Antwort von Grainfather, dazu *ignorieren*,
*korrigieren*, *Markierung entfernen* und **Messpunkt löschen** (zweiter Klick bestätigt). Markierte Zeilen tragen
„ignoriert“ bzw. „korrigiert“; der CSV-Export enthält `flag` und `gravity_corrected`. Übersprungene Sendungen erscheinen als „–“ (Grund im Tooltip). Gelöschte Messpunkte
fehlen sofort in Diagramm, Tabelle, Kacheln und Sud-Werten (auch SW), in allen offenen Dashboards; bereits an
Grainfather gesendete Werte bleiben dort erhalten.

**Grainfather** (aufklappbar): Statuszeile, Schalter „Automatisch weiterleiten“, Intervall, *Jetzt senden*, Details
(Ziel-URL, Erfolgsquote, letzte Antwort), Gravity-Quelle, Formel mit Live-Vorschau und Kalibrierung.

**Sude & Archiv**:

- **Laufender Sud**: Neue Messwerte werden ihm automatisch zugeordnet. *Neuer Sud…* legt einen an und setzt ihn
  als laufend.
- Die **Liste** zeigt je Sud Status, Zeitraum und Anzahl. *anzeigen* öffnet die Sud-Ansicht, das Menü **⋯** enthält
  *als laufenden Sud setzen*, *archivieren*/*wiederherstellen*, *umbenennen*, *auflösen* (Sud weg, Messwerte bleiben)
  und *mit Daten löschen*.
- **Daten zuordnen oder löschen**: Zeitraum (von/bis, optional nur das gewählte Gerät, innerhalb der aktuellen
  Ansicht) einem neuen oder bestehenden Sud zuordnen (optional gleich archivieren) oder löschen. Vor dem Löschen wird
  der genaue Umfang angezeigt; ohne Zeitgrenzen oder für alle Geräte muss die Anzahl eingetippt werden. Hat sich die
  Auswahl inzwischen geändert, lehnt der Server das Löschen ab.
- **Gravity neu berechnen**: Rechnet die Gravity der Auswahl mit der aktuellen Quelle (eigene Formel aus Winkel und
  Temperatur, oder Wert der iSpindel) und dem aktuellen Temperaturausgleich neu, z. B. nach einer neuen Kalibrierung für
  den laufenden Sud. Bei der eigenen Formel bleiben Datensätze ohne Winkel unverändert, ebenso Markierungen und
  Korrekturwerte. Was bereits an Grainfather gesendet wurde, ändert sich nicht.
- `RETENTION_DAYS` löscht nur Messwerte, die **keinem Sud** zugeordnet sind.

**Layout**: Ab 1600 px stehen Grainfather und Sude rechts neben Diagramm und Tabelle, ab 2200 px ist die Schrift eine
Stufe größer. Auf dem Handy liegen die Kacheln zweispaltig. Der Tab-Titel zeigt „⚠ überfällig“ bzw. die aktuelle
Gravity.

**Live-Updates** laufen per Server-Sent Events. Der Server schickt alle 15 s ein `ping`; bleibt die Verbindung 40 s
stumm (WLAN-Wechsel, Standby), verbindet das Dashboard neu und lädt alles nach. Im Hintergrund wird die Verbindung
nach 5 min geschlossen und bei Rückkehr neu aufgebaut. Schlägt das Laden fehl (Timeout 10 s), erscheint ein Hinweis
mit „erneut versuchen“.

## Entwicklung unter Windows

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt
copy .env.example .env      # GRAINFATHER_URL leer lassen oder Testwert setzen

# Server mit Auto-Reload
.\.venv\Scripts\python -m uvicorn app.main:create_app --factory --reload --port 8080

# in einem zweiten Terminal: simulierte iSpindel (alle 5 s, 10 % Ausfälle)
.\.venv\Scripts\python scripts\fake_ispindel.py --interval 5 --drop 0.1

# Tests
.\.venv\Scripts\python -m pytest
```

In VS Code gibt es fertige Debug-Konfigurationen (`.vscode/launch.json`): **iSpindel Relay (uvicorn)**,
**Fake iSpindel** und **Relay + Fake iSpindel**. Sie laden `.env`. Zum Testen mit der echten iSpindel gegen den PC
den Server mit `--host 0.0.0.0` starten (die VS-Code-Konfiguration macht das) und ggf. Port 8080 in der
Windows-Firewall freigeben.

Hinweise für automatisierte Tests (Testserver, Fake-Device, UI-Prüfung) stehen in `CLAUDE.md`.

## API

| Methode | Pfad | |
|---|---|---|
| `POST` | *beliebig* (z. B. `/ispindel`, außer `/api/…`) | Datensatz der iSpindel annehmen |
| `GET` | `/api/readings?hours=24&device=<name>&view=active&limit=20000` | Datensätze, älteste zuerst (`hours=0` = alle, `device=__none__` = ohne Gerätenamen, ohne `device` = alle Geräte; `view` = `active`, `all` oder Sud-ID) |
| `GET` | `/api/readings.csv` | CSV-Export (gleiche Parameter, ohne Limit) |
| `DELETE` | `/api/readings/{id}` | einen Datensatz löschen (404, wenn es ihn nicht gibt) |
| `POST` | `/api/readings/delete` | Datensätze per ID löschen (`{"ids": [...]}`) |
| `POST` | `/api/readings/flags` | markieren: `{"items": [{"id", "flag": "ignored"\|"corrected"\|null, "gravity", "unit": "SG"\|"P"}]}` (`null` entfernt die Markierung) |
| `POST` | `/api/outliers` | Ausreißer-Kandidaten einer Auswahl (`{since, until, device, view}`): `id`, `received_at`, `value`, `expected`, `deviation` |
| `GET` | `/api/devices` | bekannte Geräte mit neuesten Werten |
| `GET` | `/api/config` | Konfiguration und Weiterleitungsstatus |
| `PUT` | `/api/settings` | `forward_enabled`, `forward_min_interval`, `gravity_mode`, `gravity_formula`, `grainfather_unit`, `display_unit` (Dashboard: `SG`/`P`), `temp_compensation` (alle optional) |
| `POST` | `/api/forward/now` | `{"device": …}`: letzten Datensatz sofort senden |
| `POST` | `/api/gravity/preview` | Formel an einem Winkel ausrechnen |
| `GET`/`PUT` | `/api/gravity/calibration` | Kalibrierpunkte (`tilt`, `value`, `unit`, `note`, optional `temp` in °C) |
| `POST` | `/api/gravity/fit` | Polynom durch Kalibrierpunkte |
| `GET`/`POST` | `/api/batches` | Sude auflisten / anlegen |
| `PATCH`/`DELETE` | `/api/batches/{id}` | umbenennen, archivieren, laufend setzen, Stammwürze (`og_mode` = `auto`/`manual`, `og` + `og_unit` = `SG`/`P`) / löschen (`?with_readings=true`) |
| `POST` | `/api/selection/count`, `/assign`, `/delete`, `/recalculate` | Auswahl (Zeitraum, Gerät, Ansicht) zählen, einem Sud zuordnen, löschen, Gravity neu berechnen |
| `GET` | `/api/events` | Server-Sent Events (`reading`, `update`, `settings`, `reload`, `resync`, `ping`) |
| `GET` | `/healthz` | Healthcheck |
