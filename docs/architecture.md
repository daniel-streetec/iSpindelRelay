# Architektur

Ein einzelner FastAPI-Prozess mit einer SQLite-Datei und einer statischen Seite. Kein Build-Schritt, keine weiteren
Dienste.

## Komponenten

| Datei | Aufgabe |
|---|---|
| `app/main.py` | `create_app()` (App-Factory): Endpunkte, Ingest, `ForwardPolicy` (Master-Switch + Drosselung), `Broker` (SSE-Fan-out) |
| `app/db.py` | `Database`: eine SQLite-Verbindung hinter einem Lock, Schema und Migrationen, alle Abfragen |
| `app/gravity.py` | Formel-Parser (`compile_formula`, AST-Whitelist statt `eval`), SG ↔ Plato, Temperaturkorrektur, Glättung, Alkohol, Kalibrier-Fit, `GravityPolicy` (Quelle, Einheiten für Grainfather und Anzeige, Umbau des Payloads) |
| `app/forwarder.py` | `Forwarder`: HTTP-POST an Grainfather (httpx), `mask_url` für die Anzeige |
| `app/config.py` | `Settings` aus Umgebungsvariablen |
| `app/static/index.html` | das gesamte Dashboard (HTML, CSS, Vanilla JS, SVG-Diagramm) |

## Datenfluss

```
iSpindel ──POST /<beliebig>──▶ ingest()
                                 │ extract_fields()          JSON → Spalten (case-insensitive)
                                 │ GravityPolicy.convert()   gravity_corr (SG @20 °C) + Body für Grainfather (SG/,SG oder °P)
                                 │ ForwardPolicy.decide()    Master-Switch, Drosselung → pending | skipped
                                 ▼
                          Database.insert_reading()  ──▶ Broker: "reading" (+ "settings")
                                 │
                   Antwort an die iSpindel (sofort)
                                 │
                       BackgroundTask: forward_reading()
                                 │ Forwarder.forward() ──▶ Grainfather
                                 ▼
                          Database.update_forward()  ──▶ Broker: "update"

Broker ──SSE /api/events──▶ Dashboard (patcht seinen Zustand, lädt bei "reload"/"resync" neu)
```

- **Ingest** nimmt jeden POST außer auf `/api/…` an. Ohne Gerätenamen wird nur geloggt (kein Sud, keine
  Weiterleitung).
- **Drosselung**: `ForwardPolicy.last_attempt` ist der letzte Sendeversuch (beim Start aus der DB:
  `COALESCE(fwd_at, received_at)`). `decide()` belegt den Slot sofort, damit zwei gleichzeitige Readings nicht beide
  durchgehen. „Jetzt senden“ (`/api/forward/now`) umgeht Schalter und Drosselung, setzt aber `last_attempt`.
- **Neustart während einer Weiterleitung**: Beim Start werden hängende `pending` auf `error` gesetzt.
- **Gravity**: `GravityPolicy.compute()` nimmt im Modus `formula` die eigene Formel (Fallback: Wert der iSpindel),
  sonst den Wert der iSpindel, und gleicht das Ergebnis mit `compensate()` auf 20 °C aus (`temp_correct()` mit
  Temperatur und Einheit des Datensatzes; Schalter `temp_compensation`, Standard an). Das ist die einzige Stelle des
  Ausgleichs: `gravity_corr` ist SG @20 °C, alles Nachgelagerte (Anzeige, Grainfather, SW/Alkohol, Ausreißer-Suche)
  liest nur noch diesen Wert. Beim ersten Start einer neueren Version bringt `Database._migrate_temp_compensation()`
  bestehende `gravity_corr`-Werte einmalig auf @20 °C (Flag `temp_comp_migrated`). `convert()` schreibt `gravity` und den Namen (`,SG`-Suffix) in eine Kopie des Payloads.
  Kalibrierung: `fit_polynomial()` (Normalgleichungen, Gauß) und `format_polynomial()` (Dezimalschreibweise); die
  Formel wird erst mit „Speichern“ aktiv. Ein Kalibrierpunkt hat optional `temp` (°C, von der iSpindel); gefittet wird auf den
  abgelesenen Wert (Hydrometer und iSpindel messen bei derselben Temperatur), `sg20`/`fit20` in `/api/gravity/fit` sind
  die mit `temp_correct()` auf 20 °C korrigierten Werte; beim Empfang macht `compensate()` daraus SG @20 °C.
  `/api/selection/recalculate` setzt `gravity_corr` einer Auswahl neu (`Database.recalculate_gravity()` mit
  `GravityPolicy.compute()`); `fwd_payload`, Markierungen und Korrekturwerte bleiben.
- **Sude**: `settings.current_batch_id` ist der laufende Sud, neue benannte Readings bekommen dessen `batch_id`.
  Archivierte Sude sind in der Ansicht `active` ausgeblendet. `/api/batches` liefert je Sud `og`, `sg` und `abv`:
  die gespeicherten Werte (SG @20 °C) werden nicht noch einmal korrigiert. `og_auto` ist der Median der ersten
  `OG_WINDOW` (2 h) ab dem ersten Wert (`og_preliminary`, solange es noch keinen späteren Wert gibt); `og` ist bei
  `og_mode = manual` der eingegebene `og_manual`, sonst `og_auto`. `sg` ist der neueste per `rolling_median()`
  (5 Werte) geglättete Wert, `abv` daraus (`gravity.abv()`).
  Änderungen an Suden/Auswahl und gelöschte Datensätze (`DELETE /api/readings/{id}`, `/api/selection/delete`) senden
  `reload` mit der neuen Sud-Liste; alle Dashboards laden dann Datensätze und Sud-Werte neu.
- **Markierungen**: `flag = ignored` nimmt einen Datensatz aus allen Berechnungen (`NOT_IGNORED`), bei
  `corrected` zählt `gravity_corrected` statt des gemessenen Werts (`GRAVITY_SQL`). Die Originalwerte bleiben
  stehen, die Weiterleitung ist nicht betroffen. Im Dashboard legt `applyFlag()` den korrigierten Wert beim Laden in
  `gravity_corr` (gemessen: `gravity_orig`). `/api/outliers` sucht mit `gravity.hampel()` (Fenster 7, 3 MAD,
  mindestens 0,0015 SG) in der Gravity (@20 °C); Markieren und Löschen senden `reload`.
- **Retention**: nach jedem Ingest werden Readings ohne Sud gelöscht, die älter als `RETENTION_DAYS` sind.

## Datenbank

```
readings   id, received_at, remote_addr, path, raw,
           device_name, device_id, angle, temperature, temp_units, battery,
           gravity (iSpindel, roh), gravity_corr (verwendet, SG @20 °C), interval, rssi,
           fwd_status (pending|ok|error|skipped|disabled), fwd_http, fwd_ms, fwd_response, fwd_at, fwd_payload,
           batch_id → batches.id (NULL = ohne Sud),
           flag (NULL|ignored|corrected), gravity_corrected (SG, bei flag = corrected)
batches    id, name, created_at, archived, og_mode (NULL|auto|manual), og_manual (SG)
settings   key, value   (forward_enabled, forward_min_interval, gravity_mode, gravity_formula,
                         grainfather_unit, display_unit, temp_compensation, temp_comp_migrated,
                         calibration_points (JSON), current_batch_id)
```

Neue Spalten kommen über `MIGRATIONS` bzw. `BATCH_MIGRATIONS` in `db.py` (`ALTER TABLE` beim Start). Einstellungen aus dem Dashboard liegen in
`settings` und gewinnen gegen die Umgebungsvariablen.

## API

Siehe Tabelle im [README](../README.md#api). Auswahl-Endpunkte (`/api/selection/*`) nehmen
`{since, until, device, view}`; `/delete` zusätzlich `expected_count` (409, wenn sich die Anzahl geändert hat).

## Dashboard (`app/static/index.html`)

Eine Datei: `<style>`, Markup, `<script>`. Das CSS ist gegliedert in Design-Tokens (`:root`, Dark Mode per
`prefers-color-scheme` oder `data-theme`), Basis, Header, Controls, Kacheln, Karten, Grainfather, Sude, Diagramm,
Tabelle, Touch-Ziele und Layout nach Breite.

Das Script ist in markierte Abschnitte (`// ---------- … ----------`) geteilt:

| Abschnitt | Inhalt |
|---|---|
| constants & state | Grenzwerte, `METRICS`, `BANDS`, das zentrale `state`-Objekt, `localStorage`-Präferenzen |
| formatting & small helpers | Zahlen/Zeit, Status-Badges, Gravity-Einheit, Feldfehler, Zwei-Klick-Bestätigung |
| API | `getJSON`/`postJSON` mit 10-s-Timeout, Fehlertexte, Banner |
| devices, brews and readings | Geräte, Sude, Ansicht/Zeitraum, `loadReadings()` (nur die neueste Anfrage gewinnt), Lückenerkennung |
| status tiles | die vier Kacheln, Gärtrend, SW/sVG/Alkohol, Anzeige-Einheit SG/°P |
| Grainfather forwarding | Statuszeile, Schalter, Intervall, „Jetzt senden“ |
| outlier finder | „Ausreißer finden“: Kandidaten-Panel, Ringe im Diagramm, ignorieren/korrigieren/löschen |
| chart | Kurven-Umschalter, SVG-Diagramm mit bis zu zwei y-Achsen (eine je Einheit), Glättung (`smoothed()`, Median über 5 wie `rolling_median`), Lücken, Tooltip, Zoom, „Ausschnitt löschen“ |
| data table | Tabellenzeilen, Detailzeilen |
| gravity correction / calibration | Quelle, Einheit, Formel mit Vorschau, Kalibrierpunkte |
| brews (Sude) & archive | Sud-Liste, Auswahl zuordnen/löschen |
| live updates | EventSource, Watchdog, Reconnect, Hintergrund-Verhalten |
| wiring & start | Event-Listener, Timer, `init()` |

**Zustand**: `state` hält Auswahl (`hours`, `metrics`, `device`, `view`) und geladene Daten (`devices`, `batches`,
`readings`, `config`). Render-Funktionen lesen nur daraus; Live-Events ändern `state` und rendern gezielt nach.

**Live-Updates**: `reading` hängt an `state.readings` an (oder puffert, solange ein Load läuft, und mischt danach per
ID ein), `update` ersetzt eine Zeile, `settings` übernimmt Einstellungen, `reload`/`resync` laden neu. Der Server
schickt alle 15 s `ping`; nach 40 s Stille baut der Watchdog die Verbindung neu auf. Jeder (Re-)Connect nach dem ersten
lädt alles nach, weil Events in der Zwischenzeit verloren sind. Im Hintergrund wird die Verbindung nach 5 min
geschlossen.

## Testen

`tests/test_app.py` testet das Backend über `TestClient` mit Mock-Transport für Grainfather. Testserver, Fake-Device
und UI-Prüfung: siehe `CLAUDE.md`. Die Dateien `docs/ui-review*.md` sind abgearbeitete Review-Listen (Historie).
