# UI-Review iSpindel Relay – Arbeitsliste

Stand: 2026-11-28 · Version 0.2.0 · Commit `e7f0365`
Geprüft: `app/static/index.html` (gesamte UI, Vanilla JS + SVG) sowie die zugehörigen Endpunkte in `app/main.py`.
Die Befunde stammen aus dem Code-Review und aus API-Checks gegen einen lokalen Testserver. Das gerenderte Dashboard
im Browser wurde nicht geprüft. Befunde mit **[verifizieren]** zuerst reproduzieren, bevor du etwas änderst.

---

## Hinweise für den abarbeitenden Agent

### Testumgebung

```bash
# Server mit eigener Wegwerf-DB und nicht erreichbarem Grainfather-Ziel (erzeugt Fehler-Status, sendet nichts nach außen)
DB_PATH=/tmp/review.db GRAINFATHER_URL=http://127.0.0.1:9/iot/test/ispindel FORWARD_MIN_INTERVAL=30 \
  .venv/Scripts/python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8091

# Testdaten: 40 Sendungen im Sekundentakt, 15 % Ausfälle (= Lücken im Diagramm)
.venv/Scripts/python scripts/fake_ispindel.py --url http://127.0.0.1:8091/ispindel --interval 1 --count 40 --drop 0.15

# Dauerbetrieb für Live-Update-Tests
.venv/Scripts/python scripts/fake_ispindel.py --url http://127.0.0.1:8091/ispindel --interval 5
```

- **Nie** gegen die Produktivinstanz (`192.168.10.2:8080`) testen. Dort wird echt an Grainfather gesendet, und Löschen ist endgültig.
- Kein Mehr-Geräte-Test ohne zweites Gerät: `fake_ispindel.py --name iSpindel-B` parallel starten.
- Backend-Regressionen: `.venv/Scripts/python -m pytest` muss nach jedem Befund grün bleiben.
- Für UI-Tests gibt es noch keine Infrastruktur. Bei Logik-Bugs (Kategorie A) lohnt es sich, Playwright (`pytest-playwright`)
  als Dev-Dependency einzuführen und pro Befund einen Test anzulegen. Das ist optional und vorher mit dem User abzustimmen.
- Code-Stil beibehalten: eine Datei, kein Build-Schritt, keine Frameworks, deutsche UI-Texte, englische Code-Kommentare.
- Ein Commit pro Befund (oder pro eng zusammenhängender Gruppe), die ID in der Commit-Message nennen (z. B. `UI-A03`).

### Prioritäten

| Prio | Bedeutung |
|---|---|
| **P1** | Falsche oder verlorene Daten bzw. Anzeige, Risiko für Datenverlust, Bedienung blockiert |
| **P2** | Deutliche UX- oder Barrierefreiheits-Probleme |
| **P3** | Feinschliff |

### Übersicht

| ID | Prio | Titel |
|---|---|---|
| A01 | P1 | Nach SSE-Reconnect fehlen Datensätze bis zum Reload |
| A02 | P1 | Live-Re-Render zerstört laufende Eingaben (Umbenennen, scharfe Lösch-Buttons) |
| A03 | P1 | Umbenennen: Doppel-Request, Escape speichert evtl. trotzdem [verifizieren] |
| A04 | P1 | Fehler beim Speichern der Grainfather-Einstellungen sind unsichtbar |
| A05 | P2 | Statusmeldungen werden sofort durch SSE oder Timer überschrieben |
| A06 | P2 | Ladefehler beim Start wird durch „live" überdeckt |
| A07 | P2 | Kachel „RSSI im Zeitraum" zeigt veraltete Werte |
| A08 | P2 | Grainfather-Steuerung fehlt bei leerem Zeitraum (bis zu 5 s) |
| A09 | P2 | Live-Ansicht im Zeitfenster wächst unbegrenzt, Statistik enthält alte Werte |
| A10 | P2 | Geräte-Zähler im Dropdown aktualisieren sich nicht |
| A11 | P3 | „– V", „– dBm", „–°" bei fehlenden Werten |
| A12 | P3 | Gravity-Vorschau nutzt veralteten „letzten Winkel" |
| B01 | P1 | Löschen der Auswahl ohne klare Angabe des Umfangs |
| B02 | P2 | „archivieren" ist beim Zuordnen standardmäßig an |
| B03 | P2 | Fehlermeldungen der Sud-Tabelle erscheinen im Auswahl-Bereich |
| B04 | P2 | Validierung nur per Fokus, ohne Meldung |
| B05 | P2 | Enter in Namensfeldern löst nichts aus |
| B06 | P2 | Historische Ansicht zeigt „überfällig" und Live-Status |
| B07 | P2 | Tabelle zeigt still nur 300 Zeilen bzw. API max. 20 000 |
| B08 | P3 | Beschriftungen im Bereich Sude/Auswahl sind unklar |
| B09 | P3 | Zeitraum-Buttons in der Sud-Ansicht deaktiviert, ohne Erklärung |
| B10 | P3 | Kalibrierpunkt „entfernen" ohne Bestätigung, „letzter Winkel" ohne Rückmeldung |
| B11 | P3 | Datumsangaben ohne Jahr |
| C01 | P2 | Tabellenzeilen nicht per Tastatur aufklappbar |
| C02 | P2 | Fokusrahmen in Segment-Buttons abgeschnitten |
| C03 | P2 | Falsche ARIA-Rolle bei „Quelle der Gravity" |
| C04 | P2 | Kontrast von `--text-3` und Status-Farben zu niedrig |
| C05 | P2 | Diagramm blockiert auf Touch-Geräten das Scrollen |
| C06 | P3 | Diagramm ohne Text-Alternative, Tooltip nur per Maus |
| C07 | P3 | Keine Unterstützung für `prefers-reduced-motion` |
| D01 | P2 | Seitenaufbau: Einstellungen stehen vor dem Monitoring |
| D02 | P3 | Lange Hinweistexte in den Kartenköpfen |
| D03 | P3 | Sud-Tabelle: sechs Aktions-Buttons pro Zeile |
| D04 | P3 | Intervall-Feld ohne lesbare Dauer, Schalter-Text „Senden" unklar |
| D05 | P3 | Formel-Hinweis enthält typografisches Minus (U+2212) |
| D06 | P3 | Temperatur ohne Einheit in Diagramm und Tooltip |

---

## A – Funktionale UI-Bugs

### UI-A01 · P1 · Nach SSE-Reconnect fehlen Datensätze bis zum Reload
**Ort:** `app/static/index.html:1096-1099` (`connectEvents`)
**Problem:** Bei einer Unterbrechung des EventSource (Server-Neustart, WLAN, Standby) gehen alle Events während der
Trennung verloren. `onopen` setzt nur den Status auf „live" und lädt nichts nach. Das Dashboard sieht dann aktuell aus,
obwohl Datensätze und Grainfather-Status fehlen.
**Erwartet:** Ab dem zweiten `onopen` werden Config, Sude, Geräte und Readings neu geladen.
**Lösungsvorschlag:** In `onopen` über ein Flag (`let connectedOnce`) ab dem zweiten Öffnen den Ablauf aus `init()`
(ohne Kalibrierung) aufrufen. Dafür die Ladefunktion aus `init()` in eine eigene Funktion `reloadAll()` auslagern.
**Test:**
1. Server und Fake-Gerät (`--interval 5`) starten, Dashboard öffnen.
2. Server beenden, 20 s warten (das Fake-Gerät bricht mit Fehlern ab und muss danach neu gestartet werden), Server und Fake-Gerät wieder starten.
3. In der DB liegen Datensätze, die während der Trennung bzw. kurz nach dem Neustart angekommen sind. Nach dem
   Reconnect zeigen Tabelle und Kacheln dieselbe Anzahl wie `GET /api/readings` (ohne F5).

### UI-A02 · P1 · Live-Re-Render zerstört laufende Eingaben
**Ort:** `index.html:1108-1109` (SSE `reading` → `renderBatches()`), `index.html:958-986`, `index.html:1071-1084`
**Problem:** Jeder empfangene Datensatz eines Suds ruft `renderBatches()` auf. Das baut per `innerHTML` neu auf:
die Sud-Tabelle (ein offenes Umbenennen-Eingabefeld verschwindet), scharfe Bestätigungs-Buttons („Sicher? Daten bleiben",
„N Datensätze löschen?") und die Dropdowns `curBatch` und `assignTarget`, die der User vielleicht gerade offen hat.
Bei kurzem Intervall kann man kaum umbenennen oder löschen.
**Erwartet:** Live-Updates ändern nur die Zähler- und Zeitraum-Zellen. Laufende Interaktionen bleiben erhalten.
**Lösungsvorschlag:** Im SSE-Handler nur die Zellen „Zeitraum" und „Datensätze" der betroffenen Zeile per
`querySelector('tr[data-batch="…"]')` aktualisieren. Alternativ `renderBatches()` überspringen, solange
`#batchRows` ein Eingabefeld oder ein `[data-armed]`-Element enthält, und danach nachholen.
**Test:**
1. Sud starten („Neuen Sud starten"), Fake-Gerät mit `--interval 2`.
2. „umbenennen" klicken und 10 s langsam tippen: Das Feld bleibt erhalten, der Text geht nicht verloren.
3. „mit Daten löschen" einmal klicken: Die Frage bleibt bis zum 4-s-Timeout stehen und springt nicht vorher zurück.
4. Die Zählerspalte des Suds zählt weiter hoch.

### UI-A03 · P1 · Umbenennen: Doppel-Request, Escape speichert evtl. trotzdem [verifizieren]
**Ort:** `index.html:1076-1082`
**Problem:** `done()` hängt an `keydown` (Enter/Escape) **und** an `blur`. Bei Enter wird gespeichert. Danach entfernt
das Re-Render das Eingabefeld, was je nach Browser ein `blur` auslöst. `b.name` ist zu diesem Zeitpunkt noch alt,
deshalb geht ein zweiter PATCH raus. Wenn bei Escape (`renderBatches()`) ebenfalls `blur` feuert, wird **gespeichert statt verworfen**.
**Erwartet:** Genau ein Request bei Enter oder Fokusverlust. Escape verwirft immer.
**Lösungsvorschlag:** `let finished = false;` und in `done()` als erste Zeile `if (finished) return; finished = true;`.
**Test:** In den DevTools unter Network: Umbenennen + Enter ergibt genau 1× `PATCH /api/batches/{id}`.
Umbenennen, Text ändern, Escape ergibt 0 Requests und den alten Namen. Klick daneben speichert (1 Request).

### UI-A04 · P1 · Fehler beim Speichern der Grainfather-Einstellungen sind unsichtbar
**Ort:** `index.html:588-597` (`saveSettings`)
**Problem:** Wenn `PUT /api/settings` fehlschlägt, gibt es nur `console.error`. `renderForward()` setzt danach den
Schalter bzw. das Intervall still zurück. Der User glaubt, er habe z. B. das Senden deaktiviert.
**Erwartet:** Eine sichtbare Fehlermeldung in der Grainfather-Kachel. Schalter und Feld zeigen den Server-Stand.
**Lösungsvorschlag:** Im `catch` `$("tFwdSub").innerHTML = statusBadge("bad", …, "Speichern fehlgeschlagen: …")`
setzen und die Meldung vor dem Überschreiben schützen (siehe A05).
**Test:** Server stoppen und den Schalter „Senden" umlegen: Eine Fehlermeldung steht mindestens 5 s sichtbar, der
Schalter springt in den alten Zustand zurück. Server starten, umlegen: Es erscheint keine Meldung, und der Zustand bleibt nach F5 erhalten.

### UI-A05 · P2 · Statusmeldungen werden sofort überschrieben
**Ort:** `index.html:582` (Fehler bei „Jetzt senden"), `index.html:861` und `1203` (Gravity „gespeichert" / „übernommen"),
`index.html:1126-1130` (SSE `settings`), `index.html:1206` (5-s-Intervall)
**Problem:**
- Der Fehler von „Jetzt senden" landet in `tFwdSub` und wird vom 5-s-`setInterval` → `renderForward()` überschrieben.
- „gespeichert – gilt ab dem nächsten Empfang" wird vom SSE-Event `settings` überschrieben, das `put_settings` selbst
  auslöst (`main.py:280`) → `renderGravity()` → `updateGravityInfo()` ohne Prefix. Je nach Reihenfolge ist die Meldung nie zu sehen.
- „übernommen – noch nicht gespeichert" verschwindet bei jeder weitergeleiteten Sendung (`main.py:482` publiziert `settings`)
  und bei jedem Tastendruck.
**Erwartet:** Rückmeldungen bleiben eine definierte Zeit stehen (z. B. 6 s). „Nicht gespeichert" bleibt stehen, solange `gravityDirty` gilt.
**Lösungsvorschlag:** Kleiner Helfer `flash(elId, html, ms)`, der eine Meldung mit Ablaufzeit hält. Die Render-Funktionen
lassen die Meldung stehen, solange sie gültig ist. Für den Gravity-Bereich bei `gravityDirty && gravMode === "formula"`
dauerhaft den Hinweis „nicht gespeichert" anzeigen.
**Test:** (a) Ohne erreichbares Grainfather-Ziel: Bei einer Fehlerantwort von „Jetzt senden" (z. B. durch Löschen aller
Daten → 404 „Noch kein Datensatz") steht die Meldung ≥ 6 s. (b) Formel speichern: „gespeichert" ist ≥ 4 s sichtbar.
(c) „in Formel übernehmen", dann laufen weitere Sendungen ein: Der Hinweis „noch nicht gespeichert" bleibt.

### UI-A06 · P2 · Ladefehler beim Start wird durch „live" überdeckt
**Ort:** `index.html:1219-1223`
**Problem:** Wenn `init()` fehlschlägt, steht im Status „Fehler beim Laden". Direkt danach ruft der Code
`connectEvents()` auf, und `onopen` überschreibt den Text mit „live". Die Seite ist leer, behauptet aber live zu sein.
**Lösungsvorschlag:** Den Fehlerzustand merken und in `onopen` statt „live" neu laden (passt zu A01).
**Test:** In `get_config` vorübergehend eine Exception werfen oder per DevTools-Request-Blocking `/api/config` blockieren
und neu laden: Der Status zeigt dauerhaft einen Fehler, keine Meldung „live" mit leerer Seite.

### UI-A07 · P2 · Kachel „RSSI im Zeitraum" zeigt veraltete Werte
**Ort:** `index.html:511-526`
**Problem:** Gibt es im neuen Zeitraum keine RSSI-Werte oder gar keine Readings, werden `tRange` und `tRangeSub` nicht
zurückgesetzt. Beim Wechsel z. B. auf ein leeres Gerät, einen leeren Sud oder „6 h" ohne Daten bleiben Min/Ø/Max des vorherigen Zeitraums stehen.
**Lösungsvorschlag:** Im leeren Zweig und im `else` von `if (rssis.length)` `tRange` auf „–" und `tRangeSub` auf
„min / Ø / max" zurücksetzen.
**Test:** Ansicht auf einen leeren Sud stellen (Sud anlegen, keine Daten zuordnen, „anzeigen"): Alle Kacheln zeigen „–",
keine Zahlen aus der vorherigen Ansicht.

### UI-A08 · P2 · Grainfather-Steuerung fehlt bei leerem Zeitraum
**Ort:** `index.html:511-516`
**Problem:** Ohne Readings im Zeitraum kehrt `renderTiles()` zurück, bevor `renderForward()` läuft. `#gfCtl` bleibt
`hidden`, bis das 5-s-Intervall `renderForward()` aufruft. Das Ergebnis ist ein Flackern mit inkonsistentem Text („–" + URL).
**Lösungsvorschlag:** Im leeren Zweig `renderForward()` aufrufen statt `tFwd`/`tFwdSub` von Hand zu setzen.
**Test:** Frische DB, Dashboard öffnen: Schalter, Intervall und „Jetzt senden" sind sofort sichtbar (sofern `GRAINFATHER_URL` gesetzt ist).

### UI-A09 · P2 · Live-Ansicht wächst unbegrenzt, Statistik enthält alte Werte
**Ort:** `index.html:1111` (`state.readings.push`), `index.html:1207`
**Problem:** Im Zeitfenster-Modus (z. B. 6 h) werden neue Readings angehängt, alte aber nie entfernt. Nach Stunden
offener Seite enthalten Empfangsquote, RSSI min/Ø/max, die Tabelle und die Grainfather-Erfolgsquote Werte außerhalb des
gewählten Zeitraums. Der Speicher wächst.
**Lösungsvorschlag:** Bei `state.hours > 0` und nicht `batchView()` vor dem Rendern (beim Push und im 60-s-Intervall)
Readings mit `received_at < now - hours*3600` aus `state.readings` entfernen.
**Test:** Zeitraum „6 h". In der Konsole `state.readings.unshift({...state.readings[0], id: -1, received_at: Date.now()/1000 - 7*3600})`
ausführen und ein neues Reading abwarten: Das künstliche alte Reading ist aus `state.readings` und aus der Tabelle verschwunden.

### UI-A10 · P2 · Geräte-Zähler im Dropdown aktualisieren sich nicht
**Ort:** `index.html:1102-1107`
**Problem:** `dev.count++` ändert nur den State, die `<option>`-Beschriftung „(N)" bleibt stehen. Beim ersten Reading
eines neuen Geräts wird außerdem doppelt gezählt (`loadDevices()` enthält das Reading schon, danach folgt `count++`).
**Lösungsvorschlag:** Die Option-Beschriftungen in einer Funktion `renderDeviceSelect()` erzeugen und nach `count++`
aufrufen. `count++` nur ausführen, wenn das Gerät nicht gerade neu geladen wurde.
**Test:** Fake-Gerät läuft: Die Zahl im Geräte-Dropdown steigt bei jedem Reading um genau 1 und entspricht `GET /api/devices`.
Ein zweites Gerät mit `--name iSpindel-B` starten: Dessen Zähler entspricht ebenfalls der API.

### UI-A11 · P3 · „– V", „– dBm", „–°" bei fehlenden Werten
**Ort:** `index.html:757-759` (Tooltip), `index.html:779` (Tabelle Batterie)
**Problem:** `fmtNum` liefert „–", danach wird die Einheit angehängt.
**Lösungsvorschlag:** Helfer `fmtUnit(v, d, unit)`, der bei `null` nur „–" zurückgibt.
**Test:** `curl -XPOST localhost:8091/ispindel -d '{"name":"iSpindel-Test","angle":30}'`: In Tabellenzeile und Tooltip
stehen nur „–" ohne Einheit.

### UI-A12 · P3 · Gravity-Vorschau nutzt veralteten „letzten Winkel"
**Ort:** `index.html:822-851`, SSE-Handler `reading` (`index.html:1100-1113`)
**Problem:** Die Vorschau „Letzter Winkel … → … SG" wird nur bei Eingabe oder Settings-Event neu berechnet, nicht bei
neuen Readings. Der angezeigte Winkel weicht vom letzten Tabelleneintrag ab.
**Lösungsvorschlag:** Im `reading`-Handler `updateGravityInfo()` aufrufen. Das ist entprellt (250 ms) und vertretbar.
Einen eventuell stehenden Flash-Hinweis aus A05 dabei nicht überschreiben.
**Test:** Modus „eigene Formel" mit gültiger Formel, Fake-Gerät läuft: Der Winkel in der Vorschau entspricht immer der obersten Tabellenzeile.

---

## B – UX & Workflows

### UI-B01 · P1 · Löschen der Auswahl ohne klare Angabe des Umfangs
**Ort:** `index.html:308-325`, `1056-1059`
**Problem:** „Auswahl löschen" fragt nur „Wirklich N löschen?". Ohne Zeitgrenzen, mit Ansicht „Alle Daten" und
abgewähltem Gerätefilter werden **alle Daten aller Geräte und Sude** gelöscht. Die Bestätigung nennt weder Ansicht noch
Gerät noch Zeitraum. Der Button sitzt direkt neben „Zuordnen".
**Erwartet:** Die Bestätigung nennt den Umfang, z. B. „1 234 Datensätze · alle Geräte · alle Daten · ohne Zeitgrenze
endgültig löschen?". Bei „ohne Zeitgrenze" oder „alle Geräte" gibt es eine zusätzliche Hürde: den Text aus `selInfo`
wiederholen oder die Anzahl eintippen.
**Lösungsvorschlag:** Den Text aus `updateSelection()` wiederverwenden. Den Button räumlich von „Zuordnen" absetzen
(`margin-left: auto`) und die Bestätigungsfrist von 4 s auf ca. 6 s erhöhen.
**Test:** „alles", Gerätefilter aus, Ansicht „Alle Daten": Der Bestätigungstext enthält Anzahl, „alle Geräte" und
„ohne Zeitgrenze". Ohne zweite Bestätigung wird nichts gelöscht (Network: kein `POST /api/selection/delete`).

### UI-B02 · P2 · „archivieren" ist beim Zuordnen standardmäßig an
**Ort:** `index.html:322`
**Problem:** Wer einen Zeitraum einem (neuen) Sud zuordnet, archiviert ihn standardmäßig gleich mit. Die Daten
verschwinden dann aus der Standardansicht „Aktuell". Das ist überraschend, gerade beim laufenden Sud
(`main.py:380-383` nimmt ihn dann zusätzlich als „laufend" heraus).
**Lösungsvorschlag:** Checkbox standardmäßig `unchecked`. Ist das Ziel der laufende Sud, „archivieren" deaktivieren
oder einen Hinweis zeigen („beendet den laufenden Sud").
**Test:** Seite neu laden: Die Checkbox ist aus. Ziel = laufender Sud und archivieren an: Ein Hinweis ist sichtbar.

### UI-B03 · P2 · Fehlermeldungen der Sud-Tabelle erscheinen im Auswahl-Bereich
**Ort:** `index.html:1004-1014`
**Problem:** `batchAction` schreibt jeden Fehler in `#selInfo` (Auswahl-Zeile), auch Fehler von Umbenennen, Archivieren,
Löschen und „Laufender Sud". Die Meldung erscheint weit weg von der Aktion und wird beim nächsten `updateSelection()` überschrieben.
**Lösungsvorschlag:** `batchAction(fn, errorTarget)` mit Ziel-Element. Für die Sud-Tabelle eine eigene Statuszeile
unter der Tabelle oder die Meldung in der betroffenen Zeile.
**Test:** Zwei Tabs öffnen, im ersten einen Sud löschen, im zweiten (vor dem Reload-Event, z. B. mit SSE per DevTools
offline geschaltet) „umbenennen" → speichern: Die Meldung „Sud nicht gefunden" erscheint an der Sud-Tabelle.

### UI-B04 · P2 · Validierung nur per Fokus, ohne Meldung
**Ort:** `index.html:1030` (Neuer Sud), `1046` (Zuordnen „neuer Sud"), `1181-1182` (Kalibrierpunkt), `1190` („letzter Winkel")
**Problem:** Bei fehlenden oder ungültigen Eingaben springt nur der Fokus ins Feld, ohne Text, ohne `aria-invalid` und
ohne Grund (z. B. Winkel > 90).
**Lösungsvorschlag:** `aria-invalid="true"` plus roter Rahmen (wie bei `.formula input[aria-invalid]`) und eine kurze
Meldung neben dem Feld, die per `aria-describedby` verknüpft ist. Alternativ native Constraint-Validation
(`required`, `reportValidity()`), weil `min`/`max` schon gesetzt sind.
**Test:** „Neuen Sud starten" mit leerem Namen: Es erscheint eine Meldung, das Feld ist rot markiert und hat `aria-invalid="true"`.
Kalibrierung mit Winkel 95: Die Meldung nennt den Bereich 0–90.

### UI-B05 · P2 · Enter in Namensfeldern löst nichts aus
**Ort:** `index.html:300-306`, `318-325`
**Problem:** `newBatchName` und `assignName` stehen in keinem `<form>`. Enter tut nichts. Die Kalibrierung (ein `<form>`)
verhält sich anders.
**Lösungsvorschlag:** Die Zeilen in `<form>` packen (Submit → bestehender Handler, `preventDefault`). Alternativ ein
`keydown`-Handler für Enter.
**Test:** Namen eintippen + Enter: Der Sud wird angelegt (1× `POST /api/batches`). Bei „Zuordnen" mit neuem Sud: Enter löst die Zuordnung aus.

### UI-B06 · P2 · Historische Ansicht zeigt „überfällig" und Live-Status
**Ort:** `index.html:599-613` (`renderLastSeen`), `543-568` (`renderForward`)
**Problem:** Bei einem archivierten Sud zeigen „Letzter Empfang" „3 T 4 h her" und ein rotes „überfällig seit …".
Die Grainfather-Kachel zeigt „nächster Empfang wird gesendet". Das ist irreführend, denn hier wird nichts erwartet.
**Lösungsvorschlag:** In `batchView()` für einen nicht laufenden Sud „Letzter Empfang" als absolute Zeit ohne
Überfällig-Badge darstellen. Die Grainfather-Kachel zeigt den globalen Zustand, sollte dann aber als „aktuell
(unabhängig von Ansicht)" gekennzeichnet sein. Optional zeigt die Kopfzeile ein Badge „Archivansicht: <Name>".
**Test:** Sud archivieren, „anzeigen": Es gibt kein rotes Überfällig-Badge, und die Ansicht ist als historisch erkennbar.

### UI-B07 · P2 · Tabelle zeigt still nur 300 Zeilen bzw. API max. 20 000
**Ort:** `index.html:341`, `796`, `main.py:341-344`
**Problem:** Die Tabelle zeigt die neuesten 300 Datensätze ohne Hinweis. Bei „Alles" schneidet `/api/readings` ebenfalls
still bei 20 000 Datensätzen ab. Diagramm und Kacheln wirken dann vollständig, sind es aber nicht.
**Lösungsvorschlag:** Unter der Tabelle „neueste 300 von N angezeigt · vollständig per CSV" anzeigen. Bei
`state.readings.length === 20000` einen Hinweis in den Kartenkopf des Diagramms setzen.
**Test:** 350 Readings erzeugen (`--interval 0.05 --count 350`): Der Hinweis „300 von 350" ist sichtbar.

### UI-B08 · P3 · Beschriftungen im Bereich Sude/Auswahl sind unklar
**Ort:** `index.html:308-325`
**Problem:** Die Zeilen heißen „Auswahl" und „Auswahl …". Die Buttons „= Diagramm" und „alles" erklären sich nicht.
Der Zusammenhang „Auswahl ⊂ aktuelle Ansicht" ist nur im README erklärt.
**Lösungsvorschlag:** „Zeitraum wählen" bzw. „Mit Auswahl:" verwenden. Buttons in „Zeitraum aus Diagramm" und
„Zeitgrenzen entfernen" umbenennen. In `selInfo` die Ansicht prominent nennen (wird schon gemacht, steht aber hinter der Anzahl).
**Test:** Sichtprüfung. Alle Buttons haben einen selbsterklärenden Text, die `title`-Tooltips sind nicht mehr nötig.

### UI-B09 · P3 · Zeitraum-Buttons in der Sud-Ansicht deaktiviert, ohne Erklärung
**Ort:** `index.html:472`
**Problem:** In einer Sud-Ansicht sind die Zeitraum-Buttons deaktiviert. Der zuvor gewählte bleibt `aria-pressed=true`
hervorgehoben, als würde er gelten.
**Lösungsvorschlag:** In der Sud-Ansicht `aria-pressed` entfernen und `title="in der Sud-Ansicht wird der ganze Sud gezeigt"`
setzen, oder die Gruppe ausblenden.
**Test:** Sud „anzeigen": Kein Zeitraum-Button wirkt aktiv, und ein Tooltip oder Hinweis erklärt den Grund.

### UI-B10 · P3 · Kalibrierpunkt „entfernen" ohne Bestätigung, „letzter Winkel" ohne Rückmeldung
**Ort:** `index.html:899`, `1192-1196`, `1188-1191`
**Problem:** „entfernen" ist als `danger` gestylt, löscht aber sofort. Das ist inkonsistent zu den anderen Danger-Buttons,
und ein versehentlicher Klick vernichtet eine Referenzmessung. „letzter Winkel" tut ohne Reading mit Winkel nichts.
**Lösungsvorschlag:** Für `entfernen` `confirmed()` nutzen, oder besser eine Undo-Meldung „Punkt entfernt – rückgängig".
`calLast.disabled`, solange kein Reading mit `angle` vorhanden ist.
**Test:** Einmal „entfernen" klicken: Der Punkt ist noch da. Leere DB: „letzter Winkel" ist deaktiviert.

### UI-B11 · P3 · Datumsangaben ohne Jahr
**Ort:** `index.html:383` (`fmtTime`), verwendet in Sud-Zeitraum (`975`) und `selInfo` (`950`)
**Problem:** Archivierte Sude aus dem Vorjahr sind nicht unterscheidbar.
**Lösungsvorschlag:** Eine zweite Formatierung `fmtDate` mit Jahr für Sud-Zeiträume und die Auswahl-Info. Die
Live-Tabelle kann ohne Jahr bleiben.
**Test:** Sud mit Daten von vor über einem Jahr (per SQL `received_at` zurückdatieren): Der Zeitraum zeigt das Jahr.

---

## C – Barrierefreiheit & Bedienbarkeit

### UI-C01 · P2 · Tabellenzeilen nicht per Tastatur aufklappbar
**Ort:** `index.html:773-781`, `1151-1158`
**Problem:** `tr.row` reagiert nur auf Klick. Es gibt kein `tabindex`, keinen Tastatur-Handler und kein `aria-expanded`.
Rohdaten und Grainfather-Antwort sind per Tastatur bzw. Screenreader unerreichbar.
**Lösungsvorschlag:** In der ersten Zelle einen `<button class="link" aria-expanded="…" aria-controls="detail-{id}">`
mit der Zeit als Text. Der Zeilenklick bleibt als Komfortfunktion erhalten. Fokus nach dem Re-Render wiederherstellen
(der Re-Render aus A02/A09 darf den Fokus nicht verlieren).
**Test:** Nur mit Tastatur: Tab bis zur ersten Zeile, Enter klappt die Details auf, `aria-expanded="true"`, ein weiteres
Enter klappt sie zu. Der Fokus bleibt auch nach einem eintreffenden Live-Reading auf dem Button.

### UI-C02 · P2 · Fokusrahmen in Segment-Buttons abgeschnitten
**Ort:** `index.html:74-77` (`.seg { overflow: hidden }`)
**Problem:** Der Standard-Fokusring der Buttons in `#range`, `#metric` und `#gravMode` wird durch `overflow: hidden` abgeschnitten.
Global fehlt außerdem ein `:focus-visible`-Stil für die selbst gestylten Controls (Switch mit `appearance: none`).
**Lösungsvorschlag:** `overflow: hidden` entfernen und die Radien über `:first-child`/`:last-child` setzen. Global
`:focus-visible { outline: 2px solid var(--series); outline-offset: 2px; }`.
**Test:** Mit Tab durch alle Segment-Buttons und den Schalter „Senden": Ein vollständiger Fokusring ist in Light und Dark sichtbar.

### UI-C03 · P2 · Falsche ARIA-Rolle bei „Quelle der Gravity"
**Ort:** `index.html:212-215`, `805-809`
**Problem:** `role="radiogroup"` mit Kindern vom Typ `<button aria-pressed>`. Screenreader erwarten `role="radio"` plus
`aria-checked` und Pfeiltasten-Navigation.
**Lösungsvorschlag:** Einfachste Lösung: `role="group"` (wie bei `#range` und `#metric`) und `aria-pressed` beibehalten.
**Test:** Accessibility-Tree in den DevTools: Die Gruppe hat die Rolle `group`, die Buttons melden „gedrückt" bzw. „nicht gedrückt".

### UI-C04 · P2 · Kontrast von `--text-3` und Status-Farben zu niedrig
**Ort:** `index.html:9-25`
**Gemessen (WCAG-Kontrast, Light-Theme):**

| Farbe | auf | Kontrast | Soll |
|---|---|---|---|
| `--text-3` #7a7974 | `--surface` #fcfcfb | 4.25 | 4.5 (Text 11–12 px: Hinweise, Achsen, `.muted`) |
| `--text-3` #7a7974 | `--bg` #f4f4f2 | 3.96 | 4.5 (`.muted` in aufgeklappten Detailzeilen) |
| `--good` #0ca30c | `--surface` | 3.27 | 3.0 Icon ok · 4.5, falls je als Textfarbe |
| `--warning` #fab219 | `--surface` | 1.79 | 3.0 (Status-Icons, Diagramm-Bänder) |
| `--border` #e2e1dc | `--surface` | 1.28 | 3.0 für Formularfeld-Grenzen (WCAG 1.4.11) |

Dark-Theme `--text-3` auf `--surface`: 5.29 (ok).
**Lösungsvorschlag:** `--text-3` auf ca. `#6b6a65` abdunkeln (≥ 4.5 auf beiden Flächen). `--warning` nur zusammen mit
dunklerem Icon-Strich verwenden oder für Icons eine dunklere Variante (`--warning-ink: #9a6a00`) einführen.
Eingabefelder bekommen eine eigene, dunklere Rahmenfarbe (`--input-border`, ≥ 3:1).
**Test:** Kontrastberechnung (Skript oder DevTools-Kontrastanzeige) für alle Paare in der Tabelle erfüllt das Soll.
Das Dark-Theme bleibt ≥ 4.5.

### UI-C05 · P2 · Diagramm blockiert auf Touch-Geräten das Scrollen
**Ort:** `index.html:123` (`#chart { touch-action: none }`)
**Problem:** Auf dem Smartphone lässt sich die Seite nicht scrollen, wenn der Finger auf dem 320 px hohen Diagramm landet.
Bei schmalen Displays ist das ein großer Teil der Seite.
**Lösungsvorschlag:** `touch-action: pan-y`. Horizontales Ziehen zeigt dann den Tooltip (`pointermove` funktioniert
weiter), vertikal wird gescrollt.
**Test:** DevTools-Gerätemodus (z. B. 390×844, Touch): Auf dem Diagramm nach oben wischen scrollt die Seite, horizontal
ziehen zeigt den Tooltip.

### UI-C06 · P3 · Diagramm ohne Text-Alternative, Tooltip nur per Maus
**Ort:** `index.html:270`, `739-771`
**Problem:** `role="img"` ist nur mit dem Titel beschriftet. Werte sind für Screenreader und Tastatur-Nutzer nicht erreichbar.
**Lösungsvorschlag:** `aria-describedby` auf eine visuell versteckte Zusammenfassung („24 h, 288 Werte, min −82, max −61,
letzter −70 dBm, 3 Lücken"), die `renderChart()` mit aktualisiert. Die Tabelle dient als Daten-Alternative.
**Test:** Accessibility-Tree: Das Diagramm hat eine Beschreibung mit aktuellen Werten, die sich bei Metrik-Wechsel ändert.

### UI-C07 · P3 · Keine Unterstützung für `prefers-reduced-motion`
**Ort:** `index.html:148-149` (Flash-Animation), `913`, `1066`, `1204` (`behavior: "smooth"`)
**Lösungsvorschlag:** `@media (prefers-reduced-motion: reduce) { .flash td { animation: none } }` und im JS
`behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"`.
**Test:** DevTools → Rendering → „Emulate prefers-reduced-motion: reduce": Kein Flash, Sprünge ohne Animation.

---

## D – Layout, Informationsarchitektur, Texte

### UI-D01 · P2 · Seitenaufbau: Einstellungen stehen vor dem Monitoring
**Ort:** `index.html:205-254` (Gravity-Karte) vor dem Diagramm (`256`)
**Problem:** Im Alltag schaut man auf Kacheln, Diagramm und Tabelle. Die Gravity-Konfiguration ändert man selten,
sie schiebt das Diagramm aber unter den ersten Bildschirm (bei 1366×768 sowieso, auf dem Handy erst recht).
**Lösungsvorschlag:** Reihenfolge: Kacheln → Diagramm → Tabelle → Gravity an Grainfather → Sude & Archiv. Die
Gravity-Karte zeigt eingeklappt eine Zusammenfassung („Wert der iSpindel · als SG") und klappt per `<details>` auf.
Den Zustand in `localStorage` merken (`savePref`).
**Test:** Bei 1366×768 sind Kacheln und Diagramm ohne Scrollen sichtbar. Die Gravity-Zusammenfassung stimmt mit `GET /api/config` überein.
`scrollIntoView` aus `calApply` (`1204`) und `useAngleForCalibration` (`913`) klappt die Karte vorher auf.

### UI-D02 · P3 · Lange Hinweistexte in den Kartenköpfen
**Ort:** `index.html:208`, `297`
**Problem:** Die Hinweise sind satzlang und brechen auf schmalen Displays über mehrere Zeilen. Sie wiederholen
README-Inhalte und schwächen die Überschriften.
**Lösungsvorschlag:** Auf ein Stichwort kürzen und den Rest in ein `<details>`/„?"-Popover oder unter das Formelfeld verschieben.
**Test:** Bei 390 px Breite ist jeder Kartenkopf höchstens 2 Zeilen hoch.

### UI-D03 · P3 · Sud-Tabelle: sechs Aktions-Buttons pro Zeile
**Ort:** `index.html:976-983`
**Problem:** Sechs Buttons pro Zeile, darunter zwei destruktive direkt nebeneinander. Die Tabelle scrollt horizontal.
**Lösungsvorschlag:** Primäre Aktionen sichtbar lassen (anzeigen, als laufend / archivieren). Den Rest in ein „⋯"-Menü
packen (`<details>` mit Liste), die destruktiven Aktionen abgesetzt ans Ende.
**Test:** Bei 1024 px Breite passt die Sud-Tabelle ohne horizontales Scrollen. Alle Aktionen sind per Tastatur erreichbar.

### UI-D04 · P3 · Intervall-Feld ohne lesbare Dauer, Schalter-Text „Senden" unklar
**Ort:** `index.html:198-199`, `1165-1169`
**Problem:** „max. alle 900 s" muss man selbst umrechnen. Ungültige Eingaben werden still zurückgesetzt. „Senden" als
Schalterbeschriftung ist leicht mit „Jetzt senden" zu verwechseln.
**Lösungsvorschlag:** Neben dem Feld `= 15 min` (`fmtDuration`) anzeigen. Den Schalter „Automatisch weiterleiten"
nennen. Ungültige Eingaben mit `aria-invalid` und Hinweis behandeln (vgl. B04). Optional Grainfathers 15-min-Grenze
als Hinweis anzeigen, wenn der Wert < 900 ist.
**Test:** Wert 600 eingeben: Neben dem Feld steht „= 10 min" und ein Hinweis zur 15-min-Grenze. Wert −5 eingeben: sichtbarer Fehler.

### UI-D05 · P3 · Formel-Hinweis enthält typografisches Minus
**Ort:** `index.html:208` („+ − * / ^")
**Problem:** U+2212 im Hinweis. Wer das Zeichen kopiert, bekommt einen Syntaxfehler.
**Lösungsvorschlag:** ASCII `-` im `<code>` verwenden. Optional akzeptiert `compile_formula` U+2212 als `-`
(`app/gravity.py`, inkl. Test in `tests/test_app.py`).
**Test:** Hinweistext enthält kein U+2212. Optional: Preview mit `1−0.001*tilt` liefert 200.

### UI-D06 · P3 · Temperatur ohne Einheit in Diagramm und Tooltip
**Ort:** `index.html:347` (`label: "Temperatur"`), `758`
**Problem:** Die Tabelle zeigt `temp_units` (C/F), Diagrammtitel und Tooltip zeigen nur „°".
**Lösungsvorschlag:** Die Einheit aus dem letzten Reading übernehmen („Temperatur (°C)").
**Test:** Diagramm „Temperatur": Der Titel zeigt „Temperatur (°C)", der Tooltip „19,5 °C".

---

## Abschluss-Checkliste pro Befund

- [ ] Reproduziert (vorher), Fix umgesetzt, Test-Schritte aus dem Befund bestanden (nachher)
- [ ] Light- **und** Dark-Theme geprüft (`document.documentElement.dataset.theme = "dark"` in der Konsole)
- [ ] Breiten 390 px und 1366 px geprüft (DevTools-Gerätemodus)
- [ ] Keine Konsolenfehler, `pytest` grün
- [ ] README angepasst, falls sich sichtbares Verhalten ändert (z. B. B02, D01, D04)
