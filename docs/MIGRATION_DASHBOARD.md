# Migration des Wächter-Dashboards auf das gemeinsame Designsystem

Grundlage: `plugwhen/docs/DESIGN_DASHBOARD.md`, Abschnitt 8 („Migration Wächter“), Farbpalette (Abschnitt 2) und die Regel
„keine Schrift unter 13 px“ (Abschnitt 3). Zweig `dashboard-designsystem`, nicht für das nächste Release.

## Was gleich bleibt

- Aktion `viertelstunden_waechter.create_dashboard`: antwortet weiter nur mit `{"views": [...]}`, schreibt in kein Dashboard,
  dieselbe Meldung in der Glocke. `__init__.py` bleibt unverändert.
- Entity-IDs, `ENTITY_KEYS`, Verhalten der Regelung: unverändert. Neu sind nur Attribute `chart` und `chart_alt` an neun
  Sensoren (nicht aufgezeichnet, `_unrecorded_attributes`).
- **Reiterpfade bleiben** `waechter`, `heute`, `statistik` (Lesezeichen und Links am Handy funktionieren weiter). Sie werden
  dem passenden Inhalt zugeordnet (siehe unten); die Reihenfolge wird Heute, Woche, Einstellungen.
- Alle bisherigen Einstellkacheln und Zusatzfunktionen bleiben erreichbar, jetzt im Reiter „Einstellungen“.
- Die 0.16.0-Zeilen bleiben: wirksame Grenze mit Begründung, Hinweis „kein Benachrichtigungsdienst“ (direkt unter dem
  Schalter „Meldung bei Eingriff“), „Wallbox vom Wächter pausiert“.
- Karte „Quellen im Vergleich“ nur mit evcc, Karte „Vorsorgliche Sperre“ nur mit Anlaufleistung, Karte „Passt dazu:
  Plugwhen“ nur ohne Plugwhen, Plan des Auto-Planers statt des eigenen Plans (entweder Planer oder Wächter).

## Reiter

| Reiter | Pfad | Symbol | Inhalt |
|---|---|---|---|
| Heute | `heute` | `mdi:shield-check-outline` | Was jetzt los ist, diese Viertelstunde, die Viertelstunden von heute, die nächsten 24 Stunden, letzte Eingriffe, Geräte-Check (klein) |
| Woche | `statistik` | `mdi:calendar-week` | höchste Viertelstunde je Tag, Wochenprofil, Monate mit Kosten und Ersparnis, Wochenbericht |
| Einstellungen | `waechter` | `mdi:tune` | alle Einstellungen und Zusatzfunktionen, Prognose und Wetter, Ladeplan, Quellen, Geräte-Check, Rückmeldung |

Abweichung von Plugwhen (Pfade `plugwhen`, `woche`, `einstellungen`): Die Pfade des Wächters bleiben, damit das
Neu-Erstellen nichts bricht. „Statistik“ hieß schon bisher der Reiter mit den Wochen- und Monatsgrafiken; „waechter“ war der
Reiter mit den Einstellungen oben.

## Karten im Einzelnen

### Heute (höchstens sechs Abschnitte)

1. **Was jetzt los ist** (`mdi:shield-check-outline`): eine Aussage als Überschrift aus dem Status („Alles im Rahmen“, „Der
   Wächter greift ein“, „Würde eingreifen – nur beobachtet“, „Messwerte fehlen“ …) mit einer Zeile Steuerung und Stand
   (`<small>`: Betriebsart, wirksame Grenze, pausierte Wallbox). Darunter die Kacheln Status und Netzbezug jetzt (nur mit
   eigenem Sensor) und die Grafik **Diese Viertelstunde** (bisher `now_bar`): Hauptzahl groß, `fortschritt` mit Zielmarke,
   Grenze gestrichelt, Farbe nach Status plus Zeichen (✓ / ⚠ / ✕).
2. **Die Viertelstunden von heute** (bisher `today_quarters`): oben drei Kennzahl-Kacheln (Spitze heute, Spitze im Monat,
   Eingriffe heute; vier Kacheln wurden am Handy abgeschnitten), darunter 96 Säulen 0–24 Uhr in Petrol, über der Grenze rot,
   Grenze gestrichelt. Vor der ersten fertigen Viertelstunde: „lernt noch“.
3. **Die nächsten 24 Stunden** (bisher Reiter Statistik, `forecast`): nächstes Risiko als Satz, Säulen je Stunde (typisch
   voll, höchstens hell, nur der Teil über dem Ziel rot), Ziel gestrichelt. Nur bei eingeschalteter Lastprognose.
4. **Letzte Eingriffe**: die letzten sechs Eingriffe von heute als Zeitstrahl (Uhrzeit, Marke voll = geschaltet,
   gestrichelt = nur beobachtet); die Erklärung des Tages nur mit eingeschaltetem KI-Erklärer.
5. **Passt dazu: Plugwhen** (nur ohne Plugwhen, wie bei Plugwhen am Ende der Übersicht).

### Woche

1. **Höchste Viertelstunde je Tag** (bisher `daily`, 6 Wochen): zwei Kacheln (höchste Viertelstunde, Tage über der Grenze),
   42 Säulen, über der Grenze rot mit ✕, Montage beschriftet.
2. **Typisches Wochenprofil** (bisher `profile`): zwei Felder (typisch, höchste Werte), 7 Zeilen à 20 px, Rampe von Petrol
   (wenig) bis Gelb (viel), über dem Ziel rot. Nur mit Lastprognose.
3. **Monate** (bisher `months`): Säulen je Monat mit Wert, gestrichelter Umriss = Schätzung ohne Wächter, über der Grenze
   rot mit ✕; darunter **Kosten und Ersparnis** als drei Kacheln, nur bei eingeschalteter Kostenberechnung.
4. **Letzter Wochenbericht**: drei Kacheln (höchste Viertelstunde, Tage über der Grenze, Eingriffe), der Text klein
   darunter; vorher ein Satz, wann der erste kommt.

### Einstellungen

1. **Einstellungen** (`mdi:tune`): Betriebsart, Strategie, Grenze, Sicherheitsabstand; Untertitel „Zusatzfunktionen und
   Preise“: Erreichte Spitze als Grenze, Meldung bei Eingriff, darunter wirksame Grenze, Hinweis Benachrichtigungsdienst und
   Pause (wie 0.16.0), dann Kosten, Lastprognose, Vorausschauend, Akku-Reserve, KI-Erklärer, Vorwarnung, Glätten,
   Wochenbericht, Leistungspreise und Schwelle. Alles als Kachel über die ganze Breite (Feldtest 17.11.2026).
2. **Prognose und Wetter**: Schalter Wetterkorrektur, Wetterkorrektur als Grafik (Balken „x von 14 Tagen“,
   Außentemperatur, gelernte Werte als Kacheln); nicht eingerichtet oder aus: ein Satz. Darunter klein das Prognose-Protokoll.
3. **Ladeplan fürs Auto** (eigener Plan mit seinen zwei Schaltern) oder **Ladeplan vom Auto-Planer**.
4. **Quellen** (nur mit evcc oder Anlaufleistung): Quellen im Vergleich, vorsorgliche Sperre.
5. **Geräte-Check** (auch klein auf Heute, nach „Letzte Eingriffe“: Gesamtzeile, Befunde zuerst, Chips, Zahl der Lernenden;
   bei „kein Check“ steht der Grund): Status-Kachel, je Gerät eine Zeile mit Status-Pille (✓ / ⚠ / ⓘ), beim Lernen ein Balken „3 von 15
   Ladehüben“, Befunde mit Zeichen; ohne Teilen oder vor der ersten Prüfung der bisherige Satz. Schalter „Anonyme Daten teilen“.
6. **Rückmeldung**: Text, Senden, Fehlerbericht, Anonyme Daten teilen.

## Was wird Grafik statt Text

Ergänzung des Nutzers (27.11.2026): aufgeräumt wie Plugwhen, mehr Grafiken als Texte und Listen; Text nur als kurze
Beschriftung.

| Bisher | Jetzt |
|---|---|
| Status-Kachel und Zeilen „Wirksame Grenze …“ oben | Aussage als Überschrift („Alles im Rahmen“), eine kleine Zeile, Grafik mit großer Zahl |
| Balken „Prognose / Ziel“ mit Legende als Satz | Hauptzahl 30 px, Balken mit Zielmarke (Dreieck), Grenze gestrichelt, Ampel mit Zeichen |
| Kacheln Spitze heute, Spitze im Monat, Eingriffe heute (zweimal) | drei Kennzahl-Kacheln in der Grafik der Viertelstunden |
| Liste „Letzte Eingriffe“ (Text) | Zeitstrahl |
| Legenden als lange Sätze unter jeder Grafik | Legende mit Formen in der Grafik, höchstens zwei Zeilen |
| Wetterkorrektur als Textabsatz mit Zahlen | Balken bis 14 Tage, Kacheln Heizen / Kühlen / Güte |
| Geräte-Check als Aufzählung | Zeile je Gerät mit Status-Pille und Lernbalken |
| Wochenbericht als Text | drei Kacheln, Text klein darunter |
| Monate, Tagesspitzen als Tabellen (früher) | Säulen mit Werten, Überschreitung rot mit ✕ |

Text bleibt, wo er etwas erklärt, das keine Zahl ist: nächstes Risiko (ein Satz), Hinweis zur Grenze, Hinweis
Benachrichtigungsdienst, Ladeplan, Quellen im Vergleich (Grafik plus Warnsätze), vorsorgliche Sperre (Entwurf),
Erklärung des Tages, Rückmeldung.

## Was wegfällt

- Die bisher schon nicht mehr verwendeten Markdown-Tabellen und Blockzeichen-Grafiken in `dashboard.py`
  (`_config_markdown`, `_peaks_markdown`, `_weeks_markdown`, `_months_markdown`, `_interventions_markdown`,
  `_profile_markdown`, `_forecast_markdown`, `_today_markdown`, `_car_plan_markdown`): keine Tabelle mehr im Dashboard.
- Die im Template gebauten SVG (`dashboard_charts.py`: `forecast`, `profile`, `daily`, `months`, `now_bar`,
  `today_quarters`, 720 px, eigene Farben). Sie werden in Python an den Sensoren gebaut (`dashboard_bilder.py`, Abschnitt 8.2):
  testbar, kein Template-Fehler im strengen Modus, schneller im Browser. `dashboard_charts.sources` bleibt im Template (liest
  den Netzsensor live), wird aber auf 400 px, 13 px und die Palette umgestellt.
- Die doppelten Kacheln (Status, Spitzen und Eingriffe standen in zwei Reitern).

## Woher die Grafiken kommen

| Grafik | Sensor (`ENTITY_KEYS`) | Attribut |
|---|---|---|
| Diese Viertelstunde | `forecast` | `chart`, `chart_alt` |
| Viertelstunden von heute | `last_quarter` | `chart`, `chart_alt` |
| Nächste 24 Stunden | `forecast_peak` | `chart`, `chart_alt` |
| Wochenprofil | `forecast_now` | `chart`, `chart_alt` |
| Höchste Viertelstunde je Tag | `today_peak` | `chart`, `chart_alt` |
| Monate | `month_peak` | `chart`, `chart_alt` |
| Letzte Eingriffe | `interventions_today` | `chart`, `chart_alt` |
| Wetterkorrektur | `forecast_now` | `weather_chart`, `weather_chart_alt` |
| Geräte-Check | `device_check` | `chart`, `chart_alt` |
| Geräte-Check klein (Reiter Heute) | `device_check` | `today_chart`, `today_chart_alt` |
| Wochenbericht | `weekly_report` | `chart`, `chart_alt` |

Fehlen Daten, ist `chart` `None`: die Karte (`show_empty: false`) sagt „lernt noch“ oder bleibt weg. Ein Fehler beim
Zeichnen lässt nur die Grafik weg, nie den Sensor. Die Grafik wird nur neu gezeichnet, wenn sich ihre Werte ändern.

## Tests

- `tests/test_ui_bausteine.py`: Kopie mit Akzent Petrol, sonst gleich wie Plugwhen; keine Schrift unter 13 px, Breite 400,
  gültiges XML.
- `tests/test_dashboard_bilder.py`: jede Grafik mit Beispieldaten und ohne Daten, 400 px, keine Schrift unter 13 px, gültiges
  XML, `<title>` und Alternativtext, nichts ragt über den Rand.
- `tests/test_dashboard.py` angepasst: Reiterpfade, alle Entitäten, alle Einstellkacheln, Jinja rendert gegen Beispielzustände
  (auch ohne Sensoren), Karten ohne Inhalt werden ausgeblendet, keine Tabelle, 0.16.0-Zeilen.
- `tests/install/coord_dashboard_test.py` (Docker, mit den Koordinatortests): jeder Sensor liefert seine Grafik, ohne
  Daten keine, nur neu gezeichnet bei neuen Zahlen, ein Fehler bricht den Sensor nicht, Grafiken werden nicht aufgezeichnet.
- `tests/install/itest.py` (läuft später): erwartete Pfade neu, eine Karte mit `show_empty: false` darf leer rendern.
