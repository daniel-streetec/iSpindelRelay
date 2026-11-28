# iSpindel Relay

Kleiner Relay-Dienst für die iSpindel:

- **empfängt** die HTTP-Posts der iSpindel und **loggt** jeden Datensatz (SQLite),
- zeigt den **Gärverlauf** (Gravity, Trend, Stammwürze, Vergärungsgrad) und **RSSI** live und über die Zeit im Browser,
  inkl. Erkennung ausgebliebener Sendungen (Lücken),
- **leitet** den Datensatz an **Grainfather** weiter und protokolliert deren Antwort,
- reicht die Gravity der iSpindel durch **oder** rechnet sie mit einer **eigenen Formel** aus dem Winkel (im Dashboard
  umschaltbar, ohne die iSpindel neu zu konfigurieren), optional mit **Kalibrierhilfe**,
- ordnet Messwerte **Suden** zu, **archiviert** und **löscht** historische Daten,
- mit **Master-Switch** und **Drosselung** („max. alle X Sekunden“), damit Grainfather beim Testen mit kurzem Intervall nicht zugespammt wird.

```
iSpindel ──HTTP POST──▶ iSpindel Relay ──(gedrosselt)──▶ Grainfather
                            │
                            └── SQLite-Log + Dashboard (http://<server>:8080)
```

## Dashboard

Oben vier Kacheln mit dem aktuellen Stand des gewählten Geräts:

- **Gravity**: letzte (ggf. korrigierte) Gravity, groß in der Einheit, die Grainfather bekommt (SG oder °P), darunter
  die andere Einheit, Temperatur und Akku (Hinweis „Akku“ unter 3,5 V). Darunter, ob die Gärung noch läuft: Änderung in
  24 h (Median der letzten Werte gegen den Median 23–25 h vorher) bzw. „stabil seit …“, sobald sich die Gravity
  mindestens 24 h um weniger als 0,001 SG bewegt hat, und für den Sud des Geräts **SW** (Stammwürze = Median der ersten
  2 h des Sudes) und den scheinbaren Vergärungsgrad (sVG, „80 % vergoren“). Trend und „stabil“ beziehen sich auf den gewählten Zeitraum
  (bei „6 h“ gibt es also keinen 24-h-Trend). In einer archivierten Sud-Ansicht: Werte am Sud-Ende.
- **Letzter Empfang** und wann der nächste fällig ist bzw. wie lange er überfällig ist, dazu **RSSI aktuell** mit
  Einstufung (gut ≥ −67, ok ≥ −75, schwach ≥ −85, darunter kritisch). Beides gilt unabhängig vom gewählten Zeitraum
  (eine verstummte Spindel wird also auch gemeldet, wenn ihr letzter Empfang länger zurückliegt), und ein Datensatz mit
  fehlenden Feldern überschreibt nicht den zuletzt bekannten RSSI bzw. das Intervall.
- **Empfangsquote** im Zeitraum: empfangene vs. laut Intervall erwartete Sendungen, Lücken und RSSI Ø (min … max).
  Ein paar Prozent verpasste Sendungen sind normal; gewarnt wird erst unter 90 % oder bei einer Lücke über 1 h.
- **Grainfather**: Status der letzten Sendung, wann sie war und wann die nächste frühestens geht; „Einstellungen“
  öffnet die Karte *Grainfather*.

Darunter:

- **Zeitraum**: „Sud“ (Standard, solange ein laufender Sud Messwerte hat) zeigt den laufenden Sud ab seinem ersten
  Messwert, sonst 6 h, 24 h, 7 T, 30 T oder alles. Ohne laufenden Sud gelten 24 h.
- **Diagramm** für Gravity (Standard), RSSI, Temperatur, Winkel und Batterie mit markierten Ausfällen (einzelne verpasste Sendungen unterbrechen nur die Linie). Belegen die Daten weniger
  als 20 % des Zeitraums (frischer Sud, neues Gerät), zoomt es auf die Daten („ganzes Fenster“ hebt das auf). Mit der
  Maus lässt sich ein Bereich aufziehen, Doppelklick setzt zurück; „aus Diagramm übernehmen“ bei *Daten zuordnen oder
  löschen* übernimmt den sichtbaren Bereich. Auf Touch-Geräten zeigt ein Tippen den Wert an.
- **Tabelle** der Datensätze: die neuesten 25, „weitere 100 anzeigen“ lädt nach (bis 1 000, der Rest per CSV). Der
  Sud steht als Zwischenzeile über seinen Datensätzen, sobald die Liste mehr als den laufenden Sud zeigt; die
  Geräte-Spalte entfällt, da immer ein Gerät gewählt ist. Gedrosselte (übersprungene) Sendungen erscheinen als „–“
  (Grund im Tooltip), Sendungen und Fehler bleiben hervorgehoben. Auf
  dem Desktop scrollt die Tabelle innerhalb der Karte mit festem Kopf. Ein Klick zeigt den Roh-JSON und die Antwort von Grainfather (bzw. warum nicht gesendet
  wurde). **CSV-Export** (der aktuellen Ansicht) im Kopf der Tabelle.
- **Grainfather** (aufklappbar, zeigt eingeklappt Weiterleitung, Quelle und Einheit):
  - *Weiterleitung*: oben eine Statuszeile in Klartext („Zuletzt vor 7 min an Grainfather gesendet · nächste frühestens
    in 8 min“ bzw. „Letzte Sendung fehlgeschlagen: keine Verbindung“), darunter Schalter „Automatisch weiterleiten“,
    Intervall und **Jetzt senden** (letzter Datensatz des gewählten Geräts, sofort und mit aktueller Formel/Einheit,
    unabhängig von Schalter und Drosselung; zählt als Sendung für die Drosselung. Liegt die letzte Sendung unter 15 min
    zurück, wird nachgefragt, da Grainfather häufigere Daten verwerfen kann; der Zeitpunkt wird dafür beim Klick frisch
    vom Server geholt, und bis die Einstellungen geladen sind, ist der Knopf gesperrt). Ziel-URL, Erfolgsquote im Zeitraum, die
    letzte Antwort und der Hinweis zum „,SG“ im Namen stehen eingeklappt unter *Details*.
  - *Gravity*: Wert der iSpindel oder eigene Formel und Einheit SG/°Plato; beides gilt sofort (wie Schalter und
    Intervall). Formelfeld, Syntax-Hilfe und Live-Vorschau am letzten Winkel erscheinen nur bei „eigene Formel“; nur die
    Formel hat einen eigenen *Speichern*-Knopf und zeigt bis dahin „nicht gespeichert“. Ist noch keine Formel gespeichert,
    wird „eigene Formel“ erst mit der gespeicherten Formel aktiv. Optional (eingeklappt) Kalibrieren aus Referenzmessungen
- **Sude & Archiv**: laufenden Sud festlegen, Zeiträume einem Sud zuordnen, archivieren, wiederherstellen, löschen

Auf breiten Bildschirmen (ab 1600 px) stehen Diagramm und Tabelle links, *Grainfather* und *Sude & Archiv* rechts
daneben; diese Spalte bleibt beim Scrollen der Tabelle sichtbar (ist sie höher als der Bildschirm, scrollt sie für
sich). Ab 2200 px (z. B. 2560 px bei 100 %) ist die Schrift eine Stufe größer. Darunter gibt es unter dem Kopf Sprungmarken (Diagramm · Daten · Grainfather · Sude). Auf dem Handy liegen
die Kacheln zweispaltig, damit das Diagramm schon auf dem ersten Bildschirm beginnt. Der Tab-Titel zeigt
„⚠ überfällig“ bzw. die aktuelle Gravity, die Browserleiste auf dem Handy folgt dem Hell-/Dunkel-Modus.

Live-Updates laufen per Server-Sent Events, ein Reload ist nicht nötig. Der Server schickt alle 15 s ein `ping`;
bleibt die Verbindung 40 s stumm (WLAN-Wechsel, Standby), verbindet das Dashboard neu und lädt alles nach. Im
Hintergrund wird die Verbindung nach 5 min geschlossen und bei Rückkehr neu aufgebaut. Antwortet der Server nicht
(Timeout 10 s) oder schlägt das Laden fehl, erscheint unter dem Kopf ein Hinweis mit „erneut versuchen“.

## Konfiguration (Umgebungsvariablen)

| Variable | Default | Bedeutung |
|---|---|---|
| `GRAINFATHER_URL` | *(leer)* | Komplette Grainfather-URL, z. B. `http://community.grainfather.com/iot/<deine-id>/ispindel`. Leer = nur loggen. |
| `FORWARD_ENABLED` | `true` | Startwert des Master-Switch |
| `FORWARD_MIN_INTERVAL` | `900` | Startwert: höchstens alle X Sekunden an Grainfather senden (`0` = jede Sendung) |
| `RETENTION_DAYS` | `0` | Daten älter als X Tage löschen (`0` = alles behalten) |
| `FORWARD_TIMEOUT` | `10` | Timeout der Weiterleitung in Sekunden |
| `GRAVITY_FORMULA` | *(leer)* | Startwert: eigene Formel Winkel → SG, z. B. `0.959105+0.00160272*tilt+0.0000017256799*tilt^2`. Gesetzt = Modus „eigene Formel“, leer = Gravity der iSpindel |
| `GRAINFATHER_UNIT` | `SG` | Startwert: `SG` oder `P` (°Plato), siehe unten |
| `DB_PATH` | `data/ispindel.db` (Container: `/data/ispindel.db`) | Pfad zur SQLite-Datei |
| `HOST_PORT` | `8080` | nur docker compose: Port auf dem Host |

Master-Switch (im Dashboard „Automatisch weiterleiten“), Intervall, Formel und Einheit lassen sich **im Dashboard live ändern**. Der geänderte Wert wird in der DB gespeichert
und gilt dann auch nach einem Neustart, die Env-Variablen sind nur die Startwerte für eine frische Datenbank.

Übersprungene Datensätze werden trotzdem geloggt (Status „übersprungen“ mit Grund). Die Drosselung zählt ab dem
letzten *Sendeversuch*, auch fehlgeschlagene Versuche zählen also mit.

Die Grainfather-URL findest du im Grainfather-Account unter den Fermentation Devices beim iSpindel-Gerät
(Server `community.grainfather.com`, Port 80, Pfad `/iot/<id>/ispindel`).

## Gravity und Einheit an Grainfather

Grainfather interpretiert das Feld `gravity` als **°Plato**, außer der Gerätename endet auf **`,SG`**. Dann wird der
Wert als spezifisches Gewicht übernommen. Der Relay erledigt das automatisch:

- **SG** (Standard): `gravity` wird als SG (4 Nachkommastellen) gesendet und an den Namen `,SG` angehängt
  (`iSpindel000` → `iSpindel000,SG`). In der iSpindel selbst muss dafür nichts umbenannt werden.
- **°Plato**: der SG-Wert wird nach Plato umgerechnet und der Name ohne `,SG` gesendet.

Woher die Gravity kommt, ist ein Schalter im Dashboard:

- **Wert der iSpindel**: der Wert wird durchgereicht (nur die Einheit bzw. `,SG` wird angepasst).
- **Eigene Formel**: der Relay rechnet die Gravity aus dem Winkel (`tilt`) selbst, die Formel in der iSpindel spielt
  dann keine Rolle mehr. Freie Eingabe, Syntax wie in der iSpindel: Zahlen, `tilt`, `temp`, `+ - * / ^` und Klammern.
  Die Formel muss SG liefern. Ohne Winkel im Datensatz oder bei einem Rechenfehler wird der Wert der iSpindel verwendet.

Die Formel bleibt gespeichert, auch wenn auf „Wert der iSpindel“ zurückgeschaltet wird. Änderungen gelten ab dem
nächsten Empfang, bereits geloggte Werte bleiben unverändert.

**Kalibrieren (optional):** Im aufklappbaren Bereich Referenzmessungen eintragen (Winkel + Hydrometer-/Refraktometer-Wert
in SG oder °P, z. B. Wasser = 1,000 SG bzw. 0 °P; den Winkel gibt es per Klick auf eine Tabellenzeile). Angenommen
werden SG von 0,950 bis 1,200 und 0 bis 40 °P, typische Verwechslungen (1050 statt 1,050, SG-Wert bei °P) werden gemeldet. Der Relay berechnet daraus ein
Polynom 1. bis 3. Grades (Gerade/Kurve, kleinste Quadrate) und zeigt die Abweichung je Punkt sowie, wie gut es passt
(„passt auf ±0,0006 SG“). *Formel übernehmen* setzt das Polynom (als Dezimalzahlen, ohne Exponentschreibweise) nur in
das Formelfeld; aktiv wird es erst mit *Speichern*, die Formel lässt sich vorher frei anpassen. Die Punkte bleiben
in der Datenbank gespeichert.

Das Dashboard zeigt die Gravity in der Einheit, die Grainfather bekommt (SG oder °P), die jeweils andere steht im
Tooltip bzw. in der Kachel. Solange nur der Wert der iSpindel durchgereicht wird (beide Werte gleich), gibt es nur eine
Reihe „Gravity“. Sonst heißt der angezeigte und gesendete Wert überall „Gravity“, der von der iSpindel gemeldete
„Gravity (iSpindel)“ (auf dem Handy kurz „iSpindel“).

Geloggt werden beide Werte (`gravity` = iSpindel, `gravity_corr` = korrigiert) sowie der tatsächlich an Grainfather
gesendete JSON-Body (in der Tabelle per Klick sichtbar).

## Sude & Archiv

- **Laufender Sud**: neue Messwerte werden automatisch diesem Sud zugeordnet. *Neuer Sud…* legt einen an und setzt
  ihn als laufend. Datensätze ohne Gerätenamen (kein JSON, Portscanner, falsch eingerichtetes Gerät) werden nur
  geloggt: kein Sud und keine Weiterleitung (Status „übersprungen“), damit sie weder den Sud verfälschen noch die
  Drosselung für den nächsten echten Messwert verbrauchen.
- Die **Liste** zeigt je Sud Status, Zeitraum und Anzahl. *anzeigen* öffnet die Sud-Ansicht, das Menü **⋯** enthält
  *als laufenden Sud setzen*, *archivieren*/*wiederherstellen*, *umbenennen*, *auflösen* und *mit Daten löschen*.
- **Daten zuordnen oder löschen** (eingeklappt): Zeitraum (von/bis, optional nur das gewählte Gerät, innerhalb der
  aktuellen Ansicht) wählen; die Auswahl lässt sich einem neuen oder bestehenden Sud **zuordnen** (optional gleich
  **archivieren**, standardmäßig aus) oder **löschen**. Vor dem Löschen wird der genaue Umfang (Anzahl, Ansicht, Gerät,
  Zeitraum) angezeigt und muss bestätigt werden. Ohne Zeitgrenzen oder für alle Geräte muss zusätzlich die Anzahl
  eingetippt werden. Hat sich die Auswahl inzwischen geändert, lehnt der Server das Löschen ab.
- **Archivierte** Sude sind in der Ansicht „Aktuell“ ausgeblendet und über das Ansicht-Menü weiterhin einzeln abrufbar.
  *Wiederherstellen* holt sie zurück in die normale Ansicht.
- Einen Sud **auflösen** löscht nur den Sud, die Messwerte bleiben ohne Zuordnung erhalten. *Mit Daten löschen*
  entfernt auch die Messwerte endgültig.
- `RETENTION_DAYS` löscht nur Messwerte, die **keinem Sud** zugeordnet sind.

## iSpindel einrichten

Solange noch keine iSpindel gesendet hat, zeigt das Dashboard statt Kacheln und Diagramm genau diese Werte (mit der
Adresse und dem Port, unter denen es gerade aufgerufen wird) und schaltet beim ersten Messwert von selbst um.

Im Konfigurationsportal der iSpindel:

- **Service Type:** HTTP
- **Server Address:** IP des Docker-Hosts
- **Server Port:** `8080` (bzw. `HOST_PORT`)
- **Server URL:** `/ispindel` (der Pfad ist egal, jeder POST wird angenommen, außer auf `/api/…`)

## Deployment mit Portainer (Ubuntu-Host)

**Variante A – Stack aus Git-Repository (empfohlen)**

1. Repo auf GitHub/Gitea/… pushen.
2. Portainer → *Stacks* → *Add stack* → *Repository*, Repo-URL eintragen, Compose path `docker-compose.yml`.
3. Unter *Environment variables* `GRAINFATHER_URL` setzen (optional `FORWARD_MIN_INTERVAL` usw.).
4. *Deploy the stack*. Portainer baut das Image auf dem Host. Für Updates *Pull and redeploy* verwenden: das Image
   wird dabei immer neu gebaut (`pull_policy: build`), nie aus einer Registry geholt.

**Variante B – ohne Git-Remote**

```bash
# auf dem Ubuntu-Host, im Projektordner (z. B. per scp kopiert)
docker build -t ispindel-relay:latest .
```

Danach in Portainer einen Stack per *Web editor* anlegen, den Inhalt von `docker-compose.yml` einfügen und die Zeilen
`build: .` und `pull_policy: build` entfernen. Das lokal gebaute Image `ispindel-relay:latest` wird dann verwendet.

Die Daten liegen im Volume `ispindel-data` und überleben damit Updates.

## Entwicklung & Debugging unter Windows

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
**Fake iSpindel** und **Relay + Fake iSpindel** (startet beides zusammen). Breakpoints in `app/` funktionieren direkt.

Zum Testen mit der echten iSpindel gegen den Windows-PC: Server mit `--host 0.0.0.0` starten (die VS-Code-Konfiguration
macht das schon) und ggf. Port 8080 in der Windows-Firewall freigeben.

**Tipp:** Zum Testen mit kurzem iSpindel-Intervall den Master-Switch im Dashboard ausschalten oder das Intervall
hochsetzen. Grainfather bekommt dann nur jede X-te Sendung bzw. gar keine.

## API

| Methode | Pfad | |
|---|---|---|
| `POST` | *beliebig* (z. B. `/ispindel`, außer `/api/…`) | Datensatz der iSpindel annehmen |
| `GET` | `/api/readings?hours=24&device=<name>` | Datensätze (`hours=0` = alle, `device=__none__` = Datensätze ohne Gerätenamen, ohne `device` = alle Geräte) |
| `GET` | `/api/readings.csv` | CSV-Export (gleiche Parameter) |
| `GET` | `/api/devices` | bekannte Geräte |
| `GET` | `/api/config` | Konfiguration + aktueller Weiterleitungsstatus |
| `PUT` | `/api/settings` | `{"forward_enabled": bool, "forward_min_interval": int}` |
| `GET` | `/api/events` | Server-Sent Events (`reading`, `update`, `settings`, `reload`, `ping`) |
| `GET` | `/healthz` | Healthcheck |
