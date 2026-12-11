"""Builds a ready-made dashboard for the guard (pure Python, no Home Assistant imports).

`build_views(ids, lang)` gets the entity ids of this installation (key -> entity id, resolved through the entity
registry, so they are right whatever the language or the name of the device) and returns Lovelace views.
Only standard cards are used (heading, tile, markdown, entities): no custom card needs to be installed. The graphics are
drawn at the sensors (dashboard_bilder.py, attribute `chart`) and shown as an image; the design is the one of Plugwhen
(docs/MIGRATION_DASHBOARD.md).
"""

from __future__ import annotations

import json
from typing import Any

try:
    from . import dashboard_charts as charts
    from .berater import erklaerung
except ImportError:  # imported as a plain module (tests)
    import dashboard_charts as charts
    from berater import erklaerung

TEXTS: dict[str, dict[str, str]] = {
    "de": {
        "view_main": "Wächter", "view_stats": "Statistik und Prognose",
        "intro": "**Nur beobachten** = der Wächter entscheidet und schreibt mit, schaltet aber nichts. „Aktiv“ ist gesperrt, solange die Sperre aus den allgemeinen Einstellungen an ist.",
        "settings": "Einstellungen", "features": "Zusatzfunktionen und Preise",
        "weather": "Wetterkorrektur", "weather_on": "Wetterkorrektur der Prognose",
        "weather_none": "Keine Wetter-Entität und kein Außentemperatur-Sensor in den Einstellungen gewählt: die Prognose bleibt ohne Wetter.",
        "weather_off": "Die Wetterkorrektur ist ausgeschaltet: es werden keine Temperaturen gelernt und nichts korrigiert.",
        "weather_outdoor": "Außentemperatur", "weather_hours": "Stunden Vorhersage", "weather_learned": "Gelernt aus",
        "weather_days": "von mindestens 14 vollen Tagen", "weather_heat": "Heizen", "weather_cool": "Kühlen", "weather_fit": "Güte",
        "weather_learning": "Wetterkorrektur: lernt noch", "weather_of14": "von 14 Tagen mit Temperatur",
        "weather_flat": "Wetterkorrektur: nichts zu korrigieren", "weather_flat_days": "Tage gelernt, kein Einfluss der Temperatur erkennbar, keine Korrektur nötig",
        "weather_wx": "Wetterkorrektur: wartet auf Temperatur", "weather_wx_days": "Tage gelernt, gerade keine Temperatur für die nächsten Stunden, wirkt wieder, sobald eine kommt",
        "now_basis": "Basis: der Netzbezug bisher in dieser Viertelstunde plus die laufende Last (Mittel des Netzbezugs der letzten Minute) für den Rest der Viertelstunde, nicht der Verlauf der letzten Stunden. Diese Hochrechnung springt, wenn gerade eine große Last startet (zum Beispiel Laden mit 11 kW), auch wenn die Stunden davor ruhig waren. Ruhiger wird sie mit dem Schalter „Prognose am Anfang glätten“.",
        "largest_load": "Größte laufende Last deiner Geräte", "saved_budget": "Gespartes Budget der Viertelstunde nutzen (Beta, mehr Risiko von Spitzen)",
        "weather_active": "Die Korrektur wirkt jetzt auf die Prognose.", "weather_waiting": "Die Korrektur wirkt, sobald genug volle Tage mit Temperatur vorliegen (und die Steigung nicht null ist).",
        "src_title": "Quellen im Vergleich", "src_own": "Dein Sensor", "src_evcc": "evcc", "src_counts": "es gilt",
        "src_reserve": "Reserve", "src_differ": "Dein Sensor und evcc zeigen deutlich verschiedenen Bezug. Der Wächter regelt mit deinem Sensor.",
        "src_twice": "Eine Wallbox scheint doppelt eingetragen (als Wallbox und als evcc-Ladepunkt).", "src_down": "evcc liefert gerade keinen Netzbezug.",
        "pc_title": "Vorsorgliche Sperre (Entwurf)", "pc_set": "Anlauf", "pc_locked": "jetzt vorsorglich gesperrt",
        "pc_observed": "wäre jetzt gesperrt (beobachtet)", "pc_unset": "Anlaufleistung nicht eingetragen",
        "pc_none": "Kein Gerät mit Anlaufleistung (oder die Werte fehlen noch).",
        "now": "Jetzt", "costs": "Kosten und Ersparnis", "forecast": "Prognose 24 Stunden",
        "profile": "Typisches Wochenprofil", "peaks": "Spitzen", "months": "Monate", "interventions": "Eingriffe je Tag",
        "mode": "Betriebsart", "strategy": "Strategie", "limit": "Grenze (kW)", "margin": "Sicherheitsabstand (kW)",
        "paid_peak": "Erreichte Spitze als Grenze", "eff_limit": "Wirksame Grenze", "paused": "Wallbox vom Wächter pausiert (Beta)", "notify": "Meldung bei Eingriff", "costs_on": "Kosten und Ersparnis berechnen",
        "forecast_on": "Lastprognose lernen und anzeigen", "price_low": "Leistungspreis bis Schwelle",
        "price_high": "Leistungspreis über Schwelle", "threshold": "Preisschwelle (kW)",
        "status": "Status", "prognosis": "Prognose Viertelstunde", "allowed": "Erlaubt jetzt", "so_far": "Viertelstunde bisher",
        "last": "Letzte Viertelstunde", "peak_today": "Spitze heute", "peak_month": "Spitze im Monat", "iv_today": "Eingriffe heute",
        "cost_month": "Leistungspreis diesen Monat", "cost_without": "Ohne Wächter (Schätzung)", "saving_month": "Ersparnis Monat",
        "saving_year": "Ersparnis Jahr", "saved_now": "Entlastung jetzt",
        "typical_now": "Typisch jetzt", "expected_peak": "Erwartete Spitze 24 h", "next_risk": "Nächstes Risiko",
        "risk_none": "keines in den nächsten 24 Stunden", "risk_today": "heute", "risk_up_to": "bis",
        "reserve_on": "Akku-Reserve vor Spitzen", "ai_on": "KI-Erklärer",
        "ai_title": "Erklärung des Tages", "ai_none": "Noch keine Erklärung. Der Erklärer schreibt abends um 21 Uhr, wenn er eingeschaltet und in den Einstellungen eine KI-Aufgabe gewählt ist.",
        "expl_from": "Erklärung vom", "expl_next": "Die Erklärung für heute kommt abends um 21 Uhr.", "expl_error": "Die Erklärung konnte nicht erstellt werden",
        "predictive": "Vorausschauend drosseln", "prewarn": "Vorwarnung vor Eingriff", "smooth_on": "Prognose am Anfang glätten","weekly_on": "Wochenbericht (montags)", "weekly": "Letzter Wochenbericht",
        "no_report": "Noch kein Wochenbericht (der erste kommt am Montag, sobald Daten einer Woche da sind).",
        "check_title": "Geräte-Check", "check_state": "Geräte-Check", "check_share": "Anonyme Daten teilen",
        "check_off": "**Geräte-Check ist aus.** Dir entgeht eine Meldung, wenn die Wallbox plötzlich nur noch mit 2 Phasen lädt, "
                     "der Akku weniger speichert oder die Wärmepumpe mehr Strom braucht als sonst.\n\n"
                     "Einschalten: Schalter *Anonyme Daten teilen*. Gesendet werden nur Messwerte, nie Namen oder Passwörter.",
        "check_ok": "alles gut", "check_learning": "lernt noch", "check_none": "kein Check (zu unterschiedlich oder nichts zu prüfen)",
        "check_of": "von", "check_n_charges": "gemessenen Ladungen", "check_n_swings": "Ladehüben ab 40 %",
        "check_n_runs": "Läufen ab 10 Minuten", "check_n_heat_days": "Heiztagen unter 15 °C", "check_n_days": "Tagen mit Verbrauch",
        "check_wait": "Die erste Prüfung kommt im Lauf der nächsten Stunde.", "check_last": "Zuletzt geprüft",
        "check_confirm": "Neu in 0.15: Der Geräte-Check sendet dafür einmal am Tag Messwerte der Geräte. Bitte einmal bestätigen.",
        "check_repairs": "Zu den Reparaturen",
        "check_why_unsteady": "Leistung zu unterschiedlich (wechselnde Geräte an dieser Steckdose). Ein Gerät je Steckdose gibt einen Check.",
        "check_today_off": "**Geräte-Check:** nur mit *Anonyme Daten teilen*. So schaltest du ihn ein: Reiter *Einstellungen* → "
                           "Karte *Rückmeldung und Daten teilen* (oder *Geräte-Check*) → Schalter *Anonyme Daten teilen* einschalten.",
        "check_today_none": "Zurzeit lässt sich kein Gerät prüfen (zu unterschiedlich oder nichts zu prüfen).",
        "check_today_more": "Alle Geräte und Zahlen: Reiter *Einstellungen*.",
        "view_today": "Heute", "now_title": "Jetzt", "now_of": "Prognose dieser Viertelstunde / Ziel", "legend_now": "Weißer Strich = Ziel, roter gestrichelter Strich = Grenze. Grün = sicher darunter, gelb = knapp, rot = über der Grenze.", "quarters_title": "Die Viertelstunden von heute", "legend_quarters": "Jeder Balken eine abgeschlossene Viertelstunde, rot = über der Grenze.", "last_iv": "Letzte Eingriffe", "no_iv_today": "Heute noch keine Eingriffe.", "mode_title": "Betriebsart",
        "today": "Heute", "no_decisions": "Noch keine Entscheidungen heute.", "devices": "Geräte und Prioritäten",
        "measure": "Messung", "grid": "Netzbezug", "grid_now": "Netzbezug jetzt", "counter": "Bezugszähler", "lock": "Sperre „Aktiv“",
        "prio": "Prio", "device": "Gerät", "action": "Eingriff", "controls": "Steuert",
        "change": "Ändern: Konfigurieren", "loading": "Der Wächter lädt noch (oder ist nicht eingerichtet).",
        "estimate": "Die Ersparnis ist eine **Schätzung** und wird nur in der Betriebsart **Aktiv** gezählt.",
        "peak_label": "Erwartete Spitze", "target": "Ziel", "no_forecast": "Noch keine Prognose.",
        "profile_help": "Je Wochentag 24 Stunden (0–23 Uhr), höher = mehr Netzbezug. Oben: typisch, unten: höchste Werte.",
        "typical": "typisch", "highest": "höchste", "days": "Mo,Di,Mi,Do,Fr,Sa,So",
        "col_day": "Tag", "col_peak": "höchste ¼ h", "col_at": "um", "col_month": "Monat", "col_without": "ohne Wächter",
        "col_cost": "Kosten", "col_saving": "Ersparnis", "col_real": "echt", "col_observed": "beobachtet",
        "chart_peaks": "Höchste Viertelstunde je Stunde, letzte 3 Tage (kW)", "windows": "Risikofenster", "none": "keine",
        "daily": "Höchste Viertelstunde je Tag, letzte 6 Wochen", "months_chart": "Spitze je Monat",
        "legend_forecast": "Voller Balken = typischer Bezug, heller Balken = höchster erwarteter Wert, rot = über dem Ziel.",
        "legend_profile": "Je Wochentag und Stunde (0–23 Uhr): Farbe von dunkelblau über türkis, grün und gelb bis orange = mehr Netzbezug (jedes Feld auf seinen eigenen Höchstwert skaliert), rot = über dem Ziel.",
        "legend_daily": "Jeder Balken ein Tag, rot = über der Grenze. Werte aus dem importierten Verlauf sind Stundenmittel (Untergrenze).",
        "legend_months": "Voller Balken = Spitze des Monats, gestrichelt = Schätzung ohne Wächter.",
        "hour_label": "Typisch|Höchste Werte|Uhr (0–23)", "limit_label": "Grenze", "target_label": "Ziel",
        "weeks": "Tagesspitzen der letzten 10 Wochen", "day_letters": "MDMDFSS",
        "weeks_help": "Eine Zeile je Woche (Mo–So), höher = höhere Spitze, ▲ = über der Grenze, · = keine Daten.",
        "enough_data": "Die Tabelle füllt sich mit jeder Viertelstunde.",
        "when_on": "aus ab", "wallbox": "dann 1-phasig", "script": "Skript", "battery": "Batterie ab",
        "setting": "Einstellung ändern", "throttle": "Schritt", "if_only": "eingreifen nur, wenn", "again_only": "wieder an nur, wenn",
        "plan": "Ladeplan fürs Auto", "plan_on": "Ladeplan berechnen", "plan_exec": "Ladeplan auch ausführen",
        "plan_status": "Ladeplan", "ready": "Fertig ca.", "departure": "Abfahrt", "soc": "Ladestand", "missing": "Es fehlen", "vehicle_hint": "Ohne Fahrzeug-Eintrag (Konfigurieren) gibt es keinen Plan.",
        "paused_by_plan": "Der Plan hat das Laden pausiert.", "executing": "Der Plan wird ausgeführt.",
        "planner_plan": "Ladeplan vom Auto-Planer", "readiness": "Bereit zur Abfahrt",
        "planner_note": "Der Plan kommt vom gewählten Auto-Planer. Der Wächter rechnet ihn in die Prognose ein und begrenzt Spitzen weiter in Echtzeit. Mit einem Auto-Planer zeigt der Wächter keinen eigenen Ladeplan: entweder der Planer oder der Wächter.",
        "planned_word": "Geplant", "not_needed": "Es muss nichts geladen werden.",
        "from_sun": "davon Sonne/verfügbar", "car_plan": "Auto-Plan in der Prognose", "car_plan_windows": "Ladefenster", "until": "bis",
        "car_plan_off": "nicht verbunden", "car_plan_unused": "verbunden, derzeit ohne gültigen Plan",
        "protocol": "Prognose-Protokoll (bleibt in deinem Home Assistant)", "protocol_days": "Tage", "protocol_day": "Tag",
        "dec": ",",   # 0.16.2: decimal comma in German (7,0 kW)
    },
    "en": {
        "view_main": "Guard", "view_stats": "Statistics and forecast",
        "intro": "**Observe only** = the guard decides and logs but switches nothing. \"Active\" is refused while the lock from the general settings is on.",
        "settings": "Settings", "features": "Features and prices",
        "weather": "Weather correction", "weather_on": "Weather-corrected forecast",
        "weather_none": "No weather entity and no outdoor temperature sensor chosen in the settings: the forecast stays without weather.",
        "weather_off": "The weather correction is switched off: no temperatures are learned and nothing is corrected.",
        "weather_outdoor": "Outdoor temperature", "weather_hours": "hours of forecast", "weather_learned": "Learned from",
        "weather_days": "of at least 14 whole days", "weather_heat": "Heating", "weather_cool": "Cooling", "weather_fit": "Fit",
        "weather_learning": "Weather correction: still learning", "weather_of14": "of 14 days with temperature",
        "weather_flat": "Weather correction: nothing to correct", "weather_flat_days": "days learned, no effect of the temperature found, no correction needed",
        "weather_wx": "Weather correction: waiting for temperature", "weather_wx_days": "days learned, no temperature for the next hours right now, works again as soon as one comes in",
        "now_basis": "Basis: the grid import so far in this quarter hour plus the running load (mean grid import of the last minute) for the rest of the quarter hour, not the history of the last hours. This projection jumps when a large load has just started (for example charging at 11 kW), even if the hours before were quiet. It calms down with the switch “Smooth forecast at the start”.",
        "largest_load": "Largest running load of your devices", "saved_budget": "Use the saved budget of the quarter hour (Beta, more risk of peaks)",
        "weather_active": "The correction is changing the forecast now.", "weather_waiting": "The correction starts once enough whole days with temperature exist (and a slope is not zero).",
        "src_title": "Sources compared", "src_own": "Your sensor", "src_evcc": "evcc", "src_counts": "counts now",
        "src_reserve": "reserve", "src_differ": "Your sensor and evcc show clearly different import. The guard works with your sensor.",
        "src_twice": "A wallbox seems to be entered twice (as wallbox and as evcc loadpoint).", "src_down": "evcc is not delivering a grid import right now.",
        "pc_title": "Precautionary lock (draft)", "pc_set": "start", "pc_locked": "locked in advance now",
        "pc_observed": "would be locked now (observed)", "pc_unset": "start power not entered",
        "pc_none": "No device with a start power (or the values are not there yet).",
        "now": "Now", "costs": "Cost and savings", "forecast": "24-hour forecast",
        "profile": "Typical weekly profile", "peaks": "Peaks", "months": "Months", "interventions": "Interventions per day",
        "mode": "Mode", "strategy": "Strategy", "limit": "Limit (kW)", "margin": "Safety margin (kW)",
        "paid_peak": "Reached peak as limit", "eff_limit": "Effective limit", "paused": "Wallbox paused by the guard (Beta)", "notify": "Message on intervention", "costs_on": "Calculate cost and savings",
        "forecast_on": "Learn and show the load forecast", "price_low": "Demand charge to threshold",
        "price_high": "Demand charge above threshold", "threshold": "Price threshold (kW)",
        "status": "Status", "prognosis": "Quarter-hour forecast", "allowed": "Allowed now", "so_far": "Quarter hour so far",
        "last": "Last quarter hour", "peak_today": "Peak today", "peak_month": "Peak this month", "iv_today": "Interventions today",
        "cost_month": "Demand charge this month", "cost_without": "Without the guard (estimate)", "saving_month": "Savings this month",
        "saving_year": "Savings this year", "saved_now": "Relief now",
        "typical_now": "Typical now", "expected_peak": "Expected peak in 24 h", "next_risk": "Next risk",
        "risk_none": "none in the next 24 hours", "risk_today": "today", "risk_up_to": "up to",
        "reserve_on": "Battery reserve before peaks", "ai_on": "AI explainer",
        "ai_title": "Explanation of the day", "ai_none": "No explanation yet. The explainer writes at 21:00 when it is switched on and an AI task is chosen in the settings.",
        "expl_from": "Explanation of", "expl_next": "The explanation for today follows in the evening at 21:00.", "expl_error": "The explanation could not be created",
        "predictive": "Throttle ahead by forecast", "prewarn": "Warn before an intervention", "smooth_on": "Smooth forecast at the start","weekly_on": "Weekly report (Mondays)", "weekly": "Last weekly report",
        "no_report": "No weekly report yet (the first comes on Monday once a week of data exists).",
        "check_title": "Device check", "check_state": "Device check", "check_share": "Share anonymous data",
        "check_off": "**Device check is off.** You miss a message when the wallbox suddenly charges on 2 phases only, "
                     "the battery stores less or the heat pump needs more power than usual.\n\n"
                     "To switch it on: *Share anonymous data*. Only measurements are sent, never names or passwords.",
        "check_ok": "all fine", "check_learning": "still learning", "check_none": "no check (too uneven or nothing to check)",
        "check_of": "of", "check_n_charges": "measured charges", "check_n_swings": "charge swings of 40 %+",
        "check_n_runs": "runs of 10 min+", "check_n_heat_days": "heating days below 15 °C", "check_n_days": "days with use",
        "check_wait": "The first check comes within the next hour.", "check_last": "Last checked",
        "check_why_unsteady": "Power too uneven (changing devices on this socket). One device per socket gives a check.",
        "check_today_off": "**Device check:** only with *Share anonymous data*. To switch it on: tab *Settings* → card "
                           "*Feedback and data sharing* (or *Device check*) → switch on *Share anonymous data*.",
        "check_today_none": "No device can be checked at the moment (too uneven or nothing to check).",
        "check_today_more": "All devices and numbers: tab *Settings*.",
        "check_confirm": "New in 0.15: for this the device check sends measured values of the devices once a day. Please confirm once.",
        "check_repairs": "Go to Repairs",
        "view_today": "Today", "now_title": "Now", "now_of": "Forecast of this quarter hour / target", "legend_now": "White mark = target, red dashed mark = limit. Green = safely below, yellow = close, red = above the limit.", "quarters_title": "Today's quarter hours", "legend_quarters": "Each bar one finished quarter hour, red = above the limit.", "last_iv": "Latest interventions", "no_iv_today": "No interventions yet today.", "mode_title": "Mode",
        "today": "Today", "no_decisions": "No decisions yet today.", "devices": "Devices and priorities",
        "measure": "Measurement", "grid": "Grid import", "grid_now": "Grid import now", "counter": "Import counter", "lock": "Lock for \"Active\"",
        "prio": "Prio", "device": "Device", "action": "Action", "controls": "Controls",
        "change": "Change: Configure", "loading": "The guard is still loading (or not set up).",
        "estimate": "Savings are an **estimate** and are only counted in the mode **Active**.",
        "peak_label": "Expected peak", "target": "Target", "no_forecast": "No forecast yet.",
        "profile_help": "Per weekday 24 hours (0-23 h), higher = more grid import. Top: typical, bottom: highest values.",
        "typical": "typical", "highest": "highest", "days": "Mon,Tue,Wed,Thu,Fri,Sat,Sun",
        "col_day": "Day", "col_peak": "highest ¼ h", "col_at": "at", "col_month": "Month", "col_without": "without guard",
        "col_cost": "Cost", "col_saving": "Savings", "col_real": "real", "col_observed": "observed",
        "chart_peaks": "Highest quarter hour per hour, last 3 days (kW)", "windows": "Risk windows", "none": "none",
        "daily": "Highest quarter hour per day, last 6 weeks", "months_chart": "Peak per month",
        "legend_forecast": "Solid bar = typical import, light bar = highest expected value, red = above the target.",
        "legend_profile": "Per weekday and hour (0-23 h): colour from dark blue via teal, green and yellow to orange = more grid import (each panel scaled to its own maximum), red = above the target.",
        "legend_daily": "Each bar one day, red = above the limit. Values from imported history are hourly means (lower bound).",
        "legend_months": "Solid bar = peak of the month, dashed = estimate without the guard.",
        "hour_label": "Typical|Highest values|Hour (0-23)", "limit_label": "Limit", "target_label": "Target",
        "weeks": "Daily peaks of the last 10 weeks", "day_letters": "MTWTFSS",
        "weeks_help": "One line per week (Mon-Sun), higher = higher peak, ▲ = above the limit, · = no data.",
        "enough_data": "The table fills with every quarter hour.",
        "when_on": "off from", "wallbox": "then 1 phase", "script": "script", "battery": "battery from",
        "setting": "change setting", "throttle": "step", "if_only": "intervene only if", "again_only": "on again only if",
        "plan": "Charge plan for the car", "plan_on": "Calculate the charge plan", "plan_exec": "Also carry out the plan",
        "plan_status": "Charge plan", "ready": "Ready about", "departure": "Departure", "soc": "State of charge", "missing": "Missing", "vehicle_hint": "Without a vehicle entry (Configure) there is no plan.",
        "paused_by_plan": "The plan has paused the charging.", "executing": "The plan is being carried out.",
        "planner_plan": "Charge plan from the car planner", "readiness": "Ready for departure",
        "planner_note": "The plan comes from the chosen car planner. The guard includes it in the forecast and keeps limiting peaks in real time. With a car planner the guard shows no charge plan of its own: either the planner or the guard.",
        "planned_word": "Planned", "not_needed": "Nothing needs to be charged.",
        "from_sun": "of it sun/available", "car_plan": "Car plan in the forecast", "car_plan_windows": "charging windows", "until": "until",
        "car_plan_off": "not connected", "car_plan_unused": "connected, no valid plan right now",
        "protocol": "Forecast log (stays in your Home Assistant)", "protocol_days": "days", "protocol_day": "day",
        "dec": ".",
    },
}


TEXTS["de"].update({
    "view_week": "Woche", "view_settings": "Einstellungen", "h_now": "Was jetzt los ist", "h_next24": "Die nächsten 24 Stunden",
    "h_forecast": "Prognose und Wetter", "h_sources": "Quellen",
    "hl_off": "Der Wächter ist aus", "hl_locked": "„Aktiv“ ist gesperrt", "hl_idle": "Nichts zu tun",
    "hl_paused": "Pause: der Wächter greift nicht ein", "pause": "Pause (der Wächter greift nicht ein)",
    "pause_until": "Pause bis", "unreachable": "Nicht erreichbar",
    "pause_coupled": "Pause mit Plugwhen koppeln", "pause_linked": "gleichzeitig in Plugwhen",
    "hl_no_data": "Messwerte fehlen", "hl_observing": "Nur beobachten – alles im Rahmen",
    "hl_would_intervene": "Würde jetzt eingreifen (nur beobachtet)", "hl_ready": "Alles im Rahmen", "hl_intervening": "Der Wächter greift ein",
    "ln_quarters": "Noch keine fertige Viertelstunde heute: die erste ist bald fertig.",
    "ln_forecast": "Die Prognose lernt noch: sie braucht ein paar Tage Verlauf.",
    "ln_fill": "Lernt noch: die Grafik füllt sich mit jeder Viertelstunde.",
    "import_note": "Werte aus dem importierten Verlauf sind Stundenmittel (Untergrenze).",
    "t_cost": "Kosten Monat", "t_saving": "Ersparnis Monat", "t_year": "Ersparnis Jahr",
})
TEXTS["en"].update({
    "view_week": "Week", "view_settings": "Settings", "h_now": "What is going on", "h_next24": "The next 24 hours",
    "h_forecast": "Forecast and weather", "h_sources": "Sources",
    "hl_off": "The guard is off", "hl_locked": "\"Active\" is locked", "hl_idle": "Nothing to do",
    "hl_paused": "Paused: the guard does not intervene", "pause": "Pause (the guard does not intervene)",
    "pause_until": "Paused until", "unreachable": "Not reachable",
    "pause_coupled": "Link pause with Plugwhen", "pause_linked": "at the same time in Plugwhen",
    "hl_no_data": "Measurements missing", "hl_observing": "Observing only – all within the limit",
    "hl_would_intervene": "Would intervene now (observed only)", "hl_ready": "All within the limit", "hl_intervening": "The guard intervenes",
    "ln_quarters": "No finished quarter hour today yet: the first one will be finished soon.",
    "ln_forecast": "The forecast is still learning: it needs a few days of history.",
    "ln_fill": "Still learning: the graphic fills with every quarter hour.",
    "import_note": "Values from imported history are hourly means (lower bound).",
    "t_cost": "Cost month", "t_saving": "Savings month", "t_year": "Savings year",
})

TEXTS["de"].update({
    # advisor (Spitzen-Berater, stage 1): its texts address the user with "du", as he wrote them (decision 28.11.2026)
    "adv_title": "Berater", "adv_learning": "Der Berater lernt noch: er braucht mindestens 14 Tage mit Tagesspitzen.",
    "adv_clock_learning": "Die Spitzen-Uhr lernt noch: sie braucht 14 Tage mit der Uhrzeit der Tagesspitze.",
    "adv_limit": "Grenze testen", "adv_limit_tile": "Grenze testen",
    "adv_limit_note": "Nur zum Ausprobieren: die echte Grenze bleibt, wie sie ist (Reiter *Einstellungen*).",
    "adv_limit_learning": "Grenze testen lernt noch: es braucht 28 Tage mit Tagesspitzen.",
    "adv_day": "Dein Tag im Detail", "adv_day_tile": "Tag wählen", "adv_day_learning": "Noch keine Tagesspitze gespeichert: lernt noch.",
    "adv_fleet": "Flotten-Vergleich",
    "adv_fleet_hint": "**Ohne geteilte Daten siehst du den Flotten-Vergleich nicht. So schaltest du es ein:** Reiter *Einstellungen* → "
                      "Karte *Rückmeldung und Daten teilen* (oder *Geräte-Check*) → Schalter *Anonyme Daten teilen* einschalten.\n\n"
                      "Dann sendet der Wächter einmal pro Woche eine anonyme Nutzungsstatistik und einmal am Tag Messwerte für den "
                      "Geräte-Check, nie Namen, Kennwörter oder Entitäts-IDs ([Datenschutz]({url})). Deine Ratschläge oben bleiben "
                      "so oder so in deinem Home Assistant.",
    "adv_today_1": "Rat", "adv_today_n": "Ratschläge", "adv_today": "auf dem Reiter *Woche*.",
})
TEXTS["en"].update({
    "adv_title": "Advisor", "adv_learning": "The advisor is still learning: it needs at least 14 days with daily peaks.",
    "adv_clock_learning": "The peak clock is still learning: it needs 14 days with the time of the daily peak.",
    "adv_limit": "Test a limit", "adv_limit_tile": "Test a limit",
    "adv_limit_note": "Only to try out: the real limit stays as it is (tab *Settings*).",
    "adv_limit_learning": "Test a limit is still learning: it needs 28 days with daily peaks.",
    "adv_day": "Your day in detail", "adv_day_tile": "Choose a day", "adv_day_learning": "No daily peak stored yet: still learning.",
    "adv_fleet": "Fleet comparison",
    "adv_fleet_hint": "**Without shared data you do not see the fleet comparison. To switch it on:** tab *Settings* → card "
                      "*Feedback and data sharing* (or *Device check*) → switch on *Share anonymous data*.\n\n"
                      "Then the guard sends an anonymous usage statistic once a week and measured values for the device check once "
                      "a day, never names, passwords or entity ids ([privacy]({url})). Your advice above stays in your Home "
                      "Assistant either way.",
    "adv_today_1": "piece of advice", "adv_today_n": "pieces of advice", "adv_today": "on the tab *Week*.",
})

INTEGRATION_PAGE = "/config/integrations/integration/viertelstunden_waechter"   # where devices are added

TEXTS["de"].update({
    # 0.16.2: switch-over hint (wirkung.py), only in the mode Observe; the guard never switches itself
    "hint_title": "Vom Beobachten zum Eingreifen",
    "hint_would": "Der Wächter hätte in den letzten 7 Tagen in", "hint_q1": "Viertelstunde", "hint_qn": "Viertelstunden",
    "hint_did": "eingegriffen", "hint_over": "größte Überschreitung",
    "hint_how": "Zum Eingreifen die Betriebsart auf *Aktiv* stellen (oben auf dieser Seite). Der Wächter stellt nie selbst um.",
    "hint_no_device": "**Noch kein Gerät angelegt:** Der Wächter kann so nichts steuern. Lege eine Wallbox oder ein Gerät an: "
                      "[Einstellungen → Geräte & Dienste → Viertelstunden-Wächter](" + INTEGRATION_PAGE + "), dort z. B. "
                      "*Wallbox hinzufügen* oder *Schaltbares Gerät hinzufügen*.",
    "hint_hide": "Hinweis ausblenden",
    "hint_all_observe": "**Alle deine Geräte stehen auf *Nur beobachten*,** der Wächter kann so nichts steuern. Schalte bei einem "
                        "Gerät *Nur beobachten* aus: [Einstellungen → Geräte & Dienste → Viertelstunden-Wächter](" + INTEGRATION_PAGE + "), "
                        "Gerät ändern.",
    # without the word Plugwhen: once it is installed the dashboard names it nowhere (test_dashboard, card 'Goes well with')
    "hint_planner": "Wenn dein Auto-Planer die Wallbox schon steuert, ist sie vielleicht schon eingerichtet, prüfe zuerst die Geräteliste.",
})
TEXTS["en"].update({
    "hint_title": "From observing to intervening",
    "hint_would": "The guard would have intervened in", "hint_q1": "quarter hour", "hint_qn": "quarter hours",
    "hint_did": "in the last 7 days", "hint_over": "largest overshoot",
    "hint_how": "To let it intervene, set the mode to *Active* (at the top of this page). The guard never switches by itself.",
    "hint_no_device": "**No device set up yet:** this way the guard cannot control anything. Add a wallbox or a device: "
                      "[Settings → Devices & services → Viertelstunden-Wächter](" + INTEGRATION_PAGE + "), there e.g. "
                      "*Add wallbox* or *Add switchable device*.",
    "hint_hide": "Hide this hint",
    "hint_all_observe": "**All your devices are on *Observe only*,** this way the guard cannot control anything. Switch off "
                        "*Observe only* at one device: [Settings → Devices & services → Viertelstunden-Wächter](" + INTEGRATION_PAGE + "), "
                        "reconfigure the device.",
    "hint_planner": "If your car planner already controls the wallbox, it may already be set up, check the device list first.",
})

PRIVACY_URL = "https://www.aiwhatelse.eu/datenschutz/?lang={lang}#daten-teilen"   # as rueckmeldung.privacy_url


def _t(lang: str) -> dict[str, str]:
    return TEXTS["de" if lang.startswith("de") else "en"]


def _num(x: dict[str, str], expr: str, fmt: str = "%.1f") -> str:
    """A number the dashboard formats itself, as a Jinja output: with a decimal comma in German (0.16.2: 'Wirksame Grenze 7.0 kW'
    had a point), as before in English."""
    out = "('" + fmt + "' | format(" + expr + "))"
    return "{{ " + out + (" | replace('.', '" + x["dec"] + "')" if x.get("dec", ".") != "." else "") + " }}"


def _raw_num(x: dict[str, str], expr: str) -> str:
    """A number taken as it comes (e.g. the kWh of a planner's window), with the decimal comma in German."""
    return "{{ " + expr + (" | string | replace('.', '" + x["dec"] + "')" if x.get("dec", ".") != "." else "") + " }}"


def _advisor_today(ids: dict[str, str], x: dict[str, str]) -> dict[str, Any]:
    """One line on Today while the advisor has advice (the advice itself is on Week); nothing otherwise."""
    s = ids["advisor"]
    return {"type": "markdown", "show_empty": False, "content": (
        "{% set n = states('" + s + "') | int(0) %}{% if n > 0 %}\U0001f4a1 **" + x["adv_title"] + ":** {{ n }} "
        "{{ '" + x["adv_today_1"] + "' if n == 1 else '" + x["adv_today_n"] + "' }} " + x["adv_today"] + "{% endif %}")}


def _advisor_sections(ids: dict[str, str], x: dict[str, str], lang: str) -> list[dict[str, Any]]:
    """The advisor (stage 1) on Week: the advice as tiles and the peak clock, *Test a limit* with its number next to the graphic,
    *Your day in detail* with its selection, and the fleet comparison only with *Share anonymous data* (else a hint how to switch
    it on). The number and the selection only change what the advisor shows, never a setting of the guard."""
    a, share = ids["advisor"], ids["share_usage"]
    wide = {"grid_options": {"columns": 12}}    # no setting (those are full-width on Settings): only room for the day labels
    return [
        {"type": "grid", "cards": [
            {"type": "heading", "heading": x["adv_title"], "icon": "mdi:lightbulb-on-outline"},
            {"type": "markdown", "content": erklaerung(lang, "advice")},     # what is behind it (field 28.11.2026)
            _chart(a, x["adv_learning"]),
            _chart(a, x["adv_clock_learning"], attr="clock_chart"),
        ]},
        {"type": "grid", "cards": [
            {"type": "heading", "heading": x["adv_limit"], "icon": "mdi:flask-outline"},
            {**_tile(ids["advisor_limit"], x["adv_limit_tile"]), "features": [{"type": "numeric-input", "style": "buttons"}],
             "features_position": "bottom", **wide},
            {"type": "markdown", "content": erklaerung(lang, "limit") + " " + x["adv_limit_note"]},
            _chart(a, x["adv_limit_learning"], attr="limit_chart"),
        ]},
        {"type": "grid", "cards": [
            {"type": "heading", "heading": x["adv_day"], "icon": "mdi:calendar-search"},
            {"type": "markdown", "content": erklaerung(lang, "day")},        # above the selection: only the highest days
            {**_tile(ids["advisor_day"], x["adv_day_tile"]), "features": [{"type": "select-options"}], "features_position": "bottom",
             **wide},
            _chart(a, x["adv_day_learning"], attr="day_chart"),
        ]},
        {"type": "grid", "cards": [
            {"type": "heading", "heading": x["adv_fleet"], "icon": "mdi:account-group-outline"},
            {**_chart(a, attr="fleet_chart"), "visibility": [{"condition": "state", "entity": share, "state": "on"}]},
            {"type": "markdown", "content": x["adv_fleet_hint"].format(url=PRIVACY_URL.format(lang="de" if lang.startswith("de") else "en")),
             "visibility": [{"condition": "state", "entity": share, "state_not": "on"}]},
            {"type": "markdown", "content": erklaerung(lang, "fleet")},
        ]},
    ]


def _explanation_markdown(ids: dict[str, str], x: dict[str, str]) -> str:
    """The explanation of the day with its date: an old explanation is labelled and never shown as today's."""
    s = ids["ai_explanation"]
    return (
        "{% set s = '" + s + "' %}{% set r = state_attr(s, 'text') %}{% set d = states(s) %}"
        "{% if r %}{% if d == now().strftime('%Y-%m-%d') %}{{ r }}"
        "{% else %}*" + x["expl_from"] + " {{ d[8:10] }}.{{ d[5:7] }}.:* {{ r }}\n\n" + x["expl_next"] + "{% endif %}"
        "{% elif state_attr(s, 'error') %}\u26a0\ufe0f " + x["expl_error"] + ": {{ state_attr(s, 'error') }}"
        "{% else %}" + x["ai_none"] + "{% endif %}"
    )


def _learning_count(x: dict[str, str]) -> str:
    """What the check service counts while it learns (`learning` = [have, need]), named per device (user 21.11.2026: "0/15" at a
    battery read as days). As the service counts: a device of type heat pump or water heater learns days (heating days below
    15 °C, days with use), a wallbox measured charges, a battery swings of 40 points or more, a switchable device runs of 10 minutes
    or more. An unknown device keeps "a/b"."""
    a, b = "{{ d['learning'][0] }}", "{{ d['learning'][1] }}"
    n = a + " " + x["check_of"] + " " + b + " "
    return (
        "{% set art = d.get('art') %}{% set kind = d.get('kind') %}"
        "{% if art == 'heat_pump' %}" + n + x["check_n_heat_days"] + ""
        "{% elif art == 'water_heater' %}" + n + x["check_n_days"] + ""
        "{% elif kind in ['wallbox', 'evcc'] %}" + n + x["check_n_charges"] + ""
        "{% elif kind == 'battery' %}" + n + x["check_n_swings"] + ""
        "{% elif kind in ['switch', 'setting', 'throttle', 'script'] %}" + n + x["check_n_runs"] + ""
        "{% else %}" + a + "/" + b + "{% endif %}"
    )


def _check_markdown(ids: dict[str, str], x: dict[str, str]) -> str:
    """Device check: per device what was found, what is still being learned; without sharing, what it would do."""
    s = ids["device_check"]
    return (
        "{% set s = '" + s + "' %}{% set st = states(s) %}"
        "{% if st == 'sharing_off' or st in ['unknown', 'unavailable'] %}" + x["check_off"] + ""
        "{% elif st == 'confirm' %}" + x["check_confirm"] + " [" + x["check_repairs"] + "](/config/repairs)"
        "{% elif not state_attr(s, 'checked_at') %}" + x["check_wait"] + ""
        "{% else %}{% for d in state_attr(s, 'devices') or [] %}- **{{ d['name'] }}**: "
        "{% if d['found'] %}{% for f in d['found'] %}{{ '⚠️' if f['level'] == 'warn' else 'ℹ️' }} {{ f['text'] }} {% endfor %}"
        "{% elif d['status'] == 'learning' and d['learning'] %}" + x["check_learning"] + " (" + _learning_count(x) + ")"
        "{% elif d['status'] == 'ok' %}✅ " + x["check_ok"] + ""
        "{% elif (d.get('values') or {}).get('grund') == 'unsteady' %}" + x["check_none"].split(" (")[0] + " (" + x["check_why_unsteady"] + ")"
        "{% else %}" + x["check_none"] + "{% endif %}\n"
        "{% endfor %}{% set t = state_attr(s, 'checked_at') %}\n*" + x["check_last"] + ": {{ t[8:10] }}.{{ t[5:7] }}. {{ t[11:16] }}*"
        "{% endif %}"
    )


def _weather_markdown(ids: dict[str, str], x: dict[str, str]) -> str:
    s = ids["forecast_now"]
    return (
        "{% set w = state_attr('" + s + "', 'weather') or {} %}"
        "{% if not w.get('configured') %}" + x["weather_none"] + ""
        "{% elif not w.get('enabled') %}" + x["weather_off"] + ""
        # a slope of 0 is "nothing to correct"; a learned slope without temperature now waits for it (review 04.12.2026)
        "{% elif not w.get('active') and w.get('days', 0) >= 14 and not (w.get('heat_kw_per_k') or w.get('cool_kw_per_k')) %}**"
        + x["weather_flat"] + "** · {{ w.get('days', 0) }} " + x["weather_flat_days"] + ""
        "{% elif not w.get('active') and w.get('days', 0) >= 14 %}**" + x["weather_wx"] + "** · {{ w.get('days', 0) }} " + x["weather_wx_days"] + ""
        "{% elif not w.get('active') %}**" + x["weather_learning"] + "** · {{ w.get('days', 0) }} " + x["weather_of14"] + ""
        "{% else %}**" + x["weather_outdoor"] + ":** {% if w.get('temperature_now') is not none %}"
        + _raw_num(x, "w.get('temperature_now')") + "{% else %}–{% endif %} °C"
        " · {{ w.get('forecast_hours', 0) }} " + x["weather_hours"] + "\n\n"
        "**" + x["weather_learned"] + ":** {{ w.get('days', 0) }} " + x["weather_days"] + "\n\n"
        "**" + x["weather_heat"] + ":** " + _num(x, "w.get('heat_kw_per_k', 0)", "%.2f") + " kW/K · "
        "**" + x["weather_cool"] + ":** " + _num(x, "w.get('cool_kw_per_k', 0)", "%.2f") + " kW/K · "
        "**" + x["weather_fit"] + ":** " + _num(x, "w.get('r2', 0)", "%.2f") + "\n\n"
        "" + x["weather_active"] + ""
        "{% endif %}"
    )


def _next_risk_markdown(ids: dict[str, str], x: dict[str, str]) -> str:
    """The next risk window as text; the sensor has no value (shown as unknown) when there is none. While the forecast still
    learns (the expected peak has no value yet) nothing: 'none' would be misleading, the graphic below says it is learning."""
    s = ids["next_risk"]
    return (
        "{% set s = '" + s + "' %}{% set st = states(s) %}{% set names = '" + x["days"] + "'.split(',') %}"
        "{% if states('" + ids["forecast_peak"] + "') in ['unknown', 'unavailable'] %}"
        "{% elif st not in ['unknown', 'unavailable', 'none', ''] and state_attr(s, 'until') %}"
        "{% set a = as_datetime(st) | as_local %}{% set e = as_datetime(state_attr(s, 'until')) | as_local %}"
        "**" + x["next_risk"] + ":** {{ '" + x["risk_today"] + "' if a.date() == now().date() else names[a.weekday()] }} "
        "{{ a.strftime('%H:%M') }}–{{ e.strftime('%H:%M') }}, " + x["risk_up_to"] + " "
        + _num(x, "state_attr(s, 'high_kw') | float(0)") + " kW"
        "{% else %}**" + x["next_risk"] + ":** " + x["risk_none"] + "{% endif %}"
    )


def _plan_markdown(ids: dict[str, str], x: dict[str, str]) -> str:
    s = ids["charge_plan"]
    return (
        "{% set s = '" + s + "' %}{% set st = states(s) %}**{{ state_translated(s) }}**\n\n"
        "{% if st == 'no_vehicle' %}" + x["vehicle_hint"] + "{% endif %}"
        "{% if st in ['planned', 'infeasible', 'not_needed'] %}"
        "{% set ra = state_attr(s, 'ready_at') %}{% set dp = state_attr(s, 'departure') %}"
        "" + x["soc"] + " {{ state_attr(s, 'soc') | int(0) }} → {{ state_attr(s, 'target_soc') | int(0) }} %"
        "{% if dp %} · " + x["departure"] + " {{ dp[11:16] }}{% endif %}{% if ra %} · " + x["ready"] + " {{ ra[11:16] }}{% endif %}\n"
        "{% for z in state_attr(s, 'text') or [] %}\n- {{ z }}{% endfor %}\n"
        "{% if (state_attr(s, 'shortfall_kwh') or 0) > 0.1 %}\n⚠ " + x["missing"] + " "
        + _num(x, "state_attr(s, 'shortfall_kwh') | float(0)") + " kWh{% endif %}"
        "{% if state_attr(s, 'paused_by_plan') %}\n\n" + x["paused_by_plan"] + "{% elif state_attr(s, 'executing') %}\n\n" + x["executing"] + "{% endif %}"
        "{% if state_attr(s, 'hint') %}\n\n*{{ state_attr(s, 'hint') }}*{% endif %}"
        "{% endif %}"
    )


def _planner_markdown(plan: str, x: dict[str, str]) -> str:
    """A charge plan sensor of a car planner (interface: state planned/not_needed/infeasible, attributes `windows` with
    start, end, energy_kwh, peak_kw, optional available_kwh; `departure`, `ready_at`, `needed_kwh`, `shortfall_kwh`)."""
    return (
        "{% set wd = '" + x["days"] + "'.split(',') %}"
        "{% set s = '" + plan + "' %}{% set st = states(s) %}{% set w = state_attr(s, 'windows') or [] %}"
        "{% set dp = state_attr(s, 'departure') %}{% set ra = state_attr(s, 'ready_at') %}"
        "{% if st == 'planned' %}**" + x["planned_word"] + ":** " + _raw_num(x, "state_attr(s, 'planned_kwh')") + " kWh"
        "{% if dp %} · " + x["departure"] + " {{ wd[(dp | as_datetime | as_local).weekday()] }} {{ (dp | as_datetime | as_local).strftime('%H:%M') }}{% endif %}"
        "{% if ra %} · " + x["ready"] + " {{ (ra | as_datetime | as_local).strftime('%H:%M') }}{% endif %}\n"
        "{% for z in w %}\n- {{ wd[(z.start | as_datetime | as_local).weekday()] }} {{ (z.start | as_datetime | as_local).strftime('%H:%M') }}–{{ (z.end | as_datetime | as_local).strftime('%H:%M') }}"
        " · " + _raw_num(x, "z.energy_kwh") + " kWh · max " + _raw_num(x, "z.peak_kw") + " kW"
        "{% if (z.available_kwh or 0) > 0 %} · " + x["from_sun"] + " " + _raw_num(x, "z.available_kwh") + " kWh{% endif %}{% endfor %}"
        "{% elif st == 'not_needed' %}" + x["not_needed"] + "{% if dp %} · " + x["departure"] + " {{ wd[(dp | as_datetime | as_local).weekday()] }} {{ (dp | as_datetime | as_local).strftime('%H:%M') }}{% endif %}"
        "{% else %}**{{ state_translated(s) }}**{% endif %}"
        "{% if (state_attr(s, 'shortfall_kwh') or 0) > 0.1 %}\n\n⚠ " + x["missing"] + " "
        + _num(x, "state_attr(s, 'shortfall_kwh') | float(0)") + " kWh{% endif %}"
    )


def _plan_section(ids: dict[str, str], x: dict[str, str], planners: list[dict[str, Any]] | None) -> dict[str, Any]:
    """The charge plan section: with a car planner chosen only the planner's plan (either the planner or the guard, never two plans),
    otherwise the guard's own plan as before."""
    if not planners:
        return {"type": "grid", "cards": [
            {"type": "heading", "heading": x["plan"], "icon": "mdi:ev-station"},
            _tile(ids["charge_plan"], x["plan_status"]),
            _setting(ids["charge_plan_enabled"], x["plan_on"]), _setting(ids["charge_plan_execute"], x["plan_exec"]),
            {"type": "markdown", "content": _plan_markdown(ids, x)},
        ]}
    cards: list[dict[str, Any]] = [{"type": "heading", "heading": x["planner_plan"], "icon": "mdi:ev-station"}]
    for p in planners:
        name = p.get("name")
        cards.append(_tile(p["plan"], f"{x['plan_status']} · {name}" if name and len(planners) > 1 else x["plan_status"]))
        cards.append({"type": "markdown", "content": _planner_markdown(p["plan"], x)})
    return {"type": "grid", "cards": cards}


def _tile(entity: str, name: str) -> dict[str, Any]:
    return {"type": "tile", "entity": entity, "name": name}


def _setting(entity: str, name: str) -> dict[str, Any]:
    """A setting as a full-width tile: the name on its own line, the value below it. A number gets +/- buttons, a selection its
    options, a switch is toggled with a tap."""
    tile: dict[str, Any] = {"type": "tile", "entity": entity, "name": name, "grid_options": {"columns": "full"}}
    if entity.startswith("number."):
        tile.update(features=[{"type": "numeric-input", "style": "buttons"}], features_position="bottom")
    elif entity.startswith("select."):
        tile.update(features=[{"type": "select-options"}], features_position="bottom")
    else:
        tile.update(tap_action={"action": "toggle"}, icon_tap_action={"action": "toggle"}, hold_action={"action": "more-info"})
    return tile


def _grid_now(ids: dict[str, str], x: dict[str, str]) -> list[dict[str, Any]]:
    """The grid import at this moment (the measured sensor of the set-up), right below the status; asked for in the feedback."""
    return [_tile(ids["grid_power_sensor"], x["grid_now"])] if ids.get("grid_power_sensor") else []


PLUGWHEN_LINK = "https://my.home-assistant.io/redirect/hacs_repository/?owner=mobilewhatelse&repository=plugwhen&category=integration"
PLUGWHEN_TEXT = {
    "de": ("Passt dazu: Plugwhen",
           "**Plugwhen** plant das Laden deines E-Autos: mit Sonne, nur so viel wie bis zur nächsten Abfahrt nötig und passend zum "
           "Kalender. Der Wächter findet es automatisch und rechnet das Auto dann nicht mehr als Last, sondern plant mit dessen "
           "Ladeplan.\n\n"
           f"Kostenlos im [Marketplace]({PLUGWHEN_LINK}) · mehr auf [aiwhatelse.eu/plugwhen](https://www.aiwhatelse.eu/plugwhen/)\n\n"
           "*Nach der Installation: Dashboard neu erstellen, dann verschwindet diese Karte.*"),
    "en": ("Goes well with: Plugwhen",
           "**Plugwhen** plans the charging of your electric car: with the sun, only as much as is needed by the next departure, "
           "and in line with your calendar. The guard finds it automatically and then no longer counts the car as load but plans "
           "with its charge plan.\n\n"
           f"Free in the [Marketplace]({PLUGWHEN_LINK}) · more at [aiwhatelse.eu/plugwhen](https://www.aiwhatelse.eu/plugwhen/?lang=en)\n\n"
           "*After installing it: create the dashboard again, then this card disappears.*"),
}
# 0.16.1: the short list "what you miss" (points that come with Plugwhen 0.11, not released yet, say so; remove the note at its release), only the points that fit what is set up in the guard (display only; each point is
# stated in Plugwhen's README / CHANGELOG / manual). Keys: sun, plan, pause, cost always; wallbox / evcc by the kind of wallbox,
# sun_battery with a battery, reserve (incl. earlier start) only while "throttle ahead by forecast" is on (a template, so it follows the switch).
PLUGWHEN_POINTS = {
    "de": {"head": "**Das verpasst du ohne Plugwhen:**",
           "wallbox": "Plugwhen plant genau diese Wallbox, die du im Wächter eingerichtet hast, und übernimmt sie von dort",
           "evcc": "Plugwhen schreibt den Plan in evcc, evcc lädt (ein Plan, den du selbst in evcc setzt, bleibt unberührt)",
           "sun": "Sonne zuerst laden, den Rest ruhig über die Standzeit verteilt",
           "sun_battery": "Sonne zuerst laden (mit Abzug für Haus und Speicher), den Rest ruhig über die Standzeit verteilt",
           "plan": "Ein Ladeplan statt einer Last: der Wächter rechnet mit dem Plan",
           "reserve": "Die Reserve je Viertelstunde, die der Wächter lässt, fließt in den Plan; früherer Start, wenn er drosseln wird (ab Plugwhen 0.11)",
           "pause": "Pause im Wächter und in Plugwhen gekoppelt (ab Plugwhen 0.11)",
           "cost": "Kosten deiner Ladungen, sobald du einen Strompreis einträgst (ab Plugwhen 0.11)"},
    "en": {"head": "**What you miss without Plugwhen:**",
           "wallbox": "Plugwhen plans exactly this wallbox that you set up in the guard and takes it over from there",
           "evcc": "Plugwhen writes the plan into evcc, evcc charges (a plan you set in evcc yourself is left alone)",
           "sun": "Sun first, the rest spread calmly over the parking time",
           "sun_battery": "Sun first (less the house and the battery), the rest spread calmly over the parking time",
           "plan": "A charge plan instead of a load: the guard works with the plan",
           "reserve": "The reserve per quarter hour that the guard leaves goes into the plan; an earlier start when it will throttle (from Plugwhen 0.11)",
           "pause": "Pause in the guard and in Plugwhen linked (from Plugwhen 0.11)",
           "cost": "Cost of your charges once you enter an energy price (from Plugwhen 0.11)"},
}


def plugwhen_points(code: str, wallbox: Any = None, battery: bool = False, predictive: str | None = None) -> str:
    """The list for the card: without a wallbox the short general version (sun, plan, pause, cost); with one the point for its kind
    first; reserve and early start (one point) only with the switch 'throttle ahead by forecast' (entity id `predictive`) on."""
    t = PLUGWHEN_POINTS[code]
    kind = None if not wallbox else ("evcc" if wallbox == "evcc" else "wallbox")
    lines = [t[kind]] if kind else []
    plan = t["plan"]
    if kind and predictive:   # glued to the line above so that no empty line breaks the list while the switch is off
        plan += "{% if is_state('" + predictive + "', 'on') %}\n- " + t["reserve"] + "{% endif %}"
    lines += [t["sun_battery"] if battery and kind else t["sun"], plan, t["pause"], t["cost"]]
    return t["head"] + "\n" + "\n".join("- " + ln for ln in lines)


def is_installed(entries: Any) -> bool:
    """Does the other integration run here? Only a loaded config entry counts (state ConfigEntryState.LOADED, value 'loaded'): a
    disabled entry or one that failed to set up does nothing, then the card 'Goes well with' stays."""
    return any(getattr(getattr(e, "state", None), "value", getattr(e, "state", None)) == "loaded" for e in entries or ())


def plugwhen_section(lang: str | None, wallbox: Any = None, battery: bool = False, predictive: str | None = None) -> dict[str, Any]:
    """A quiet card near the end of the overview, only while the car planner Plugwhen is not installed: what it does, then a short
    list of what you miss (display only), fitted to the set-up (wallbox kind, battery, throttle ahead by forecast)."""
    code = "de" if str(lang or "").lower().startswith("de") else "en"
    head, text = PLUGWHEN_TEXT[code]
    intro, outro = text.split("\n\n", 1)
    text = intro + "\n\n" + plugwhen_points(code, wallbox, battery, predictive) + "\n\n" + outro
    return {"type": "grid", "cards": [
        {"type": "heading", "heading": head, "icon": "mdi:ev-station"},
        {"type": "markdown", "content": text}]}


def _limit_markdown(ids: dict[str, str], x: dict[str, str]) -> str:
    """The limit the guard works with (0.16.0) and, when the month peak raised it, one sentence why; below it the hint when messages
    are on but no notify service is entered. Without the status sensor (right after a restart) nothing is shown."""
    s = ids["status"]
    return (
        "{% set e = state_attr('" + s + "', 'effective_limit_kw') %}{% set n = state_attr('" + s + "', 'limit_note') %}"
        "{% if e is not none %}**" + x["eff_limit"] + ":** " + _num(x, "e | float(0)") + " kW{% if n %}\n\nℹ️ {{ n }}{% endif %}{% endif %}"
        # 0.16.0: message switch on but no notify service: one line right below that switch, gone when a service is entered
        "{% set h = state_attr('" + s + "', 'notify_hint') %}{% if h %}\n\n⚠️ {{ h }}{% endif %}"
        # 0.16.0 (Beta): a wallbox the guard paused as the last measure, so nobody wonders why the car does not charge
        "{% set pz = state_attr('" + s + "', 'paused_by_guard') or [] %}{% if pz %}\n\n⏸️ **" + x["paused"] + ":** {{ pz | join(', ') }}{% endif %}"
    )


def _precaution_markdown(ids: dict[str, str], x: dict[str, str]) -> str:
    """Precautionary lock (0.15.1): per device the start power, whether it is held now and the measured start peak as a
    suggestion. Robust: without the attribute (older version, no device) a plain line."""
    s = ids["status"]
    return (
        "{% set p = state_attr('" + s + "', 'precaution') or [] %}"
        "{% for d in p %}- **{{ d['name'] }}**: "
        "{% if d['start_kw'] %}" + x["pc_set"] + " " + _num(x, "d['start_kw'] | float(0)") + " kW"
        "{% if d['locked'] %} · {{ '" + x["pc_observed"] + "' if d['observed'] else '" + x["pc_locked"] + "' }}{% endif %}"
        "{% else %}" + x["pc_unset"] + "{% endif %}"
        "{% if d['suggestion'] %} · {{ d['suggestion'] }}{% endif %}\n"
        "{% else %}" + x["pc_none"] + "{% endfor %}"
    )


def _alt(entity: str, attr: str = "chart") -> str:
    """The alt text of a graphic for the image link: a square bracket would end the link, so ( ) instead."""
    return ("{{ (state_attr('" + entity + "', '" + attr + "_alt') or '') | string | replace('[', '(') | replace(']', ')') }}")


def _chart(entity: str, learning: str | None = None, attr: str = "chart", after: str = "") -> dict[str, Any]:
    """A markdown card with the graphic a sensor draws (attribute `chart`, its numbers in `chart_alt` as the alt text). No
    graphic: a short 'still learning' line while the sensor is there, otherwise nothing (`show_empty: false` hides the card).
    'There' means not unavailable: while it learns a sensor is exactly `unknown` (the forecast, the last quarter hour of a new
    installation), and then the line is needed most (review 28.11.2026)."""
    c = ("{% set c = state_attr('" + entity + "', '" + attr + "') %}{% if c %}"
         "![" + _alt(entity, attr) + "](data:image/svg+xml;utf8,{{ c | urlencode }})" + after)
    if learning:
        c += "{% elif states('" + entity + "') != 'unavailable' %}*" + learning + "*"
    return {"type": "markdown", "show_empty": False, "content": c + "{% endif %}"}


def _visible(cards: list[dict[str, Any]], entity: str) -> list[dict[str, Any]]:
    """Cards shown only while a switch is on (for example the forecast graphics while the load forecast is switched off)."""
    return [{**c, "visibility": [{"condition": "state", "entity": entity, "state": "on"}]} for c in cards]


def _now_markdown(ids: dict[str, str], x: dict[str, str]) -> str:
    """What is going on now, as one headline from the status, and one small line: the mode, the effective limit (0.16.0) and a
    wallbox paused by the guard (0.16.0), the end of a pause and devices not reachable (0.16.1). Without the status sensor (right after a restart): the loading line."""
    s = ids["status"]
    # as JSON, which is also a Jinja literal: an apostrophe or a quote in a text cannot break the template
    heads = json.dumps({k: x["hl_" + k] for k in (
        "off", "locked", "paused", "idle", "no_data", "observing", "would_intervene", "ready", "intervening")}, ensure_ascii=False)
    return (
        "{% set s = '" + s + "' %}{% set st = states(s) %}{% set hl = " + heads + " %}"
        "{% if st in hl %}## {{ hl[st] }}"
        "{% set e = state_attr(s, 'interventions') or [] %}{% if e and st in ['intervening', 'would_intervene'] %}\n{{ e | join(', ') }}{% endif %}"
        "\n\n" + x["mode"] + ": {{ state_translated('" + ids["mode"] + "') }}"
        "{% set g = state_attr(s, 'effective_limit_kw') %}{% if g is not none %} · " + x["eff_limit"]
        + " " + _num(x, "g | float(0)") + " kW{% endif %}"
        "{% set pz = state_attr(s, 'paused_by_guard') or [] %}{% if pz %}\n\n⏸️ **" + x["paused"] + ":** {{ pz | join(', ') }}{% endif %}"
        # 0.16.1: the end of a pause and the devices without a state for a while (only while there is one)
        "{% set pu = state_attr(s, 'pause_until') %}{% if pu %}\n\n⏸️ **" + x["pause_until"] + "** {% if pu[:10] == now().isoformat()[:10] %}{{ pu[11:16] }}{% else %}{{ pu[8:10] }}.{{ pu[5:7] }}. {{ pu[11:16] }}{% endif %}"
        "{% if state_attr(s, 'pause_linked') %}, " + x["pause_linked"] + "{% endif %}{% endif %}"   # 0.16.1: coupled with Plugwhen
        "{% set nr = state_attr(s, 'unreachable') or [] %}{% if nr %}\n\n⚠️ **" + x["unreachable"] + ":** {{ nr | join(', ') }}{% endif %}"
        "{% else %}" + x["loading"] + "{% endif %}"
    )


def _check_today_markdown(ids: dict[str, str], x: dict[str, str]) -> str:
    """The small device check for Today: the graphic of the sensor (`today_chart`); without sharing one quiet line with the way
    to switch it on; to be confirmed, not yet checked or nothing to check: one sentence. The sensor away: nothing."""
    s = ids["device_check"]
    img = "![" + _alt(s, "today_chart") + "](data:image/svg+xml;utf8,{{ c | urlencode }})"
    # without sharing (or before the consent) the graphic holds only the car battery from Plugwhen (local), if there is one
    car = "{% if c %}" + img + "\n\n{% endif %}"
    return (
        "{% set s = '" + s + "' %}{% set st = states(s) %}{% set c = state_attr(s, 'today_chart') %}"
        "{% if st == 'sharing_off' %}" + car + x["check_today_off"] + ""
        "{% elif st in ['unknown', 'unavailable'] %}"
        "{% elif st == 'confirm' %}" + car + x["check_confirm"] + " [" + x["check_repairs"] + "](/config/repairs)"
        "{% else %}{% if c %}"
        + img + "\n\n*" + x["check_today_more"] + "*"
        "{% elif not state_attr(s, 'checked_at') %}" + x["check_wait"] + ""
        "{% else %}" + x["check_today_none"] + "{% endif %}{% endif %}"
    )


def _check_today(ids: dict[str, str], x: dict[str, str]) -> dict[str, Any]:
    """Section Today: heading and card, both only while the sensor is there (not unavailable): no empty heading without it."""
    hide = [{"condition": "state", "entity": ids["device_check"], "state_not": "unavailable"}]
    return {"type": "grid", "cards": [
        {"type": "heading", "heading": x["check_title"], "icon": "mdi:stethoscope", "visibility": hide},
        {"type": "markdown", "show_empty": False, "content": _check_today_markdown(ids, x), "visibility": hide},
    ]}


def _switch_hint_markdown(ids: dict[str, str], x: dict[str, str]) -> str:
    """0.16.2 (wirkung.py): case 1 'suggest_active' (quarter hours the guard would have intervened in the last 7 days, the
    largest overshoot only when there was one) and case 2 'no_device'; any other state: nothing."""
    s = ids["switch_hint"]
    return (
        "{% set s = '" + s + "' %}{% set st = states(s) %}"
        "{% if st == 'suggest_active' %}{% set n = state_attr(s, 'quarters') | int(0) %}"
        "{% set m = state_attr(s, 'max_over_kw') | float(0) %}"
        "### " + x["hint_title"] + "\n\n" + x["hint_would"] + " **{{ n }} {{ '" + x["hint_q1"] + "' if n == 1 else '"
        + x["hint_qn"] + "' }}** " + x["hint_did"] + "{% if m > 0 %} (" + x["hint_over"] + " " + _num(x, "m") + " kW){% endif %}.\n\n"
        + x["hint_how"] +
        "{% elif st == 'no_device' %}### " + x["hint_title"] + "\n\n"
        "{% if state_attr(s, 'all_observe_only') %}" + x["hint_all_observe"] + "{% else %}" + x["hint_no_device"] + "{% endif %}"
        "{% if state_attr(s, 'planner') %}\n\n" + x["hint_planner"] + "{% endif %}{% endif %}"
    )


def _switch_hint_cards(ids: dict[str, str], x: dict[str, str]) -> list[dict[str, Any]]:
    """The switch-over hint and its switch *Hide this hint*, both only while there is a hint and it is not hidden. Without the
    two entities (ids of before) nothing."""
    if not ids.get("switch_hint") or not ids.get("hint_hidden"):
        return []
    show = [{"condition": "state", "entity": ids["switch_hint"], "state": ["suggest_active", "no_device"]},
            {"condition": "state", "entity": ids["hint_hidden"], "state": "off"}]
    return [{"type": "markdown", "show_empty": False, "content": _switch_hint_markdown(ids, x), "visibility": show},
            # a toggle tile, not the full-width tile of Settings (Today only shows, test_dashboard): half width as the mode
            {"type": "tile", "entity": ids["hint_hidden"], "name": x["hint_hide"], "grid_options": {"columns": 6},
             "tap_action": {"action": "toggle"}, "icon_tap_action": {"action": "toggle"}, "visibility": show}]


def _notice_section(ids: dict[str, str], x: dict[str, str], lang: str) -> list[dict[str, Any]]:
    """Right below *What is going on*: the news card (0.16.2, unchanged) and the switch-over hint (0.16.2) in one section, so Today
    keeps at most seven sections. Both hidden while there is nothing to show."""
    cards = (news_section(ids["news"], lang)["cards"] if ids.get("news") else []) + _switch_hint_cards(ids, x)
    return [{"type": "grid", "cards": cards}] if cards else []


def _largest_load_line(ids: dict[str, str], x: dict[str, str]) -> str:
    """0.16.2 (feedback 'I had no such use in the last 24 hours'): below the forecast of the quarter hour the device of the guard
    with the highest power now, only while there is one (attributes of the forecast sensor)."""
    f = ids["forecast"]
    return ("{% set ln = state_attr('" + f + "', 'largest_load_name') %}{% set lk = state_attr('" + f + "', 'largest_load_kw') %}"
            "{% if ln and lk is not none %}\n\n**" + x["largest_load"] + ":** {{ ln }} " + _num(x, "lk | float(0)") + " kW{% endif %}")


def _weather_card(ids: dict[str, str], x: dict[str, str]) -> str:
    """The weather correction as a graphic (bar of the learned days, slopes as tiles); not set up or switched off: one sentence.
    Below it how many days the local forecast log holds (0.15.1)."""
    f = ids["forecast_now"]
    return (
        "{% set c = state_attr('" + f + "', 'weather_chart') %}{% if c %}"
        "![" + _alt(f, "weather_chart") + "](data:image/svg+xml;utf8,{{ c | urlencode }})"
        "{% else %}" + _weather_markdown(ids, x) + "{% endif %}"
        "{% set n = state_attr('" + f + "', 'protocol_days') | int(0) %}"
        "{% if n > 0 %}\n\n*" + x["protocol"] + ": {{ n }} {{ '" + x["protocol_day"] + "' if n == 1 else '" + x["protocol_days"]
        + "' }}*{% endif %}"   # 0.16.2: "1 Tag", not "1 Tage"
    )


def build_views(ids: dict[str, str], lang: str = "en", planners: list[dict[str, Any]] | None = None,
                evcc: bool = False, plugwhen: bool | None = None, precaution: bool = False,
                wallbox: Any = None, battery: bool = False) -> list[dict[str, Any]]:
    """Three tabs in the design of Plugwhen (docs/MIGRATION_DASHBOARD.md): Today (what is going on, this quarter hour, the
    quarter hours of today, the next 24 hours, the latest interventions), Week (first the advisor, then daily peaks, weekly
    profile, months with cost, weekly report) and Settings (every setting and feature, forecast and weather, charge plan, sources, device check,
    feedback). Graphics instead of text and tables: they are drawn at the sensors (dashboard_bilder.py). The paths stay
    `heute`, `statistik` and `waechter`, so links keep working.
    `planners`: charge plans of a car planner (each {name, plan, ready}); then those are shown instead of the own plan.
    `plugwhen`: False = known not installed, then a quiet card points to it (True or None: no card).
    `wallbox`: kind of the wallbox set up in the guard ("wallbox", "evcc"; None: none); `battery`: a battery is set up. The card
    'Goes well with' fits its list to them and to the switch 'throttle ahead by forecast'.
    `precaution`: a device has a start power (precautionary lock, draft): its card under sources (else none)."""
    x = _t(lang)
    half = {"grid_options": {"columns": 6}}
    third = {"grid_options": {"columns": 4}}
    today = {
        "title": x["view_today"], "path": "heute", "icon": "mdi:shield-check-outline", "type": "sections", "max_columns": 2,
        "sections": [
            {"type": "grid", "cards": [
                {"type": "heading", "heading": x["h_now"], "icon": "mdi:shield-check-outline"},
                {"type": "markdown", "content": _now_markdown(ids, x)},
                {**_tile(ids["status"], x["status"]), **half}, *[{**c, **half} for c in _grid_now(ids, x)],
                # the mode, switched on the go (as in 0.16.0 and the manual): narrow, with its options
                {**_tile(ids["mode"], x["mode_title"]), "features": [{"type": "select-options"}], "features_position": "bottom",
                 **half},
                _chart(ids["forecast"], after=_largest_load_line(ids, x) + chr(10) * 2 + "*" + x["now_basis"] + "*"),
            ]},
            # 0.16.2: the news card right below, hidden while there is none (or the switch *News* is off); in the same section
            # the switch-over hint (only in the mode Observe, hidden with its switch)
            *_notice_section(ids, x, lang),
            {"type": "grid", "cards": [
                {"type": "heading", "heading": x["quarters_title"], "icon": "mdi:chart-bar"},
                _chart(ids["last_quarter"], x["ln_quarters"]),
            ]},
            {"type": "grid", "cards": _visible([
                {"type": "heading", "heading": x["h_next24"], "icon": "mdi:chart-timeline-variant"},
                {"type": "markdown", "show_empty": False, "content": _next_risk_markdown(ids, x)},
                _chart(ids["forecast_peak"], x["ln_forecast"]),
            ], ids["forecast_enabled"])},
            {"type": "grid", "cards": [
                {"type": "heading", "heading": x["last_iv"], "icon": "mdi:message-text-clock-outline"},
                _chart(ids["interventions_today"], x["no_iv_today"]),
                {"type": "conditional", "conditions": [{"condition": "state", "entity": ids["ai_explainer"], "state": "on"}],
                 "card": {"type": "markdown", "title": x["ai_title"], "content": _explanation_markdown(ids, x)}},
                _advisor_today(ids, x),
            ]},
            _check_today(ids, x),
            *([plugwhen_section(lang, wallbox, battery, ids.get("predictive"))] if plugwhen is False and not planners else []),
        ],
    }
    report = ids["weekly_report"]
    week = {
        "title": x["view_week"], "path": "statistik", "icon": "mdi:calendar-week", "type": "sections", "max_columns": 2,
        "sections": [
            *_advisor_sections(ids, x, lang),
            {"type": "grid", "cards": [
                {"type": "heading", "heading": x["daily"], "icon": "mdi:chart-bar"},
                _chart(ids["today_peak"], x["ln_fill"], after="\n\n*" + x["import_note"] + "*"),
            ]},
            {"type": "grid", "cards": _visible([
                {"type": "heading", "heading": x["profile"], "icon": "mdi:calendar-week"},
                _chart(ids["forecast_now"], x["ln_forecast"]),
            ], ids["forecast_enabled"])},
            {"type": "grid", "cards": [
                {"type": "heading", "heading": x["months"], "icon": "mdi:calendar-range"},
                _chart(ids["month_peak"], x["ln_fill"]),
                *_visible([
                    {"type": "heading", "heading": x["costs"], "heading_style": "subtitle", "icon": "mdi:currency-eur"},
                    {**_tile(ids["cost_month"], x["t_cost"]), **third}, {**_tile(ids["savings_month"], x["t_saving"]), **third},
                    {**_tile(ids["savings_year"], x["t_year"]), **third},
                    {"type": "markdown", "content": x["estimate"]},
                ], ids["costs_enabled"]),
            ]},
            {"type": "grid", "cards": [
                {"type": "heading", "heading": x["weekly"], "icon": "mdi:email-newsletter"},
                {"type": "markdown", "content": (
                    "{% set c = state_attr('" + report + "', 'chart') %}{% set r = state_attr('" + report + "', 'text') %}"
                    "{% if c %}![" + _alt(report) + "](data:image/svg+xml;utf8,{{ c | urlencode }})\n\n{% endif %}"
                    "{% if r %}{{ r | replace('\n', '  \n') }}{% else %}" + x["no_report"] + "{% endif %}")},
            ]},
        ],
    }
    settings_cards = [
        {"type": "heading", "heading": x["settings"], "icon": "mdi:tune"},
        # one full-width tile per setting: on a phone the names in an entities row were cut off (field 17.11.2026)
        *[_setting(ids[k], x[n]) for k, n in (("mode", "mode"), ("pause", "pause"),
                                                   # 0.16.1: right below the pause; not when Plugwhen is known not to be there
                                                   *([("pause_coupled", "pause_coupled")] if plugwhen is not False else []),
                                                   ("strategy", "strategy"), ("limit", "limit"), ("margin", "margin"))],
        {"type": "heading", "heading": x["features"], "heading_style": "subtitle"},
        _setting(ids["paid_peak"], x["paid_peak"]),
        # 0.16.2 (Beta, default off): among the switches of the control, also while it is off; not there: nothing changes
        *([_setting(ids["saved_budget"], x["saved_budget"])] if ids.get("saved_budget") else []),
        _setting(ids["notify_intervention"], x["notify"]),
        {"type": "markdown", "content": _limit_markdown(ids, x)},   # 0.16.0: the effective limit and why, the notify hint
        *[_setting(ids[k], x[n]) for k, n in (
            ("costs_enabled", "costs_on"),
            ("forecast_enabled", "forecast_on"), ("predictive", "predictive"), ("battery_reserve", "reserve_on"),
            ("ai_explainer", "ai_on"), ("prewarn", "prewarn"), ("forecast_smooth", "smooth_on"),
            ("weekly_report_enabled", "weekly_on"),
            ("price_low", "price_low"), ("price_high", "price_high"), ("price_threshold", "threshold"))],
    ]
    sources = ([{"type": "markdown", "content": charts.sources(ids, x["src_title"], x["src_own"], x["src_evcc"], x["src_counts"],
                                                              x["src_reserve"], x["src_differ"], x["src_twice"], x["src_down"])}] if evcc else [])
    sources += [{"type": "markdown", "title": x["pc_title"], "content": _precaution_markdown(ids, x)}] if precaution else []
    check = ids["device_check"]
    settings = {
        "title": x["view_settings"], "path": "waechter", "icon": "mdi:tune", "type": "sections", "max_columns": 2,
        "sections": [
            {"type": "grid", "cards": settings_cards},
            {"type": "grid", "cards": [
                {"type": "heading", "heading": x["h_forecast"], "icon": "mdi:weather-partly-cloudy"},
                _setting(ids["weather_enabled"], x["weather_on"]),
                {"type": "markdown", "content": _weather_card(ids, x)},
            ]},
            _plan_section(ids, x, planners),
            *([{"type": "grid", "cards": [{"type": "heading", "heading": x["h_sources"], "icon": "mdi:source-branch"}, *sources]}]
              if sources else []),
            {"type": "grid", "cards": [
                {"type": "heading", "heading": x["check_title"], "icon": "mdi:stethoscope"},
                _tile(check, x["check_state"]),
                {"type": "markdown", "content": (
                    "{% set c = state_attr('" + check + "', 'chart') %}{% if c %}"
                    "![" + _alt(check) + "](data:image/svg+xml;utf8,{{ c | urlencode }})"
                    "{% set t = state_attr('" + check + "', 'checked_at') %}{% if t %}\n\n*" + x["check_last"]
                    + ": {{ t[8:10] }}.{{ t[5:7] }}. {{ t[11:16] }}*{% endif %}"
                    "{% else %}" + _check_markdown(ids, x) + "{% endif %}")},
                _setting(ids["share_usage"], x["check_share"]),
            ]},
            *feedback_section(ids, lang),
        ],
    }
    return [today, week, settings]


ENTITY_KEYS: dict[str, str] = {
    "mode": "select", "strategy": "select", "pause": "select",   # pause for some hours (0.16.1)
    "pause_coupled": "switch",   # pause coupled with Plugwhen (0.16.1)
    "limit": "number", "margin": "number", "price_low": "number", "price_high": "number", "price_threshold": "number",
    "paid_peak": "switch", "notify_intervention": "switch", "prewarn": "switch", "forecast_smooth": "switch", "predictive": "switch", "battery_reserve": "switch", "ai_explainer": "switch", "ai_explanation": "sensor", "weekly_report_enabled": "switch", "weekly_report": "sensor", "costs_enabled": "switch", "forecast_enabled": "switch", "weather_enabled": "switch",
    "status": "sensor", "forecast": "sensor", "allowed": "sensor", "quarter_energy": "sensor", "last_quarter": "sensor",
    "today_peak": "sensor", "month_peak": "sensor", "interventions_today": "sensor", "cost_month": "sensor",
    "cost_without": "sensor", "savings_month": "sensor", "savings_year": "sensor", "saved_now": "sensor",
    "forecast_now": "sensor", "forecast_peak": "sensor", "next_risk": "sensor",
    "charge_plan": "sensor", "charge_plan_enabled": "switch", "charge_plan_execute": "switch",
    "feedback_text": "text", "feedback_send": "button", "feedback_report": "button", "share_usage": "switch", "device_check": "sensor",
    "advisor": "sensor", "advisor_limit": "number", "advisor_day": "select",   # advisor (stage 1)
    "news": "switch",   # news tile (0.16.2): the switch carries the news as attributes
    "saved_budget": "switch",   # 0.16.2 (Beta): use the saved budget of the quarter hour, on the settings card
    "switch_hint": "sensor", "hint_hidden": "switch",   # 0.16.2: switch-over hint on Today and its switch *Hide this hint*
}


NEWS_HEAD = {"de": "Neuigkeiten", "en": "News"}


def news_section(news_id: str, lang: str | None) -> dict[str, Any]:
    """On Today (0.16.2, nachrichten.py as in Plugwhen): the news chosen in the house, only while the switch *News* is on and
    there is one. The attribute `news_card` is already plain text (nachrichten.sicher); a template only prints it, it is never
    evaluated."""
    head = NEWS_HEAD["de" if str(lang or "").lower().startswith("de") else "en"]
    return {"type": "grid", "cards": [{
        "type": "conditional", "conditions": [{"condition": "state", "entity": news_id, "state": "on"}],
        "card": {"type": "markdown", "show_empty": False,
                 "content": "{% set n = state_attr('" + news_id + "', 'news_card') %}{% if n %}### " + head + "\n\n{{ n }}{% endif %}"}}]}


FEEDBACK_TEXT = {'de': ('Rückmeldung', 'Etwas funktioniert nicht, fehlt oder gefällt dir? Text eingeben, Enter, dann bei *Rückmeldung senden* auf *Drücken*. Sie geht an den Autor; mitgesendet wird nur eine Übersicht der Einrichtung, keine Namen oder Messwerte. Möchtest du eine Antwort, gib freiwillig einen Kontakt an (z. B. eine E-Mail-Adresse im Text oder im Feld *Kontakt* der Aktion *Rückmeldung senden*). Er wird nur für Rückfragen und eine Antwort genutzt, nicht weitergegeben und nicht veröffentlicht. Ohne Kontakt ist keine Antwort möglich. Greift der Wächter falsch oder gar nicht ein, *Fehlerbericht senden* drücken (Text optional): Er enthält, was zur Fehlersuche nötig ist, ohne Namen und Entitäts-IDs; die Glocke zeigt danach genau, was gesendet wurde.', 'Text', 'Senden', 'Anonyme Daten teilen', 'Fehlerbericht senden'), 'en': ('Feedback', 'Something does not work, is missing or you like it? Type it, press Enter, then *Press* at *Send feedback*. It goes to the author; only an overview of the setup goes along, no names or measurements. If you would like an answer, give a contact of your own free will (e.g. an e-mail address in the text or in the field *Contact* of the action *Send feedback*). It is used only for follow-up questions and an answer, never passed on and never published. Without a contact no answer is possible. If the guard acts wrongly or not at all, press *Send bug report* (text optional): it holds what is needed to find the error, without names and entity ids; the bell then shows exactly what was sent.', 'Text', 'Send', 'Share anonymous data', 'Send bug report')}


# what *Share anonymous data* sends (the same as the hint of the fleet comparison): one sentence below the feedback text
SHARE_TEXT = {"de": "*Anonyme Daten teilen* sendet einmal pro Woche eine anonyme Nutzungsstatistik und einmal am Tag Messwerte "
                    "für den Geräte-Check, nie Namen, Kennwörter oder Entitäts-IDs.",
              "en": "*Share anonymous data* sends an anonymous usage statistic once a week and measured values for the device "
                    "check once a day, never names, passwords or entity ids."}
# the switch *News* (0.16.2): what it does, in one sentence below
NEWS_TEXT = {"de": "*Nachrichten* holt höchstens zweimal am Tag kurze Texte von unserem Server, sendet dabei nichts mit und zeigt "
                   "auf *Heute* nur, was zu deiner Einrichtung passt. Aus: nichts wird geholt.",
             "en": "*News* fetches short texts from our server at most twice a day, sends nothing along and shows on *Today* only "
                   "what fits your setup. Off: nothing is fetched."}


def feedback_section(ids: dict[str, str], lang: str | None) -> list[dict]:
    """Like Plugwhen: the group 'Feedback and data sharing' (text, text field, button, the switch of the voluntary usage
    statistics) and the group 'Bug report' (its button), a group of its own: found at once when something does not work."""
    de = str(lang or "").lower().startswith("de")
    head, text, f_text, f_send, f_share, f_report = FEEDBACK_TEXT["de" if de else "en"]
    out = [{"type": "grid", "cards": [
        {"type": "heading", "heading": head + (" und Daten teilen" if de else " and data sharing"), "icon": "mdi:message-text-outline"},
        {"type": "markdown", "content": text + "\n\n" + SHARE_TEXT["de" if de else "en"]
                                        + ("\n\n" + NEWS_TEXT["de" if de else "en"] if ids.get("news") else "")},
        {"type": "entities", "show_header_toggle": False, "entities": [
            {"entity": ids["feedback_text"], "name": f_text}, {"entity": ids["feedback_send"], "name": f_send},
            # 0.16.2: the switch of the news tile (default on, independent of sharing)
            *([{"entity": ids["news"], "name": "Nachrichten" if de else "News"}] if ids.get("news") else [])]},
    ]}]
    if ids.get("feedback_report"):
        out.append({"type": "grid", "cards": [
            {"type": "heading", "heading": "Fehlerbericht" if de else "Bug report", "icon": "mdi:bug-outline"},
            {"type": "entities", "show_header_toggle": False, "entities": [{"entity": ids["feedback_report"], "name": f_report}]},
        ]})
    return out
