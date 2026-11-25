# iSpindel Relay

Kleiner Relay-Dienst für die iSpindel:

- **empfängt** die HTTP-Posts der iSpindel und **loggt** jeden Datensatz (SQLite),
- zeigt **RSSI live und über die Zeit** im Browser, inkl. Erkennung ausgebliebener Sendungen (Lücken),
- **leitet** den Datensatz unverändert an **Grainfather** weiter und protokolliert deren Antwort,
- mit **Master-Switch** und **Drosselung** („max. alle X Sekunden“), damit Grainfather beim Testen mit kurzem Intervall nicht zugespammt wird.

```
iSpindel ──HTTP POST──▶ iSpindel Relay ──(gedrosselt)──▶ Grainfather
                            │
                            └── SQLite-Log + Dashboard (http://<server>:8080)
```

## Dashboard

- **RSSI aktuell** mit Einstufung (gut ≥ −67, ok ≥ −75, schwach ≥ −85, darunter kritisch)
- **Letzter Empfang** und wann der nächste fällig ist bzw. wie lange er überfällig ist
- **Empfangsquote**: empfangene vs. laut Intervall erwartete Sendungen
- **Grainfather**: letzter Sende-Status, Countdown bis zur nächsten erlaubten Sendung, Schalter + Intervall
- **Diagramm** für RSSI, Gravity, Temperatur, Winkel und Batterie mit markierten Lücken
- **Tabelle** aller Datensätze. Ein Klick zeigt den Roh-JSON und die Antwort von Grainfather (bzw. warum nicht gesendet wurde)
- CSV-Export

Live-Updates laufen per Server-Sent Events, ein Reload ist nicht nötig.

## Konfiguration (Umgebungsvariablen)

| Variable | Default | Bedeutung |
|---|---|---|
| `GRAINFATHER_URL` | *(leer)* | Komplette Grainfather-URL, z. B. `http://community.grainfather.com/iot/<deine-id>/ispindel`. Leer = nur loggen. |
| `FORWARD_ENABLED` | `true` | Startwert des Master-Switch |
| `FORWARD_MIN_INTERVAL` | `900` | Startwert: höchstens alle X Sekunden an Grainfather senden (`0` = jede Sendung) |
| `RETENTION_DAYS` | `0` | Daten älter als X Tage löschen (`0` = alles behalten) |
| `FORWARD_TIMEOUT` | `10` | Timeout der Weiterleitung in Sekunden |
| `DB_PATH` | `data/ispindel.db` (Container: `/data/ispindel.db`) | Pfad zur SQLite-Datei |
| `HOST_PORT` | `8080` | nur docker compose: Port auf dem Host |

Master-Switch und Intervall lassen sich **im Dashboard live ändern**. Der geänderte Wert wird in der DB gespeichert
und gilt dann auch nach einem Neustart, die Env-Variablen sind nur die Startwerte für eine frische Datenbank.

Übersprungene Datensätze werden trotzdem geloggt (Status „übersprungen“ mit Grund). Die Drosselung zählt ab dem
letzten *Sendeversuch*, auch fehlgeschlagene Versuche zählen also mit.

Die Grainfather-URL findest du im Grainfather-Account unter den Fermentation Devices beim iSpindel-Gerät
(Server `community.grainfather.com`, Port 80, Pfad `/iot/<id>/ispindel`).

## iSpindel einrichten

Im Konfigurationsportal der iSpindel:

- **Service Type:** HTTP
- **Server Address:** IP des Docker-Hosts
- **Server Port:** `8080` (bzw. `HOST_PORT`)
- **Server URL:** `/ispindel` (der Pfad ist egal, jeder POST wird angenommen)

## Deployment mit Portainer (Ubuntu-Host)

**Variante A – Stack aus Git-Repository (empfohlen)**

1. Repo auf GitHub/Gitea/… pushen.
2. Portainer → *Stacks* → *Add stack* → *Repository*, Repo-URL eintragen, Compose path `docker-compose.yml`.
3. Unter *Environment variables* `GRAINFATHER_URL` setzen (optional `FORWARD_MIN_INTERVAL` usw.).
4. *Deploy the stack*. Portainer baut das Image auf dem Host. Für Updates *Pull and redeploy* verwenden.

**Variante B – ohne Git-Remote**

```bash
# auf dem Ubuntu-Host, im Projektordner (z. B. per scp kopiert)
docker build -t ispindel-relay:latest .
```

Danach in Portainer einen Stack per *Web editor* anlegen, den Inhalt von `docker-compose.yml` einfügen und die Zeile
`build: .` entfernen. Das lokal gebaute Image `ispindel-relay:latest` wird dann verwendet.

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
| `POST` | *beliebig* (z. B. `/ispindel`) | Datensatz der iSpindel annehmen |
| `GET` | `/api/readings?hours=24&device=<name>` | Datensätze (`hours=0` = alle) |
| `GET` | `/api/readings.csv` | CSV-Export (gleiche Parameter) |
| `GET` | `/api/devices` | bekannte Geräte |
| `GET` | `/api/config` | Konfiguration + aktueller Weiterleitungsstatus |
| `PUT` | `/api/settings` | `{"forward_enabled": bool, "forward_min_interval": int}` |
| `GET` | `/api/events` | Server-Sent Events (`reading`, `update`, `settings`) |
| `GET` | `/healthz` | Healthcheck |
