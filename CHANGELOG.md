# Changelog / Änderungen

Format: newest first. German version below each English block is a short summary in German.

## 0.16.3 - 2026-12-19

- **The limit goes up to 100 kW (before 50 kW).** For small businesses with a higher peak: the number *Limit*, the trial limit of the advisor and the limit in the set-up take up to 100 kW. A limit set before stays as it is; up to 50 kW nothing changes. *Deutsch:* **Die Grenze geht bis 100 kW (vorher 50 kW).** Für kleine Betriebe mit höherer Spitze: die Zahl *Grenze*, die Probe-Grenze des Beraters und die Grenze in der Einrichtung nehmen bis 100 kW. Eine eingestellte Grenze bleibt, wie sie ist; bis 50 kW ändert sich nichts.
- **Clearer hint on the voluntary contact** in the feedback card of the dashboard and in the field *Contact* of the action *Send feedback*: of your own free will, only for follow-up questions and an answer, never passed on and never published; without a contact no answer is possible. Only texts, nothing new is collected. **Create the dashboard again** after the update. *Deutsch:* **Deutlicherer Hinweis zum freiwilligen Kontakt** in der Rückmelde-Karte des Dashboards und im Feld *Kontakt* der Aktion *Rückmeldung senden*: freiwillig, nur für Rückfragen und eine Antwort, nicht weitergegeben und nicht veröffentlicht; ohne Kontakt ist keine Antwort möglich. Nur Texte, nichts Neues wird erhoben. Nach dem Update das Dashboard neu erstellen.
- **Fix: "limit cannot be held" no longer counts as an intervention.** The line switches nothing, but up to 0.16.2 it added one to the daily count of interventions (in *Active* as real, in *Observe* as observed), and with it to the week report, the rough class of interventions in the anonymous statistics, the advisor and the AI explainer. Now it is a notice only; the message is still sent. "Command not carried out" did not count before and still does not (it keeps its own count). Counts already stored are not changed. *Deutsch:* **Fehlerbehebung: „Grenze nicht zu halten“ zählt nicht mehr als Eingriff.** Die Zeile schaltet nichts, zählte bis 0.16.2 aber im Tageszähler der Eingriffe mit (in *Aktiv* als echt, in *Beobachten* als beobachtet), und damit im Wochenbericht, in der groben Eingriffs-Klasse der anonymen Statistik, im Berater und im KI-Erklärer. Jetzt ist sie nur ein Hinweis; die Meldung kommt weiter. „Befehl nicht umgesetzt“ zählte schon vorher nicht und zählt weiter nicht (es hat einen eigenen Zähler). Bereits gespeicherte Zähler bleiben unverändert.
- **Older log lines shown as a notice, too.** Lines stored before 0.16.2 for "not reachable", "reachable again", the pause, "limit cannot be held" and "command not carried out" (German and English) are marked as a notice when the log is loaded, so the card *Latest interventions* no longer shows them as "switched". Real switch lines and observed lines stay as they are; the counts are not changed afterwards. *Deutsch:* **Auch ältere Protokollzeilen als Hinweis.** Vor 0.16.2 gespeicherte Zeilen zu „nicht erreichbar“, „wieder erreichbar“, der Pause, „Grenze nicht zu halten“ und „Befehl nicht umgesetzt“ (Deutsch und Englisch) werden beim Laden als Hinweis markiert, die Karte *Letzte Eingriffe* zeigt sie nicht mehr als „geschaltet“. Echte Schaltzeilen und beobachtete Zeilen bleiben, wie sie sind; die Zähler werden nicht nachträglich geändert.
- **Fix: the battery no longer swings between release and recharge.** With *Recharge from* the guard started charging the battery from the grid in the same cycle in which it took the battery back after a release, without asking whether there was room for it. House and car plus the recharge went over the target again and the battery was released again, every 12-18 minutes (field report with a Victron ESS). Now the recharge from the grid starts only from the next quarter hour, only while the guard holds no other device, and only with room for the expected charging power plus 0.2 kW. Expected charging power: the field *Expected relief* of the battery, or more if the optional sensor *Power of the battery* measured more while recharging, or, after a recharge that was released again, a little more (see the review fixes of 15.12.2026 below). While the guard is not needed (*Only needed while* off or a pause runs) no room is asked for; the quarter hour after the take-back still holds. Until then the minimum SOC follows the charge as before (PV can still charge). **Effect:** the recharge can start later; with little room in the evening and no PV the battery stays below its old minimum longer or is not recharged from the grid at all. Still open (0.16.4): limiting the recharge power, and a release that only stops the recharge. *Deutsch:* **Fehlerbehebung: Der Speicher pendelt nicht mehr zwischen Freigabe und Nachladen.** Mit *Nachladen ab* begann der Wächter im selben Durchlauf, in dem er den Akku nach einer Freigabe zurücknahm, mit dem Nachladen aus dem Netz, ohne zu prüfen, ob dafür Spielraum ist. Haus und Auto plus Nachladen lagen wieder über dem Ziel, der Akku wurde wieder freigegeben, alle 12-18 Minuten (Rückmeldung mit Victron ESS). Jetzt beginnt das Nachladen aus dem Netz erst ab der nächsten Viertelstunde, nur solange der Wächter kein anderes Gerät hält, und nur mit Spielraum für die erwartete Ladeleistung plus 0,2 kW. Erwartete Ladeleistung: das Feld *Erwartete Entlastung* des Akkus, oder mehr, wenn der optionale Sensor *Leistung des Akkus* beim Nachladen mehr gemessen hat, oder nach einem Nachladen, das wieder freigegeben wurde, etwas mehr (siehe die Review-Korrekturen vom 15.12.2026 unten). Ist der Wächter gerade nicht nötig (*Nur nötig, solange* aus oder eine Pause läuft), wird kein Spielraum verlangt; die Viertelstunde nach dem Zurücknehmen gilt trotzdem. Bis dahin folgt der Mindest-Ladestand wie bisher dem Ladestand (die PV kann weiter laden). **Folge:** Das Nachladen kann später beginnen; mit wenig Spielraum am Abend und ohne PV bleibt der Akku länger unter dem alten Mindestwert oder wird gar nicht aus dem Netz nachgeladen. Noch offen (0.16.4): die Ladeleistung beim Nachladen begrenzen und eine Freigabe, die nur das Nachladen stoppt.
- **Fix: the recharge ends when the battery stops close below the old minimum SOC.** With *Recharge from* the guard waited until the state of charge reached the old minimum SOC, without a time limit. Some batteries do not charge for a small difference because of their own hysteresis (field report with a Victron ESS: 37 % at an old minimum of 40 %); the *Setting while recharging* (e.g. a reduced maximum charge current) then stayed until someone stepped in. Now the recharge counts as done when the state of charge is at most 3 percentage points below the old minimum and has not charged for 10 minutes (what counts as charging: see the review fixes of 15.12.2026 below): the setting is put back as when the old value is reached, the minimum SOC goes down to the state of charge and follows it back up (see the review fixes of 18.12.2026), the log says "recharge ended, state of charge ... is close enough to ...". "Close enough" is a fixed tolerance, not a measured one; further below, the recharge goes on as before. *Deutsch:* **Fehlerbehebung: Das Nachladen endet, wenn der Speicher knapp unter dem alten Mindest-Ladestand stehen bleibt.** Mit *Nachladen ab* wartete der Wächter ohne Zeitgrenze, bis der Ladestand den alten Mindest-Ladestand erreicht. Manche Speicher laden bei kleinem Abstand wegen ihrer eigenen Hysterese nicht nach (Rückmeldung mit Victron ESS: 37 % bei altem Mindestwert 40 %); die *Einstellung beim Nachladen* (z. B. ein reduzierter maximaler Ladestrom) blieb dann, bis jemand eingriff. Jetzt gilt das Nachladen als beendet, wenn der Ladestand höchstens 3 Prozentpunkte unter dem alten Mindestwert liegt und 10 Minuten nicht geladen hat (was als Laden zählt: siehe die Review-Korrekturen vom 15.12.2026 unten): Die Einstellung kommt zurück wie beim Erreichen, der Mindest-Ladestand geht auf den Ladestand und folgt ihm wieder nach oben (siehe die Review-Korrekturen vom 18.12.2026), im Protokoll steht „Nachladen beendet, Ladestand … reicht nahe genug an …“. „Nahe genug“ ist eine feste Toleranz, kein gemessener Wert; liegt der Ladestand weiter darunter, wird wie bisher weiter nachgeladen.

### Review fixes (review 18.12.2026, recharge ended close below)

- **After a recharge that ended close below the old minimum SOC, the guard keeps following the battery.** In the first version the minimum SOC stayed at the old value, above the state of charge, and the guard stopped watching: if the state of charge fell further (or a slow charge without *Power of the battery* had only paused), the battery charged from the grid again with the full current, unwatched - a new peak in the quarter hour was possible. Now the minimum SOC first goes down to the state of charge (rounded down, never above the old value), then the *Setting while recharging* is put back, and the minimum SOC follows the charge back up as after a release (in the morning with PV). No second recharge starts in the same recharge window (it would stop close below again); the next night it tries once more. If the setting does not take that low a value (its own minimum), it ends as before. The log line names the new minimum SOC and no longer says "for 10 minutes" (the still time is 10 to 30 minutes). *Deutsch:* **Nach einem Nachladen, das knapp unter dem alten Mindest-Ladestand endet, folgt der Wächter dem Speicher weiter.** In der ersten Fassung blieb der Mindest-Ladestand auf dem alten Wert über dem Ladestand, und der Wächter beobachtete nicht mehr: Sank der Ladestand weiter (oder hatte ein langsames Laden ohne *Leistung des Akkus* nur pausiert), lud der Speicher wieder aus dem Netz, mit vollem Strom und unbeobachtet - eine neue Spitze in der Viertelstunde war möglich. Jetzt geht der Mindest-Ladestand zuerst auf den Ladestand (abgerundet, nie über den alten Wert), dann kommt die *Einstellung beim Nachladen* zurück, und der Mindest-Ladestand folgt dem Ladestand wieder nach oben wie nach einer Freigabe (morgens mit PV). Im selben Nachladefenster startet kein zweites Nachladen (es bliebe wieder knapp darunter stehen); in der nächsten Nacht versucht er es noch einmal. Nimmt die Einstellung so einen kleinen Wert nicht an (eigener Mindestwert), endet es wie bisher. Die Protokollzeile nennt den neuen Mindest-Ladestand und sagt nicht mehr „seit 10 Minuten“ (die Wartezeit ist 10 bis 30 Minuten).

### Review fixes (review 15.12.2026, recharge from the grid)

- **The recharge no longer ends while the battery still charges slowly.** Every new highest state of charge counts as charging (before: at least 0.5 points more in 10 minutes; a 10.2 kWh battery recharging with 0.5 kW and a whole-percent sensor "ended" at 37 %). With *Power of the battery* the battery also counts as charging while that sensor shows at least 50 W (either sign) and the state of charge does not fall (also a stuck state-of-charge sensor). Without that sensor, after a rise was seen, the guard waits 1.5 times the time between two steps (10 to 30 minutes). Unchanged: 3 points, 10 minutes when nothing rose (the Victron case), a missing state of charge ends nothing. *Deutsch:* **Das Nachladen endet nicht mehr, solange der Speicher noch langsam lädt.** Jeder neue Höchstwert des Ladestands zählt als Laden (vorher: mindestens 0,5 Punkte mehr in 10 Minuten; ein 10,2-kWh-Speicher mit 0,5 kW und ganzzahligem Sensor „endete“ bei 37 %). Mit *Leistung des Akkus* zählt außerdem, solange dieser Sensor mindestens 50 W zeigt (Vorzeichen egal) und der Ladestand nicht sinkt (auch bei hängendem Ladestand-Sensor). Ohne diesen Sensor wartet der Wächter nach einem gesehenen Anstieg das 1,5-Fache des Abstands zwischen zwei Stufen (10 bis 30 Minuten). Unverändert: 3 Punkte, 10 Minuten, wenn nichts gestiegen ist (Victron-Fall), ein fehlender Ladestand beendet nichts.
- **A release during the recharge no longer blocks the next recharge.** Up to now the whole room at the start + 0.1 kW was learned as charging power (at night 8.5 kW), and the recharge did not start again until a restart. Now a release without a measurement raises the expected charging power by at most 0.5 kW (never more than *Expected relief* plus 1 kW), a measurement with *Power of the battery* counts only the part from the grid (a PV charge in the morning does not count), and the learned value expires after 24 hours (a recharge that ended undisturbed replaces it with its measurement). *Deutsch:* **Eine Freigabe während des Nachladens sperrt das nächste Nachladen nicht mehr.** Bisher wurde der ganze Spielraum zu Beginn + 0,1 kW als Ladeleistung gelernt (nachts 8,5 kW), und das Nachladen begann bis zum Neustart nicht mehr. Jetzt hebt eine Freigabe ohne Messung die erwartete Ladeleistung um höchstens 0,5 kW (nie mehr als *Erwartete Entlastung* plus 1 kW), eine Messung mit *Leistung des Akkus* zählt nur den Teil aus dem Netz (PV-Ladung am Morgen zählt nicht), und der gelernte Wert verfällt nach 24 Stunden (ein ungestört beendetes Nachladen ersetzt ihn durch seine Messung).
- **Several batteries do not start their recharge against the same room.** A recharge of another battery that started in the same cycle or less than 2 minutes ago (the average does not show it yet) counts as load. *Deutsch:* **Mehrere Speicher starten ihr Nachladen nicht gegen denselben Spielraum.** Ein Nachladen eines anderen Speichers, das im selben Durchlauf oder vor weniger als 2 Minuten begann (der Mittelwert zeigt es noch nicht), zählt als Last.

### Review fixes (review 14.12.2026)

- **Wallbox controlled by services: the sensor *Set charging current* is judged only after it showed a command of the guard.** According to its source code the library `keba_kecontact` 1.3.0 sends the current as `currtime`; whether the sensor of the KEBA integration shows that value is **not checked and not confirmed on hardware** (the finding is plausible, not proven). If it does not, up to 0.16.2 the guard could let go without giving the current back (the box stayed at 6 A), or report *check the box* after 10 tries at the end of every charge under a limit. Now the sensor counts only once it changed to a value the guard sent (kept across a restart); until then the box is treated like one without the sensor (the value sent counts, a release is sent once more, a change by someone else is not seen). A value of 0 (no car, a full car) from such a sensor is no change by someone else, and at 0 a release never counts as not taken. A sensor that shows the commands behaves as before, also at 0 A (see the next point). **KEBA: leave the field *Set charging current* empty for now.** *Deutsch:* **Wallbox mit Dienst-Steuerung: Der Sensor *Eingestellter Ladestrom* wird erst gewertet, wenn er einen Befehl des Wächters gezeigt hat.** Die Bibliothek `keba_kecontact` 1.3.0 sendet den Strom laut Quellcode als `currtime`; ob der Sensor der KEBA-Integration diesen Wert zeigt, ist **nicht an Hardware geprüft und nicht bestätigt** (der Fund ist plausibel, nicht bewiesen). Zeigte er ihn nicht, konnte der Wächter bis 0.16.2 loslassen, ohne den Strom zurückzugeben (Box blieb auf 6 A), oder bei jedem Ende einer Ladung unter Drosselung nach 10 Versuchen *Box prüfen* melden. Jetzt zählt der Sensor erst, wenn er auf einen gesendeten Wert gewechselt hat (bleibt über einen Neustart); bis dahin wie ohne Sensor. Ein Wert 0 eines solchen Sensors gilt nicht als fremde Änderung, und bei 0 gilt eine Freigabe nie als nicht übernommen. Ein Sensor, der die Befehle zeigt, verhält sich wie bisher, auch bei 0 A (siehe nächster Punkt). **KEBA: das Feld *Eingestellter Ladestrom* vorerst leer lassen.**
- **Fix of the fix above (second review round): 0 A set by someone else is seen again.** The first version of the point above ignored a sensor value of 0 always, also from a sensor that had shown the commands - a regression against 0.16.2: when the user or Plugwhen 0.11.0 ("0 A as stop") set 0 A while the guard throttled, the guard kept sending its value and gave 16 A back as soon as the car stopped charging. Now 0 A from a sensor that showed the commands counts again as a change by someone else after about 30 s: the guard lets go and gives nothing back, as up to 0.16.2. Also: whether the sensor showed the commands is kept only for the same sensor (another sensor entered starts anew), and the phases are estimated only with a sensor the guard judges. *Deutsch:* **Korrektur der Korrektur oben (zweite Review-Runde): 0 A, die jemand anderer setzt, erkennt der Wächter wieder.** Die erste Fassung ignorierte einen Sensorwert 0 immer, auch bei einem Sensor, der die Befehle gezeigt hatte - ein Rückschritt gegenüber 0.16.2: Setzten Nutzer oder Plugwhen 0.11.0 („0 A als Stopp“) 0 A während einer Drosselung, sendete der Wächter weiter seinen Wert und gab 16 A zurück, sobald das Auto nicht mehr lud. Jetzt gilt 0 A eines Sensors, der die Befehle gezeigt hat, nach etwa 30 s wieder als fremde Änderung: loslassen, nichts zurückgeben, wie bis 0.16.2. Außerdem gilt „Sensor hat die Befehle gezeigt“ nur für denselben Sensor (ein anderer eingetragener Sensor beginnt neu), und die Phasen werden nur mit einem Sensor geschätzt, den der Wächter wertet.
- **0 A from outside: no rest of 10 minutes (third review round).** After 0 A from a sensor that showed the commands the guard let go and then left the wallbox alone for 10 minutes; if Plugwhen started again in that time (next window, "charge now"), the guard could not throttle that box and a peak could pass. Now it lets go without the rest (own log line) and limits at once when the car charges again; while the car does not charge it sends nothing. Other changes by someone else keep the rest. **Guard and Plugwhen at the same KEBA (not checked):** in Plugwhen stop with `keba.disable`/`keba.enable` instead of "0 A as stop", otherwise the current switches between 0 A and the guard's value; keep the field *Set charging current* of the guard empty. *Deutsch:* **0 A von außen: keine 10 Minuten Ruhe (dritte Review-Runde).** Nach 0 A eines Sensors, der die Befehle gezeigt hat, ließ der Wächter los und ließ die Wallbox 10 Minuten in Ruhe; startete Plugwhen in der Zeit wieder (nächstes Fenster, „Jetzt laden“), konnte er diese Box nicht drosseln und eine Spitze konnte durchgehen. Jetzt lässt er ohne Ruhezeit los (eigene Protokollzeile) und begrenzt sofort, wenn das Auto wieder lädt; solange es nicht lädt, sendet er nichts. Andere fremde Änderungen behalten die Ruhezeit. **Wächter und Plugwhen an derselben KEBA (nicht geprüft):** in Plugwhen mit `keba.disable`/`keba.enable` stoppen statt „0 A als Stopp“, sonst wechselt der Strom zwischen 0 A und dem Wert des Wächters; das Feld *Eingestellter Ladestrom* beim Wächter leer lassen.
- **Wallbox controlled by services: smaller fixes.** Without the sensor *Set charging current* the phases are no longer estimated (the current is only the maximum assumed; a three-phase car at a box set lower by its app looked one-phase), and the field text of *Maximum current* says that without the sensor this value is given back: enter the value the box normally has. A failing service after the box is back is no longer called every 5 s and logged as a warning each time (once per disturbance, again at the earliest after the repetition interval, at least 10 s). Stored values are bounded (a stored 0 A never goes out; the guard sends 6 to 62 A only). The refused services (e.g. `homeassistant.restart`, now also `cloud.*`) are never called, also not from a device set up before. A release the box did not take is sent again at most once a minute (before every 30 s). *Deutsch:* **Wallbox mit Dienst-Steuerung: kleinere Korrekturen.** Ohne Sensor *Eingestellter Ladestrom* werden die Phasen nicht mehr geschätzt, und der Feldtext *Höchststrom* sagt, dass ohne Sensor dieser Wert zurückgegeben wird: den Wert eintragen, den die Box sonst hat. Ein fehlschlagender Dienst nach dem Wiederkommen der Box wird nicht mehr alle 5 s aufgerufen und jedes Mal als Warnung geloggt (einmal je Störung, frühestens nach dem Wiederholabstand, mindestens 10 s). Gespeicherte Werte werden begrenzt (nie 0 A). Abgelehnte Dienste (z. B. `homeassistant.restart`, jetzt auch `cloud.*`) werden nie aufgerufen, auch nicht bei einem früher eingerichteten Gerät. Eine nicht übernommene Freigabe wird höchstens einmal pro Minute erneut gesendet (vorher alle 30 s).
- **Load forecast with a limit above 15 kW:** quarter hours up to four times the limit are learned (before at most 60 kW: with a limit of 90 kW the peaks of 65-90 kW were never learned, the forecast, the precaution, the battery reserve and the warning came out too low). Up to a limit of 15 kW nothing changes. *Deutsch:* **Lastprognose bei einer Grenze über 15 kW:** Viertelstunden bis zum Vierfachen der Grenze werden gelernt (vorher höchstens 60 kW). Bis 15 kW Grenze ändert sich nichts.
- **Note on going back to 0.16.2:** a limit above 50 kW is taken over unchanged by 0.16.2 after a restart (its number allows only 50 kW in the dialog). Before going back set the limit to 50 kW or less. *Deutsch:* **Hinweis zum Rückschritt auf 0.16.2:** Eine Grenze über 50 kW übernimmt 0.16.2 nach dem Neustart unverändert (der Dialog erlaubt dort nur 50 kW). Vor dem Rückschritt die Grenze auf 50 kW oder weniger stellen.

## 0.16.2 - 2026-12-11

- **New device type *Wallbox controlled by services* (EXPERIMENTAL, not tested on hardware).** For a wallbox whose charging current can only be set through services of Home Assistant, without evcc. The defaults are the services of the `keba` integration (`keba.set_current` with `current`, `keba.disable`, `keba.enable`); KEBA P20/P30 is the only box known so far for it, from the documentation and source of the HA integration and a user's confirmation. The guard treats it like a wallbox (steps down to the minimum current, a pause only as the last measure and only with both services, give-back after 120 s), never sends 0 A, sends whole amps only and keeps the current between 6 and 62 A. At least 10 s between two changed commands; while it holds a limit it repeats the value (default every 15 s, 0 = never) so a failsafe of the box does not fall back. On a release (also at a restart, unload and *Observe only*) it sets the current from before its intervention, at most the maximum current, and allows a pause it set itself again; a pause it can no longer confirm is allowed again (if that does not work: a line and a notification). *Observe only*: no service calls for a limit or pause, only a release still pending goes out. A box that is offline gets nothing, one line in the log, no loop; a release that did not arrive is sent later (time while the box is gone does not count; after 10 failed tries with the box reachable a line and a notification). The last release is checked with the sensor *Set charging current* (without it sent once more); allowing charging is checked with the optional sensors *Plug* and *Charging* or the power (car plugged in and not charging after 90 s: sent again, after 10 tries a notification; without them sent once more). A fall-back of the box to its failsafe current (its fallback current shown, or a repetition failed or overdue; the sensor *Failsafe mode* on alone is no proof, off rules a fall-back out) is no foreign change: the guard sends its value again, once per intervention; a second drop counts as someone else. With an active failsafe the box falls back to its fallback current after every release (the guard repeats nothing then). A car charging on one phase at a box set to three phases is seen from power and current, only for lowering (once three phases were seen in a charge they stay; a pause is ended on the phases set). A current someone else set is never set back; the guard then leaves the box alone for 10 minutes. A wallbox removed while the guard still had it disabled or throttled gets one line in the log. **Before going back to 0.16.1** set the wallbox to *Observe only* and check that it charges (0.16.1 does not know this type and would not send a pending release). According to the source code of the library `keba_kecontact` 1.3.0 used by HA (not checked on hardware) a refused command is not reported as an error; the guard checks the effect with the optional sensor *Set charging current*. Not checked: the reaction time of the box, how many commands it accepts, whether `keba.enable` needs a prior authorisation, whether the box accepts a current the library sends with a decimal. **If evcc controls the wallbox today: try it with *Observe only* first, and for a short test in mode *Active* switch the loadpoint in evcc off or to a fixed current - never two controls at the same time.** In the device check the type counts as a wallbox; the anonymous statistic counts it under the new key `wallbox_service` in the existing device count. The dialog first asks *Which wallbox?* (KEBA (P20/P30) fills in the keba services, Other leaves them empty); the choice is only for troubleshooting and the statistics: only with *Share anonymous data* and the consent text of 0.15 the weekly statistics and the bug report hold `einrichtung.wallbox_dienst` with the counts of the fixed classes `keba` and `andere`, never the names of the services. No new consent is asked for; devices from before the choice count as KEBA when their service is a keba one. The set-up refuses services that act on Home Assistant or the system (the domains `homeassistant`, `hassio`, `backup`, `recorder`, `system_log`, `logger`, `persistent_notification`, the guard's own services and every reload service): a wrong choice such as `homeassistant.restart` as *Pause* would restart Home Assistant at a peak; a script of your own (`script.…`) stays allowed. KEBA is a trademark of KEBA AG, no affiliation. *Deutsch:* **Neuer Gerätetyp *Wallbox mit Dienst-Steuerung* (EXPERIMENTELL, nicht an Hardware getestet).** Für eine Wallbox, deren Ladestrom nur über Dienste von Home Assistant gesetzt wird, ohne evcc. Voreingestellt sind die Dienste der Integration `keba`; KEBA P20/P30 ist die einzige bisher bekannte Box dafür. Stufenweise bis zum Mindeststrom, Pause nur als letzte Maßnahme, nie 0 A, ganze Ampere von 6 bis 62 A, mindestens 10 s zwischen geänderten Befehlen, Wiederholung für den Failsafe (Standard 15 s), bei einer Freigabe der Strom von vor dem Eingriff (höchstens der Höchststrom), auch bei Neustart, Entladen und *Nur beobachten*; eine nicht bestätigte Pause wird wieder erlaubt (klappt das nicht: Zeile und Benachrichtigung); *Nur beobachten*: nur eine ausstehende Freigabe geht noch raus; offline nichts steuern, Aufgeben erst nach 10 Versuchen bei erreichbarer Box mit Benachrichtigung; die letzte Freigabe wird geprüft, *Laden erlauben* mit Stecker und Lädt oder der Leistung; ein Failsafe-Rückfall gilt einmal je Eingriff nicht als fremde Änderung (der Sensor *Failsafe-Modus* an allein ist kein Beweis), mit aktivem Failsafe fällt die Box nach jeder Freigabe auf ihren Ersatzstrom; ein einphasig ladendes Auto wird für die Absenkung erkannt, eine Pause endet nach der eingestellten Phasenzahl; nach einer fremden Änderung 10 Minuten Ruhe. **Vor einem Rückschritt auf 0.16.1** die Wallbox auf *Nur beobachten* stellen und prüfen, dass sie lädt. Zuerst fragt der Dialog *Welche Wallbox?* (KEBA füllt die Dienste vor, Andere lässt sie leer); die Auswahl dient nur der Fehlersuche und Statistik: nur mit *Anonyme Daten teilen* und dem Text ab 0.15 gehen in Wochenstatistik und Fehlerbericht die Anzahlen der festen Klassen `keba` und `andere` mit (`einrichtung.wallbox_dienst`), nie die Namen der Dienste, ohne neue Zustimmung. Ein abgelehnter Befehl fällt laut Quellcode der Bibliothek 1.3.0 nur am Sensor *Eingestellter Ladestrom* auf. **Steuert evcc die Wallbox heute: zuerst mit *Nur beobachten* ausprobieren, für einen kurzen Test im Modus *Aktiv* den Ladepunkt in evcc ausschalten oder auf festen Strom stellen, nie zwei Steuerungen gleichzeitig.** Die Einrichtung lehnt Dienste ab, die auf Home Assistant oder das System wirken (die Domains `homeassistant`, `hassio`, `backup`, `recorder`, `system_log`, `logger`, `persistent_notification`, die eigenen Dienste des Wächters und jeden Reload-Dienst): Eine falsche Wahl wie `homeassistant.restart` als *Pausieren* würde Home Assistant bei einer Spitze neu starten; ein eigenes Skript (`script.…`) bleibt erlaubt. KEBA ist eine Marke der KEBA AG, keine Verbindung.

- **Switch-over hint on *Today*: from observing to intervening.** Most installations stay in *Observe only*, and almost half have no device set up, so the guard can do nothing for them. Now, only in the mode *Observe only*, the guard counts in your Home Assistant in how many quarter hours it would have intervened (status *Would intervene now* because of a device not on *Observe only*, each quarter hour once) and the largest overshoot of the forecast over the limit (per day, kept 30 days). For the classes below it also keeps locally per day the quarter hours with a real intervention in *Active* and those above the effective limit as it was at the start of the quarter hour (7 days), whether it ever ran in *Active* and whether the card was shown; only the list of rough classes is sent, only with *Share anonymous data*. With at least one device, from 3 days of observing and at least one such quarter hour in the last 7 days, a card right below *What is going on* says: "The guard would have intervened in N quarter hours in the last 7 days (largest overshoot X kW). To let it intervene, set the mode to *Active*." Without any device it says how to add one (a car for the charge plan does not count); with all devices on *Observe only* it asks to switch that off at one device; with a car planner chosen it adds to check the device list first. The guard **never** switches to *Active* by itself; no notification, no repair. New switch *Hide the switch-over hint* (configuration, off by default) and the sensor *Switch-over hint* (`none`, `suggest_active`, `no_device`). The control does not change. **Create the dashboard again** after the update. *Deutsch:* **Umstiegshinweis auf *Heute*: vom Beobachten zum Eingreifen.** Die meisten Installationen bleiben auf *Nur beobachten*, und fast die Hälfte hat kein Gerät angelegt, dort kann der Wächter nichts tun. Jetzt zählt der Wächter, nur in der Betriebsart *Nur beobachten*, in deinem Home Assistant mit, in wie vielen Viertelstunden er eingegriffen hätte (Status *Würde jetzt eingreifen* wegen eines Geräts, das nicht auf *Nur beobachten* steht, jede Viertelstunde einmal), und die größte Überschreitung der Grenze durch die Prognose (je Tag, 30 Tage lang). Für die Klassen unten merkt er außerdem lokal je Tag die Viertelstunden mit echtem Eingriff im Modus *Aktiv* und die über der wirksamen Grenze, wie sie zu Beginn der Viertelstunde galt (7 Tage), ob er schon einmal auf *Aktiv* lief und ob die Karte gezeigt wurde; gesendet wird nur die Liste der groben Klassen, nur mit *Anonyme Daten teilen*. Mit mindestens einem Gerät, ab 3 Tagen Beobachtung und mindestens einer solchen Viertelstunde in den letzten 7 Tagen sagt eine Karte direkt unter *Was jetzt los ist*: „Der Wächter hätte in den letzten 7 Tagen in N Viertelstunden eingegriffen (größte Überschreitung X kW). Zum Eingreifen die Betriebsart auf *Aktiv* stellen.“ Ohne Gerät sagt sie, wie du eines anlegst (ein Auto für den Ladeplan zählt nicht); stehen alle Geräte auf *Nur beobachten*, bittet sie, das bei einem Gerät auszuschalten; mit gewähltem Auto-Planer kommt dazu, zuerst die Geräteliste zu prüfen. Der Wächter stellt **nie selbst** auf *Aktiv* um; keine Benachrichtigung, keine Reparatur-Meldung. Neuer Schalter *Umstiegshinweis ausblenden* (Konfiguration, standardmäßig aus) und der Sensor *Umstiegshinweis* (`none`, `suggest_active`, `no_device`). Die Regelung ändert sich nicht. Nach dem Update das Dashboard neu erstellen.
- **Weekly statistics: rough classes of what the guard does (only with *Share anonymous data*).** From this update the weekly statistics also hold, under `einrichtung.nutzung` and only with the consent text of 0.15, six rough classes: days observed (`0`, `1-3`, `4-14`, `>14`), quarter hours of the last 7 days in which the guard would have intervened, really intervened in *Active* and the import was above the limit (each `0`, `1-5`, `6-20`, `>20`), whether it ever ran in *Active* (yes/no) and whether the switch-over hint was never shown, shown or hidden. Never exact numbers, times, dates, power or consumption values, names or ids; a test keeps the list of keys. Without *Share anonymous data* nothing is sent, as before. To stop it: switch off *Share anonymous data* (that also asks the service to delete the weekly data). The consent text in the set-up names the rough steps; nobody is asked again. *Deutsch:* **Wochenstatistik: grobe Klassen, was der Wächter tut (nur mit *Anonyme Daten teilen*).** Ab diesem Update enthält die Wochenstatistik zusätzlich, unter `einrichtung.nutzung` und nur mit dem Zustimmungstext ab 0.15, sechs grobe Klassen: beobachtete Tage (`0`, `1-3`, `4-14`, `>14`), Viertelstunden der letzten 7 Tage, in denen der Wächter eingegriffen hätte, im Modus *Aktiv* wirklich eingegriffen hat und der Bezug über der Grenze lag (je `0`, `1-5`, `6-20`, `>20`), ob er schon einmal auf *Aktiv* lief (ja/nein) und ob der Umstiegshinweis nie, gezeigt oder ausgeblendet war. Nie genaue Zahlen, Zeiten, Daten, Leistungs- oder Verbrauchswerte, Namen oder Kennungen; ein Test hält die Liste der Schlüssel fest. Ohne *Anonyme Daten teilen* wird wie bisher nichts gesendet. Abschalten: Schalter *Anonyme Daten teilen* aus (damit wird auch das Löschen der Wochendaten beim Dienst angefordert). Der Zustimmungstext in der Einrichtung nennt die groben Stufen; niemand wird erneut gefragt.
- **Precautionary lock also for switchable sockets (draft, off by default), e.g. a washing machine.** User wish: "the washing machine may only be switched on while the power is below about 9 kW". A device of the kind *Switchable* now has the fields *Start power*, *Running entity*, *Rest after the run*, *Maximum duration*, *Minimum gap* and *Daily limit* (as *Change settings*); the power sensor of the socket tells whether the device runs. While the device does not run and the headroom of the quarter hour is smaller than its start power, the guard keeps the socket **off** (the device cannot be started), and switches it **on** again once the start has fitted for two minutes. The lock never switches off a device that runs (power above *Counts as running above* **or** the running entity on), and only after the *Rest after the run* (default 30 min, 5 to 120): pauses in a program up to that length are protected, longer pauses below *Counts as running above* only with a running entity (check with *Observe only* first). The normal control may still switch a running machine off at a peak, as for every switchable device (priority 10 = last lever). Never locked while *Switch on again only while* is off. A socket that is off is never touched and never switched on; it is switched on again only if it was on before the lock, is still off and *Switch on again only while* allows it (not known yet after a restart: it waits up to 10 minutes for it, then stays off). An "off" during the lock cannot be seen (the socket is off already): at the release it is switched on all the same. Switched on by someone during the lock: the same rest after the run holds, then the lock again if the device did not start. The log says "switched on again" only once the socket really was. Observe mode, maximum duration, daily limit and restart work as for the heat pump; a switch-on that failed is done later only within the maximum duration of the lock (not up to 24 h). **Before a step back to 0.16.1** set the start power of the socket to 0 (0.16.1 would leave a locked socket off). Choose the program at the machine beforehand (start time, remote start); that works only if the machine keeps it over a power cut. There is no fixed house-power threshold: with a 10 kW limit and 0.5 kW margin a start power of 0.5 kW means "off while more than about 9 kW flow". Start power 0 (default): exactly as 0.16.1 (test). *Counts as running above* can now be set in steps of 5 W (before 10 W), for *Switchable* and *Change settings*. *Deutsch:* **Vorsorgliche Sperre auch für schaltbare Steckdosen (Entwurf, standardmäßig aus), z. B. eine Waschmaschine.** Wunsch eines Nutzers: „Die Waschmaschine lässt sich nur einschalten, wenn die Leistung unter etwa 9 kW ist.“ Ein Gerät vom Typ *Schaltbar* hat jetzt die Felder *Anlaufleistung*, *Läuft-Entität*, *Ruhezeit nach dem Lauf*, *Höchstdauer*, *Mindestabstand* und *Tagesgrenze* (wie *Einstellung ändern*); ob das Gerät läuft, sieht der Wächter am Leistungssensor der Steckdose. Solange das Gerät nicht läuft und der Spielraum der Viertelstunde kleiner als die Anlaufleistung ist, hält der Wächter die Steckdose **aus** (das Gerät lässt sich nicht starten) und schaltet sie wieder **ein**, sobald der Anlauf zwei Minuten lang passt. Die Sperre schaltet ein laufendes Gerät nie ab (Leistung über *Läuft ab* **oder** Läuft-Entität an), und erst nach der *Ruhezeit nach dem Lauf* (Standard 30 min, 5 bis 120): Pausen im Programm bis zu dieser Länge sind geschützt, längere Pausen unter *Läuft ab* nur mit einer Läuft-Entität (zuerst mit *Nur beobachten* prüfen). Die normale Regelung kann eine laufende Maschine bei einer Spitze weiter abschalten, wie jedes schaltbare Gerät (Priorität 10 = letzter Hebel). Solange *Nur wieder einschalten, solange* aus ist, wird nie gesperrt. Eine Steckdose, die aus ist, fasst er nie an und schaltet sie nie ein; wieder eingeschaltet wird sie nur, wenn sie vor der Sperre an war, noch aus ist und *Nur wieder einschalten, solange* es erlaubt (nach einem Neustart noch unbekannt: bis zu 10 Minuten warten, danach bleibt sie aus). Ein Aus während der Sperre sieht er nicht (die Steckdose ist schon aus): Bei der Freigabe schaltet er sie trotzdem ein. Schaltet jemand sie während der Sperre ein: dieselbe Ruhezeit, danach wieder die Sperre, wenn das Gerät nicht anlief. Im Protokoll steht „wieder eingeschaltet“ erst, wenn die Steckdose wirklich eingeschaltet wurde. Beobachten, Höchstdauer, Tagesgrenze und Neustart wie bei der Wärmepumpe; ein misslungenes Einschalten wird nur innerhalb der Höchstdauer der Sperre nachgeholt (nicht bis zu 24 h). **Vor einem Rückschritt auf 0.16.1** die Anlaufleistung der Steckdose auf 0 setzen (0.16.1 ließe eine gesperrte Steckdose aus). Das Programm vorher an der Maschine wählen (Startzeit, Fernstart); das klappt nur, wenn die Maschine die Vorwahl über eine Stromunterbrechung behält. Eine feste Hausleistungs-Schwelle gibt es nicht: Bei Grenze 10 kW und Abstand 0,5 kW heißt Anlaufleistung 0,5 kW „aus, solange mehr als etwa 9 kW fließen“. Anlaufleistung 0 (Standard): genau wie 0.16.1 (Test). *Läuft ab* lässt sich jetzt in 5-W-Schritten einstellen (vorher 10 W), bei *Schaltbar* und *Einstellung ändern*.
- **Battery: new optional field *Script at release*.** User wish (Marstek Venus E): to release the battery the mode must change, a timer be activated and the power be set, more than the two settings of the device *Battery* can do. The script is started when the guard releases the battery, in addition to the settings 1 and 2 or alone (then both settings may stay empty, and *Script after taking back* is required, so a release has an end). It is started once per release (a repetition of the check never starts it twice), only in a real release: in observe mode or with *Observe only* only the log line. Every condition of before still holds (state of charge, minimum, maximum duration, expected relief, priority, *Only while*). The guard passes **no variables** to the script, it only starts it. The log says "script at release started"; if the script is not there or its start fails, the release did not happen (no setting is changed, a log line) and the guard leaves the battery alone for 10 minutes, no loop. With the field a *Script after taking back* that cannot be started is not lost as long as the device stays set up that way: it is started as soon as it can be (also after a restart), at most once a minute, after 24 hours a log line asks to set the battery back by hand; if the device is deleted or *Script at release* removed meanwhile, a log line says it is no longer done later. A script done later runs blind (it may overwrite a setting changed by hand meanwhile), and a script at release that is still running is not stopped when the battery is taken back; the manual says how to write both scripts. The device line on the integration page says "mit Skript". Without the field the battery works exactly as in 0.16.1 (test). A step back to 0.16.1 never releases a battery that has only the script (0.16.1 sees no setting). The FAQ shows an example with two scripts for the Marstek Venus E (not tested on a real one yet). *Deutsch:* **Batterie: neues optionales Feld *Skript beim Freigeben*.** Wunsch eines Nutzers (Marstek Venus E): Zum Freigeben des Speichers muss er den Modus ändern, einen Timer aktivieren und die Leistung einstellen, mehr als die zwei Einstellungen des Geräts *Batterie* abbilden. Das Skript wird gestartet, wenn der Wächter die Batterie freigibt, zusätzlich zu den Einstellungen 1 und 2 oder allein (dann dürfen beide Einstellungen leer bleiben, und *Skript nach dem Zurücknehmen* ist Pflicht, damit eine Freigabe ein Ende hat). Es wird je Freigabe einmal gestartet (eine Wiederholung der Prüfung startet es nie doppelt), nur bei einer echten Freigabe: im Beobachten-Modus und mit *Nur beobachten* nur die Protokollzeile. Alle bisherigen Bedingungen gelten weiter (Ladestand, Mindest-Ladestand, Höchste Dauer, Erwartete Entlastung, Priorität, *Eingriff nur, solange*). Der Wächter gibt dem Skript **keine Variablen** mit, er startet es nur. Im Protokoll steht „Skript beim Freigeben gestartet“; ist das Skript nicht da oder schlägt sein Start fehl, ist die Freigabe nicht erfolgt (keine Einstellung wird geändert, eine Protokollzeile), und der Wächter lässt die Batterie 10 Minuten in Ruhe, keine Schleife. Mit dem Feld geht ein *Skript nach dem Zurücknehmen*, das sich nicht starten lässt, nicht verloren, solange das Gerät so eingerichtet bleibt: Es wird gestartet, sobald es geht (auch nach einem Neustart), höchstens einmal je Minute, nach 24 Stunden bittet eine Protokollzeile, die Batterie von Hand zurückzustellen; wird das Gerät inzwischen gelöscht oder *Skript beim Freigeben* herausgenommen, sagt eine Protokollzeile, dass es nicht mehr nachgeholt wird. Ein nachgeholtes Skript läuft blind (es kann eine inzwischen von Hand geänderte Einstellung überschreiben), und ein noch laufendes Skript beim Freigeben wird beim Zurücknehmen nicht angehalten; die Anleitung sagt, wie man beide Skripte schreibt. Die Gerätezeile auf der Integrationsseite sagt „mit Skript“. Ohne das Feld arbeitet die Batterie genau wie in 0.16.1 (Test). Ein Rückschritt auf 0.16.1 gibt eine Batterie, die nur das Skript hat, nie frei (0.16.1 sieht keine Einstellung). Die Häufigen Fragen zeigen ein Beispiel mit zwei Skripten für den Marstek Venus E (noch nicht an einem echten getestet).
- **New switch (Beta, off by default): *Use the saved budget of the quarter hour*.** With it on, only the raising of a wallbox or throttle may use the budget saved earlier in the quarter hour, minus a fixed cushion of 0.1 kWh, and only with at least 3 minutes left; never after a restart without the counter, after a gap in the grid reading (until the next quarter hour), with the forecast reserve, while a command is unconfirmed, or with a wallbox whose power comes only every 30 s or less often or whose interval is not known (always with evcc, with a wallbox without its own power sensor, and after every start or reload until the guard has measured the interval while charging). Switches, batteries, settings, scripts and the precautionary lock are not affected. The log line of such a raise says "(saved budget of the quarter hour, up to +x kW)", the status sensor shows `budget_extra_kw`. **The risk, openly:** the saved budget is exactly the cushion that catches late peaks. In the simulation of the concept (10 kW limit, 8 runs of 8 hours) using the full budget raised the average from 9.3 to up to 9.7 kW, but clearly more quarter hours went above the limit (with a wallbox slow by 60 s, 31 instead of 17 of 240). The variant built here, with the cushion of 0.1 kWh and at least 3 minutes left, gained about +0.07 kW (9.37 to 9.51 instead of 9.30 to 9.44 kW); with a wallbox that follows at once it went above the limit as often as 0.16.1 (2 of 240), with the slow one 19 instead of 17 of 240, and with a load jump of +4 kW from minute 12 and the slow wallbox 17 instead of 9 of 30. Wallboxes whose power comes every 30 s or less often or whose interval is unknown are left out; a wallbox that reports quickly but follows a command late is not recognised and keeps this risk (a check in the review: 12 instead of 11 of 160 quarter hours above the limit, highest average 10.46 instead of 10.28 kW). With the switch on the wallbox is also changed more often, because it is raised above the target in the middle of the quarter hour and lowered again at the start of the next one (in one scenario 192 instead of 129 changes in 8 hours, and the average there even fell slightly, 9.52 instead of 9.58 kW). Keep it off with slow wallboxes (Wattpilot, cloud). Off, the guard does exactly what 0.16.1 did (test against a trace of 0.16.1, action for action). *Deutsch:* **Neuer Schalter (Beta, standardmäßig aus): *Gespartes Budget der Viertelstunde nutzen*.** Ist er an, darf nur das Anheben von Wallbox oder Drossel das früher in der Viertelstunde gesparte Budget nutzen, abzüglich eines festen Polsters von 0,1 kWh, und nur mit mindestens 3 Minuten Rest; nie nach einem Neustart ohne Zähler, nach einer Lücke im Netzwert (bis zur nächsten Viertelstunde), mit der Prognose-Reserve, solange ein Befehl unbestätigt ist, und bei einer Wallbox, deren Leistung nur alle 30 s oder seltener kommt oder deren Intervall unbekannt ist (bei evcc immer, bei einer Wallbox ohne eigenen Leistungssensor und nach jedem Start oder Neuladen, bis der Wächter das Intervall beim Laden gemessen hat). Schalter, Akkus, Einstellungen, Skripte und die vorsorgliche Sperre bleiben unberührt. Die Protokollzeile eines solchen Anhebens sagt „(gespartes Budget der Viertelstunde, bis +x kW)“, der Status-Sensor zeigt `budget_extra_kw`. **Das Risiko, offen gesagt:** Das gesparte Budget ist genau das Polster, das späte Spitzen abfängt. In der Simulation des Konzepts (10 kW Grenze, 8 Läufe zu 8 Stunden) stieg das Mittel mit voll genutztem Budget von 9,3 auf bis zu 9,7 kW, aber deutlich mehr Viertelstunden lagen über der Grenze (bei einer um 60 s trägen Wallbox 31 statt 17 von 240). Die hier gebaute Variante mit Polster 0,1 kWh und mindestens 3 Minuten Rest brachte rund +0,07 kW (9,37 bis 9,51 statt 9,30 bis 9,44 kW); mit einer Wallbox, die sofort folgt, lag sie so oft über der Grenze wie 0.16.1 (2 von 240), mit der trägen 19 statt 17 von 240, und bei einem Lastsprung um +4 kW ab Minute 12 mit der trägen Wallbox 17 statt 9 von 30. Wallboxen, deren Leistung alle 30 s oder seltener kommt oder deren Intervall unbekannt ist, sind ausgenommen; eine Wallbox, die schnell meldet, aber einen Befehl erst spät umsetzt, erkennt der Wächter nicht, bei ihr bleibt dieses Risiko (Nachrechnung im Review: 12 statt 11 von 160 Viertelstunden über der Grenze, höchstes Mittel 10,46 statt 10,28 kW). Mit dem Schalter wird die Wallbox außerdem öfter umgestellt, weil der Wächter in der Mitte der Viertelstunde über das Ziel anhebt und am Anfang der nächsten wieder senkt (in einem Szenario 192 statt 129 Änderungen in 8 Stunden, und das Mittel sank dort sogar leicht, 9,52 statt 9,58 kW). Bei trägen Wallboxen (Wattpilot, Cloud) aus lassen. Aus macht der Wächter genau dasselbe wie 0.16.1 (Test gegen eine Spur von 0.16.1, Aktion für Aktion).
- **Fix: a failed restore is done later.** When a battery, a setting or a precautionary lock is given back and the setting is just not reachable (unavailable, unknown) or the command fails, the old value was lost up to 0.16.1: the battery stayed at the release value (e.g. a Fronius minimum reserve at 10 %), a heat pump relay stayed locked. Now the guard keeps the old value (stored, also over a restart or reload) and puts it back as soon as the setting is reachable again and **still holds the release value**; another value meanwhile (by hand, by the grid operator) stays and is never overwritten, also when the guard releases again right when the setting is back. Set up anew meanwhile (another setting, *Restore previous values* off) or deleted: the old setting is left alone. At most one try per minute, a failure in the log at most every 10 minutes; a new release of the same device takes the old value over as "before" (not the release value). After 24 hours without success no further try, a hint under *Repairs* asks to set it back by hand (it disappears once the setting holds another value). Without such a failure the guard does exactly what 0.16.1 did (test). *Deutsch:* **Fehlerbehebung: misslungenes Zurückstellen wird nachgeholt.** Wenn ein Akku, eine Einstellung oder eine vorsorgliche Sperre zurückgegeben wird und die Einstellung gerade nicht erreichbar ist (nicht verfügbar, unbekannt) oder der Befehl fehlschlägt, war der alte Wert bis 0.16.1 verloren: Der Akku blieb auf dem Freigabewert (z. B. die Mindest-Reserve eines Fronius auf 10 %), ein Wärmepumpen-Relais blieb gesperrt. Jetzt merkt sich der Wächter den alten Wert (gespeichert, auch über Neustart und Neuladen) und stellt ihn zurück, sobald die Einstellung wieder erreichbar ist und **noch den Freigabewert** zeigt; ein inzwischen anderer Wert (von Hand, vom Netzbetreiber) bleibt und wird nie überschrieben, auch wenn der Wächter gerade dann wieder freigibt, wenn die Einstellung zurück ist. Inzwischen umgestellt (andere Einstellung, *Vorherige Werte wiederherstellen* aus) oder gelöscht: Die alte Einstellung bleibt in Ruhe. Höchstens ein Versuch je Minute, ein Fehler höchstens alle 10 Minuten im Protokoll; eine neue Freigabe am selben Gerät übernimmt den alten Wert als „vorher“ (nicht den Freigabewert). Nach 24 Stunden ohne Erfolg kein weiterer Versuch, ein Hinweis unter *Reparaturen* bittet, sie von Hand zurückzustellen (er verschwindet, sobald die Einstellung einen anderen Wert hat). Ohne einen solchen Fehler macht der Wächter genau dasselbe wie 0.16.1 (Test).
- **Precautionary lock: daily counts for testers.** The attribute `precaution` of the status sensor shows per device with a start power `today` (number of locks, minutes, longest lock, freed by the maximum time) and `today_text` ("today 6 ×, 74 min, longest 21 min"); observed locks apart in `today_observed`. At midnight one line for the day before goes into the log ("Precautionary lock yesterday: heat pump 6 ×, 74 min, longest 21 min"), only on days with a lock. A lock over midnight counts its part for each day, in real time also in the night of the change of time. Kept over a restart, local only, nothing is sent; the lock itself does not change. Docs: *Minimum gap* is the hold time (10 min recommended for heat pumps with their own restart delay, the default stays 3 min), keep *Runs from* below the circulation pump. *Deutsch:* **Vorsorgliche Sperre: Tageszähler für Tester.** Das Attribut `precaution` des Status-Sensors zeigt je Gerät mit Anlaufleistung `today` (Anzahl Sperren, Minuten, längste Sperre, durch die Höchstdauer freigegeben) und `today_text` („heute 6 ×, 74 min, längste 21 min“); nur beobachtete Sperren getrennt in `today_observed`. Um Mitternacht kommt eine Zeile für den Vortag ins Protokoll („Vorsorgliche Sperre gestern: Wärmepumpe 6 ×, 74 min, längste 21 min“), nur an Tagen mit Sperre. Eine Sperre über Mitternacht zählt ihren Teil für jeden Tag, auch in der Nacht der Zeitumstellung in echter Zeit. Übersteht einen Neustart, bleibt lokal, nichts wird gesendet; die Sperre selbst ändert sich nicht. Doku: *Mindestabstand* ist die Haltezeit (10 min empfohlen bei Wärmepumpen mit eigener Wiederanlaufzeit, Standard bleibt 3 min), *Läuft ab* unter der Umwälzpumpe lassen.
- **Docs: Fronius battery and "only 9 kW at a 10 kW limit".** The FAQ shows how to lower a Fronius minimum reserve at a peak with the device *Battery* (field by field, not tested on a real system yet), and explains why the average stays about 0.5 kW below the limit (wallbox steps of 0.69 kW, distance, evcc below its ceiling). *Deutsch:* **Doku: Fronius-Akku und „nur 9 kW bei 10 kW Grenze“.** Die Häufigen Fragen zeigen, wie man die Mindest-Reserve eines Fronius bei einer Spitze mit dem Gerät *Batterie* senkt (Feld für Feld, noch nicht an einer echten Anlage getestet), und erklären, warum das Mittel etwa 0,5 kW unter der Grenze bleibt (Wallbox-Stufen von 0,69 kW, Abstand, evcc unter seiner Obergrenze).
- **News on the dashboard, like in Plugwhen:** a new switch *News* (on by default, independent of *Share anonymous data*). While it is on, the guard fetches a small file with short texts from our server at most every 12 hours (a plain download, nothing is sent along except the product name "waechter" as User-Agent; no values, no ID). The guard picks in your house only the texts that fit your set-up (wallbox, evcc, battery, PV) and your version, and shows them in a card on *Today*; with nothing to show there is no card. Server text is shown as plain text, never as a template or Markdown. Switched off (or the entity disabled): nothing is fetched and the card is gone at once; switching off and on again during a fetch keeps no old result. **Create the dashboard again** after the update. *Deutsch:* **Nachrichten im Dashboard, wie in Plugwhen:** Ein neuer Schalter *Nachrichten* (standardmäßig an, unabhängig von *Anonyme Daten teilen*). Solange er an ist, holt der Wächter höchstens alle 12 Stunden eine kleine Datei mit kurzen Texten von unserem Server (ein einfacher Abruf, mitgeschickt wird nur der Produktname „waechter“ als User-Agent; keine Werte, keine Kennung). Der Wächter wählt bei dir zu Hause nur die Texte aus, die zu deiner Einrichtung (Wallbox, evcc, Speicher, PV) und deiner Version passen, und zeigt sie in einer Karte auf *Heute*; gibt es nichts, gibt es keine Karte. Text vom Server erscheint als reiner Text, nie als Template oder Markdown. Aus (oder die Entität deaktiviert): nichts wird geholt, und die Karte ist sofort weg; Aus- und wieder Einschalten während eines Abrufs übernimmt kein altes Ergebnis. Nach dem Update das Dashboard neu erstellen.
- **Numbers with a decimal comma in German:** "Effective limit 7,0 kW", the planner, the forecast, the weather card and the precaution card now show a comma in the German dashboard (English keeps the point). *Deutsch:* **Zahlen mit Komma auf Deutsch:** „Wirksame Grenze 7,0 kW“, Planer, Prognose, Wetterkarte und die Karte zur vorsorglichen Sperre zeigen im deutschen Dashboard ein Komma (Englisch behält den Punkt).
- **Decimal comma also in the German log and messages:** "Gemessene Anlaufspitze: 4,6 kW", "Spielraum 2,0 kW", "1,6 kW zu viel" and every other German log line or message of the guard; English keeps the point. Only the text: stored values and number attributes (e.g. `suggestion_kw`, `room_kw`) stay numbers as before. The advisor, which reads the amounts back out of the log, reads the new comma and the point of older lines. *Deutsch:* **Dezimalkomma auch im deutschen Protokoll und in den Meldungen:** „Gemessene Anlaufspitze: 4,6 kW“, „Spielraum 2,0 kW“, „1,6 kW zu viel“ und alle anderen deutschen Protokollzeilen und Meldungen des Wächters; Englisch behält den Punkt. Nur der Text: Gespeicherte Werte und Zahlen-Attribute (z. B. `suggestion_kw`, `room_kw`) bleiben Zahlen wie bisher. Der Berater, der die Mengen aus dem Protokoll zurückliest, liest das neue Komma und den Punkt älterer Zeilen.
- **Small display fixes:** "1 day" instead of "1 days" in the weather card; the device check card on *Today* no longer cuts the sentence about drop-outs; a long advisor title (for example "Time pattern of your peaks") wraps to a second line instead of being cut; the grid import sensor counts its drop-outs also without evcc (before only when evcc took over); the PV row no longer says "no value" at night (sun below or just over the horizon); after a failed device check the card says that the check service was not reachable instead of "being checked" for ever; with *Message on intervention* on, "not reachable", "reachable again" and the pause lines are shown as a notice on the card *Latest interventions today*, no longer as "switched" (the message is still sent), and so are "limit cannot be held" and "command not carried out"; "... done later" of a wallbox controlled by services, a command the guard really sent, now stands as "switched" like the other give-backs done later. Display only, the control does not change. *Deutsch:* **Kleine Anzeige-Korrekturen:** „1 Tag“ statt „1 Tage“ in der Wetterkarte; die Geräte-Check-Karte auf *Heute* schneidet den Satz über Ausfälle nicht mehr ab; ein langer Titel im Berater (z. B. „Zeitmuster deiner Spitzen“ auf Englisch) bricht in eine zweite Zeile um statt abgeschnitten zu werden; der Netzbezug-Sensor zählt seine Ausfälle auch ohne evcc (vorher nur, wenn evcc übernahm); die PV-Zeile sagt nachts nicht mehr „kein Wert“ (Sonne unter oder knapp über dem Horizont); nach einem fehlgeschlagenen Geräte-Check sagt die Karte, dass der Check-Dienst nicht erreichbar war, statt für immer „wird geprüft“; mit *Meldung bei Eingriff* an stehen „nicht erreichbar“, „wieder erreichbar“ und die Pause-Zeilen auf der Karte *Letzte Eingriffe heute* als Hinweis, nicht mehr als „geschaltet“ (die Meldung kommt weiter), ebenso „Grenze nicht zu halten“ und „Befehl nicht umgesetzt“; „… nachgeholt“ bei einer Wallbox mit Dienst-Steuerung, ein Befehl, den der Wächter wirklich gesendet hat, steht jetzt wie die anderen nachgeholten Rückgaben als „geschaltet“. Nur Anzeige, die Regelung ändert sich nicht.
- **The forecast card says what its number is made of.** Feedback: "10.96 kW, I had no such use in the last 24 hours." The forecast of the quarter hour is a projection: the grid import so far in this quarter hour plus the running load (mean grid import of the last minute) for the rest of the quarter hour, not the history of the last hours. A car that has just started charging at 11 kW therefore counts at once for the whole rest. One sentence below the card on *Today* now says so, and a line names the largest running load among the devices set up in the guard ("Largest running load of your devices: go-e 10.9 kW"), only while one draws power (new attributes `largest_load_name` and `largest_load_kw` of the forecast sensor, not recorded). Display only, the control does not change (test against the trace of 0.16.1, action for action). **Create the dashboard again** after the update. *Deutsch:* **Die Prognose-Karte sagt, woraus ihre Zahl besteht.** Rückmeldung: „10,96 kW, ich hatte keinen so hohen Verbrauch in den letzten 24 Stunden.“ Die Prognose der Viertelstunde ist eine Hochrechnung: der Netzbezug bisher in dieser Viertelstunde plus die laufende Last (Mittel des Netzbezugs der letzten Minute) für den Rest der Viertelstunde, nicht der Verlauf der letzten Stunden. Ein Auto, das gerade mit 11 kW zu laden beginnt, zählt deshalb sofort für den ganzen Rest. Ein Satz unter der Karte auf *Heute* sagt das jetzt, und eine Zeile nennt die größte laufende Last unter den im Wächter eingerichteten Geräten („Größte laufende Last deiner Geräte: go-e 10,9 kW“), nur solange eines Leistung zieht (neue Attribute `largest_load_name` und `largest_load_kw` am Prognose-Sensor, nicht aufgezeichnet). Nur Anzeige, die Regelung ändert sich nicht (Test gegen die Spur von 0.16.1, Aktion für Aktion). Nach dem Update das Dashboard neu erstellen.
- **The Beta switch *Use the saved budget of the quarter hour* is also on the dashboard:** on the settings card next to the other switches of the control, labelled "Beta, more risk of peaks", shown also while it is off (default off as before). **Create the dashboard again** after the update. The FAQ and the switch table of the manual say where it is; the README names the switch *News* (on by default) with a link to the privacy policy. *Deutsch:* **Der Beta-Schalter *Gespartes Budget der Viertelstunde nutzen* steht auch im Dashboard:** auf der Einstellungskarte bei den übrigen Schaltern der Regelung, beschriftet „Beta, mehr Risiko von Spitzen“, sichtbar auch wenn er aus ist (Standard weiterhin aus). Nach dem Update das Dashboard neu erstellen. Häufige Fragen und die Schaltertabelle der Anleitung sagen, wo er steht; das README nennt den Schalter *Nachrichten* (standardmäßig an) mit Verweis auf die Datenschutzerklärung.

## 0.16.1 - 2026-12-05

- **Weather card: from 14 days it no longer says "still learning":** with 14 or more days and a slope of 0 (the temperature shows no effect on your use) the card said "learns, 74 of 14 days" and it looked as if the forecast did not work. It now says "Weather correction: nothing to correct" with "N days learned, no effect of the temperature found"; below 14 days it still says "learns". When a slope was learned but no temperature comes in right now (no forecast, sensor gone) it says "Weather correction: waiting for temperature" instead, not "nothing to correct". The forecast works as before (a slope of 0 means no correction). *Deutsch:* **Wetterkarte: ab 14 Tagen steht nicht mehr „lernt noch“:** Bei 14 oder mehr Tagen und einer Steigung von 0 (die Temperatur zeigt keinen Einfluss auf deinen Verbrauch) stand „lernt, 74 von 14 Tagen“, und es sah aus, als funktioniere die Prognose nicht. Jetzt steht dort „Wetterkorrektur: nichts zu korrigieren“ mit „N Tage gelernt, kein Einfluss der Temperatur erkennbar“; unter 14 Tagen steht weiter „lernt“. Ist eine Steigung gelernt, kommt aber gerade keine Temperatur (keine Vorhersage, Sensor weg), steht „Wetterkorrektur: wartet auf Temperatur“ statt „nichts zu korrigieren“. Die Prognose arbeitet wie bisher (eine Steigung von 0 heißt keine Korrektur).
- **Forecast of the quarter hour explains its basis:** one sentence under the graphic says that it is a projection (use so far plus the load of the last minute for the rest), that it jumps when a large load starts (for example charging at 11 kW) even after quiet hours, and that the switch *Smooth forecast at the start* calms it. *Deutsch:* **Die Prognose der Viertelstunde erklärt ihre Grundlage:** Ein Satz unter der Grafik sagt, dass es eine Hochrechnung ist (Verbrauch bisher plus die Last der letzten Minute für den Rest), dass sie springt, wenn eine große Last startet (zum Beispiel Laden mit 11 kW), auch nach ruhigen Stunden, und dass der Schalter *Prognose am Anfang glätten* sie beruhigt. Nur Anzeige, die Regelung ändert sich nicht. **Create the dashboard again** after the update / Nach dem Update das Dashboard neu erstellen.

- **Card "Latest interventions" readable on a phone, in the style of the Plugwhen timeline, messages marked as notices:** time, a rounded marker with a symbol on the line and a pill with the kind (switched, observed, notice); the text of an entry runs over up to five lines instead of being cut after one with "…". Messages of the guard that switch nothing (for example "Grid import: your sensor is delivering again") are no longer labelled "switched" in green but "Notice" with a warning triangle in the warning colour; real switches stay as they were, also the steps of the battery's step-wise return and recharge and the battery reserve, and observed entries stay "observed". *Deutsch:* **Karte „Letzte Eingriffe“ am Handy lesbar, Meldungen als Hinweis markiert:** Der Text eines Eintrags läuft über bis zu fünf Zeilen statt nach einer mit „…“ abgeschnitten zu werden. Meldungen des Wächters, die nichts schalten (z. B. „Netzbezug: Dein Sensor liefert wieder“), stehen nicht mehr als „geschaltet“ in Grün, sondern als „Hinweis“ mit Warndreieck in der Warnfarbe; echte Schaltungen bleiben wie bisher, auch die Schritte der schrittweisen Rückgabe und des Nachladens beim Akku und die Akku-Reserve, und beobachtete Einträge bleiben „beobachtet“.
- **Device check: a device that keeps dropping out gets a warning (also short gaps):** every time a device has no state in Home Assistant it is counted per day (kept over a restart); from three times a day the device check shows a warning for that device ("was briefly not reachable N times today, usually a connection problem"). The 30 minute rule of "not reachable" is unchanged. A gap counts only once the device was seen reachable since the start of Home Assistant (or the reload) and since the mode was switched on: an entity that is unavailable until its integration has loaded is no drop. Counted per device, so a renamed device keeps its count and two devices of the same name stay apart; a deleted device is forgotten. Gaps shorter than the 20 second check cycle can be missed. Local, nothing is sent. *Deutsch:* **Geräte-Check: ein Gerät, das immer wieder ausfällt, bekommt eine Warnung (auch kurze Lücken):** Jedes Mal, wenn ein Gerät in Home Assistant keinen Zustand hat, wird es je Tag gezählt (übersteht einen Neustart); ab dreimal am Tag zeigt der Geräte-Check eine Warnung für dieses Gerät („war heute N-mal kurz nicht erreichbar, meist ein Verbindungsproblem“). Die 30-Minuten-Regel von „nicht erreichbar“ bleibt. Eine Lücke zählt erst, wenn das Gerät seit dem Start von Home Assistant (oder dem Neuladen) und seit dem Einschalten der Betriebsart einmal erreichbar war: eine Entität, die nicht verfügbar ist, bis ihre Integration geladen hat, ist kein Ausfall. Gezählt wird je Gerät, ein umbenanntes Gerät behält also seine Zahl, und zwei Geräte mit gleichem Namen bleiben getrennt; ein gelöschtes Gerät wird vergessen. Lücken, die kürzer sind als der 20-Sekunden-Takt, können durchrutschen. Lokal, nichts wird gesendet.
- **Car battery only with the device check:** the row *Car battery* (from Plugwhen) belongs to the device check and shows only with *Share anonymous data*; without it the dashboard shows only the hint. *Deutsch:* **Autoakku nur mit dem Geräte-Check:** Die Zeile *Autoakku* (von Plugwhen) gehört zum Geräte-Check und erscheint nur mit *Anonyme Daten teilen*; ohne zeigt das Dashboard nur den Hinweis.
- **Device check: the set-up sources get a row each:** grid import sensor, grid import counter and outdoor temperature (when set) are listed in the device check like devices: "all fine", a warning when there is no value now or when the source drops out three times a day or more (kept over a restart; as for the devices, a gap right after the start or after switching the mode on is not counted). Like the whole check only with *Share anonymous data*; without it the dashboard says so as before. *Deutsch:* **Geräte-Check: die eingerichteten Quellen bekommen je eine Zeile:** Netzbezug-Sensor, Netzbezug-Zähler und Außentemperatur (wenn eingerichtet) stehen im Geräte-Check wie Geräte: „alles gut“, eine Warnung, wenn gerade kein Wert da ist oder die Quelle dreimal am Tag oder öfter ausfällt (übersteht einen Neustart; wie bei den Geräten zählt eine Lücke direkt nach dem Start oder nach dem Einschalten der Betriebsart nicht). Wie der ganze Check nur mit *Anonyme Daten teilen*; ohne sagt das Dashboard es wie bisher.

- **Review fixes 3 for pause and "not reachable" (small things).** After the mode *off* and switching on again, "not reachable"
  no longer reports an old gap at once (a gap not announced yet starts anew). During a pause there is no "not reachable" message
  (log line and status stay). The end of the battery reserve or of the step-wise return in a pause says "Pause" as the reason,
  not "mode changed". A long expired pause of Plugwhen is no longer announced as "taken over" (taken silently so that both sides
  are equal). A pause that does not end today shows the day too (message and dashboard, e.g. "03.12. 14:00" for 24 h).
  *Deutsch:* **Review-Korrekturen 3 für Pause und „nicht erreichbar“ (Kleinigkeiten).** Nach der Betriebsart *aus* und
  Wiedereinschalten meldet „nicht erreichbar“ nicht mehr sofort eine alte Lücke (eine noch nicht gemeldete Lücke beginnt neu).
  In einer Pause kommt keine Meldung „nicht erreichbar“ (Protokollzeile und Status bleiben). Das Ende der Akku-Reserve oder der
  schrittweisen Rückgabe in einer Pause nennt den Grund „Pause“ statt „Betriebsart geändert“. Eine längst abgelaufene Pause aus
  Plugwhen wird nicht mehr als „übernommen“ gemeldet (sie wird still übernommen, damit beide Seiten gleich sind). Eine Pause, die
  nicht heute endet, zeigt auch den Tag (Meldung und Dashboard, z. B. „03.12. 14:00“ bei 24 Stunden).
- **Card "Goes well with: Plugwhen": a short list of what you miss.** Only while Plugwhen is not installed, only on this card,
  display only (no message, the control does not change). Four to six points that fit your set-up: sun first with the rest spread
  over the parking time, a charge plan instead of a load, the pause linked, the cost of your charges once you enter an energy
  price; with a wallbox set up the point that Plugwhen plans exactly that wallbox (with evcc: that it writes the plan into evcc),
  with a battery "less the house and the battery", and the reserve per quarter hour with an earlier start only while *Throttle
  ahead by forecast* is on (a template, it follows the switch). Without a wallbox the short general list of four points. The points that come with Plugwhen 0.11 (reserve, earlier start, linked pause, cost) say "from Plugwhen 0.11". Every
  point is stated in Plugwhen's README, manual or changelog. **Create the dashboard again** after the update. *Deutsch:*
  **Karte „Passt dazu: Plugwhen“: kurze Liste, was du verpasst.** Nur solange Plugwhen nicht installiert ist, nur auf dieser Karte,
  nur Anzeige (keine Meldung, die Regelung ändert sich nicht). Vier bis sechs Punkte, passend zu deiner Einrichtung: Sonne zuerst
  und den Rest über die Standzeit verteilt, ein Ladeplan statt einer Last, die gekoppelte Pause, die Kosten deiner Ladungen, sobald
  du einen Strompreis einträgst; mit eingerichteter Wallbox der Punkt, dass Plugwhen genau diese Wallbox plant (bei evcc: den Plan
  in evcc schreibt), mit Speicher „mit Abzug für Haus und Speicher“, und die Reserve je Viertelstunde samt früherem Start nur bei
  eingeschaltetem *Vorausschauend drosseln* (ein Template, folgt dem Schalter). Ohne Wallbox die kurze allgemeine Liste mit vier
  Punkten. Jeder Punkt steht in README, Handbuch oder Änderungsliste von Plugwhen. Nach dem Update das Dashboard neu erstellen.
- **Review fixes 2 for Plugwhen's original, "not reachable" and the reserve plan.** Without Plugwhen's attribute `current` (a
  restart of Home Assistant or a reload of Plugwhen before its first run, its sensor gone for a moment) the guard took Plugwhen's
  window as over and gave back up to the real original in the window, with a pause, the mode off or a car that does not charge at
  once (16 A instead of 10 A). It now keeps the window's end with the intervention and gives back only to Plugwhen's value until
  then (without a kept end it stays there). A state of Plugwhen that only comes while its window runs (`set`, `same`, `too_soon`,
  `waiting`, `foreign`, `below_max`) always holds, also with an old `window_until`. "Not reachable" no longer counts the time Home
  Assistant was off (a gap not announced yet starts anew at the load), and a device is announced at most once in 6 hours (a
  flickering one sent two messages each time; the status still shows it). The reserve plan for Plugwhen is empty while the lock
  entity is on (the guard acts on nothing then, Plugwhen planned more carefully than needed). No new setting. *Deutsch:*
  **Review-Korrekturen 2 für Plugwhens Original, „nicht erreichbar“ und den Reserve-Plan.** Ohne Plugwhens Attribut `current`
  (Neustart von Home Assistant oder Neuladen von Plugwhen vor dessen erstem Lauf, Sensor kurz weg) hielt der Wächter Plugwhens
  Fenster für vorbei und gab mitten im Fenster bis zum echten Original frei, bei Pause, Betriebsart aus oder einem Auto, das gerade
  nicht lädt, sofort (16 A statt 10 A). Jetzt speichert er das Fensterende mit dem Eingriff und gibt bis dahin nur bis zu Plugwhens
  Wert frei (ohne gespeichertes Ende bleibt er dort). Ein Zustand von Plugwhen, den es nur im laufenden Fenster gibt (`set`,
  `same`, `too_soon`, `waiting`, `foreign`, `below_max`), hält immer, auch mit einem alten `window_until`. „Nicht erreichbar“ zählt
  die Zeit nicht mehr mit, in der Home Assistant aus war (eine noch nicht gemeldete Lücke beginnt beim Laden neu), und ein Gerät
  meldet sich höchstens einmal in 6 Stunden (ein flatterndes schickte jedes Mal zwei Meldungen; der Status zeigt es trotzdem). Der
  Reserve-Plan für Plugwhen ist leer, solange die Sperr-Entität an ist (der Wächter greift dann nirgends ein, Plugwhen plante
  vorsichtiger als nötig). Keine neue Einstellung.
- **Plugwhen's lowered charging current no longer becomes the guard's original.** When Plugwhen had lowered the charging
  current to its plan (e.g. 16 A -> 10 A) and the guard throttled in that window, the guard took 10 A as its original and gave
  back only to 10 A; if Plugwhen had forgotten its value by then, 10 A stayed on the wallbox. The guard now reads Plugwhen's
  attribute `current` of the charge plan sensor (only while it holds a wallbox current or a throttle number, only read): while
  Plugwhen's window runs it gives back to Plugwhen's value as before, afterwards up to Plugwhen's real original (`orig_a`, kept
  with the intervention, never above the device's maximum). Without Plugwhen nothing changes, no new setting, the control is the
  same. See the manual, section *For Plugwhen*. *Deutsch:* **Plugwhens gesenkter Ladestrom wird nicht mehr zum Original des
  Wächters.** Hatte Plugwhen den Ladestrom auf seinen Plan gesenkt (z. B. 16 A -> 10 A) und drosselte der Wächter in diesem
  Fenster, merkte er sich 10 A als Original und gab nur bis 10 A frei; hatte Plugwhen seinen Wert bis dahin vergessen, blieben
  10 A auf der Wallbox. Der Wächter liest jetzt Plugwhens Attribut `current` am Ladeplan-Sensor (nur solange er einen
  Wallbox-Strom oder eine Drossel-Zahl hält, nur lesend): solange Plugwhens Fenster läuft, gibt er wie bisher bis zu Plugwhens
  Wert frei, danach bis zu Plugwhens echtem Original (`orig_a`, beim Eingriff gespeichert, nie über dem Gerätemaximum). Ohne
  Plugwhen ändert sich nichts, keine neue Einstellung, die Regelung bleibt gleich. Siehe Anleitung, Abschnitt *For Plugwhen*.
- **Reserve per quarter hour for Plugwhen.** The status sensor has four new attributes so that Plugwhen can follow
  *Throttle ahead using the forecast* exactly instead of guessing it: `predictive` (the switch), `paused` (a pause runs),
  `reserve_plan` (per quarter hour of the next 24 hours from the current one: `start` with time zone, `reserve_kw` = the reserve
  the guard would apply there, the same calculation as in the cycle, and `target_kw` = effective limit minus margin; empty with the
  switch off, during a pause or outside the mode *Active*) and `reserve_plan_computed_at`. Worked out once per quarter hour and at
  once after a change of switch, pause, mode, limit or margin; the list and its time are not recorded. The control does not change.
  *Deutsch:* **Reserve je Viertelstunde für Plugwhen.** Der Statussensor hat vier neue Attribute, damit Plugwhen *Vorausschauend
  drosseln nach Prognose* genau nachvollziehen kann statt es zu schätzen: `predictive` (der Schalter), `paused` (eine Pause läuft),
  `reserve_plan` (je Viertelstunde der nächsten 24 Stunden ab der aktuellen: `start` mit Zeitzone, `reserve_kw` = die Reserve, die
  der Wächter dort anwenden würde, dieselbe Rechnung wie im Regelschritt, und `target_kw` = wirksame Grenze minus
  Sicherheitsabstand; leer bei Schalter aus, während einer Pause oder außerhalb der Betriebsart *Aktiv*) und
  `reserve_plan_computed_at`. Einmal je Viertelstunde gerechnet und sofort nach einer Änderung von Schalter, Pause, Betriebsart,
  Grenze oder Sicherheitsabstand; Liste und Zeitpunkt kommen nicht in den Recorder. An der Regelung ändert sich nichts.
- **Pause linked with Plugwhen (the partner side comes with Plugwhen 0.11; with an older Plugwhen nothing is linked).** If Plugwhen 0.11 or later is installed too, the pause of the guard and the pause of Plugwhen belong together:
  a pause in the guard is a pause in Plugwhen and the other way round; ending it (or another length) in one of them counts for both.
  The last input wins, the other side follows by only reading it (never through a service, so nothing goes back and forth). The
  message comes only from the side where you entered the pause; the side that follows writes only a line in its log. New switch
  *Link pause with Plugwhen* (on by default, without Plugwhen it does nothing) right below the pause under *Settings* (shown when
  Plugwhen is not known to be missing). The selection *Pause* now has the attributes `pause_until`, `pause_set_at` (time of the
  original input) and `pause_source` (`hand` or `partner`); the status sensor has `pause_linked` while a linked pause runs, and the
  dashboard says "Paused until 22:00, at the same time in Plugwhen". If evcc is set up, the pause also covers evcc loadpoints: the
  ceiling and a loadpoint the guard paused are given back, nothing is sent to evcc during the pause, afterwards as before. Without
  Plugwhen and without a pause nothing changes. **Create the dashboard again** after the update. *Deutsch:* **Pause mit Plugwhen
  gekoppelt (die Gegenseite kommt mit Plugwhen 0.11; mit einem älteren Plugwhen ist nichts gekoppelt).** Ist Plugwhen ab 0.11 auch installiert, gehören die Pause des Wächters und die Pause von Plugwhen zusammen: Pause im Wächter
  heißt Pause in Plugwhen und umgekehrt; Beenden (oder eine andere Dauer) in einem gilt für beide. Die letzte Eingabe gewinnt, die
  andere Seite folgt, indem sie nur liest (nie über einen Dienst, also kein Hin und Her). Die Meldung kommt nur von der Seite, an der
  du die Pause eingegeben hast; die folgende Seite schreibt nur eine Zeile ins Protokoll. Neuer Schalter *Pause mit Plugwhen
  koppeln* (standardmäßig an, ohne Plugwhen wirkungslos) direkt unter der Pause in den *Einstellungen* (angezeigt, solange Plugwhen
  nicht sicher fehlt). Die Auswahl *Pause* hat jetzt die Attribute `pause_until`, `pause_set_at` (Zeitpunkt der ursprünglichen
  Eingabe) und `pause_source` (`hand` oder `partner`); der Statussensor hat `pause_linked`, solange eine gekoppelte Pause läuft, und
  das Dashboard zeigt „Pause bis 22:00, gleichzeitig in Plugwhen“. Falls evcc eingerichtet ist, gilt die Pause auch für
  evcc-Ladepunkte: die Obergrenze und ein vom Wächter pausierter Ladepunkt werden zurückgegeben, während der Pause sendet der
  Wächter nichts an evcc, danach wie vorher. Ohne Plugwhen und ohne Pause ändert sich nichts. **Dashboard nach dem Update neu
  erstellen.**
- **Pause for some hours (idea E6).** New selection *Pause* (None, 1, 2, 4, 8 or 24 hours) for a party, guests who charge or a
  test: the guard gives back everything it changed (reason "pause"), does not intervene, the charge plan pauses nothing, and after
  the time it works as before by itself. Never longer than 24 hours, so it cannot stay on by mistake. The mode itself is not changed;
  the end is kept in the store, so a restart in between goes on with the rest of the time. *None* ends it early. New status
  *Paused* (above *Blocked* and *Not needed*, not above *Off* or *Readings missing*), on the dashboard the headline "Paused: the
  guard does not intervene" with the end time, the selection under *Settings* right after the mode. A line in the log and, with
  *Message on intervention*, a message at the start, at the end and when ended by hand. New status attributes `pause_until` and
  `pause_remaining_min` (only during a pause, not recorded). **Create the dashboard again** after the update (restart Home
  Assistant first). *Deutsch:* **Pause für ein paar Stunden (Idee E6).** Neue Auswahl *Pause* (Keine, 1, 2, 4, 8 oder 24 Stunden)
  für eine Party, Gäste, die laden, oder einen Test: Der Wächter gibt alles zurück, was er verändert hat (Grund „Pause“), greift
  nicht ein, der Ladeplan pausiert nichts, und nach der Zeit arbeitet er von selbst wie vorher. Nie länger als 24 Stunden, damit sie
  nicht aus Versehen an bleibt. Die Betriebsart bleibt, wie sie ist; das Ende steht im Speicher, ein Neustart dazwischen setzt die
  restliche Zeit fort. *Keine* beendet sie vorzeitig. Neuer Status *Pausiert* (vor *Gesperrt* und *Nicht nötig*, nicht vor *Aus*
  oder *Messwerte fehlen*), im Dashboard die Überschrift „Pause: der Wächter greift nicht ein“ mit dem Ende, die Auswahl unter
  *Einstellungen* direkt nach der Betriebsart. Eine Zeile im Protokoll und, mit *Meldung bei Eingriff*, eine Meldung beim Start,
  am Ende und beim Beenden von Hand. Neue Statusattribute `pause_until` und `pause_remaining_min` (nur während einer Pause, nicht
  aufgezeichnet). **Dashboard nach dem Update neu erstellen** (vorher Home Assistant neu starten).
- **Device not reachable (idea E7).** A device whose entity has no state (unavailable, deleted) for longer than 30 minutes is
  announced once ("Wallbox not reachable since 20:00.") and once more when it is back ("Wallbox reachable again (gone since
  20:00)."). A short gap says nothing. Always in the log, as a message only with *Message on intervention*; not in the mode *Off*.
  New status attribute `unreachable` (the names, only while there is one, not recorded), shown on the dashboard under *What is
  going on*. This is not the device check: it only says whether Home Assistant gets a state at all. *Deutsch:* **Gerät nicht
  erreichbar (Idee E7).** Ein Gerät, dessen Entität länger als 30 Minuten keinen Zustand hat (nicht verfügbar, gelöscht), wird
  einmal gemeldet („Wallbox ist nicht erreichbar seit 20:00.“) und noch einmal, wenn es wieder da ist („Wallbox ist wieder
  erreichbar (war weg seit 20:00).“). Eine kurze Lücke sagt nichts. Immer im Protokoll, als Meldung nur mit *Meldung bei
  Eingriff*; nicht in der Betriebsart *Aus*. Neues Statusattribut `unreachable` (die Namen, nur solange es eines gibt, nicht
  aufgezeichnet), im Dashboard unter *Was jetzt los ist*. Das ist nicht der Geräte-Check: Es sagt nur, ob Home Assistant überhaupt
  einen Zustand bekommt.
- **Device check: one full power of the wallbox (field 30.11.2026).** The local value (*full_kw*) was the mean of up to 10 charges at
  full current, the check service shows the mean of the last 3 (*volle_kw*): with two weak and three full charges 7.36 kW against
  10.61 kW. Both now use the last 3 charges. *Deutsch:* **Geräte-Check: eine volle Leistung der Wallbox.** Der Wert vor Ort war das
  Mittel von bis zu 10 Ladungen bei vollem Strom, der Prüfdienst zeigt das Mittel der letzten 3: bei zwei schwachen und drei vollen
  Ladungen 7,36 kW gegen 10,61 kW. Jetzt nehmen beide die letzten 3 Ladungen.
- **Car battery in the device check, with Plugwhen (user request).** Where Plugwhen runs, both device check cards get a line
  *Car battery* with a chip: *still learning, 1 of 3*, later *✓ 98 % of its start value*. Per charge with a rise of at least 40
  percentage points the guard takes Plugwhen's energy of the charge (sensor *Sun share charging*, attribute `last`) and the state
  of charge before and after it (sensor *Energy to charge*, attribute `soc`); the start value is the median of the first charges
  (from 3 on), the value now the median of the latest ones. Shown is only the trend in percent of the car's own start value, with
  "estimate, depends on the season", never kWh as a health. No note in the first 12 months, afterwards only below 90 %. The
  guard finds the Plugwhen cars in the entity registry, only reads, creates no vehicle device and leaves both charge plan switches
  alone. Everything stays local (also without *Share anonymous data*): nothing of it is sent. Without Plugwhen nothing changes.
  New attribute `car_battery` of the sensor *Device check* (not recorded).
  *Deutsch:* **Autoakku im Geräte-Check, mit Plugwhen (Wunsch des Nutzers).** Wo Plugwhen läuft, bekommen beide Karten des
  Geräte-Checks die Zeile *Autoakku* mit einem Chip: *lernt noch, 1 von 3*, später *✓ 98 % vom Ausgangswert*. Je Ladung mit einem
  Hub ab 40 Prozentpunkten nimmt der Wächter die Energie der Ladung von Plugwhen (Sensor *Sonnenanteil Laden*, Attribut `last`)
  und den Ladestand davor und danach (Sensor *Zu ladende Energie*, Attribut `soc`); Ausgangswert ist der Median der ersten Ladungen
  (ab 3), der Wert jetzt der Median der letzten. Angezeigt wird nur der Trend in Prozent des eigenen Ausgangswerts, mit „Schätzung,
  jahreszeitabhängig“, nie kWh als Gesundheit. Kein Hinweis in den ersten 12 Monaten, danach nur unter 90 %. Der Wächter findet die
  Plugwhen-Autos über die Entitäten-Registry, liest nur, legt kein Fahrzeug-Gerät an und lässt beide Ladeplan-Schalter in Ruhe.
  Alles bleibt lokal (auch ohne *Anonyme Daten teilen*), nichts davon wird gesendet. Ohne Plugwhen ändert sich nichts.

- **The device check is now on the tab Today, and every "no check" says why (user request).** Until now it was only on
  *Settings*, which hid a strong feature. Today gets a small card *Device check* right after *Latest interventions*: one line
  with the number of devices checked and a pill with the worst result (*✓ All fine*, *⚠ 1 warning*, *ⓘ 2 notes*), the devices with
  a finding first with their sentence, one chip per device that is fine, and devices that still learn only as a number (*2
  devices still learning*). Without *Share anonymous data* the card is one quiet line that tells you how to switch it on; the
  card is not shown at all while the sensor is missing. The long card stays on *Settings*. A device with *no check* now shows
  the reason on both cards: "Power too uneven (changing devices on this socket)" with the hint that one device per socket gives a
  check; for any other reason the general sentence. New attributes `today_chart` and `today_chart_alt` of the sensor *Device
  check* (about 1 to 3 KB, not recorded, drawn again only when the numbers change, i.e. about once a day when the check is
  updated). Nothing new is sent anywhere. **Create the dashboard again** after the update (restart Home Assistant first).
  *Deutsch:* **Der Geräte-Check steht jetzt auch auf dem Reiter Heute, und jedes „kein Check“ nennt den Grund (Wunsch des
  Nutzers).** Bisher war er nur unter *Einstellungen* und damit versteckt. Heute bekommt direkt nach *Letzte Eingriffe* eine
  kleine Karte *Geräte-Check*: eine Zeile mit der Zahl der geprüften Geräte und einer Kapsel mit dem schlechtesten Ergebnis (*✓ Alles
  gut*, *⚠ 1 Warnung*, *ⓘ 2 Hinweise*), zuerst die Geräte mit Befund samt Satz, ein Chip je Gerät, das in Ordnung ist, und Geräte,
  die noch lernen, nur als Zahl (*2 Geräte lernen noch*). Ohne *Anonyme Daten teilen* ist die Karte eine ruhige Zeile, die zeigt,
  wie du es einschaltest; fehlt der Sensor, erscheint sie gar nicht. Die lange Karte bleibt unter *Einstellungen*. Bei einem Gerät
  mit „kein Check“ steht auf beiden Karten der Grund: „Leistung zu unterschiedlich (wechselnde Geräte an dieser Steckdose)“ mit
  dem Tipp, dass ein Gerät je Steckdose einen Check gibt; bei jedem anderen Grund der allgemeine Satz. Neue Attribute `today_chart`
  und `today_chart_alt` am Sensor *Geräte-Check* (etwa 1 bis 3 KB, nicht aufgezeichnet, nur neu gezeichnet, wenn sich die Werte
  ändern, also etwa einmal am Tag). Es wird nichts Neues gesendet. **Dashboard neu erstellen** nach dem Update (vorher Home
  Assistant neu starten).

- **All German texts now address you with "du" (user decision).** Set-up and options dialogs, messages, repairs, the dashboard
  and the German guides (ANLEITUNG, HAEUFIGE_FRAGEN, KOMPATIBILITAET) no longer use the formal "Sie"; the advisor already did.
  English texts are unchanged. A test makes sure no formal address comes back.
  *Deutsch:* **Alle deutschen Texte duzen jetzt (Entscheidung des Nutzers).** Einrichtung und Optionen, Meldungen, Reparaturen,
  das Dashboard und die deutschen Anleitungen (ANLEITUNG, HAEUFIGE_FRAGEN, KOMPATIBILITAET) sprechen dich mit „du“ an statt mit
  „Sie“, wie schon der Berater. Englische Texte bleiben gleich. Ein Test sorgt dafür, dass kein „Sie“ zurückkommt.

- **New: the peak advisor (stage 1) on the tab Week.** It only reads what the guard has stored and gives advice you enter
  yourself; it never changes a setting and does not touch the control. On top of Week: the **advice as tiles** (each with
  *Suggestion: enter it yourself* and the setting it means), the **peak clock** (at what time of day your highest days were,
  from 14 days on), **Test a limit** (a slider with a graphic: on how many of the last 56 days you would have been above it and
  what the demand charge would have been, "with your past peaks, without working out the effect of the guard again"; from 28
  days), **Your day in detail** (choose one of your highest days: its quarter hours, the interventions and the log of that day,
  only stored data) and the **fleet comparison**, only with *Share anonymous data* (until there is enough data: "Comparison
  follows once there is enough data"; without sharing a card says how to switch it on). On Today one line says how much
  advice there is. The weekly report gets one line with the most important advice. Amounts of an intervention that are worked
  out from amperes are marked *estimated*; a priority is only a suggestion. New entities: `sensor` *Advisor* (state = number of
  pieces of advice, attributes not recorded), `number` *Test a limit (advisor)* and `select` *Choose a day (advisor)*; both only
  change what the advisor shows, never the real limit. Nothing new is sent anywhere. **Create the dashboard again** after the
  update (restart Home Assistant first, otherwise *Create dashboard* misses the new entities).
  *Deutsch:* **Neu: der Spitzen-Berater (Stufe 1) auf dem Reiter Woche.** Er liest nur, was der Wächter gespeichert hat, und gibt
  Ratschläge, die du selbst einträgst; er ändert keine Einstellung und greift nicht in die Regelung ein. Oben auf Woche: die
  **Ratschläge als Kacheln** (jeweils *Vorschlag: trage es selbst ein* mit der gemeinten Einstellung), die **Spitzen-Uhr** (zu
  welcher Tageszeit deine höchsten Tage waren, ab 14 Tagen), **Grenze testen** (Regler mit Grafik: an wie vielen der letzten 56
  Tage du darüber gelegen hättest und was der Leistungspreis gewesen wäre, „mit deinen bisherigen Spitzen, ohne die Wirkung des
  Wächters neu zu rechnen“; ab 28 Tagen), **Dein Tag im Detail** (einen deiner höchsten Tage wählen: Viertelstunden, Eingriffe und
  Protokoll des Tages, nur gespeicherte Daten) und der **Flotten-Vergleich**, nur mit *Anonyme Daten teilen* (bis genug Daten da
  sind: „Vergleich folgt, sobald genug Daten da sind“; ohne Teilen sagt eine Karte, wie man es einschaltet). Auf Heute sagt eine
  Zeile, wie viele Ratschläge es gibt. Der Wochenbericht bekommt eine Zeile mit dem wichtigsten Rat. Aus Ampere abgeleitete Mengen
  heißen *geschätzt*; eine Priorität ist nur ein Vorschlag. Neue Entitäten: `sensor` *Berater* (Zustand = Zahl der Ratschläge,
  Attribute nicht aufgezeichnet), `number` *Grenze testen (Berater)* und `select` *Tag wählen (Berater)*; beide ändern nur die
  Anzeige des Beraters, nie die echte Grenze. Es wird nichts Neues gesendet. **Dashboard neu erstellen** nach dem Update (vorher
  Home Assistant neu starten, sonst fehlen *Dashboard erstellen* die neuen Entitäten).

- **Advisor easier to read (field test on a phone).** Every advisor card says in one short sentence what is behind it (which
  data, which period, from how much). *Your day in detail* says above the selection that it lists the 10 highest days of the
  last 90 days, and picks the highest day **with data** first; days from the history import stay choosable and say *peak
  only*. Instead of four hints one sentence says what is not stored; interventions of a day without data show "–", not 0.
  *Deutsch:* **Berater verständlicher (Test am Handy).** Jede Berater-Karte sagt in einem kurzen Satz, was dahinter steckt
  (welche Daten, welcher Zeitraum, ab wie viel). *Dein Tag im Detail* sagt über der Auswahl, dass dort die 10 höchsten Tage der
  letzten 90 Tage stehen, und wählt zuerst den höchsten Tag **mit Daten**; Tage aus dem Verlaufsimport bleiben wählbar und
  heißen *nur Spitze*. Statt vier Hinweisen sagt ein Satz, was nicht gespeichert ist; Eingriffe eines Tages ohne Daten zeigen
  „–“ statt 0.

- **Peak clock easier to read, now in colour.** The ring shows the times of day in colour with their words (*Night* 22-6,
  *Morning* 6-12, *Day* 12-18, *Evening* 18-22; 0/6/12/18 stay). Each circle is one of your highest days: the higher its peak,
  the redder, bigger and farther out (legend: "higher peak = redder, further out"). The most frequent 6-hour window is an arc
  in the accent colour; the middle says it in two lines ("02:45–06:00", "14 of 14 days"). A clear cluster (60 % or more) has a
  strong arc, a thick rim around its days and ➜ in the line below; otherwise the arc is pale and the line says "Most often
  between …, no clear cluster yet" (a finding, no advice). Three short lines explain it ("Circle = one of your 14 highest
  days", "Direction = time of the peak", "Colour and distance = height of the peak"). Readable in every colour scheme.
  *Deutsch:* **Spitzen-Uhr verständlicher und farbig.** Der Ring zeigt die Tageszeiten farbig mit ihrem Wort (*Nacht* 22–6,
  *Morgen* 6–12, *Tag* 12–18, *Abend* 18–22; 0/6/12/18 bleiben). Jeder Kreis ist einer deiner höchsten Tage: je höher die
  Spitze, desto röter, größer und weiter außen (Legende „höhere Spitze = röter, weiter außen“). Das häufigste 6-Stunden-Fenster
  ist ein Bogen in der Akzentfarbe, die Mitte nennt es in zwei Zeilen („02:45–06:00“, „14 von 14 Tagen“). Eine klare Häufung
  (ab 60 %) hat einen kräftigen Bogen, einen dicken Rand um ihre Tage und ➜ in der Zeile darunter; sonst ist der Bogen blass und
  die Zeile sagt „Am häufigsten zwischen …, noch keine klare Häufung“ (Befund, kein Rat). Drei kurze Zeilen erklären sie („Kreis
  = einer deiner 14 höchsten Tage“, „Richtung = Uhrzeit der Spitze“, „Farbe und Abstand = Höhe der Spitze“). In jedem
  Farbschema lesbar.

- **New option: colour scheme of the graphics (Configure).** The graphics are images and cannot follow the theme; in a dark
  theme the mid tones were too pale. *Mid tones* (default) stays exactly as before, *Dark theme* draws light text, *Light
  theme* dark text, each with a contrast of at least 4.5:1; the status colours stay. It applies to every graphic of the guard
  (Today, Week, advisor, device check); for the sources graphic create the dashboard again.
  *Deutsch:* **Neue Option: Farbschema der Grafiken (Konfigurieren).** Die Grafiken sind Bilder und folgen dem Thema nicht; im
  dunklen Thema waren die Mitteltöne zu blass. *Mittel* (Standard) bleibt genau wie bisher, *Dunkles Thema* zeichnet helle
  Schrift, *Helles Thema* dunkle, jeweils mit einem Kontrast von mindestens 4,5:1; die Statusfarben bleiben. Es gilt für alle
  Grafiken des Wächters (Heute, Woche, Berater, Geräte-Check); für die Grafik der Quellen das Dashboard neu erstellen.

- **Saturated status chips in the schemes Dark theme and Light theme.** The chip "✓ all good" of the device check was an almost
  grey field. In *Dark theme* and *Light theme* chips, status pills, capsules and status circles are now drawn in full colour
  (OK green, info blue, warning amber, error red, learning petrol, no check a mid grey) with white or very dark text and sign
  (contrast at least 4.5:1). *Mid tones* (default) stays exactly as before. The signs stay, colour is never alone.
  *Deutsch:* **Satte Status-Chips in den Schemata Dunkles und Helles Thema.** Der Chip „✓ alles gut“ im Geräte-Check war ein fast
  graues Feld. In *Dunkles Thema* und *Helles Thema* sind Chips, Status-Kapseln und Statuskreise jetzt voll farbig (OK grün,
  Hinweis blau, Warnung bernstein, Fehler rot, lernt noch petrol, kein Check mittelgrau) mit weißer oder sehr dunkler Schrift und
  Zeichen (Kontrast mindestens 4,5:1). *Mittel* (Standard) bleibt genau wie bisher. Die Zeichen bleiben, nie Farbe allein.

- **Feedback laid out like in Plugwhen.** At the end of *Settings* there are now two groups: **Feedback and data sharing** (the
  text, one sentence on what *Share anonymous data* sends, the text field, *Send* and *Share anonymous data*) and **Bug report**
  (its own card *Send bug report*). Entity ids, paths and the other cards are unchanged; the switch in the device check stays.
  Create the dashboard again to see it.
  *Deutsch:* **Rückmeldung aufgebaut wie in Plugwhen.** Am Ende von *Einstellungen* stehen jetzt zwei Gruppen: **Rückmeldung und
  Daten teilen** (der Text, ein Satz, was *Anonyme Daten teilen* sendet, Textfeld, *Senden* und *Anonyme Daten teilen*) und
  **Fehlerbericht** (eine eigene Karte *Fehlerbericht senden*). Entitäts-IDs, Pfade und die anderen Karten bleiben; der Schalter im
  Geräte-Check bleibt. Dashboard neu erstellen, um es zu sehen.

- **The dashboard in the design of Plugwhen (user wish): tidy, graphics instead of text, lists and tables.** *Create dashboard*
  now gives three tabs: **Today** (what is going on as one headline, this quarter hour with the main number, a bar with the target
  and the limit and a status sign; the quarter hours of today with tiles; the next 24 hours; the latest interventions as a
  timeline), **Week** (highest quarter hour per day, weekly profile, months with cost and savings, the weekly report as tiles) and
  **Settings** (every setting and feature as before, forecast and weather, charge plan, sources, device check, feedback). The
  paths `heute`, `statistik` and `waechter` stay, so links keep working. The graphics are drawn at the sensors (new attributes
  `chart` and `chart_alt`, not recorded; 400 px wide, no text below 13 px, accent petrol, the building blocks shared with
  Plugwhen) instead of in the template. A card without content is hidden or says "still learning". The mode can still be
  switched on Today (a narrow tile with its options). Entity ids and the control are
  unchanged; the lines of 0.16.0 (effective limit, no notify service, wallbox paused by the guard) stay. No version change yet.
  *Deutsch:* **Das Dashboard im Design von Plugwhen (Wunsch des Nutzers): aufgeräumt, Grafiken statt Text, Listen und
  Tabellen.** *Dashboard erstellen* liefert jetzt drei Reiter: **Heute** (was jetzt los ist als Überschrift, diese Viertelstunde mit
  großer Zahl, Balken mit Ziel und Grenze und Statuszeichen; die Viertelstunden von heute mit Kacheln; die nächsten 24 Stunden; die
  letzten Eingriffe als Zeitstrahl), **Woche** (höchste Viertelstunde je Tag, Wochenprofil, Monate mit Kosten und Ersparnis,
  Wochenbericht als Kacheln) und **Einstellungen** (alle Einstellungen und Zusatzfunktionen wie bisher, Prognose und Wetter,
  Ladeplan, Quellen, Geräte-Check, Rückmeldung). Die Pfade `heute`, `statistik` und `waechter` bleiben, Links funktionieren weiter.
  Die Grafiken werden an den Sensoren gezeichnet (neue Attribute `chart` und `chart_alt`, nicht aufgezeichnet; 400 px breit, keine
  Schrift unter 13 px, Akzent Petrol, dieselben Bausteine wie Plugwhen) statt im Template. Karten ohne Inhalt sind ausgeblendet oder
  sagen „lernt noch“. Die Betriebsart lässt sich weiter auf Heute umschalten (schmale Kachel mit ihren Optionen). Entity-IDs und Regelung unverändert; die Zeilen aus 0.16.0 (wirksame Grenze, kein Benachrichtigungsdienst,
  vom Wächter pausierte Wallbox) bleiben. Noch keine neue Version.

## 0.16.0 - 2026-11-28

- **Fixed: absurd "kW too much" at the end of a quarter hour.** In a quarter hour that was already over its budget, the allowed power
  (budget / remaining seconds) became strongly negative and log lines said e.g. "245.9 kW zu viel" (seen in the setup film, 135.6 kW in the
  test); with *Least loss of comfort* this also made the guard take every lever. The amount is now capped at the power that actually flows
  (same arithmetic since 0.1). Nothing changes while the quarter hour is within its budget.
- **New (beta, off by default): the wallbox may be paused as the last measure (user wish 23.11.2026).** A new switch *May be paused as
  the last measure (Beta)* at the devices *Wallbox* and *evcc loadpoint*. While it is off nothing changes: a wallbox is only lowered to its
  minimum current and never stopped (an older device without the field counts as off). With it on, the guard pauses the charging only when
  the wallbox already charges at its minimum current (three-phase with phase switching: only after the switch to 1 phase; 1, 2 and 3 phases
  are counted), every other lever is used up (switches, battery, settings, throttles) and this lasted 2 minutes; never in observe mode or with
  *Observe only* at the device (then only the line "would be paused"). evcc (only with a known evcc mode): `POST /api/loadpoints/{n}/mode/off`, the mode from before is
  remembered with the intervention (also over a restart) and set again; another wallbox needs a command that pauses and one that allows
  charging again (as in the charge plan). Taken back first (reverse order) when the headroom fits the minimum current plus 0.5 kW, after the
  *Minimum duration of a pause*; no new pause before the *Pause after taking back* (both 0 = 5 minutes); at once on a reload, a restart, a
  change of the mode and when the switch is turned off. A pause someone ended meanwhile (another evcc mode) stays theirs. Every pause sends a
  message, counts as an intervention, shows in the log, in the bug report (`pausiert`) and as `paused_by_guard` at the status sensor and in
  the dashboard. Not every car charges again by itself after a pause: test it with *Observe only* first. The way with a *Script* device
  still works.
  *Deutsch:* **Neu (Beta, standardmäßig aus): Die Wallbox darf als letzte Maßnahme pausiert werden (Wunsch vom 23.11.2026).** Neuer Schalter
  *Darf als letzte Maßnahme pausiert werden (Beta)* bei den Geräten *Wallbox* und *evcc-Ladepunkt*. Solange er aus ist, ändert sich nichts:
  eine Wallbox wird nur bis zum Mindeststrom gesenkt und nie gestoppt (ein älteres Gerät ohne das Feld gilt als aus). Ist er an, pausiert der
  Wächter das Laden nur, wenn die Wallbox schon mit dem Mindeststrom lädt (dreiphasig mit Umschaltung erst nach dem Wechsel auf 1 Phase; 1, 2
  und 3 Phasen werden gerechnet), alle anderen Hebel ausgeschöpft sind (Schalter, Speicher, Einstellungen, Drosseln) und das 2 Minuten lang so
  bleibt; nie im Beobachten-Modus oder mit *Nur beobachten* am Gerät (dann nur die Zeile „würde pausiert“). evcc: `POST
  /api/loadpoints/{n}/mode/off` (nur bei bekanntem evcc-Modus), der Modus von vorher wird mit dem Eingriff gemerkt (auch über einen Neustart) und wieder gesetzt; eine andere
  Wallbox braucht einen Befehl zum Pausieren und einen zum Erlauben (wie beim Ladeplan). Zurück als Erstes (umgekehrte Reihenfolge), wenn der
  Spielraum für den Mindeststrom plus 0,5 kW reicht, nach der *Mindestdauer einer Pause*; keine neue Pause vor der *Pause nach dem
  Zurücknehmen* (beide 0 = 5 Minuten); sofort beim Neuladen, Neustart, Wechsel der Betriebsart und beim Ausschalten des Schalters. Eine Pause,
  die jemand inzwischen beendet hat (anderer evcc-Modus), bleibt so. Jede Pause kommt als Meldung, zählt als Eingriff, steht im Protokoll, im
  Fehlerbericht (`pausiert`) und als `paused_by_guard` am Status-Sensor und im Dashboard. Nicht jedes Auto lädt nach einer Pause von selbst
  weiter: vorher mit *Nur beobachten* testen. Die Lösung mit einem Gerät *Skript* geht weiterhin.
- **Fix: two-phase wallboxes are calculated right (field case 26.11.2026).** A wallbox that charges on two phases (e.g. a car whose
  charger uses two; here a Victron EV Charging Station behind evcc, about 9 A and 4.3 to 4.5 kW) was counted as three-phase. The guard
  took 6 A x 3 x 230 V = 4.14 kW as its lowest power, so it saw only about 0.26 kW of headroom instead of about 1.6 kW (6 A on two phases
  is 2.76 kW). When the power was a little lower (9 A on two phases is 4.14 kW at 230 V; below 4.24 kW) the wallbox was no lever at all,
  and with the strategy *strict order* the battery (priority 3) was released before the wallbox (priority 1) - that is what the field
  case showed. Now the guard counts two phases when evcc (*phasesActive*) or the sensor *Phases in use* reports exactly 2: for the
  headroom, the current it sets, the check whether the wallbox followed, the savings estimate and the step back up ("more room again").
  At two phases the current is only lowered to the minimum, never switched to one phase (the switch stays for three phases). One and
  three phases, and an unknown phase count (counted as three), work exactly as before.
  *Deutsch:* **Korrektur: Zweiphasige Wallboxen werden richtig gerechnet (Fall vom 26.11.2026).** Eine Wallbox, die auf zwei Phasen lädt
  (z. B. ein Auto, dessen Ladegerät zwei nutzt; hier eine Victron EV Charging Station über evcc, etwa 9 A und 4,3 bis 4,5 kW), wurde als
  dreiphasig gerechnet. Als niedrigste Leistung nahm der Wächter 6 A x 3 x 230 V = 4,14 kW und sah nur etwa 0,26 kW Spielraum statt etwa
  1,6 kW (6 A zweiphasig sind 2,76 kW). Bei etwas weniger Leistung (9 A zweiphasig sind bei 230 V 4,14 kW; unter 4,24 kW) war die Wallbox
  gar kein Hebel mehr, und mit der Strategie *Strenge Reihenfolge* wurde der Speicher (Priorität 3) vor der Wallbox (Priorität 1)
  freigegeben, wie im Fall beobachtet. Jetzt rechnet der Wächter mit zwei Phasen, wenn evcc (*phasesActive*) oder der Sensor *Genutzte
  Phasen* genau 2 meldet: beim Spielraum, beim gesetzten Strom, bei der Prüfung, ob die Wallbox gefolgt ist, bei der geschätzten Ersparnis
  und beim Hochstellen („wieder mehr Luft“). Bei zwei Phasen wird nur bis zum Mindeststrom gesenkt, nie auf eine Phase umgeschaltet (die
  Umschaltung bleibt für drei Phasen). Ein- und dreiphasig sowie eine unbekannte Phasenzahl (zählt als drei) verhalten sich wie bisher.
- **New: the effective limit is shown, and the switch has a clearer name (user case).** A user had set 4 kW, the month peak was already
  9.7 kW, and the guard did not step in at 7 kW: with *Use peak already reached as limit* (on by default) it works with the month peak
  as long as that is higher, because up to it a higher import costs nothing more. That was not visible anywhere. Now the dashboard shows
  *Effective limit* under the settings, with one sentence when it is above the set limit ("effective 9.7 kW instead of 4.0 kW, because
  the month peak is higher ..."), the status sensor has the attributes `limit_kw`, `effective_limit_kw` and `limit_note`, and the
  explanation of the day names it. The switch is now called *Use peak already reached as limit* (before: *Use peak already reached*);
  existing entity ids stay as they are. The control itself is unchanged. The new dashboard line comes with *Create dashboard* again.
  *Deutsch:* **Neu: Die wirksame Grenze wird angezeigt, und der Schalter heißt klarer (Fall eines Nutzers).** Eingestellt waren 4 kW, die
  Monatsspitze lag schon bei 9,7 kW, und bei 7 kW griff der Wächter nicht ein: Mit *Bereits erreichte Spitze als Grenze nutzen*
  (standardmäßig an) arbeitet er mit der Monatsspitze, solange sie höher ist, weil bis dorthin ein höherer Bezug nichts mehr kostet. Das
  war nirgends zu sehen. Jetzt zeigt das Dashboard unter den Einstellungen die *Wirksame Grenze*, mit einem Satz, wenn sie über der
  eingestellten liegt („Wirksam 9,7 kW statt 4,0 kW, weil die Monatsspitze höher ist …“); der Status-Sensor hat dazu die Attribute
  `limit_kw`, `effective_limit_kw` und `limit_note`, und die Erklärung des Tages nennt sie. Der Schalter heißt jetzt *Bereits erreichte
  Spitze als Grenze nutzen* (vorher *Bereits erreichte Spitze nutzen*); vorhandene Entitäts-IDs bleiben, wie sie sind. An der Regelung
  selbst ändert sich nichts. Die neue Zeile im Dashboard kommt mit *Dashboard erstellen* neu.
- **New: a hint when *Message on intervention* is on but no notify service is entered (user case).** A user waited for messages, but
  no notify service was entered in the general settings, so none could come. Now the dashboard shows one line below the switch, and
  the status sensor has the attribute `notify_hint`. The hint goes away by itself when a service is entered (e.g.
  `notify.mobile_app_phone`) or the switch is turned off. It is deliberately quiet: no Repairs entry and no message, because the switch
  is on by default and such an entry would stay for everybody who does not use messages. Sending itself is unchanged.
  *Deutsch:* **Neu: Hinweis, wenn *Meldung bei Eingriff* an ist, aber kein Benachrichtigungsdienst eingetragen ist (Fall eines Nutzers).**
  Ein Nutzer wartete auf Meldungen, in den allgemeinen Einstellungen war aber kein Benachrichtigungsdienst eingetragen, also konnte keine
  kommen. Jetzt zeigt das Dashboard eine Zeile unter dem Schalter, und der Status-Sensor hat das Attribut `notify_hint`. Der Hinweis
  verschwindet von selbst, sobald ein Dienst eingetragen (z. B. `notify.mobile_app_handy`) oder der Schalter ausgeschaltet ist. Er ist
  bewusst leise: kein Eintrag unter Reparaturen und keine Meldung, weil der Schalter standardmäßig an ist und ein solcher Eintrag bei
  allen stehen bliebe, die keine Meldungen nutzen. Das Senden selbst ist unverändert.
- **Clearer text: *Recharge from* (battery device).** The description now says what the FAQ says: only after a real release, from
  this time the minimum SOC is set back to its old value and the battery charges from the grid (for up to 12 hours); without an
  intervention before, nothing happens at that time. It needs *Put the previous values back* and *Minimum SOC follows the charge back up*
  (before it only said "needs the switch above"). Nothing changes in what the guard does.
  *Deutsch:* **Klarerer Text: *Nachladen ab* (Batterie).** Die Beschreibung sagt jetzt, was auch in den häufigen Fragen steht: Nur nach
  einer echten Freigabe wird ab dieser Uhrzeit der Mindest-Ladestand wieder auf den alten Wert gesetzt, und der Akku lädt aus dem Netz nach
  (bis zu 12 Stunden lang); ohne vorherigen Eingriff passiert zur Uhrzeit nichts. Es braucht *Vorherige Werte wiederherstellen* und
  *Mindest-Ladestand folgt dem Ladestand zurück* (vorher stand nur „braucht den Schalter darüber“). Am Verhalten des Wächters ändert sich
  nichts.

## 0.15.1 - 2026-11-26

- **Fix: the set-up no longer "works for ever" when the database is slow (field report 26.11.2026: Raspberry Pi 5, Deye inverter via Solarman).** The set-up looks
  into the recorder twice: the states of the grid sensor of the last 3 days (sign check, also for the power sensor of a wallbox or switch) and its statistics of the last 10
  days (the hint for the limit). With a busy or slow database (a big history, a running migration) these looks could take minutes and the dialog stayed on "working". Both
  now give up after 12 seconds and the hint is simply left out (you can still set the sign and the limit by hand). **And they are much cheaper:** the sign check reads the
  short-term statistics (five-minute means, 288 rows a day) instead of every recorded state (a sensor that reports every 5 seconds has about 17 000 a day), and only without
  statistics the states are read, without their attributes. Also: the own client session for evcc is released with `detach()` as Home Assistant 2026.10+ asks, instead of
  `close()` (which logged "closes the Home Assistant aiohttp session").
  *Deutsch:* **Korrektur: Die Einrichtung „arbeitet nicht mehr ewig“, wenn die Datenbank langsam ist (Fall vom 26.11.2026: Raspberry Pi 5, Deye über Solarman).** Die
  Einrichtung fragt zweimal den Recorder ab: die Zustände des Netzbezug-Sensors der letzten 3 Tage (Vorzeichen-Prüfung, auch beim Leistungssensor einer Wallbox oder eines
  Schalters) und seine Statistik der letzten 10 Tage (der Hinweis zur Grenze). Bei einer ausgelasteten oder langsamen Datenbank (große Historie, laufende Migration) konnte das
  Minuten dauern, und der Dialog blieb auf „arbeitet“. Beide Abfragen geben jetzt nach 12 Sekunden auf, der Hinweis entfällt (Vorzeichen und Grenze lassen sich von Hand einstellen). **Außerdem sind sie viel billiger:** Die
  Vorzeichen-Prüfung liest die Kurzzeit-Statistik (5-Minuten-Mittel, 288 Zeilen je Tag) statt jedes gespeicherten Zustands (ein Sensor mit Meldung alle 5 Sekunden hat rund 17 000
  am Tag); nur ohne Statistik werden die Zustände gelesen, ohne Attribute. Dazu: Die eigene Sitzung für evcc wird mit `detach()` freigegeben, wie es Home Assistant 2026.10+ verlangt,
  statt mit `close()` (das „closes the Home Assistant aiohttp session“ ins Protokoll schrieb).
- **Fix: the recharge current is put back when the minimum SOC is changed by hand during a recharge (field case 22.11.2026).** The battery
  recharge (*Recharge from*) sets a slow charge current (e.g. the ESS maximum charge current at 40 A). If someone else changed the minimum SOC
  while the recharge was running, the guard ended the stepping ("changed by someone else") but did not put the charge current back, so it stayed
  at 40 A. Now the current goes back (only if it still holds the value the guard set), also when the device is deleted during the recharge.
  *Deutsch:* **Korrektur: Der Nachladestrom wird zurückgestellt, wenn der Mindest-Ladestand während des Nachladens von Hand geändert wird
  (Fall vom 22.11.2026).** Das Nachladen (*Nachladen ab*) setzt einen langsamen Ladestrom (z. B. den maximalen ESS-Ladestrom auf 40 A). Änderte jemand
  währenddessen den Mindest-Ladestand, beendete der Wächter das Mitziehen („anders eingestellt“), stellte den Ladestrom aber nicht zurück; er blieb
  auf 40 A. Jetzt geht der Strom zurück (nur wenn er noch den Wert hat, den der Wächter gesetzt hat), auch wenn das Gerät währenddessen gelöscht wird.
- **Precautionary lock before the start (beta, off by default, issue #5):** a heat pump with a utility lock contact
  (entered as *Change setting*) draws 4 to 5 kW right at its start; with the house already at 5 to 6 kW the quarter hour was over
  the limit at once, and the guard locked the pump only after it had started (a short cycle for the compressor). A device of the
  kind *Change setting* now has an optional field **Start power** (kW, 0 = off): while the device is not running (its power
  below *Counts as running above*, or its optional *Running entity* off) and the headroom `min(allowed, target) - grid import`
  is smaller than the start power, the guard keeps it locked with the same values as its normal intervention (value for
  "lowered") and frees it once the start fits for 120 seconds without a break (as the normal control gives back). Safety nets:
  never a device that runs (that stays with the normal control), never longer than the **maximum duration** (default 30
  minutes, then freed with a note and not locked in advance again for the same time), at most the **daily limit** of locked
  hours per calendar day and device (default 4 h, 0 to 24, 0 = none; when reached freed with one note and no further
  precautionary lock until midnight; the daily sum survives a restart), at least the **minimum gap** between two changes
  (default 3 minutes), never while the comfort value
  is below its minimum, never over a lock that was already there (the utility, the user), given back on a restart, a change of
  the mode, missing readings and when the integration stops. Observe mode (and *Observe only* at the device) sends nothing and
  logs "would have been locked" and, when the device then starts, "a lock would have put this start off". The status sensor
  (attribute `precaution`) shows the measured start peak of the local start log as a suggestion ("Measured start peak: 4.6 kW
  (median of N runs)"); it is never taken over by itself. A card on the main page when a device has a start power (create the
  dashboard again). New optional fields at *Change setting*: power sensor, running entity. Nothing new is sent: the device check
  and the overview of the setup leave out these two entities. Many heat pumps wait by themselves after a utility lock (restart
  delay); the guard does not know that time, so test in observe mode first. Other kinds of devices may follow after feedback.
  *Deutsch:* **Vorsorgliche Sperre vor dem Anlauf (Beta, Standard aus, Issue #5):** Eine Wärmepumpe mit
  EVU-Sperrkontakt (als *Einstellung ändern* eingetragen) zieht beim Anlauf sofort 4 bis 5 kW; liegt das Haus schon bei 5 bis 6
  kW, war die Viertelstunde sofort über der Grenze, und der Wächter sperrte die Wärmepumpe erst nach dem Start (kurzer Takt für
  den Verdichter). Ein Gerät vom Typ *Einstellung ändern* hat jetzt ein optionales Feld **Anlaufleistung** (kW, 0 = aus): Solange
  das Gerät nicht läuft (Leistung unter *Läuft ab* oder die optionale *Läuft-Entität* aus) und der Spielraum
  `min(erlaubt, Ziel) − Netzbezug` kleiner als die Anlaufleistung ist, hält der Wächter es mit denselben Werten wie bei seinem
  normalen Eingriff (Wert für „gesenkt“) gesperrt und gibt es frei, sobald der Anlauf 120 Sekunden ohne Unterbrechung passt (wie
  die normale Regelung beim Zurückgeben). Sicherheitsnetze: nie ein Gerät, das läuft (das bleibt bei der normalen Regelung), nie
  länger als die **Höchstdauer** (Standard 30 Minuten, danach Freigabe mit Hinweis und für dieselbe Zeit keine neue vorsorgliche
  Sperre), höchstens die **Tagesgrenze** gesperrter Stunden je Kalendertag und Gerät (Standard 4 h, 0 bis 24, 0 = keine; bei
  Erreichen Freigabe mit einem Hinweis und bis Mitternacht keine weitere vorsorgliche Sperre; die Tagessumme überlebt einen
  Neustart), mindestens der **Mindestabstand** zwischen zwei Änderungen
  (Standard 3 Minuten), nie unter dem Komfort-Minimum, nie über eine schon bestehende Sperre (EVU, Nutzer), Rücknahme bei
  Neustart, Wechsel der Betriebsart, fehlenden Messwerten und Beenden der Integration. Im Modus *Beobachten* (und bei *Nur
  beobachten* am Gerät) wird nichts gesendet, das Protokoll sagt „hätte vorsorglich gesperrt“ und beim folgenden Anlauf „eine
  Sperre hätte diesen Anlauf verschoben“. Der Status-Sensor (Attribut `precaution`) zeigt die gemessene Anlaufspitze aus dem
  lokalen Anlauf-Protokoll als Vorschlag („Gemessene Anlaufspitze: 4.6 kW (Median aus N Läufen)“), übernommen wird sie nie von
  selbst. Eine Karte auf der Hauptseite, wenn ein Gerät eine Anlaufleistung hat (Dashboard neu erstellen). Neue optionale Felder
  bei *Einstellung ändern*: Leistungssensor, Läuft-Entität. Es wird nichts Neues gesendet: Geräte-Check und
  Einrichtungsübersicht lassen diese beiden Entitäten weg. Viele Wärmepumpen warten nach einer EVU-Sperre von selbst
  (Wiederanlaufzeit); der Wächter kennt diese Zeit nicht, deshalb zuerst im Modus *Beobachten* testen. Andere Gerätetypen können
  nach Rückmeldungen folgen.


- **Local forecast log (stays in your Home Assistant, nothing is sent):** per quarter hour the guard now writes down what its
  *Quarter-hour forecast* said after 1, 3, 5 and 10 minutes, *typical* and *high* of the load forecast (with the car plan, and
  for the house alone), the end value of the quarter hour and whether the guard reduced a device or the value was estimated.
  Kept for 400 days in a compact form (about 1.5 MB for a full year); written at most every 15 minutes, the large part about
  once a day. It is the ground for checking the forecast later and for a proposal of the safety margin; it cannot be collected
  afterwards. The control, the limits and the forecast itself are unchanged. The bug report and the diagnostics only say how
  many days the log holds. The statistics page shows a line *Forecast log: N days* (create the dashboard again).
  *Deutsch:* **Lokales Prognose-Protokoll (bleibt in Ihrem Home Assistant, nichts wird gesendet):** Je Viertelstunde schreibt
  der Wächter mit, was die *Prognose Viertelstunde* nach 1, 3, 5 und 10 Minuten sagte, *typisch* und *hoch* der Lastprognose
  (mit Auto-Plan und für das Haus allein), den Endwert der Viertelstunde und ob der Wächter eingegriffen hat oder der Wert
  geschätzt war. 400 Tage, kompakt (etwa 1,5 MB für ein ganzes Jahr), gespeichert höchstens alle 15 Minuten, der große Teil etwa
  einmal am Tag. Grundlage, um die Prognose später zu prüfen und einen Sicherheitsabstand vorzuschlagen; nicht nachholbar.
  Regelung, Grenzen und Prognose selbst bleiben unverändert. Fehlerbericht und Diagnose nennen nur die Zahl der Tage. Die Seite
  *Statistik und Prognose* zeigt eine Zeile *Prognose-Protokoll: N Tage* (Dashboard neu erstellen).
- **Local start log (only written down, nothing is switched):** per run of a switchable device, a heat pump (*Change
  setting*) or a wallbox: the highest power in the first three minutes, the steady power, the seconds until it stays steady and
  at a wallbox the seconds until it reaches what the current setting allows. Same rules as the forecast log (400 days, local,
  not in the bug report). Ground for a later *block a device before it starts* (issue #5), which is not part of this version.
  With a power sensor that reports only every 30 seconds or more the start is marked as coarse. *Deutsch:* **Lokales
  Anlauf-Protokoll (nur Mitschreiben, es wird nichts geschaltet):** je Lauf eines schaltbaren Geräts, einer Wärmepumpe
  (*Einstellung ändern*) oder einer Wallbox: die höchste Leistung in den ersten drei Minuten, die Dauerleistung, die Sekunden
  bis stabil und bei der Wallbox die Sekunden bis zur Vorgabe des eingestellten Stroms. Gleiche Regeln wie beim
  Prognose-Protokoll (400 Tage, lokal, nicht im Fehlerbericht). Grundlage für das spätere vorsorgliche Sperren vor dem Anlauf
  (Issue #5), das nicht Teil dieser Version ist. Meldet der Leistungssensor nur alle 30 Sekunden oder seltener, ist der Anlauf als
  grob markiert.
- **Same feedback module as Plugwhen:** `rueckmeldung.py` now holds the functions of both integrations under the same names
  (`katalog_fassung`, `katalog_fehlt` next to `katalog`, `zustimmung_merken`); nothing changes in what is sent or when.
  *Deutsch:* Gleiches Rückmeldungs-Modul wie Plugwhen: `rueckmeldung.py` enthält die Funktionen beider Integrationen unter
  denselben Namen; an dem, was wann gesendet wird, ändert sich nichts.
- **A counter that reports only every 20 to 30 minutes is no outage:** since 0.15.0 a step of the import counter after more
  than 20 minutes of silence was taken for the backlog of an outage (issue #4), and the quarter hour counted as estimated. With
  a cloud counter that always reports so rarely nearly every quarter hour was estimated, did not count as a peak, and the real
  peaks were too low. The guard now learns the usual interval of the counter (median of the last gaps, as with the power
  sensor) and takes a step for a backlog only after a gap clearly longer than that (2.5 times, at least 20 minutes); while the
  interval is not known yet, only if the power sensor had no value in the gap either. A normal step that began in the quarter
  hour before is shared by time: only the part after the quarter start counts for the running one. The outage of issue #4
  (counter 2628.5 kWh at 02:00, 2632.9 kWh at 06:15, no power value in between) stays no peak. *Deutsch:* **Ein Zähler, der nur
  alle 20 bis 30 Minuten meldet, ist kein Ausfall:** Seit 0.15.0 galt ein Schritt des Bezugszählers nach mehr als 20 Minuten
  Stille als Nachholen nach einem Ausfall (Issue #4), die Viertelstunde als geschätzt. Bei einem Cloud-Zähler, der immer so
  selten meldet, war damit fast jede Viertelstunde geschätzt, zählte nicht als Spitze, und die echten Spitzen erschienen zu
  niedrig. Der Wächter lernt jetzt den üblichen Abstand der Zählerwerte (Median der letzten Abstände, wie beim
  Leistungssensor) und hält einen Schritt nur nach einer Lücke deutlich darüber (das 2,5-Fache, mindestens 20 Minuten) für
  Nachholen; solange der Abstand noch nicht bekannt ist, nur wenn auch der Leistungssensor in der Lücke nichts geliefert hat.
  Ein normaler Schritt, der in der Viertelstunde davor begann, wird nach der Zeit geteilt: nur der Teil nach dem
  Viertelstundenbeginn zählt für die laufende. Der Ausfall aus Issue #4 (Zähler 2628,5 kWh um 2:00, 2632,9 kWh um 6:15, kein
  Leistungswert dazwischen) bleibt keine Spitze.
- **Wallbox list "3x16 A" read right:** an entry with the phases in front ("3x16 A", "1x16 A") was read as 3 or 1 A (the first
  number); now the current after the x counts. With entries for one and three phases in one list the guard picks, when it
  lowers the current, the entry with the phase count of the present one, so it never switches the phases. *Deutsch:*
  **Wallbox-Liste „3x16 A“ richtig gelesen:** Ein Eintrag mit Phasen vorne („3x16 A“, „1x16 A“) wurde als 3 bzw. 1 A gelesen (die
  erste Zahl); jetzt zählt der Strom nach dem x. Stehen Einträge für eine und drei Phasen in einer Liste, wählt der Wächter beim
  Absenken den Eintrag mit der Phasenzahl des aktuellen, schaltet also nie die Phasen um.
- **Note "Grid import: your sensor shows X, evcc shows Y" less touchy** (evcc with delayed cloud values, e.g. Anker): a
  difference now counts only if evcc fits none of the sensor's values of the last five minutes (a delayed evcc shows what the
  sensor showed a little earlier) and only if it lasts ten minutes (was two). The control is unchanged; it always works with
  the own sensor. *Deutsch:* **Meldung „Netzbezug: Ihr Sensor zeigt X, evcc zeigt Y“ weniger empfindlich** (evcc mit
  verzögerten Cloud-Werten, z. B. Anker): Eine Abweichung zählt jetzt nur, wenn evcc zu keinem Wert des Sensors aus den
  letzten fünf Minuten passt (ein verzögertes evcc zeigt, was der Sensor kurz vorher zeigte), und nur, wenn sie zehn Minuten
  anhält (bisher zwei). Die Regelung bleibt unverändert, sie arbeitet immer mit dem eigenen Sensor.
- **New display option *Smooth the forecast at the quarter start* (off by default):** right after a quarter hour began the
  *Quarter-hour forecast* is nearly the power of this moment, so a kettle shows as a quarter hour of 10 kW (feedback: "the
  forecast shows 10.96"). Switched on, the sensor mixes the projection in the first two minutes with the typical value of this
  quarter hour from the load forecast and then shows the projection as before; the attribute `projection_kw` keeps the
  unsmoothed value. Only the display changes: the control, the limits, the early warning and the forecast log keep working with
  the projection. Create the dashboard again to see the switch. *Deutsch:* **Neue Anzeige-Option *Prognose zu
  Viertelstundenbeginn glätten* (Vorgabe aus):** Kurz nach Beginn einer Viertelstunde ist die *Prognose Viertelstunde* fast die
  Leistung dieses Moments, ein Wasserkocher erscheint dann als Viertelstunde mit 10 kW (Rückmeldung: „Prognose zeigt 10,96“).
  Eingeschaltet mischt der Sensor in den ersten zwei Minuten die Hochrechnung mit dem typischen Wert dieser Viertelstunde aus
  der Lastprognose und zeigt danach die Hochrechnung wie bisher; das Attribut `projection_kw` behält den ungeglätteten Wert. Nur
  die Anzeige ändert sich: Regelung, Grenzen, Vorwarnung und Prognose-Protokoll arbeiten weiter mit der Hochrechnung. Dashboard
  neu erstellen, damit der Schalter erscheint.
- **Device counter (data catalogue K4, announced in the catalogue and on the privacy page):** with consent to the data
  catalogue, the device check marks each device once with `neu: true`, in the first check after the consent (a device entered
  later, or deleted and entered again, gets its own once). The service only counts how many devices of a kind, maker and model
  there are, so that the comparison with the same devices can start from 5 devices per model. Nothing else is sent; which
  devices were counted is kept only in your Home Assistant and is not in the bug report or the diagnostics. *Deutsch:*
  **Gerätezähler (Datenkatalog K4, angekündigt im Katalog und auf der Datenschutzseite):** Mit Zustimmung zum Datenkatalog
  kennzeichnet der Geräte-Check jedes Gerät einmal mit `neu: true`, in der ersten Prüfung nach der Zustimmung (ein später
  eingetragenes oder gelöschtes und neu angelegtes Gerät bekommt sein eigenes einmal). Der Dienst zählt nur, wie viele Geräte je
  Art, Hersteller und Modell es gibt, damit der Vergleich mit gleichen Geräten ab 5 Geräten je Modell beginnen kann. Sonst wird
  nichts gesendet; welche Geräte gezählt sind, bleibt nur in Ihrem Home Assistant und steht nicht im Fehlerbericht oder in der
  Diagnose.

## 0.15.0 - 2026-11-21

- **After the update: create the dashboard again** (action `create_dashboard`). New in the dashboard: the card *Goes well with: Plugwhen*, the settings as full-width tiles, no template error after a restart. Without it the old dashboard stays as it is. *Deutsch:* **Nach dem Update das Dashboard neu erstellen** (Aktion `create_dashboard`). Neu im Dashboard: die Karte *Passt dazu: Plugwhen*, die Einstellungen als Kacheln über die ganze Breite, kein Template-Fehler nach einem Neustart. Ohne das bleibt das alte Dashboard, wie es ist.
- **Goes well with: Plugwhen:** while the car planner [Plugwhen](https://github.com/mobilewhatelse/plugwhen) is not installed, the overview ends with a short card and a link into the Marketplace (Plugwhen is in the Marketplace since 19 November 2026); the README points to it as well. After installing it: create the dashboard again, then the card disappears. *Deutsch:* Passt dazu: Plugwhen: Solange der Auto-Planer [Plugwhen](https://github.com/mobilewhatelse/plugwhen) nicht installiert ist, endet die Übersicht mit einer kurzen Karte und einem Link in den Marketplace (Plugwhen ist seit 19.11.2026 im Marketplace); auch die README verweist darauf. Nach der Installation: Dashboard neu erstellen, dann verschwindet die Karte.
- **Device check says what it counts while learning** (user feedback: "0/15" at a battery was read as days): the card names per device what the service counts, for example *Jackery: still learning (0 of 15 charge swings of 40 %+)*, *Pool pump: still learning (3 of 20 runs of 10 min+)*, measured charges at a wallbox, heating days below 15 °C at a heat pump, days with use at a water heater; an unknown device keeps *(a/b)*. Create the dashboard again. *Deutsch:* Der Geräte-Check sagt beim Lernen, was er zählt (Rückmeldung: „0/15“ beim Akku wurde als Tage gelesen): z. B. *Jackery: lernt noch (0 von 15 Ladehüben ab 40 %)*, *Poolpumpe: lernt noch (3 von 20 Läufen ab 10 Minuten)*, gemessene Ladungen bei der Wallbox, Heiztage unter 15 °C bei der Wärmepumpe, Tage mit Verbrauch beim Boiler; ein unbekanntes Gerät zeigt weiter *(a/b)*. Dashboard neu erstellen.
- **FAQ:** what the *Quarter-hour forecast* shows (the running quarter hour if the power stays as it is now, not the past 24 hours) and why there is only one guard per Home Assistant. *Deutsch:* Häufige Fragen: was die *Viertelstunden-Prognose* zeigt (die laufende Viertelstunde, wenn die Leistung so bleibt wie jetzt, nicht die letzten 24 Stunden) und warum es nur einen Wächter je Home Assistant gibt.
- **No template error after a restart:** right after a restart a dashboard card no longer writes a template error to the log while its sensor is not back yet. *Deutsch:* Kein Template-Fehler nach einem Neustart: Direkt nach einem Neustart schreibt eine Dashboard-Karte keinen Template-Fehler mehr ins Protokoll, solange ihr Sensor noch nicht wieder da ist. (Die Grafik-Seite zum Antippen ist wieder entfernt, sie hat am Handy nicht gut funktioniert; **Dashboard neu erstellen**.)
- **A counter step after a gap is no peak (issue #4):** if the import counter said nothing for longer than a quarter hour (the meter
  or its connection was away) and then brings the energy of the whole gap at once, the step is left out: the quarter hour goes on
  with what the power sensor measured and is not recorded as a peak. A counter that only rested because nothing was imported is
  not affected. The bound for a believable counter step now follows the own limit (four times the limit, at least 25 kW) instead
  of 60 kW for every house. **Action `correct_quarter` can also remove:** without a value the quarter hour is taken out of the
  record and the peaks are worked out again; described in the FAQ. *Deutsch:* Ein Zählersprung nach einer Lücke ist keine Spitze
  (Issue #4): Meldet der Bezugszähler länger als eine Viertelstunde nichts und bringt dann die Energie der ganzen Lücke auf
  einmal, zählt dieser Sprung nicht; die Viertelstunde läuft mit dem Wert des Leistungssensors weiter und wird nicht als Spitze
  verbucht. Ein Zähler, der nur ruht, weil nichts bezogen wurde, ist nicht betroffen. Die Grenze für einen glaubhaften
  Zählersprung richtet sich jetzt nach der eigenen Grenze (das Vierfache, mindestens 25 kW) statt 60 kW für jedes Haus. Die Aktion
  `correct_quarter` kann auch löschen: Ohne Wert wird die Viertelstunde aus der Aufzeichnung genommen und die Spitzen werden neu
  berechnet; beschrieben in den häufigen Fragen.
- **FAQ:** why the import can get above the limit although the guard runs, and which power sensor to enter for a wallbox (the
  whole power straight from the wallbox, not one phase, not the car's cloud). *Deutsch:* Häufige Fragen: warum der Bezug trotz
  Wächter über die Grenze kommen kann, und welcher Leistungssensor bei der Wallbox einzutragen ist (die gesamte Leistung direkt
  von der Wallbox, nicht eine Phase, nicht die Cloud des Autos).
- **evcc on its own connection:** the guard talks to evcc on a client session of its own (one per installation) instead of Home Assistant's
  shared one, so evcc's login cookie never reaches other integrations. *Deutsch:* evcc über eine eigene Verbindung: Der Wächter spricht mit
  evcc über eine eigene Sitzung statt über die gemeinsame von Home Assistant, das Anmelde-Cookie von evcc erreicht keine andere Integration.
  (The password fix of 0.14.5 is included. / Die Korrektur zum Passwort aus 0.14.5 ist enthalten.)
- **Bug report on request:** new button *Send bug report* next to the feedback (text optional). One press sends it, and the
  notification then shows exactly what was sent. It holds what is needed to find an error: version, mode, limit, the values of
  the running quarter hour, where the grid reading comes from and how old it is, per device the kind, whether it is being reduced,
  per setting its integration, model, firmware, the value now and its range, how fast and how often commands arrived or failed,
  whether the sensors deliver values, the last 20 log entries (only as a distance in hours) and the last 20 warnings of the guard.
  Names, entity ids, addresses, IP addresses and identifiers are removed first. Independent of *Share anonymous data*. Create
  the dashboard again to see the button in the card *Feedback*.
  *Deutsch:* Fehlerbericht auf Knopfdruck: neuer Knopf *Fehlerbericht senden* bei der Rückmeldung (Text optional). Ein Druck
  sendet ihn, die Benachrichtigung zeigt danach genau, was gesendet wurde. Er enthält, was zur Fehlersuche nötig ist: Version,
  Betriebsart, Grenze, die Werte der laufenden Viertelstunde, woher der Netzbezug kommt und wie alt er ist, je Gerät Art und ob
  gerade eingegriffen wird, je Einstellung Integration, Modell, Firmware, aktueller Wert und Bereich, wie schnell und wie oft Befehle
  ankamen oder fehlschlugen, ob die Sensoren Werte liefern, die letzten 20 Protokolleinträge (nur als Abstand in Stunden) und die
  letzten 20 Warnungen. Namen, Entitäts-IDs, Adressen, IP-Adressen und Kennungen werden vorher entfernt. Unabhängig von *Anonyme
  Daten teilen*. Dashboard neu erstellen, damit der Knopf in der Karte *Rückmeldung* erscheint.

- **Devices behind a cloud are no longer reported too early (from feedback):** the guard measures how often a device's power
  sensor delivers a new value while it draws power. If that takes longer than usual (e.g. a wallbox whose power comes through
  the manufacturer's cloud only every few minutes), it waits that long before it calls a command "not carried out", at most
  5 minutes. Before, it checked after one minute and reported a miss that was only a late report. The bug report shows the
  measured interval per device.
  *Deutsch:* Geräte hinter einer Cloud werden nicht mehr zu früh gemeldet (aus einer Rückmeldung): Der Wächter misst, wie oft
  der Leistungssensor eines Geräts einen neuen Wert liefert, während es Strom zieht. Dauert das länger als üblich (z. B. eine
  Wallbox, deren Leistung nur alle paar Minuten über die Cloud des Herstellers kommt), wartet er so lange, bevor er einen Befehl
  „nicht umgesetzt“ nennt, höchstens 5 Minuten. Bisher prüfte er nach einer Minute und meldete einen Fehler, der nur eine späte
  Meldung war. Der Fehlerbericht zeigt den gemessenen Abstand je Gerät.

- **Battery reserve: freeze at the current state of charge (from feedback):** with a minimum-SOC setting (e.g. Victron) enter
  `soc` as the value that keeps the charge. Before a forecast peak the minimum is set to the state of charge at that moment,
  rounded down (a minimum above it would make some inverters charge from the grid) and never below the value already set.
  *Deutsch:* Akku-Reserve beim aktuellen Ladestand einfrieren (aus einer Rückmeldung): Bei einer Mindest-SOC-Einstellung (z. B.
  Victron) als Wert `soc` eintragen. Vor einer erwarteten Spitze wird das Minimum auf den Ladestand in diesem Moment gesetzt,
  abgerundet (ein Minimum darüber lässt manche Wechselrichter aus dem Netz laden) und nie unter den schon eingestellten Wert.
- **Battery: minimum SOC follows the charge back up (from feedback, switch at the battery, default off):** after a release the
  minimum SOC is not set back at once (e.g. 15 -> 30 % with the battery at 20 %, which makes a Victron ESS charge from the grid),
  but to the state of charge, rounded down, and raised with it until the old value is reached. Stops if the value is changed by
  someone else; the old value comes back at once in observe mode, when switched off or when the integration is unloaded.
  *Deutsch:* Akku: Mindest-Ladestand folgt dem Ladestand zurück (aus einer Rückmeldung, Schalter beim Akku, Standard aus): Nach
  einer Freigabe wird das Minimum nicht auf einmal zurückgestellt (z. B. 15 -> 30 % bei 20 % Ladestand, ein Victron ESS lädt dann
  aus dem Netz), sondern auf den Ladestand, abgerundet, und mit ihm angehoben, bis der alte Wert erreicht ist. Endet, wenn jemand
  anderer den Wert ändert; im Beobachtungsmodus, beim Ausschalten oder Entladen der Integration kommt der alte Wert sofort zurück.
- **Battery: recharge from a time (from feedback, optional):** if PV has not reached the old minimum by the set time, it is set
  back and the battery charges from the grid, slowly with an optional setting (e.g. maximum charge current 40 A) that is put back
  when the old value is reached.
  *Deutsch:* Akku: Nachladen ab einer Uhrzeit (aus einer Rückmeldung, optional): Hat die PV den alten Mindest-Ladestand bis zur
  eingestellten Uhrzeit nicht erreicht, wird er zurückgestellt und der Akku aus dem Netz nachgeladen, langsam mit einer optionalen
  Einstellung (z. B. maximaler Ladestrom 40 A), die zurückkommt, wenn der alte Wert erreicht ist.
- **Battery, step of the minimum SOC (from feedback):** new optional field *Step of the minimum SOC*. Some integrations report a
  coarse step (Victron ESS 5 %) although the battery takes every whole percent; with `1` the minimum follows 20, 21, 22 … instead of
  20, 25, 30. For any battery. *Deutsch:* Neues optionales Feld *Schrittweite Mindest-Ladestand*: Melden Integrationen einen groben
  Schritt (Victron ESS 5 %), obwohl der Akku jedes ganze Prozent annimmt, folgt das Minimum mit `1` in 1-%-Schritten. Für jeden Akku.
- **Battery, details for these three:** the minimum is always set in whole percent (a Victron takes no decimals). A device that
  reports a new value late is waited for up to two minutes before the value counts as changed by someone else.
  *Deutsch:* Akku, Details zu diesen drei: Das Minimum wird immer in ganzen Prozent gesetzt (ein Victron nimmt keine
  Nachkommastellen). Meldet ein Gerät einen neuen Wert verspätet, wartet der Wächter bis zu zwei Minuten, bevor der Wert als von
  jemand anderem geändert gilt.
- **Slow commands are no longer cut off (also in 0.14.4):** after 15 s without an answer Home Assistant cancelled the command, so a
  device that always needs longer (a car waking up, a wallbox through its cloud) never got one. Now the command goes on in the
  background, the log says "device answers slowly", and a later error is logged too.
  *Deutsch:* Langsame Befehle werden nicht mehr abgebrochen (auch in 0.14.4): Nach 15 s ohne Antwort brach Home Assistant den
  Befehl ab, ein Gerät, das immer länger braucht (Auto beim Aufwecken, Wallbox über die Cloud), bekam so nie einen. Jetzt läuft der
  Befehl im Hintergrund weiter, das Protokoll sagt „Gerät antwortet langsam“, ein späterer Fehler wird auch protokolliert.
- **Charge plan: a failed command is no longer sent every 20 s (from feedback):** after a failed pause the next try comes after
  5 minutes, after a failed resume after 1 minute. The log says what went wrong, e.g. "no answer within 15 s", instead of empty
  brackets; this applies to all error lines.
  *Deutsch:* Ladeplan: Ein fehlgeschlagener Befehl wird nicht mehr alle 20 s gesendet (aus einer Rückmeldung): Nach einer
  fehlgeschlagenen Pause kommt der nächste Versuch nach 5 Minuten, nach einer fehlgeschlagenen Freigabe nach 1 Minute. Das
  Protokoll sagt, was schiefging, z. B. „keine Antwort innerhalb von 15 s“, statt leerer Klammern; das gilt für alle Fehlerzeilen.
- **Vehicle: unused field removed (from feedback):** the vehicle dialog showed an unlabelled field "allow_entity" that the charge
  plan never used. A value already entered there is ignored as before.
  *Deutsch:* Fahrzeug: unbenutztes Feld entfernt (aus einer Rückmeldung): Der Fahrzeug-Dialog zeigte ein unbeschriftetes Feld
  „allow_entity“, das der Ladeplan nie benutzt hat. Ein dort schon eingetragener Wert wird wie bisher nicht beachtet.

- **Sharing, new text:** the weekly statistic now uses a random id that changes every month (the fixed id of older versions is
  deleted on the service once), plus how long the guard has been running as a rough class. With the text of 0.15 (the same
  confirmation as for the device check) also the peak of the last month with and without the guard and the interventions of the
  last 30 days, only as rough classes. The text names every purpose, also summaries passed on to research or partners, always
  from at least 10 installations. The service keeps the weekly data at most 60 days.
  *Deutsch:* Teilen mit neuem Text: Die Wochenstatistik hat jetzt eine zufällige Kennung, die jeden Monat wechselt (die feste
  Kennung früherer Versionen wird am Dienst einmal gelöscht), dazu grob, wie lange der Wächter schon läuft. Mit dem Text von 0.15
  (dieselbe Bestätigung wie für den Geräte-Check) auch die Spitze des letzten Monats mit und ohne Wächter und die Eingriffe der
  letzten 30 Tage, nur als grobe Klassen. Der Text nennt alle Zwecke, auch Zusammenfassungen für Forschung oder Partner, immer aus
  mindestens 10 Installationen. Der Dienst behält die Wochendaten höchstens 60 Tage.
- **Short consent text with the full list behind a link:** the question in the set-up and both questions under Repairs now say in a few
  lines what is sent, what for and what never, and link the complete list on the privacy page (section *What the integrations send,
  when and why*). A Yes also keeps the version of this data catalogue (version 1) locally; nothing new is sent in this version.
  *Deutsch:* Kurzer Einwilligungstext mit Link auf die vollständige Liste: Die Frage beim Einrichten und beide Fragen unter Reparaturen
  sagen jetzt in wenigen Zeilen, was gesendet wird, wofür und was nie, und verlinken die vollständige Liste auf der Datenschutzseite
  (Abschnitt *Was die Integrationen wann senden und warum*). Ein Ja merkt lokal auch die Fassung dieses Datenkatalogs (Fassung 1); in
  dieser Version wird nichts Neues gesendet.

- **Device check (only with *Share anonymous data*):** once a day the guard asks our service whether the connected devices still work
  as usual. Wallbox: charging power against set current and phases (drop in power, a missing phase, a slow trend); home battery:
  usable capacity from full swings of at least 40 points; switches, pumps, water heaters: power while running ("needs more than
  usual", "draws nothing although on"); heat pump: daily energy against outdoor temperature; water heater: daily energy against its
  own mean. The guard only measures; the thresholds and the judging live on the service, so they can improve without an update.
  The request carries "days ago" instead of dates, device numbers valid only within one request, no names, entity ids or id of the
  installation; the service answers and keeps only anonymous rows of finished days. Nothing is switched, the check only tells.
- **Comparable with the same devices of others (for later):** the anonymous rows also carry values that do not depend on the size
  of the house: a home battery's capacity in percent of its own base value, its rated capacity and age in half years; a heat
  pump's day against its own curve at the same outdoor temperature and the shape of that curve (0 against 10 deg C); a water
  heater's day against its own mean.
- **How it shows:** a sensor *Device check* (ok, hint, warn, learning, none, sharing off, confirm) with the result per device as an
  attribute, a card in the statistics view of the dashboard, a warning once under Repairs and, if *Notify on intervention* is on, as a
  notification.
- **New optional fields per device:** *Power of the battery* (home battery, needed for the capacity) and *Kind of device* (heat pump,
  water heater/heating rod, pump, other) for switches, settings, throttle and scripts. Manufacturer and model come from the device list
  of Home Assistant.
- **Shared before 0.15?** One quiet entry under Repairs asks to confirm the device check once (preset to keep sharing). Until then the
  weekly statistics go on as before and the device check sends nothing. Switching *Share anonymous data* on, or choosing it in the
  set-up, counts as the consent.

*Deutsch:* Geräte-Check einmal am Tag (nur mit *Anonyme Daten teilen*): Wallbox, Hausakku, schaltbare Geräte, Wärmepumpe und Boiler;
der Wächter misst nur, beurteilt wird auf unserem Dienst. Sensor, Karte, Reparatur-Meldung; neue Felder *Leistung des Akkus* und
*Art des Geräts*. Wer schon geteilt hat, bestätigt den Geräte-Check einmal unter Reparaturen; bis dahin sendet er nichts.
Für den späteren Vergleich mit gleichen Geräten zusätzlich Werte, die nicht von der Hausgröße abhängen (Akku in Prozent vom
Anfangswert, Nennkapazität, Alter; Wärmepumpe und Boiler gegen den eigenen üblichen Wert).

## 0.14.5 - 2026-11-17

Security fix.

- **The evcc password is no longer shown:** with an evcc loadpoint that has a password, the password was in the attribute
  `configuration` of the status sensor and in the downloaded diagnostics. It was never sent anywhere and never written to the
  database. Now settings with a password, token or secret are left out. If you shared a diagnostics file with an evcc password,
  change the password in evcc.

*Deutsch:* Sicherheitskorrektur: Bei einem evcc-Ladepunkt mit Passwort stand das Passwort im Attribut `configuration` des
Status-Sensors und in der heruntergeladenen Diagnose. Es wurde nie gesendet und nicht in die Datenbank geschrieben. Jetzt fehlen
Einstellungen mit Passwort, Token oder Geheimnis dort. Wer eine Diagnosedatei mit evcc-Passwort geteilt hat: Passwort in evcc ändern.

## 0.14.4 - 2026-11-15

Fix for devices that answer slowly, e.g. a car or wallbox through its cloud.

- **Slow commands are no longer cut off (from feedback):** the guard waited at most 15 s for a command and then Home Assistant
  cancelled it, so a device that always needs longer (a car that has to wake up, a wallbox through its cloud) never got a command:
  neither the lowering of the charging current nor the pause of the charge plan. Now the guard still waits at most 15 s, but the
  command goes on in the background; the log says "device answers slowly", and an error that comes later is logged too.
- **Charge plan:** a slow command counts as sent. A command that really failed is tried again after 5 minutes (pause) or 1 minute
  (resume) instead of every 20 s.
- **Log:** errors say what went wrong, e.g. "no answer within 15 s", instead of empty brackets.

*Deutsch:* Fix für Geräte, die langsam antworten, z. B. Auto oder Wallbox über die Cloud. Der Wächter wartete höchstens 15 s auf
einen Befehl, danach brach Home Assistant ihn ab, so bekam ein Gerät, das immer länger braucht, nie einen Befehl (weder das Senken
des Ladestroms noch die Pause des Ladeplans). Jetzt wartet er weiter höchstens 15 s, der Befehl läuft aber im Hintergrund weiter;
das Protokoll sagt „Gerät antwortet langsam“, ein späterer Fehler wird auch protokolliert. Ladeplan: ein langsamer Befehl gilt als
gesendet, ein wirklich fehlgeschlagener wird nach 5 Minuten (Pause) bzw. 1 Minute (Freigabe) erneut versucht statt alle 20 s.
Fehlertexte sagen, was schiefging, statt leerer Klammern.

## 0.14.3 - 2026-11-14

Small things: wallboxes with the charging current as a list, the car's target from a list, and the current grid import in the dashboard.

- **Grid import now (from feedback):** the dashboard shows the grid import at this moment as a tile right below the status, in the
  overview and in the view *Today*. Create the dashboard again to get it (developer tools > actions > *Create dashboard*).
- **Wallbox with a list of currents:** the field *Charging current setting* now also takes a `select`. The guard reads the amps from
  the entries and picks the matching one, never a higher one; it lowers and raises step by step as with a number. If the list starts above the
  minimum current you set (list from 8 A, minimum 6 A), its lowest entry counts as the minimum. Tested in the
  simulator and in a test Home Assistant with a list like the Anker SOLIX V1, not on the real device (reports welcome).
- **Target of the car from a list (from feedback):** the field *Target from a sensor* now also takes a `select`, e.g. the target
  charge of Fordpass (shown as "80%"). Values like "80", "80%" or "80.0" are read; "Unsupported" counts as no value, then the fixed
  target applies. Tested with such a list in a test Home Assistant, not with a real Ford (reports welcome).
- **FAQ:** questions users really asked, with short answers: [docs/FAQ.md](docs/FAQ.md), German [docs/HAEUFIGE_FRAGEN.md](docs/HAEUFIGE_FRAGEN.md).
  With two short videos: creating the dashboard, and adding a wallbox with a list.

*Deutsch:* Kleine Dinge. **Netzbezug jetzt (aus einer Rückmeldung):** Das Dashboard zeigt den aktuellen Netzbezug als Kachel
direkt unter dem Status, in der Übersicht und in der Ansicht *Heute*. Dafür das Dashboard neu erstellen. **Wallbox mit Auswahlliste**
(„6 A“, „8 A“ …, z. B. Anker SOLIX V1): Das Feld *Einstellung Ladestrom* nimmt jetzt auch eine solche Liste; der Wächter wählt den
passenden Eintrag, nie einen höheren, und drosselt stufenweise wie bei einer Zahl. Beginnt die Liste über dem
eingestellten Mindeststrom (Liste ab 8 A, Mindeststrom 6 A), gilt ihr kleinster Eintrag als Mindeststrom. Getestet im Simulator und in einem Test-Home-Assistant
mit einer Liste wie bei der Anker SOLIX V1, nicht am echten Gerät (Rückmeldungen willkommen). **Ziel des Autos aus einer Auswahlliste (aus einer Rückmeldung):** Das Feld *Ziel aus einem Sensor* nimmt jetzt auch eine Liste,
z. B. den Ziel-Ladestand von Fordpass („80%“); „Unsupported“ zählt als kein Wert, dann gilt das feste Ziel. Getestet mit so einer
Liste im Test-Home-Assistant, nicht mit einem echten Ford. Neu: **Häufige Fragen**
([docs/HAEUFIGE_FRAGEN.md](docs/HAEUFIGE_FRAGEN.md)) mit zwei kurzen Videos: Dashboard anlegen und Wallbox mit Liste hinzufügen.

## 0.14.2 - 2026-11-13

**From feedback:** "Switched to *Active*, the guard says it would lower the Wattpilot, but nothing happens." The cause: besides the
mode (*Observe only* / *Active*) every device has its own switch *Observe only*. With it on, the guard never touches that device,
also in the mode *Active*; it only writes to the log what it would have done. Two switches with nearly the same name - easy to miss.

- **New hint under Settings > Repairs:** with the mode *Active* and a device still on *Observe only*, the guard names the device.
  *Fix* switches *Observe only* off there with one click; *Ignore* keeps it, for a device you want to watch on purpose.
- **Clearer log line:** "... nothing was sent (Observe only is on at the device)".
- **Dashboard from the developer tools:** the response of *Create dashboard* is now the dashboard itself. Copy all of it and paste it
  into the raw configuration editor. Before, the response also held a `yaml:` part, and pasting all of it gave an error.
- The switch in the dashboard is called *Share anonymous data*, as the entity.

*Deutsch:* **Aus einer Rückmeldung:** „Auf *Aktiv* umgeschaltet, der Wächter sagt, er würde den Wattpilot drosseln, aber es passiert
nichts.“ Der Grund: Neben der Betriebsart (*Nur beobachten* / *Aktiv*) hat jedes Gerät einen eigenen Schalter *Nur beobachten*. Ist
er an, greift der Wächter bei diesem Gerät nie ein, auch nicht in der Betriebsart *Aktiv*; er schreibt nur ins Protokoll, was er tun
würde. **So beheben Sie es (auch ohne Update):** Einstellungen > Geräte & Dienste > Viertelstunden-Wächter > beim Gerät (z. B.
„Wallbox · … · nur beobachten“) die drei Punkte > *Neu konfigurieren* > *Nur beobachten* ausschalten > Absenden.
Neu in 0.14.2: Steht die Betriebsart auf *Aktiv* und ein Gerät noch auf *Nur beobachten*, erscheint unter Einstellungen > Reparaturen
ein Hinweis mit dem Gerätenamen; *Reparieren* schaltet *Nur beobachten* mit einem Klick aus. Die Protokollzeile sagt jetzt dazu „beim
Gerät ist ‚Nur beobachten‘ an“. **Dashboard:** Die Antwort von *Dashboard erstellen* in den Entwicklerwerkzeugen ist jetzt das
Dashboard selbst – alles kopieren und in den Rohkonfigurationseditor einfügen. Bisher stand darin zusätzlich ein Teil `yaml:`, und wer
alles eingefügt hat, bekam einen Fehler. Der Schalter im Dashboard heißt jetzt *Anonyme Daten teilen*.

## 0.14.1 - 2026-11-12

- **House forecast without the car for charge planners:** the sensor *expected peak in 24 h* gets the attribute `hours_house`
  (the house alone: no wallbox, no running charge, no car plan). `hours` stays as it is (the guard's own view with the expected charging).
  A charge planner such as Plugwhen must not count the car it plans as load, otherwise it finds "no room" every night.
- **First fill of the forecast without the wallboxes:** the hourly statistics of the grid import get the mean power of every wallbox
  (and evcc loadpoint) with a power sensor taken off, so the house model no longer learns the charging of the car as house load.
- **Rebuilt once:** a house model from an earlier version is filled again on the first start (statistics without the wallboxes, then
  the quarter hours measured here, wallbox taken off). Nothing to do.
- **Short README:** the README is down to the essentials; the full text is now the manual in `docs/MANUAL.md`.
- **Question about sharing anonymous data, said more precisely:** from 0.15 the device check is done by our service, once a day and
  only with *Share anonymous data*; without it there is no device check, everything else stays local. The text now lists what 0.15 will
  send for the check, and the preview no longer says "runs locally, no cloud".

*Deutsch:* Kurzes README, der volle Text steht jetzt als Handbuch in `docs/MANUAL.md`. Eigene Hausprognose ohne Auto (`hours_house`) für Lade-Planer wie Plugwhen; die Startbefüllung aus der Statistik zieht die
Wallboxen ab; das Hausmodell wird beim ersten Start einmal neu aufgebaut. Die Frage zur Datenfreigabe sagt jetzt genau, dass der
Geräte-Check ab 0.15 über unseren Dienst läuft und nur mit Datenfreigabe; die Vorschau sagt nicht mehr „läuft lokal, ohne Cloud“.

## 0.14.0 - 2026-11-12

- **Share anonymous data, voluntary (default off), one switch:** asked in the last step of the set-up (and once under Repairs after
  the update), with a small animated preview of the coming device check (served by the integration itself, nothing loaded from
  outside); afterwards the switch *Share anonymous data*. Today it sends the weekly usage statistics: a random id, versions, country and
  language, kinds of devices and the integrations their entities come from; never names, entity ids, measurements or passwords;
  switching off requests deletion. The consent already covers anonymous daily values of the devices (energy, highest power, running
  time, outdoor temperature, manufacturer and model; without date, time of day or any id), which a later version sends for the device
  check, so nobody has to be asked twice. **Feedback:** a text field and a button on the device, and the action `send_feedback`.
- **Service `correct_quarter`:** a quarter hour recorded wrong gets the value from the meter; the day's and the month's peak are
  worked out again from the recorded quarter hours (an older real peak outside the record is never removed) and a line goes to the log.
- **Fix: a reload or restart in the middle of a quarter hour could record a peak that never happened.** When it stops, the guard gives
  everything back (the wallbox to full power); when it started again it took the power of that moment for the whole quarter hour so
  far. Seen: 10.8 kW recorded as the month's peak, "limit cannot be kept" sent and the wallbox set to 6 A, while the meter counted
  8.4 kW. Now the running quarter hour is saved on stop and continued on start - exactly with the import counter (it kept counting
  while the guard was away), else the saved energy plus the gap. A quarter hour that really has to begin with a guess (first start,
  nothing saved) is still handled carefully, but it is not recorded as a peak, not learned, and sends no "limit cannot be kept".
- **A running charge is in the forecast:** a car that charges right now stays in the 24-hour forecast until its probable end (the
  energy missing up to the car's limit at the present power; two hours if state of charge or capacity are unknown). Before, an
  evening charge showed 0.4 kW in the forecast while the wallbox drew 8.6 kW, because the learned pattern had no charging there.
  Attribute `running_charge` (power, until). The forecast is never lowered by it.
- **An executed plan covers the car until the next need:** when the planner switches the wallbox by its plan and its look-ahead says
  that nothing has to be charged before a later day, the learned wallbox pattern does not count until then (before: only until the
  next departure). A plan that only recommends changes nothing, the car may then charge whenever it is plugged in.
- **Fix: one wallbox entered twice was counted twice.** A wallbox entered directly and, set to observe only, as an evcc loadpoint
  was added up (17 kW instead of 8.5 kW) for learning the house without the wallbox. An observed device with nearly the same power
  as a real wallbox now counts once.
- **Set-up with evcc, three gaps closed:** an evcc without a grid meter is still found for its loadpoints (before, the assistant offered
  no evcc loadpoint then); a loadpoint that is a heating device in evcc (heat pump, heating rod) is not offered and refused with a clear
  message; a password is tried when saving (evcc answers its state without a login, so a wrong password only showed at the first
  intervention).
- **Observe only says the real step for a wallbox or an evcc loadpoint:** the note named the whole lever ("lowered by 6.5 kW", down
  to the minimum) although only 2.0 kW were too much. Now it says what the guard would set: "limited from 16 A to 12 A (−2.0 kW)",
  the same arithmetic as for a real wallbox.
- **Set-up assistant:** adding the integration is now four short steps instead of one long page: grid import (a sensor and/or evcc,
  a local evcc is filled in), *is the sign right?* (current value and a check of the last nights), the limit (with the highest quarter
  hour of the last days as a hint), the devices that matter most (evcc loadpoint or wallbox) - then finish. Everything else stays on the
  integration page.
- **Turn the sign round** for the grid sensor (set-up and settings) and for the power sensor of every device: a meter that counts
  import as negative needs no template sensor any more. The set-up proposes it when the sensor was negative at night (no sun, so it
  must be import); a device dialog says so when a consumer shows nearly only negative values.
- **evcc loadpoint taken over:** the dialog lists evcc's loadpoints by name and takes name, minimum and maximum current and whether the
  charger can switch phases from evcc.

  *Deutsch:* Einrichtungsassistent in vier Schritten; „Vorzeichen umkehren“ für Netzbezug und Geräte, mit Erkennung aus der Nacht;
  evcc-Ladepunkt mit Name, Strömen und Phasen aus evcc übernommen.
- **An unplugged car is planned from the second hour on:** before, a car that was not plugged in was left out of the 24-hour forecast
  completely, although it is often plugged in later that day (expected peak 1 kW in the morning, 9 kW in the afternoon). Now the first hour
  is the house alone (the car cannot charge right now), after that the learned wallbox pattern counts. A full car stays out. Attribute
  `vehicle_included` says `after_1h` then.
- **Fix:** a reload of the guard (for example after a change in the settings) within five minutes after a quarter hour lost the
  last quarter hours of the CSV export and of the learned model; both are saved on unload now. Found by an installation test that failed once.
- **Shelly 3EM Pro confirmed:** a user set the guard up with a template sensor for the grid import of a real Shelly 3EM Pro and ran it
  for 24 h with 0.13.3 (issue 1). README and guide say so now.
- **Little to set with evcc:** an evcc on the same machine as Home Assistant (add-on) is found and its address suggested at set-up
  (only if it reports a grid meter) and for a new evcc loadpoint; a loadpoint takes address and password from the general settings.
  Suggested only, nothing is saved unless the form is saved with it; an evcc elsewhere on the network is entered as before.
  *Deutsch:* Ein evcc auf demselben Rechner wird bei der Einrichtung vorgeschlagen; ein evcc-Ladepunkt übernimmt Adresse und
  Passwort aus den allgemeinen Einstellungen.
- **A charge plan that nobody executes no longer lowers the forecast.** With a car planner chosen, the plan replaced the learned
  wallbox pattern until departure, also when the planner only recommends (Plugwhen in learn mode): "not needed" took the car out of
  the forecast although it charged when plugged in (expected peak 2.5 kW, real 9.1 kW). Now the plan says so (attribute
  `executed: false`), and the higher of the plan and the usual view counts; attribute `car_plan.executed`. A plan without the
  attribute counts as executed, as before.
  *Deutsch:* Ein Ladeplan, den niemand ausführt (Lernmodus), senkt die Prognose nicht mehr; es zählt der höhere Wert aus Plan und
  gelerntem Wallbox-Muster.
- **evcc loadpoint** (new device type, experimental): a wallbox that evcc controls. The guard sets the loadpoint's maximum current
  (a ceiling, evcc keeps regulating below it), works with the current evcc offers right now and gives back the original ceiling,
  also after a restart. Charging is never stopped, evcc's mode is not touched. Only the address of evcc is needed (password if evcc
  asks for one); the connection and the loadpoint are checked when saving. Tested against a demo evcc 0.319.0, not on hardware.
  *Deutsch:* neuer Gerätetyp evcc-Ladepunkt (experimentell): der Wächter setzt die Obergrenze des Ladestroms in evcc und gibt die
  ursprüngliche zurück.
- **Grid import from evcc** (optional, general settings): the entered sensor always wins; evcc is used without a sensor, or as a
  reserve (switch, default on) while the sensor has no usable value. Never averaged; a clear difference of the grid import (over 0.3 kW and 15 % for
  two minutes; export counts as 0 on both sides) is noted once in the log. Attributes `grid_source`, `grid_evcc_kw`, `sources_differ` on the status sensor.
  The grid import sensor is now optional when evcc is entered. *Deutsch:* Netzbezug aus evcc, der eigene Sensor gilt zuerst,
  evcc als Reserve, nie gemittelt, Abweichungen werden gemeldet.
- **Card Sources compared** in the generated dashboard, only with an evcc address: your sensor and evcc as bars, which one counts,
  warnings. *Deutsch:* Karte Quellen im Vergleich, nur mit evcc.
- **Observe only per device** (switch in every device): the guard writes what it would do with the device, sends nothing and does not
  count it as a lever. *Deutsch:* Nur beobachten je Gerät.
- **Warning for a wallbox entered twice:** a Wallbox device and an evcc loadpoint charging with nearly the same power for two minutes are
  noted once in the log (attribute `wallbox_twice`). *Deutsch:* Warnung, wenn eine Wallbox doppelt eingetragen scheint.
- Installation tests: new `tests/install/itest_evcc.py` (with a demo evcc); `itest.py` no longer runs itself when imported;
  the simulated grid sensor changes every minute so that it never counts as stale.

- **Weather correction of the load forecast** (switch, default on; needs a weather entity or an outdoor temperature sensor in
  the general settings, otherwise nothing changes): samples remember the outdoor temperature, two slopes (heating below
  15 C, cooling above 22 C, never negative, at least 14 days) are fitted from whole days, and the forecast moves each
  sample to the expected temperature. Temperature history of the sensor is read once. Attribute `weather` on the forecast
  sensor. Also used by *Throttle ahead* and the charge plan. *Deutsch:* Wetterkorrektur der Lastprognose (Heizen im Winter,
  Klimaanlage im Sommer), Schalter standardmäßig an, wirkt nur mit Wetter-Entität oder Außentemperatur-Sensor.
- **Charge plan of a car planner as an optional input** (general settings): you choose the car planner (for example Plugwhen) and the
  guard finds the charge plans of all its vehicles by itself; other sensors can be named by hand. Until the departure the forecast is
  the house plus the planned car load instead of the learned wallbox pattern. Without a plan nothing changes. Attribute `car_plan`
  on the forecast sensor. Tested with both integrations in one Home Assistant.
- **Dashboard with a car planner:** when a car planner is chosen in the general settings, *Create dashboard* shows the
  planner's charge plan (per vehicle: plan sensor, *Ready for departure* if the planner has one, windows with energy, highest
  power and share from the sun) instead of the guard's own plan, plus the line *Car plan in the forecast* (connected, windows,
  until when). **Either the planner or the guard:** with a car planner the guard's own plan and its switches are not on the dashboard
  at all (one plan instead of two that disagree; they stay on the device page). Without a planner the dashboard is unchanged. Planners are found by unique id (charge plan and readiness sensors of the chosen entry) or
  taken from *Other charge plan sensors*; nothing of the planner is imported. New documentation section *The guard and a car
  planner together* (roles, last word stays with the guard, one plan instead of two). *Deutsch:* Mit gewähltem Auto-Planer zeigt
  das Dashboard dessen Ladeplan statt des eigenen, mit Zeile "Auto-Plan in der Prognose"; neuer Abschnitt "Wächter und
  Auto-Planer zusammen". Ohne Planer bleibt alles wie bisher.
- **Weather card says only what it knows:** until the correction can say something (fewer than 14 whole days with temperature, or a
  slope of zero) the card is one line, *Weather correction: still learning, 3 of 14 days with temperature*; the numbers (heating,
  cooling, fit in kW per kelvin) appear once it is active. *Deutsch:* Wetterkarte zeigt nur "lernt noch", bis sie etwas aussagen kann.
- **Dashboard cleaned up, graphics first** (user feedback): fewer cards; settings and features stay. Left out: the explanation text,
  the table of devices and priorities, intermediate tiles (allowed now, quarter hour so far, last quarter hour, without the guard,
  relief now), the tables of daily peaks, months and interventions (the charts show them), the 3-day statistics graph. The explanation
  of the day only shows while the AI explainer is on. Titled cards have no header toggle (it flipped all switches at once).
- Documentation: HACS is the built-in **Marketplace** since Home Assistant 2026.11; installation texts and tables say so
  (catalog, `hacs.json` and the validation keep their names). *Deutsch:* HACS heißt seit 2026.11 Marketplace.
- **Maximum age of the grid reading** (setting, default 120 s, 0 = off): a reading that was not written for longer counts as
  missing (no interventions, everything given back after 90 s, status *no data*). Protects against sensors that only update every
  few minutes. Attributes `grid_age_s` and `grid_stale` on the status sensor. *Deutsch:* Höchstalter des Netzbezug-Messwerts.
- Dashboard (view *Statistics and forecast*): new card *Weather correction* with the switch and what is learned (temperature, hours of forecast, days, slopes, fit).
- Roadmap (documentation only): a smarter house forecast (weather, temperature, solar forecast) is noted as planned.
- Documentation only: README status and installation text updated (now in the HACS default list), new section *Support and
  feedback*, issue template *Bug report*, outdated dashboard-URL notes removed from README and guide.

## 0.13.3 - 2026-11-08

- **Fix (issue 1):** grid power, grid energy and the power sensor of a device can be **any sensor**, also a template sensor with the unit
  `W` but without `device_class: power` (for example one built from the three phases of a Shelly 3EM Pro). Before, such sensors were missing
  from the list. Instead of the device class the dialog now checks the **unit** when saving (W, kW, MW for power; Wh, kWh, MWh for energy)
  and says what to add if it is missing. Covered by the installation test with an equivalent simulated sensor; not tested with a real Shelly
  device here.

Deutsch: Netzbezug, Bezugszähler und die Leistungssensoren der Geräte können **jeder Sensor** sein, auch ein Template-Sensor mit der Einheit W
ohne Geräteklasse (z. B. aus den drei Phasen eines Shelly 3EM Pro). Statt der Geräteklasse prüft der Dialog beim Speichern die Einheit.

## 0.13.2 - 2026-11-03

- **Security (review by the HACS team):** the service `create_dashboard` no longer writes into dashboards. It only builds the
  dashboard and returns it as YAML (response key `yaml`, also as a notification) to paste into the raw configuration editor of a
  new dashboard. Before, it could replace all views of any storage dashboard, including ones the integration never created.
  The `dashboard` field is gone.
- All services (`create_dashboard`, `import_history`, `send_week_report`, `export_csv`, `explain_today`) are now registered as
  administrator services: a non-admin user can no longer call them; automations and scripts are not affected.
- The response of `create_dashboard` also contains the dashboard as `config` (the same content as the YAML).
- README and guide: installation leads with searching for the integration in HACS; adding a custom repository is the fallback
  until it is in the default list. The dashboard section explains how to paste the YAML.

Deutsch: `create_dashboard` schreibt nicht mehr in bestehende Dashboards, sondern liefert nur das YAML (auch als Meldung).
Alle Dienste dürfen nur noch Administratoren aufrufen (Automationen und Skripte nicht betroffen).

## 0.13.1 - 2026-10-28

- Dashboard: the explanation of the day now shows its date. An older explanation is labelled "Explanation of 27.10."
  with the hint that today's follows at 21:00, so it can no longer pass for today's. The fixed sentence on days without
  interventions names the day ("On 27.10. the guard did not need to intervene"). An error (for example no AI task chosen) is shown on the card.

## 0.13.0 - 2026-10-27

- **House and car apart:** with a wallbox the forecast learns the house and the wallbox separately; a full or unplugged
  car is left out of the forecast, the risk windows, *Throttle ahead* and *Battery reserve*. The charge plan no longer
  counts the car twice.
- **Battery reserve before a peak** (switch, default off): holds the battery with a configurable setting before a
  forecast risk window and puts the previous value back afterwards.
- **CSV export** (service `export_csv`): quarter-hour load profile (120 days) or daily peaks (400 days), standard or
  German Excel format, written to `config/viertelstunden_waechter/export/`.
- **AI explainer** (switch, default off, off after restart): daily explanation of the interventions via a Home
  Assistant AI task entity, sensor *Explanation of the day*, service `explain_today`; at most 4 AI calls per day.
- **Dashboard view *Today*** for the phone: status, forecast bar against the target, mode switch, peaks, the quarter
  hours of today, the latest log lines and the explanation of the day (one column, standard cards only).
- Charts of quarter hours and daily peaks: every bar is at least 2 pixels high, so a quiet day does not look empty.
- **English log lines and messages:** the guard's own texts follow the Home Assistant language (German or English).

*Deutsch:* Haus und Auto in der Prognose getrennt (volles oder nicht angestecktes Auto zählt nicht), Akku-Reserve vor einer
Spitze (Standard aus), CSV-Export, KI-Erklärer (Standard aus); Protokoll und Meldungen auch auf Englisch; neue Dashboard-Ansicht *Heute* fürs Handy.

## 0.12.1 - 2026-10-25

- Dashboard: the tile *Next risk* showed "Unknown" when no risk window is expected. It is now a text card: "none in the
  next 24 hours", or day, time window and expected peak (the sensor itself is unchanged).

## 0.12.0 - 2026-10-25

- **Throttle ahead by the forecast** (switch, default off): in a forecast risk quarter hour the guard keeps a reserve
  free and lowers the wallbox current and throttles early; it never switches a device off and never switches to 1 phase
  because of a forecast.
- Message on intervention lists every step of the first intervention and sends a summary when everything is given back.
- hassfest fixes: `energy` in `after_dependencies`, no braces in service texts, sorted manifest keys. `hacs.json`
  requires Home Assistant 2026.3.0.
- Installation test in Docker (`tests/install`).

*Deutsch:* Vorausschauend drosseln nach Prognose (Schalter, Standard aus); Meldung bei Eingriff mit allen Schritten und
Zusammenfassung; hassfest-Korrekturen; Installationstest.

## 0.11.0 / 0.11.1

- **Confirmation of commands:** every real intervention is read back after about 60 seconds; repeated once, then
  reported, and the device is left alone for 10 minutes so the next lever is used.
- Early warning (switch, default off), weekly report (switch, Monday 07:00, sensor and service `send_week_report`).

*Deutsch:* Rückmeldung nach jedem Befehl, Vorwarnung (Standard aus), Wochenbericht.

## 0.10.x

- Service `import_history`, `peaks_by_day` (400 days), large attributes are not stored in the database.
- Statistics view with SVG charts (forecast, weekly profile, daily peaks, months); colour scale per panel.

## 0.9.x

- **Charge plan for the car** (solar forecast of the Energy dashboard optional, executing it is a switch, default off).
- Nothing installation-specific in the code: mains voltage, charging efficiency and currency come from the
  Home Assistant configuration.

## 0.8.0

- Ready-made dashboard from the integration (service `create_dashboard`), overview and statistics view.

## 0.7.0

- Weekly profile, month overview and interventions per day as attributes.

## 0.6.0

- Heat pumps: device types *Throttle power* and *Change settings*, comfort guard, minimum duration, pause after
  taking back. Compatibility lists.

## 0.5.0

- Device type *Battery* (release by settings and values, minimum state of charge, restore).

## 0.4.x

- Load forecast (typical import per weekday and quarter hour, risk windows).

## 0.3.0

- Cost and savings (prices configurable), "use peak already reached", message on intervention; every feature switchable,
  default on.

## 0.2.0

- Devices as config subentries (add, reconfigure, delete on the integration page); migration from 0.1.

## 0.1

- Decision logic (quarter-hour budget), Home Assistant integration with set-up dialog, observe mode, tests.
