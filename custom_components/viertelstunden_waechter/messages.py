"""Texts of the log lines and messages in German and English (pure Python, no Home Assistant imports).

The language follows Home Assistant: German for "de...", English for every other language. Lines already in the log
keep the language they were written in.
"""

from __future__ import annotations

import re
import string
from typing import Any

MESSAGES: dict[str, dict[str, str]] = {
    "de": {
        # decisions
        "ahead": "Vorausschauend ({why}): {text}",
        "watch": "Nur beobachten: {name} würde um {kw:.1f} kW gesenkt ({excess:.1f} kW zu viel), es wurde nichts gesendet (beim Gerät ist „Nur beobachten“ an)",
        "corrected": "Viertelstunde {start} korrigiert: {old:.2f} kW -> {new:.2f} kW (Wert vom Zähler)",
        "removed": "Viertelstunde {start} aus der Aufzeichnung genommen: {old:.2f} kW war kein Messwert",
        "watch_wb": "Nur beobachten: {name} würde von {cur} A auf {new} A begrenzt (−{kw:.1f} kW, {excess:.1f} kW zu viel), es wurde nichts gesendet (beim Gerät ist „Nur beobachten“ an)",
        "watch_wb1": "Nur beobachten: {name} würde auf 1 Phase mit {new} A umgeschaltet ({excess:.1f} kW zu viel), es wurde nichts gesendet (beim Gerät ist „Nur beobachten“ an)",
        "wb_twice": "Wallbox {a} und evcc-Ladepunkt {b} laden gleichzeitig mit fast gleicher Leistung ({kw:.1f} kW). Ist das dieselbe Wallbox? Bitte nur einmal eintragen.",
        "grid_differ": "Netzbezug: Dein Sensor zeigt {a:.1f} kW, evcc zeigt {b:.1f} kW. Der Wächter regelt mit deinem Sensor.",
        "grid_backup_on": "Netzbezug: Dein Sensor liefert nichts Brauchbares, der Wächter nimmt vorübergehend den Wert von evcc ({b:.1f} kW).",
        "grid_backup_off": "Netzbezug: Dein Sensor liefert wieder, der Wächter regelt wieder damit.",
        "limit_lost": "Grenze nicht zu halten: Prognose {fc:.1f} kW (Grenze {limit:.1f} kW), alle Hebel ausgeschöpft",
        "sw_off": "{name} aus ({w:.0f} W, {excess:.1f} kW zu viel)",
        "soc_part": ", Ladestand {soc:.0f} %",
        "bat_rel": "{name}: Batterie freigegeben ({excess:.1f} kW zu viel{soc})",
        "set_rel": "{name}: Einstellung geändert ({excess:.1f} kW zu viel)",
        "script_on": "{name}: Notfall-Eingriff ({excess:.1f} kW zu viel)",
        "thr_down": "{name} {cur:g} → {new:g} ({excess:.1f} kW zu viel)",
        "thr_back": "{name} wieder {v:g}",
        "thr_up": "{name} {cur:g} → {new:g} (wieder mehr Luft)",
        "free": "{name} wieder frei",
        "free_a": "{name} wieder frei ({a} A)",
        "wb3_down": "{name} {cur} A -> {new} A (3-phasig, {excess:.1f} kW zu viel)",
        "wb2_down": "{name} {cur} A -> {new} A (2-phasig, {excess:.1f} kW zu viel)",
        "wb_to1": "{name} auf 1-phasig {a} A ({excess:.1f} kW zu viel), kurze Ladepause durch Phasenwechsel",
        "wb1_down": "{name} 1-phasig {cur} A -> {new} A",
        "wb_back": "{name} wieder {a} A",
        "wb_phase_back": "{name} wieder {opt}",
        "wb_to3": "{name} wieder 3-phasig ({a} A), kurze Ladepause durch Phasenwechsel",
        "wb1_up": "{name} 1-phasig {cur} A -> {new} A (wieder mehr Luft)",
        "wb3_up": "{name} {cur} A -> {new} A (wieder mehr Luft)",
        "sw_on": "{name} wieder an",
        "sw_stays": "{name} bleibt aus (Zeitplan oder inzwischen anders geschaltet)",
        "bat_back": "{name}: wieder wie vorher",
        "script_off": "{name}: Eingriff zurückgenommen",
        "word_soc": "Ladestand",
        "word_guard": "Schutzwert",
        "below_min": "{name}: {what} {v:g} unter dem Mindestwert ({min:g})",
        "max_off": "{name}: höchste Auszeit ({min:.0f} min) erreicht",
        "all_free": "Alles freigegeben: {reason}",
        # precautionary lock (0.15.1)
        "pc_lock": "Vorsorgliche Sperre: {name} gesperrt (Spielraum {room:.1f} kW, Anlauf {kw:.1f} kW)",
        "pc_would_lock": "Vorsorgliche Sperre: {name} hätte vorsorglich gesperrt (Spielraum {room:.1f} kW, Anlauf {kw:.1f} kW), es wurde nichts gesendet",
        "pc_free": "Vorsorgliche Sperre: {name} freigegeben (Spielraum {room:.1f} kW)",
        "pc_would_free": "Vorsorgliche Sperre: {name} hätte wieder freigegeben (Spielraum {room:.1f} kW)",
        "pc_max": "Vorsorgliche Sperre: {name} nach der Höchstdauer ({min:.0f} min) freigegeben, die nächste vorsorgliche Sperre frühestens in {min:.0f} min",
        "pc_running": "Vorsorgliche Sperre: {name} läuft trotz Sperre, Sperre zurückgenommen (die normale Regelung übernimmt)",
        "pc_would_start": "Vorsorgliche Sperre: {name} läuft an (Spielraum {room:.1f} kW, Anlauf {kw:.1f} kW), eine Sperre hätte diesen Anlauf verschoben",
        "pc_not_followed": "Vorsorgliche Sperre: {name} hat die Sperre nicht übernommen, das Gerät wird {min} min ausgelassen",
        "pc_no_sensor": "Vorsorgliche Sperre: {name} hat keinen Leistungssensor und keine Läuft-Entität, ohne sie wird nie vorsorglich gesperrt",
        "pc_off": "Vorsorgliche Sperre: {name} freigegeben (Anlaufleistung ist 0)",
        "pc_back": "Vorsorgliche Sperre: {name} freigegeben",
        "pc_day": "Vorsorgliche Sperre: {name} freigegeben, Tagesgrenze ({h:g} h) erreicht, heute keine weitere vorsorgliche Sperre",
        "pc_suggest": "Gemessene Anlaufspitze: {kw:.1f} kW (Median aus {n} Läufen)",
        # 0.16.2: a switchable socket (washing machine) is kept off instead of locked
        "pc_lock_sw": "Vorsorgliche Sperre: {name} ausgeschaltet (Spielraum {room:.1f} kW, Anlauf {kw:.1f} kW), das Gerät lief nicht",
        "pc_would_lock_sw": "Vorsorgliche Sperre: {name} hätte vorsorglich ausgeschaltet (Spielraum {room:.1f} kW, Anlauf {kw:.1f} kW), es wurde nichts gesendet",
        "pc_free_sw": "Vorsorgliche Sperre: {name} wieder eingeschaltet (Spielraum {room:.1f} kW)",
        "pc_would_free_sw": "Vorsorgliche Sperre: {name} hätte wieder eingeschaltet (Spielraum {room:.1f} kW)",
        "pc_user_on": "Vorsorgliche Sperre: {name} wurde eingeschaltet (nicht vom Wächter). Läuft das Gerät in den nächsten {min:g} min nicht an und reicht der Spielraum dann weiter nicht, schaltet der Wächter es danach wieder aus",
        "pc_end_sw": "Vorsorgliche Sperre: {name} beendet (Spielraum {room:.1f} kW)",
        "pc_sw_already": "Vorsorgliche Sperre: {name} beendet, die Steckdose ist schon an",
        "pc_sw_wait": "Vorsorgliche Sperre: {name} beendet. „Nur wieder einschalten, solange“ ist noch nicht bekannt (z. B. kurz nach einem Neustart): eingeschaltet wird, sobald es das erlaubt; ist es nach {min} min noch unbekannt, bleibt die Steckdose aus",
        "word_on": "an",
        "word_off": "aus",
        "pc_sw_stays": "Vorsorgliche Sperre: {name} bleibt aus (war vor der Sperre aus, oder „Nur wieder einschalten, solange“ ist aus)",
        # daily counts for testers (0.16.2): one line for the day before, only with a lock that day
        "pc_day_sum": "Vorsorgliche Sperre gestern: {name} {n} ×, {min} min, längste {longest} min",
        "pc_day_sum_obs": "Vorsorgliche Sperre gestern (nur beobachtet): {name} {n} ×, {min} min, längste {longest} min",
        "pc_day_sum_max": ", davon {n} × nach der Höchstdauer freigegeben",
        "pc_today": "heute {n} ×, {min} min, längste {longest} min",
        # 0.16.2 (Beta): the raise used the budget saved earlier in the quarter hour
        "budget_note": " (gespartes Budget der Viertelstunde, bis +{kw:.1f} kW)",
        # wallbox pause as the last measure (0.16.0, Beta)
        "wb_pause": "{name} pausiert ({excess:.1f} kW zu viel, Mindeststrom reicht nicht, alle anderen Hebel ausgeschöpft; vorher {kw:.1f} kW)",
        "wb_would_pause": "Nur beobachten: {name} würde pausiert ({excess:.1f} kW zu viel, Mindeststrom reicht nicht), es wurde nichts gesendet",
        "wb_resume": "{name} wieder erlaubt (Spielraum {room:.1f} kW)",
        "wb_resume_now": "{name} wieder erlaubt",
        "wb_pause_user": "{name}: Pause inzwischen selbst geändert, das bleibt so; der Wächter pausiert {name} die nächsten {min} min nicht",
        "wb_pause_kept": "{name}: Pause inzwischen anders beendet, nichts gesendet",
        "still_charging": "lädt noch mit {kw:.1f} kW",
        "wb_mode_unknown": "{name}: Modus von vorher unbekannt, nichts an evcc gesendet; bitte den Lademodus in evcc selbst wählen",
        # confirmation
        "unreachable": "Gerät nicht erreichbar",
        "cur_not": "Strom steht bei {cur:g} A statt {want} A",
        "no_cur": "kein Stromwert",
        "power_despite": "Leistung {kw:.1f} kW trotz {want} A",
        "still_on": "Gerät ist noch an",
        "val_not": "Wert steht bei {cur:g} statt {want:g}",
        "no_val": "kein Wert",
        "rel_not": "Freigabe nicht übernommen",
        "retry": "{name}: keine Reaktion ({problem}), Befehl wird wiederholt",
        "miss": "{name}: Befehl nicht umgesetzt ({problem}). Das Gerät wird {min} min ausgelassen, der nächste Hebel kommt dran",
        # reasons
        "r_missing": "Messwerte fehlen",
        "r_not_needed": "nicht nötig",
        "r_restart": "Neustart",
        "r_mode": "Betriebsart geändert",
        "r_unload": "Integration beendet",
        "r_risk_over": "Risiko vorbei",
        "r_pause": "Pause",
        # coordinator
        "why_forecast": "laut Prognose Spitzen bis {high:.1f} kW, typisch {typ:.1f} kW",
        "push_iv": "Eingriff: {text}",
        "push_done": "Eingriff beendet, alles wieder freigegeben. Das habe ich gemacht:",
        "prewarn": "Vorwarnung: Die Viertelstunde läuft auf {fc:.1f} kW zu (Grenze {limit:.1f} kW, Bezug jetzt {now:.1f} kW)",
        "res_hold": "Akku-Reserve: {name} hält die Ladung für das Risiko {start}–{end} (bis {high:.1f} kW)",
        "res_freeze": "Akku-Reserve: {name} bleibt beim aktuellen Ladestand (Minimum {value} %) für das Risiko {start}–{end}",
        "step_start": "{name}: Mindest-Ladestand folgt dem Ladestand zurück auf {target} % (jetzt {value} %), damit der Akku nicht auf einmal aus dem Netz lädt",
        "step_done": "{name}: Mindest-Ladestand wieder {target} %",
        "recharge_start": "{name}: Nachladezeit, Mindest-Ladestand wieder {target} %, der Akku wird aus dem Netz nachgeladen",
        "recharge_near": "{name}: Nachladen beendet, Ladestand {soc:g} % reicht nahe genug an {target} % (lädt nicht weiter), Mindest-Ladestand jetzt {value} %",
        "step_end": "{name}: Mindest-Ladestand wieder {target} % ({reason})",
        "step_changed": "{name}: Mindest-Ladestand inzwischen anders eingestellt, schrittweises Zurückstellen beendet",
        "step_fail": "{name}: Mindest-Ladestand nicht nachgezogen ({err})",
        "res_fail": "Akku-Reserve: {name} nicht gesetzt ({err})",
        "res_back_fail": "Akku-Reserve: {name} nicht zurückgestellt ({err})",
        "res_end": "Akku-Reserve beendet ({reason}): {name} wieder wie vorher",
        "res_end_changed": "Akku-Reserve beendet ({reason}): {name} inzwischen anders eingestellt, nichts geändert",
        # a failed restore is done later (0.16.2)
        "err_unreachable": "nicht erreichbar",
        "restore_owed": "{name}: {entity} nicht zurückgestellt ({err}), wird nachgeholt (alter Wert {value})",
        "restore_done": "{name}: Zurückstellen nachgeholt, {entity} wieder {value}",
        "restore_changed": "{name}: {entity} inzwischen anders eingestellt, Nachholen nicht mehr nötig",
        "restore_retry_fail": "{name}: Nachholen von {entity} noch nicht möglich ({err}), neuer Versuch folgt",
        "restore_give_up": "{name}: {entity} seit {h} nicht zurückgestellt (zuletzt auf {cur}), bitte von Hand auf {value} stellen (Hinweis unter Reparaturen)",
        # script at the release of a battery (0.16.2)
        "rel_script_on": "{name}: Skript beim Freigeben gestartet ({entity})",
        "rel_script_fail": "{name}: Skript beim Freigeben ({entity}) nicht gestartet ({err}), Freigabe nicht erfolgt, nächster Versuch frühestens in {min} min",
        "off_script_owed": "{name}: Skript nach dem Zurücknehmen ({entity}) nicht gestartet ({err}), wird nachgeholt",
        "off_script_done": "{name}: Skript nach dem Zurücknehmen ({entity}) nachgeholt",
        "off_script_retry_fail": "{name}: Skript nach dem Zurücknehmen ({entity}) noch nicht startbar ({err}), neuer Versuch folgt",
        "off_script_give_up": "{name}: Skript nach dem Zurücknehmen ({entity}) seit {h} nicht startbar, bitte die Batterie von Hand zurückstellen",
        "off_script_dropped": "{name}: Skript nach dem Zurücknehmen ({entity}) wird nicht mehr nachgeholt (Gerät geändert oder gelöscht), bitte die Batterie von Hand zurückstellen",
        "plan_pause": "Ladeplan: Laden pausiert (außerhalb der geplanten Zeiten)",
        # pause for some hours and devices without a state (0.16.1)
        "pause_start": "Pause bis {until}: Der Wächter gibt alles zurück und greift nicht ein. Danach arbeitet er von selbst wieder wie vorher.",
        "pause_end": "Pause vorbei: Der Wächter arbeitet wieder wie vorher.",
        "pause_cancel": "Pause beendet: Der Wächter arbeitet wieder wie vorher.",
        # coupled with the pause of Plugwhen (0.16.1): only in the log, the message comes from the side of the input
        "pause_follow": "Pause aus Plugwhen übernommen: bis {until}. Der Wächter gibt alles zurück und greift nicht ein.",
        "pause_follow_end": "Pause in Plugwhen beendet: Der Wächter arbeitet wieder wie vorher.",
        "lost": "{name} ist nicht erreichbar seit {since:%H:%M}.",
        "back": "{name} ist wieder erreichbar (war weg seit {since:%H:%M}).",
        "plan_go": "Ladeplan: Laden freigegeben",
        "plan_fail": "Ladeplan: Befehl fehlgeschlagen ({err}), neuer Versuch in {min} Min.",
        "err_timeout": "keine Antwort innerhalb von {s} s",
        "err_slow": "keine Antwort innerhalb von {s} s, der Befehl läuft weiter",
        "slow": "{what} (Gerät antwortet langsam, über {s} s; der Befehl läuft weiter)",
        "slow_note": "(Gerät antwortet langsam, der Befehl läuft weiter)",
        "late_fail": "Befehl {what} ist nach langer Wartezeit doch fehlgeschlagen ({err})",
        "error": "Fehler: {what} ({err})",
        "observed": "(beobachtet)",
        # wallbox driven by services (0.16.2, experimental)
        "svc_down": "{name}: nicht erreichbar ({why}), nichts gesendet. Eine Freigabe wird nachgeholt, sobald die Wallbox wieder da ist",
        "svc_back": "{name}: wieder erreichbar, der Wächter bestimmt den Zustand neu",
        "svc_foreign": "{name}: Ladestrom wurde inzwischen anders gesetzt ({a:g} A). Der Wächter lässt los, setzt nichts zurück und lässt die Wallbox {min} min in Ruhe",
    "svc_zero": "{name}: Ladestrom wurde von außen auf 0 A gesetzt (z. B. Stopp). Der Wächter lässt los und setzt nichts zurück; lädt das Auto wieder, begrenzt er sofort, wenn nötig",
        "svc_not_charging": "{name}: Das Auto ist angesteckt, lädt aber {s} s nach „Laden wieder erlauben“ nicht. Der Wächter sendet erneut",
        "svc_moot": "{name}: Die Wallbox zeigt inzwischen {a:g} A (anders gesetzt). Die ausstehende Freigabe entfällt, der Wächter setzt nichts zurück",
        "svc_removed_open": "{name}: Die Wallbox wurde entfernt, als der Wächter sie noch gesperrt oder gedrosselt hatte. Bitte prüfe die Wallbox und erlaube das Laden bzw. setze den Ladestrom dort selbst",
        "svc_removed_noname": "Wallbox mit Dienst-Steuerung",
        "svc_owed_done": "{name}: {what} nachgeholt",
        "svc_give_up_current": "{name}: Der Ladestrom ließ sich nach {n} Versuchen nicht zurückgeben. Bitte prüfe die Wallbox und setze den Ladestrom selbst",
        "svc_give_up_enable": "{name}: Das Laden ließ sich nach {n} Versuchen nicht wieder erlauben. Bitte prüfe die Wallbox und erlaube das Laden selbst",
        "svc_unpaused": "{name}: Die Pause ist nicht bestätigt oder beendet, der Wächter erlaubt das Laden wieder",
        "svc_failsafe": "{name}: Die Wallbox zeigt {a:g} A statt {held} A (Rückfall auf den Ersatzstrom, Failsafe). Der Wächter sendet den Wert erneut",
        "svc_not_taken": "{name}: Die Wallbox zeigt {what} nach {s} s nicht, der Wächter sendet erneut",
        "svc_repeat_fail": "{name}: Wiederholen des Ladestroms fehlgeschlagen ({err}). Die Wallbox kann auf ihren Ersatzstrom (Failsafe) zurückfallen",
        "svc_retry_fail": "{name}: Befehl an die Wallbox fehlgeschlagen ({err}), neuer Versuch in einer Minute",
        "svc_no_service": "{name}: kein Dienst für {what} eingetragen, nichts gesendet",
        "svc_why_offline": "„Online“ ist aus",
        "svc_why_unavailable": "Entität ohne Zustand",
        "svc_what_current": "Ladestrom setzen",
        "svc_what_disable": "Pausieren",
        "svc_what_enable": "Laden wieder erlauben",
    },
    "en": {
        "ahead": "Ahead ({why}): {text}",
        "watch": "Observe only: {name} would be lowered by {kw:.1f} kW ({excess:.1f} kW too much), nothing was sent (Observe only is on at the device)",
        "corrected": "Quarter hour {start} corrected: {old:.2f} kW -> {new:.2f} kW (value from the meter)",
        "removed": "Quarter hour {start} taken out of the record: {old:.2f} kW was no measurement",
        "watch_wb": "Observe only: {name} would be limited from {cur} A to {new} A (−{kw:.1f} kW, {excess:.1f} kW too much), nothing was sent (Observe only is on at the device)",
        "watch_wb1": "Observe only: {name} would be switched to 1 phase with {new} A ({excess:.1f} kW too much), nothing was sent (Observe only is on at the device)",
        "wb_twice": "Wallbox {a} and evcc loadpoint {b} charge at the same time with nearly the same power ({kw:.1f} kW). Is it the same wallbox? Please enter it only once.",
        "grid_differ": "Grid import: your sensor shows {a:.1f} kW, evcc shows {b:.1f} kW. The guard works with your sensor.",
        "grid_backup_on": "Grid import: your sensor has no usable value, the guard temporarily uses the value from evcc ({b:.1f} kW).",
        "grid_backup_off": "Grid import: your sensor is delivering again, the guard works with it again.",
        "limit_lost": "Limit cannot be held: forecast {fc:.1f} kW (limit {limit:.1f} kW), all levers used",
        "sw_off": "{name} off ({w:.0f} W, {excess:.1f} kW too much)",
        "soc_part": ", charge {soc:.0f} %",
        "bat_rel": "{name}: battery released ({excess:.1f} kW too much{soc})",
        "set_rel": "{name}: setting changed ({excess:.1f} kW too much)",
        "script_on": "{name}: emergency action ({excess:.1f} kW too much)",
        "thr_down": "{name} {cur:g} → {new:g} ({excess:.1f} kW too much)",
        "thr_back": "{name} back to {v:g}",
        "thr_up": "{name} {cur:g} → {new:g} (more room again)",
        "free": "{name} released",
        "free_a": "{name} released ({a} A)",
        "wb3_down": "{name} {cur} A -> {new} A (3-phase, {excess:.1f} kW too much)",
        "wb2_down": "{name} {cur} A -> {new} A (2-phase, {excess:.1f} kW too much)",
        "wb_to1": "{name} to 1-phase {a} A ({excess:.1f} kW too much), short charging pause for the phase switch",
        "wb1_down": "{name} 1-phase {cur} A -> {new} A",
        "wb_back": "{name} back to {a} A",
        "wb_phase_back": "{name} back to {opt}",
        "wb_to3": "{name} back to 3-phase ({a} A), short charging pause for the phase switch",
        "wb1_up": "{name} 1-phase {cur} A -> {new} A (more room again)",
        "wb3_up": "{name} {cur} A -> {new} A (more room again)",
        "sw_on": "{name} on again",
        "sw_stays": "{name} stays off (schedule, or switched otherwise meanwhile)",
        "bat_back": "{name}: back as before",
        "script_off": "{name}: action taken back",
        "word_soc": "charge",
        "word_guard": "protection value",
        "below_min": "{name}: {what} {v:g} below the minimum ({min:g})",
        "max_off": "{name}: maximum off time ({min:.0f} min) reached",
        "all_free": "Everything released: {reason}",
        "pc_lock": "Precautionary lock: {name} locked (headroom {room:.1f} kW, start {kw:.1f} kW)",
        "pc_would_lock": "Precautionary lock: {name} would have been locked (headroom {room:.1f} kW, start {kw:.1f} kW), nothing was sent",
        "pc_free": "Precautionary lock: {name} released (headroom {room:.1f} kW)",
        "pc_would_free": "Precautionary lock: {name} would have been released (headroom {room:.1f} kW)",
        "pc_max": "Precautionary lock: {name} released after the maximum time ({min:.0f} min), the next precautionary lock at the earliest in {min:.0f} min",
        "pc_running": "Precautionary lock: {name} runs despite the lock, lock taken back (the normal control takes over)",
        "pc_would_start": "Precautionary lock: {name} starts (headroom {room:.1f} kW, start {kw:.1f} kW), a lock would have put this start off",
        "pc_not_followed": "Precautionary lock: {name} did not take the lock, the device is left alone for {min} min",
        "pc_no_sensor": "Precautionary lock: {name} has no power sensor and no running entity, without one it is never locked in advance",
        "pc_off": "Precautionary lock: {name} released (start power is 0)",
        "pc_back": "Precautionary lock: {name} released",
        "pc_day": "Precautionary lock: {name} released, daily limit ({h:g} h) reached, no further precautionary lock today",
        "pc_suggest": "Measured start peak: {kw:.1f} kW (median of {n} runs)",
        "pc_lock_sw": "Precautionary lock: {name} switched off (headroom {room:.1f} kW, start {kw:.1f} kW), the device was not running",
        "pc_would_lock_sw": "Precautionary lock: {name} would have been switched off (headroom {room:.1f} kW, start {kw:.1f} kW), nothing was sent",
        "pc_free_sw": "Precautionary lock: {name} switched on again (headroom {room:.1f} kW)",
        "pc_would_free_sw": "Precautionary lock: {name} would have been switched on again (headroom {room:.1f} kW)",
        "pc_user_on": "Precautionary lock: {name} was switched on (not by the guard). If the device does not start within the next {min:g} min and the headroom is then still too small, the guard switches it off again after that",
        "pc_end_sw": "Precautionary lock: {name} ended (headroom {room:.1f} kW)",
        "pc_sw_already": "Precautionary lock: {name} ended, the socket is on already",
        "pc_sw_wait": "Precautionary lock: {name} ended. \"Switch on again only while\" is not known yet (e.g. shortly after a restart): it is switched on as soon as that allows it; still unknown after {min} min, the socket stays off",
        "word_on": "on",
        "word_off": "off",
        "pc_sw_stays": "Precautionary lock: {name} stays off (it was off before the lock, or \"Switch on again only while\" is off)",
        "pc_day_sum": "Precautionary lock yesterday: {name} {n} ×, {min} min, longest {longest} min",
        "pc_day_sum_obs": "Precautionary lock yesterday (observed only): {name} {n} ×, {min} min, longest {longest} min",
        "pc_day_sum_max": ", {n} × of them freed after the maximum time",
        "pc_today": "today {n} ×, {min} min, longest {longest} min",
        "budget_note": " (saved budget of the quarter hour, up to +{kw:.1f} kW)",
        "wb_pause": "{name} paused ({excess:.1f} kW too much, the minimum current is not enough, every other lever used; before {kw:.1f} kW)",
        "wb_would_pause": "Observe only: {name} would be paused ({excess:.1f} kW too much, the minimum current is not enough), nothing was sent",
        "wb_resume": "{name} allowed again (headroom {room:.1f} kW)",
        "wb_resume_now": "{name} allowed again",
        "wb_pause_user": "{name}: the pause was changed by someone meanwhile, it stays so; the guard does not pause {name} for the next {min} min",
        "wb_pause_kept": "{name}: the pause was ended otherwise meanwhile, nothing sent",
        "still_charging": "still charging with {kw:.1f} kW",
        "wb_mode_unknown": "{name}: the mode from before is unknown, nothing sent to evcc; please choose the charging mode in evcc yourself",
        "unreachable": "device not reachable",
        "cur_not": "current is {cur:g} A instead of {want} A",
        "no_cur": "no current value",
        "power_despite": "power {kw:.1f} kW despite {want} A",
        "still_on": "device is still on",
        "val_not": "value is {cur:g} instead of {want:g}",
        "no_val": "no value",
        "rel_not": "release not applied",
        "retry": "{name}: no reaction ({problem}), repeating the command",
        "miss": "{name}: command not carried out ({problem}). The device is left alone for {min} min, the next lever is used",
        "r_missing": "readings missing",
        "r_not_needed": "not needed",
        "r_restart": "restart",
        "r_mode": "mode changed",
        "r_unload": "integration stopped",
        "r_risk_over": "risk over",
        "r_pause": "pause",
        "why_forecast": "forecast peaks up to {high:.1f} kW, typically {typ:.1f} kW",
        "push_iv": "Intervention: {text}",
        "push_done": "Intervention over, everything released. What I did:",
        "prewarn": "Early warning: the quarter hour heads for {fc:.1f} kW (limit {limit:.1f} kW, import now {now:.1f} kW)",
        "res_hold": "Battery reserve: {name} keeps its charge for the risk {start}–{end} (up to {high:.1f} kW)",
        "res_freeze": "Battery reserve: {name} stays at its current state of charge (minimum {value} %) for the risk {start}–{end}",
        "step_start": "{name}: the minimum state of charge follows the charge back up to {target} % (now {value} %), so the battery does not charge from the grid all at once",
        "step_done": "{name}: minimum state of charge back at {target} %",
        "recharge_start": "{name}: recharge time, minimum state of charge back at {target} %, the battery is charged from the grid",
        "recharge_near": "{name}: recharge ended, state of charge {soc:g} % is close enough to {target} % (no further charging), minimum state of charge now {value} %",
        "step_end": "{name}: minimum state of charge back at {target} % ({reason})",
        "step_changed": "{name}: minimum state of charge was changed meanwhile, stepping back ended",
        "step_fail": "{name}: minimum state of charge not raised ({err})",
        "res_fail": "Battery reserve: {name} not set ({err})",
        "res_back_fail": "Battery reserve: {name} not put back ({err})",
        "res_end": "Battery reserve ended ({reason}): {name} back as before",
        "res_end_changed": "Battery reserve ended ({reason}): {name} was changed meanwhile, nothing done",
        "err_unreachable": "not reachable",
        "restore_owed": "{name}: {entity} not put back ({err}), will be done later (old value {value})",
        "restore_done": "{name}: put back later, {entity} is {value} again",
        "restore_changed": "{name}: {entity} was changed meanwhile, putting it back is not needed any more",
        "restore_retry_fail": "{name}: putting {entity} back is not possible yet ({err}), will try again",
        "restore_give_up": "{name}: {entity} not put back for {h} (last at {cur}), please set it back to {value} by hand (hint under Repairs)",
        "rel_script_on": "{name}: script at release started ({entity})",
        "rel_script_fail": "{name}: script at release ({entity}) not started ({err}), battery not released, next try in {min} min at the earliest",
        "off_script_owed": "{name}: script after taking back ({entity}) not started ({err}), will be done later",
        "off_script_done": "{name}: script after taking back ({entity}) started later",
        "off_script_retry_fail": "{name}: script after taking back ({entity}) cannot be started yet ({err}), will try again",
        "off_script_give_up": "{name}: script after taking back ({entity}) could not be started for {h}, please set the battery back by hand",
        "off_script_dropped": "{name}: script after taking back ({entity}) will no longer be done later (device changed or deleted), please set the battery back by hand",
        "plan_pause": "Charge plan: charging paused (outside the planned times)",
        "pause_start": "Paused until {until}: the guard gives everything back and does not intervene. Afterwards it works as before by itself.",
        "pause_end": "Pause over: the guard works as before again.",
        "pause_cancel": "Pause ended: the guard works as before again.",
        "pause_follow": "Pause taken over from Plugwhen: until {until}. The guard gives everything back and does not intervene.",
        "pause_follow_end": "Pause ended in Plugwhen: the guard works as before again.",
        "lost": "{name} not reachable since {since:%H:%M}.",
        "back": "{name} reachable again (gone since {since:%H:%M}).",
        "plan_go": "Charge plan: charging allowed",
        "plan_fail": "Charge plan: command failed ({err}), next try in {min} min",
        "err_timeout": "no answer within {s} s",
        "err_slow": "no answer within {s} s, the command goes on",
        "slow": "{what} (device answers slowly, over {s} s; the command goes on)",
        "slow_note": "(device answers slowly, the command goes on)",
        "late_fail": "Command {what} failed after all, after a long wait ({err})",
        "error": "Error: {what} ({err})",
        "observed": "(observed)",
        "svc_down": "{name}: not reachable ({why}), nothing sent. A release is sent as soon as the wallbox is back",
        "svc_back": "{name}: reachable again, the guard works out its state anew",
        "svc_foreign": "{name}: the charging current was set otherwise meanwhile ({a:g} A). The guard lets go, sets nothing back and leaves the wallbox alone for {min} min",
    "svc_zero": "{name}: the charging current was set to 0 A from outside (e.g. a stop). The guard lets go and sets nothing back; when the car charges again it limits at once if needed",
        "svc_not_charging": "{name}: the car is plugged in but does not charge {s} s after \"allow charging\". The guard sends it again",
        "svc_moot": "{name}: the wallbox shows {a:g} A meanwhile (set otherwise). The pending release is dropped, the guard sets nothing back",
        "svc_removed_open": "{name}: the wallbox was removed while the guard still had it disabled or throttled. Please check the wallbox and allow charging or set the charging current there yourself",
        "svc_removed_noname": "Wallbox driven by services",
        "svc_owed_done": "{name}: {what} done later",
        "svc_give_up_current": "{name}: the charging current could not be given back after {n} tries. Please check the wallbox and set the charging current yourself",
        "svc_give_up_enable": "{name}: charging could not be allowed again after {n} tries. Please check the wallbox and allow charging yourself",
        "svc_unpaused": "{name}: the pause is not confirmed or over, the guard allows charging again",
        "svc_failsafe": "{name}: the wallbox shows {a:g} A instead of {held} A (fall-back to its failsafe current). The guard sends the value again",
        "svc_not_taken": "{name}: the wallbox does not show {what} after {s} s, the guard sends it again",
        "svc_repeat_fail": "{name}: repeating the charging current failed ({err}). The wallbox may fall back to its fallback current (failsafe)",
        "svc_retry_fail": "{name}: command to the wallbox failed ({err}), next try in a minute",
        "svc_no_service": "{name}: no service entered for {what}, nothing sent",
        "svc_why_offline": "\"Online\" is off",
        "svc_why_unavailable": "entity without a state",
        "svc_what_current": "setting the charging current",
        "svc_what_disable": "pausing",
        "svc_what_enable": "allowing charging again",
    },
}


def language(lang: str | None) -> str:
    """'de' for German Home Assistant installations, 'en' for all others."""
    return "de" if str(lang or "").lower().startswith("de") else "en"


_NUMBER_TEXT = re.compile(r"[+-]?\d+\.\d+")


class _CommaFormatter(string.Formatter):
    """German texts (0.16.2): a number with decimals is written with a comma ("4,6 kW"), also one given as text ("20.5");
    names, entity ids, times and whole numbers stay as they are. Only the text: the values themselves are not touched."""

    def format_field(self, value: Any, format_spec: str) -> str:
        out = super().format_field(value, format_spec)
        if isinstance(value, bool):
            return out
        if isinstance(value, (int, float)) or (isinstance(value, str) and _NUMBER_TEXT.fullmatch(value.strip())):
            return out.replace(".", ",")
        return out


_COMMA = _CommaFormatter()


class Messages:
    def __init__(self, lang: str | None = "de") -> None:
        self.lang = language(lang)

    def __call__(self, key: str, **values: Any) -> str:
        if self.lang == "de":
            return _COMMA.format(MESSAGES["de"][key], **values)
        return MESSAGES[self.lang][key].format(**values)


def log_line(stamp: str, text: str, shadow: bool, lang: str | None) -> str:
    """One line of the log for the entities: 'HH:MM:SS  text', an observed one with the word for observed in front."""
    return f"{stamp}  {MESSAGES[language(lang)]['observed'] + ' ' if shadow else ''}{text}"


# Entries of the log written before the mark `note` existed (up to 0.16.1): the messages about the grid sensor were no switches
_NOTE_PREFIXES = ("Netzbezug:", "Grid import:")


def _pattern(template: str) -> re.Pattern[str]:
    """A message template as a pattern: the fixed text exactly, every placeholder any text."""
    return re.compile(".+?".join(re.escape(p) for p in re.split(r"\{[^{}]*\}", template)), re.DOTALL)


# 0.16.3: messages that switch nothing but were stored before 0.16.2 without `note` (or with `note: false`)
_OLD_NOTE_KEYS = ("lost", "back", "svc_down", "svc_back", "pause_start", "pause_end", "pause_cancel", "pause_follow",
                  "pause_follow_end", "limit_lost", "miss")
_OLD_NOTES = tuple(_pattern(MESSAGES[lang][k]) for lang in MESSAGES for k in _OLD_NOTE_KEYS if k in MESSAGES[lang])


def mark_old_notes(log: Any) -> list:
    """The stored log when it is loaded: an entry that is not observed, has no `note: true` and whose text is one of the messages
    above (German or English) gets `note: true`. Real switch lines, observed lines and odd entries stay as they are."""
    if not isinstance(log, list):
        return []
    for x in log:
        if (isinstance(x, dict) and not x.get("shadow") and not x.get("note") and isinstance(x.get("text"), str)
                and any(p.fullmatch(x["text"].strip()) for p in _OLD_NOTES)):
            x["note"] = True
    return log


def is_note_text(text: str) -> bool:
    """A log text that only tells something (the grid sensor dropped out or is back), for an entry without the mark `note`."""
    return str(text or "").lstrip().startswith(_NOTE_PREFIXES)


# what an observed line starts with, in every language (a line keeps the language it was written in)
OBSERVED_PREFIXES = tuple(MESSAGES[k]["observed"] + " " for k in MESSAGES)


def _kw(lang: str, v: float) -> str:
    s = f"{v:.1f}"
    return s.replace(".", ",") if lang == "de" else s


def limit_note(lang: str | None, limit_kw: float, effective_kw: float) -> str | None:
    """One sentence when the effective limit is above the set one (0.16.0, user case: 4 kW set, 9.7 kW month peak); else None."""
    if effective_kw <= limit_kw + 0.005:
        return None
    lg = language(lang)
    if lg == "de":
        return (f"Wirksam {_kw(lg, effective_kw)} kW statt {_kw(lg, limit_kw)} kW, weil die Monatsspitze höher ist: bis dorthin kostet "
                "ein höherer Bezug nichts mehr, deshalb greift der Wächter erst darüber ein.")
    return (f"Effective {_kw(lg, effective_kw)} kW instead of {_kw(lg, limit_kw)} kW, because the month peak is higher: up to it a "
            "higher import costs nothing more, so the guard only steps in above it.")

def notify_targets(raw: Any) -> list[str]:
    """The notify services of the general settings (comma-separated); only 'domain.service' counts, as when sending."""
    return [s.strip() for s in str(raw or "").split(",") if "." in s.strip()]


def notify_hint(lang: str | None, notify_on: bool, raw: Any) -> str | None:
    """0.16.0, user case: *Message on intervention* is on, but no notify service is entered, so no message can come. A quiet hint
    (status attribute and dashboard), None when a service is entered or the switch is off."""
    if not notify_on or notify_targets(raw):
        return None
    if language(lang) == "de":
        return ("„Meldung bei Eingriff“ ist an, aber in den allgemeinen Einstellungen ist kein Benachrichtigungsdienst eingetragen "
                "(z. B. notify.mobile_app_handy). Ohne Dienst kommt keine Meldung.")
    return ("“Message on intervention” is on, but no notify service is entered in the general settings "
            "(e.g. notify.mobile_app_phone). Without a service no message is sent.")
