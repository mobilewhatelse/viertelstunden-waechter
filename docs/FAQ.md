# FAQ (technical)

Questions users really asked, with a short answer. More in the [manual](MANUAL.md).
*Deutsch: [HAEUFIGE_FRAGEN.md](HAEUFIGE_FRAGEN.md)*

## Setting up

**Do I need solar panels?**
No. The guard only needs the grid import. Only the charge plan uses solar, and there it is optional.

**Which sensors do I need?**
1. **Grid import power** (required): in W or kW, with a new value every few seconds. A sensor that goes negative while exporting
   works as well.
2. **Grid import energy counter** (recommended): in Wh or kWh, counts only the import and keeps rising. It keeps the quarter hour
   right after a restart.

**I have no meter of my own, only the grid operator's smart meter.**
Two ways, see [manual, section 1](MANUAL.md):
- A meter in the distribution board, for example a Shelly with current clamps. The easiest start.
- The customer interface of the smart meter with a reading head. The grid operator hands out the key on request.

The grid operator's web portal is not enough: its values arrive the next day.

**Are values every 15 minutes or every hour enough?**
Not for controlling. The guard has to see the *running* quarter hour. A value older than 2 minutes counts as missing: the guard
does not act and shows *no data*. It still shows peaks and costs afterwards.

**My template sensor (e.g. from a Shelly 3EM Pro) is missing from the list.**
Since 0.13.3 any sensor can be chosen. The dialog checks the **unit** (W/kW or Wh/kWh), not the device class.

**How do I set up a battery with an adjustable minimum charge (from 0.15)?**
This works for any battery whose lower limit in percent can be set in Home Assistant (minimum SOC, discharge limit, reserve).
Example with a Victron: normally the minimum SOC is 30 %; to catch a peak the battery may deliver down to 15 %. At the device
*Battery*:

| Field | Entry |
|---|---|
| State of charge | the battery's SOC sensor |
| Setting that releases the battery / value | the setting *ESS minimum SOC* / `15` |
| Put the previous values back | on |
| Minimum SOC follows the charge back up | on: after the peak the minimum does not jump to 30 % but follows the charge in the steps of the setting (Victron 5 %: 20, 25, 30), otherwise the Victron charges from the grid at once |
| Step of the minimum SOC | optional, e.g. `1`: then 20, 21, 22 … if your battery takes every whole percent (try once by hand) |
| Recharge from | optional, e.g. 22:00: if PV has not reached 30 % by then, the battery charges from the grid |
| Setting while recharging / value | optional, e.g. *ESS maximum charge current* / `40`: so it charges slowly; the old value comes back afterwards |
| Setting that keeps the charge / value | optional for the battery reserve before a peak: *ESS minimum SOC* / `soc` (stays at the current charge) |

Your own peak-shaving automations (lower the minimum SOC at a peak, set it back afterwards, recharge in the evening) are then
no longer needed: **disable** them (do not delete), otherwise two of them set the same values. The guard's mode must be *Active*,
and *Observe only* must be off at the battery. The first time, check in the log that everything runs as expected.

More in the [manual](MANUAL.md), section *Battery reserve before a peak*.

**Fronius: lower the discharge limit (minimum reserve) at a peak, set it back afterwards and recharge in the evening?** (described from 0.16.2)
This works without a script of your own with the device **Battery** (not *Change a setting*: that knows neither the state of
charge nor the step-wise return). Example: normally 20 %, down to 10 % at a peak.

| Field | Entry |
|---|---|
| State of charge | the battery's SOC sensor |
| Minimum state of charge | e.g. `12`: below it the guard does not release the battery |
| Setting that releases the battery / value | the setting *Minimum reserve* / `10` |
| Expected relief | clearly below *limit − margin*, as much as the battery surely delivers |
| Maximum duration | 15 to 30 min |
| Restore previous values | on |
| Minimum SOC follows the charge back up | on: otherwise the reserve jumps to 20 % and the inverter charges from the grid at once; that charging counts as load in the same quarter hour |
| Recharge from / setting while recharging | optional, e.g. 22:00 and a charge power setting, if there is one |

Whether the Fronius charges from the grid below the reserve is decided by the inverter (setting *grid charging allowed*). Not tested
on a real system yet: please watch it with *Observe only* first and send feedback. Fronius over Modbus is sometimes briefly not
reachable; from 0.16.2 the guard does a failed restore later (see *What happens when putting a setting back fails?*).

## In operation

**Mode *Active*, the log says "would lower", but nothing happens.**
Every device has its own switch *Observe only* as well. With it on, the guard never acts on that device.
Since 0.14.2 a hint appears under **Settings > Repairs**, and *Fix* switches it off with one click.
Without the update: at the device, three dots > *Reconfigure* > switch *Observe only* off.

**I set the limit to 4 kW, but the guard does not step in at 7 kW.**
Check the switch **Use peak already reached as limit** (on by default). If the highest quarter hour of the month is already above your limit,
that peak applies instead of the limit for the rest of the month, because quarter hours below it cost nothing extra. With a reached peak of
9.7 kW the guard regulates against 9.7 kW, and 7 kW is no reason to step in. From 0.16.0 the dashboard shows the *Effective limit* under the settings, with one sentence why it is higher;
the status sensor has `effective_limit_kw` and `limit_note` for it, the log says "limit 9.7 kW". If you want to stay below the set limit regardless of cost, switch *Use peak already reached as limit* off; this month
that no longer saves money, because the peak is already paid for.
More points: a wallbox is only lowered to its minimum current and (without the beta switch *May be paused as the last measure*) never stopped (3-phase at 6 A about 4.1 kW, 1-phase about 1.4 kW, 2-phase
about 2.8 kW). A battery needs an entered release setting to help. And with *Observe only* at the device it only logs (see the question before).

**The quarter-hour forecast shows 10.96 kW, but I did not use that much in the last 24 hours.**
That value is not a forecast of the past. It is the average of the *running* quarter hour if the power stays as it is now: (energy so far + current power x time left) / 0.25 h. A short high load, for example an oven, a kettle or a car that has just started charging, makes it jump for a moment and it falls back when the load stops. Only the average of the whole quarter hour is billed, and that is what the guard watches. What the house usually needs is shown by *Typical import now (forecast)*, and the highest expected quarter hour of the next 24 hours by *Expected peak in 24 h (forecast)* and the graphic *The next 24 hours* on the tab *Today*.

**The charge plan starts and pauses, but does not set the charging current.**
Right, it does not do that yet: inside a planned window the car charges with what the wallbox is set to. Only the guard lowers
the current, and only when a peak threatens. The guard's charge plan is a simple planner and gets no new features. When and how
fast the car charges is planned by [Plugwhen](https://github.com/mobilewhatelse/plugwhen); setting the current is planned there.

**Can it control my Wattpilot?**
Yes, through the integration `wattpilot-HA` (charging current and phases). Tested on real hardware.
Other wallboxes: see [compatibility](COMPATIBILITY.md).

**My wallbox only knows the charging current as a service, e.g. KEBA P20/P30 with `keba.set_current`. Can the guard control it directly, without evcc?** (from 0.16.2, experimental)
Yes, with the device type *Wallbox controlled by services*. The services of the `keba` integration are the defaults. This is **not tested on
hardware**. If evcc controls the wallbox today, keep evcc as a fall-back, but never two
controls at the same time: try it with *Observe only* first, and for a short test in mode *Active* switch the loadpoint in evcc *Off* or to
a fixed current. Never enter the wallbox twice. With KEBA leave the sensor *Set charging current* **empty** for now: whether it shows the
current the integration sends is not checked and not confirmed (from 0.16.3 the guard judges it only once it has shown a command of the
guard). Without it the guard sees a refused command only in the power, and at a release it gives the maximum current back: enter the value
the box normally has there. If Plugwhen controls the same KEBA too, use `keba.disable`/`keba.enable` there to stop instead of "0 A as
stop" (not checked). Details and what is not checked yet:
[manual](MANUAL.md#wallbox-controlled-by-services-since-0162-experimental). The question *Which wallbox?* (KEBA or Other) is only for
troubleshooting and the statistics: with *Share anonymous data* and the text of 0.15 only the class goes along, never the names of the
services, and nobody is asked again because of it. KEBA is a trademark of KEBA AG, no affiliation.

**My wallbox has the charging current as a list ("6 A", "8 A" …), e.g. Anker SOLIX V1.**
Since 0.14.3 the field *Charging current setting* takes such a list. The guard picks the matching entry, never a higher one, and
lowers step by step. Up to 0.14.2: add it as *device with settings*, value `6 A` (exactly as in the list), *Put the previous
values back* on. Then it lowers to 6 A in one step.

Video (40 s, test system, wallbox simulated; [as MP4](videos/wallbox_with_list_en.mp4)):

![Add a wallbox with a list](videos/wallbox_with_list_en.gif)

**How do I add my battery when I already have my own min-SOC logic (e.g. Victron)?**
**From 0.15 you usually do not need your own script:** For a min-SOC in percent (Victron ESS and similar) there is *Minimum SOC follows the charge back up* (the min-SOC is set to the current charge level after the peak and follows it up to the old value), *Recharge from* and
*Setting that keeps the charge* with the value `soc`; see the question "How do I set up a battery with an adjustable minimum charge (from 0.15)?"
above. **Use that way first.** The example below with your own script is for batteries where that does not fit (no percent min-SOC, special logic of
your own). Doing both is double work; if in doubt, use the built-in one and leave the script out. **Important:** *Minimum SOC follows the charge back up* and
*Recharge from* only work **with *Put the previous values back* switched on**. If it is off (as it must be for the way with your own script), both do
nothing and only the script runs. Together with the script, the following can also stop if the script sets a different value than the guard
("changed by someone else").
A tried example from Markus (Victron, keeping peaks below 4 kW; the min-SOC is normally high, the battery is only released for peaks, afterwards
the min-SOC is frozen at the current charge level; in his case *Expected relief* 2500 W, *Maximum duration* 15 minutes, many thanks for the example):
1. **Create a script** (*Settings > Automations & scenes > Scripts*, three dots > *Edit in YAML*). Replace the two entities with yours (min-SOC number
   and charge-level sensor), and write the prefix `number.` or `sensor.` only **once**:
   ```yaml
   alias: Freeze min SOC at the current charge level
   sequence:
     - action: number.set_value
       target:
         entity_id: number.victron_settings_ess_batterylife_minimumsoc
       data:
         value: "{{ states('sensor.victron_system_battery_soc') | float(0) | round(0) }}"
   ```
   Test it once with *Run*: the min-SOC entity must jump to the current charge level. The value must lie within the entity's allowed range.
2. **Device *Battery* in the guard:** *State of charge* = your sensor; *Minimum state of charge* e.g. 15 %; *Setting that releases the battery* = the min-SOC
   entity, *Value for "released"* = the low min-SOC (e.g. `15`); *Put the previous values back* **off**; *Script after taking back* = the script from
   step 1. Switch your own trigger automation off, or two controllers act at once.
3. **Understand taking back:** The guard takes the battery back (and then runs the script) only when (a) the *minimum duration* is over (default 5
   minutes) **and** (b) the headroom is larger than the *Expected relief*. The headroom can be at most **limit minus safety margin** (4.0 − 0.3 = 3.7
   kW). If the *Expected relief* is above that (e.g. 4000 W), the condition is **never** met, and the battery stays released until the state of charge
   falls below the minimum. So enter a value **clearly below** the limit that fits your usual house load (e.g. 2500 W), and in addition a **maximum
   duration** (e.g. 15 to 30 minutes) as a safety net.
4. **Victron prerequisites:** In the ESS mode *Keep batteries charged* the min-SOC is ignored, so the battery does not help. And the guard only steps
   in once the effective limit is reached (see the question about the switch *Use peak already reached as limit*).

**My battery needs more than two settings to release it (e.g. Marstek Venus E: mode, timer, power). (from 0.16.2)**
Use the field *Script at release* of the device *Battery*: the guard starts that script when it releases the battery, in addition to the
two settings or alone. A second script under *Script after taking back* sets everything back. The guard **passes no variables** to the
scripts, it only starts them, so write the values into the scripts themselves. Not tested on a real Marstek yet; the entity names
below are examples and differ by integration (look them up under *Settings > Devices*), and test each script once with *Run*.
1. **Script that releases** (*Settings > Automations & scenes > Scripts*, three dots > *Edit in YAML*):
   ```yaml
   alias: Marstek release for the guard
   sequence:
     - action: select.select_option          # 1. mode that lets you set the power yourself
       target:
         entity_id: select.marstek_venus_e_work_mode
       data:
         option: manual
     - action: switch.turn_on                # 2. activate the timer / time period
       target:
         entity_id: switch.marstek_venus_e_time_period_1
     - action: number.set_value              # 3. discharge power
       target:
         entity_id: number.marstek_venus_e_discharge_power
       data:
         value: 2500
   ```
2. **Script that sets back** (the mode of before, timer off):
   ```yaml
   alias: Marstek back to normal for the guard
   sequence:
     - action: switch.turn_off
       target:
         entity_id: switch.marstek_venus_e_time_period_1
     - action: select.select_option
       target:
         entity_id: select.marstek_venus_e_work_mode
       data:
         option: anti_feed
   ```
3. **Device *Battery* in the guard:** *State of charge* and *Minimum state of charge* as usual; *Setting that releases the battery* and
   the second setting **empty**; *Script at release* = script 1; *Script after taking back* = script 2 (required when no setting is
   chosen, so a release has an end); *Expected relief* about the discharge power (here 2500 W); a *Maximum duration* (e.g. 30 min) as
   a safety net. Try it in observe mode first: the log then only says what the guard would do and starts nothing.
4. **What the log says:** "Marstek: battery released (...)" and "Marstek: script at release started (script....)". If the script is not
   there or cannot be started, "... not started (...), battery not released, next try in 10 min at the earliest": no setting was
   changed. The guard only starts the script; an error *in* one of its steps (e.g. a Marstek entity briefly not reachable) does not
   reach the guard, the release then counts as done: look at the Home Assistant log and the script's trace (*Scripts*, three dots >
   *Traces*). If script 2 cannot be started when the guard takes the battery back, it is started as soon as it can be (also after a
   restart), as long as the device stays set up that way; if you delete the device or remove *Script at release* meanwhile, a log
   line asks you to set the battery back by hand.
5. **Write both scripts so they may run at any time.** Script 2 done later may run hours after the release (up to 24 hours) and
   then overwrites a mode you set by hand meanwhile. Script 1 is not stopped when the guard takes the battery back: with waiting
   times (`delay`) it could still write after script 2, so keep it short as in the example, or let it check the state itself.

**Typical mistakes when setting up a battery (from real cases).**
- **Entity in the wrong field:** *Setting while recharging* takes the **charge current of the battery** (e.g. with Victron "Ess maxchargecurrent"),
  **not** the charge current of a wallbox (e.g. "Maxcurrent" of the evcharger). Otherwise the guard changes the wallbox current at the *Recharge from*
  time. Check for every entity that it really belongs to the battery; the prefix before the dot (`number.`, `sensor.`) and the device shown below it
  tell you.
- **Value outside the allowed range:** If the entity has a range of, say, 0 to 20, it cannot take `40`. The range is shown in the entity's developer
  tools dialog and in the error report.
- **Recharging not needed:** For the "freeze the min-SOC" flow (see above), leave *Recharge from*, *Setting while recharging* and *Value while
  recharging* **empty** (clear them with the X). Recharging is only meant for batteries that should charge from the grid in the evening.
- **Entity entered twice:** When pasting into YAML, write the prefix (`number.`, `sensor.`) only once; a leftover bracket or line at the end turns the
  editor red.
- **Sensor ending in `_2`:** If there are two charge-level sensors (e.g. from two Victron integrations), check which one is current.
- **Built-in way and your own script at once:** If you use *Minimum SOC follows the charge back up* (with *Put the previous values back* **on**), leave
  *Script after taking back* **empty**. Otherwise the script runs after the guard and can break the following if it sets a different value. If you use
  the script instead, switch *Put the previous values back*, *follows back* and *Recharge* off.
- **Recharging does not happen "every evening at 8 pm":** It belongs to the following after a **real release**. Only after the guard has released the
  battery for a peak and taken it back is it recharged up to the **old value**, from the time *Recharge from* and up to 12 hours after it. Without a
  release before, nothing happens at that time. The **old value is the one that was in the min-SOC entity when the release began**: if your own script
  had set the min-SOC to the charge level before (e.g. 21), 21 is the old value, and there is nothing to recharge to 30 %. Set the min-SOC by hand once to
  your normal value (e.g. 30) before the release comes. If the integration is reloaded in the middle of a release (e.g. when you change settings),
  everything is given back at once and the following does not start. The bug report's *History* shows "... released (..., charge 30 %)" and "All
  released: integration ended".
- **Recharging counts as load:** If the battery recharges from the grid in the evening (e.g. 40 A at about 52 V, roughly 2 kW), that shows up as grid
  import and counts for the limit. For a safe limit choose a smaller value (e.g. 20 A) or a later time.
- **Leftover values in unused fields:** A *Value that keeps the charge* without a chosen *Setting that keeps the charge* is not used (best delete it); for
  "stays at the current charge level" enter `soc` there, and the switch *Battery reserve before a peak* is needed.
- **Battery power** (optional) is for the device check (how much the battery stores) and, from 0.16.3 with *Recharge from*, to learn the
  charging power of the recharge (only the part from the grid, expires after 24 hours) and to see that the battery still charges (at least 50 W).
- **Battery swings, recharges at once** (release, take-back, recharge from the grid right away, a new release every 10-20 minutes): up to 0.16.2
  the recharge started in the same cycle as the take-back, without looking at the room. From 0.16.3 it waits for the next quarter hour and for room
  for the expected charging power plus 0.2 kW. Enter at least the charging power of the recharge in *Expected relief* (e.g. 40 A at about 52 V,
  roughly 2000 W) or choose *Power of the battery*; then it does not swing even the first time. Effect: with little room and no PV the battery is
  recharged from the grid later or not at all. Exception: while the guard is not needed (*Only needed while* off or a pause) no room is asked for.
  A release during the recharge without *Power of the battery* raises the expected charging power by at most 0.5 kW (expires after 24 hours);
  a recharge of another battery that has just started counts as load for 2 minutes.
- **Battery does not charge up to the target, the recharge current stays reduced** (e.g. 37 % with an old minimum SOC of 40 %, the *Setting while
  recharging* stays at its small value): some batteries (e.g. a Victron ESS) do not charge for a difference that small because of their own
  hysteresis. Up to 0.16.2 the guard then waited for the old value without end. From 0.16.3 the recharge counts as done when the state of charge is
  at most 3 percentage points below and has not charged for 10 minutes (charged: a new highest value, or *Power of the battery* at least 50 W;
  without that sensor and after a rise seen up to 30 minutes, so a slow charge does not end too early): the setting comes back, the minimum SOC
  goes down to the state of charge and follows it back up (no second recharge that night), the log says
  "recharge ended, state of charge … is close enough to …, minimum state of charge now …". If the state of charge is further below, the guard keeps recharging (then the battery
  does not charge for another reason, e.g. a charge current too small or the battery blocked).
- **The limit does not take effect:** Check *Use peak already reached as limit* (see the question about it): if the month peak is above your limit, the guard
  works with that.

**How do I check that the battery setup works (test procedure and reading the bug report)?**
1. **Set up first:** min-SOC at its **normal value** (e.g. 30), *Put the previous values back* on, *Minimum SOC follows the charge back up* on, *Recharge from*
   (e.g. 20:00) with the **charge-current entity of the battery** (Victron "Ess maxchargecurrent") and a value within its allowed range, *Script after taking
   back* empty. Afterwards **change nothing in the guard's settings**: every change reloads the integration and gives back a running release at once (in the
   history: "All released: integration ended").
2. **Trigger a release:** wait for a real peak, or set the limit very low for a moment (e.g. 0.5 kW) until the log says "... released (... too much, charge
   30 %)", then **put the limit back**.
3. **Expected lines in the history:** release, taking back, then "Minimum SOC follows ..." (the min-SOC sits at the charge level and rises step by step up to the
   old value) and from the time *Recharge from* (up to 12 hours after it) "Recharging ...": the min-SOC goes to the old value, the charge-current entity to the
   entered value, at the end both are put back. Without a release before, nothing happens at that time.
4. **Read the bug report:** dashboard, button *Send bug report* (no names and addresses). Important are `werte.limit_kw` (the effective limit), per device
   `eingriff_aktiv` and `nur_beobachten`, and the lines under *Verlauf* (history, newest first, with "x hours ago"). Typical lines: "Wallbox 16 A -> 8 A"
   (lowered), "... released (...)" (battery released), "... back to 16 A" / "... as before" (given back), "All released: integration ended" (reload, e.g.
   after changes), "Observe only: ... would ..." (*Observe only* is on at the device).
5. **Check ranges:** the value while recharging must lie within the entity's allowed range (Victron "Ess maxchargecurrent": e.g. −100 to 100 in steps of 10; the
   Maxcurrent entity of a wallbox has another range and does not belong there).

**Can it put the heat pump on "standby"?**
Yes, device type *device with settings*: the mode select, value as in the list (e.g. `Standby`). For protection set a *Comfort
sensor* (e.g. hot water), *Minimum duration* and *Pause after taking back*, so the compressor does not cycle.

**I have no wallbox, but a heating element (e.g. 3 phases with 1.5 kW each). Does that work?**
Yes. The guard only needs the grid measurement, a wallbox is not required.
- Phases switchable one by one (three switches): three *switchable devices*, each with its own priority. Then it takes away only
  as much as needed (1.5, 3 or 4.5 kW).
- Power controller with a number (percent or watts): *power throttle*. Then it lowers step by step.
- Switchable only as a whole: one *switchable device*, it then switches all 4.5 kW at once.

Other large loads with a switch in Home Assistant work the same way. It sees the use of a single device only if that device has
its own power sensor. At first let it run a few days in mode *Observe only*: it switches nothing and shows what it would do.

**I see no update.**
Updates come through the Marketplace under **Settings > Updates**. It can take a few hours until a new version shows up.

**Limit 10 kW, but only about 9 to 9.5 kW on average. Why does the guard not use more?**
Mostly because of the wallbox steps: 1 A more is 0.69 kW on three phases (0.23 kW on one). The guard raises only when a whole
step plus 0.15 kW fits, and lowers with a little reserve. On top comes the *distance to the limit*. In a simulation (limit 10 kW,
distance 0.2 kW, one car at 16 A three-phase) the average was 9.3 to 9.4 kW instead of 9.8 kW. With evcc the guard only sets the
ceiling, below it evcc regulates by itself (in PV mode evcc may charge less). What helps: keep the distance at 0.2 kW or more, a
wallbox with phase switching, with evcc check the charging mode.
"Allow more at the start of the quarter hour" sounds obvious, but it uses up exactly the cushion that catches late peaks: in the
simulation the average rose up to 9.7 kW, but clearly more quarter hours went above the limit (with a slow wallbox 31 instead of
17 of 240). From 0.16.2 there is the switch *Use the saved budget of the quarter hour (Beta)* for it, **off** by default, with a
fixed cushion of 0.1 kWh (on the settings card of the dashboard, after *Create the dashboard again*, and under *Settings > Devices & services >
Viertelstunden-Wächter*, entities). When
on, only the raising of a wallbox or throttle may use the budget saved earlier in the quarter hour, minus the cushion, and only
with at least 3 minutes left; never after a restart without the counter, after a gap in the grid reading (until the next quarter
hour), with the forecast reserve, while a command is unconfirmed, and with a wallbox whose power comes only every 30 s or less
often or whose interval is not known (always with evcc, with a wallbox without its own power sensor, and after every start or reload until the guard has measured the interval while charging). The log says "(saved budget of the quarter hour, up to +… kW)" at the raise, the status sensor has the attribute
`budget_extra_kw`. By the simulation it brings little (about +0.07 kW) and **more risk**: using the budget leaves less cushion
against late peaks (with a wallbox slow by 60 s 19 instead of 17 of 240 quarter hours above the limit, see the CHANGELOG).
The wallbox is also changed more often, and in some cases the average even falls slightly. Keep it off with slow wallboxes (Wattpilot, cloud). Off, the guard behaves exactly as in 0.16.1.

**What happens when putting a setting back fails (battery, setting, precautionary lock)?** (from 0.16.2)
If the setting is not reachable just when it should go back, or the command fails, the guard keeps the old value (also over a
restart) and puts it back as soon as the setting is reachable again and **still holds the release value**; at most one try per
minute, a failure at most every 10 minutes in the log. If it holds another value meanwhile (by hand, by the grid operator), that
stays. If it does not work for 24 hours, a hint comes under *Settings > Repairs* ("… was last at 10, please set it back to 20 by
hand"); it disappears once the setting holds another value. Before (up to 0.16.1) the old value was lost in this case and the
battery stayed at 10 %, for example.

**Precautionary lock: it often locks only briefly (a few minutes). Does it need a longer hold time?**
It has one: the field *Minimum gap* is the minimum time between lock and release. For heat pumps with their own restart delay
**10 min** is a good value; in a simulation no lock was shorter than 6 min with it. Keep *Runs from* below the power of the
circulation pump (default 100 W), otherwise the lock breaks off starts. From 0.16.2 the attribute `precaution` of the status
sensor shows today's locks per device (number, minutes, longest), and at midnight one line for the day before goes into the log.

**Can the guard keep the washing machine from starting while the use is high?** (from 0.16.2, draft)
Yes, if it is plugged into a switchable socket with power measurement: at the device *Switchable* enter the **Start power** (e.g.
2 kW, its heating) and set *Counts as running above* just above standby (e.g. 5 W). While the machine does not run and the
headroom is smaller, the socket stays off; once it has fitted for two minutes, the socket goes on again. A running machine (power
above *Counts as running above* or the running entity on) is never switched off by the lock, and only after the *Rest after the
run* (default 30 min). Pauses in the program up to that length are protected; longer pauses below *Counts as running above* only
with a running entity. The normal control may still switch a running machine off at a peak (priority 10 = last lever). A socket
that was off is never switched on by the guard; an "off" during the lock it cannot see, though (the socket is off already), and
at the release it switches it on. Important: while the socket is off the machine cannot be started; presetting the program
(start time, remote start) works only if the machine keeps it over a power cut. The lock never lasts longer than the *Maximum
duration* (default 30 min). There is no fixed "only below 9 kW": the guard uses the headroom of the quarter hour (target minus
grid import). With a 10 kW limit and 0.5 kW margin a start power of 0.5 kW acts like "off while more than about 9 kW flow"; after
that the heating may lift the quarter hour above the target, then the normal control acts. Test with *Observe only* first. More in the [manual](MANUAL.md#keeping-a-socket-off-in-advance-eg-a-washing-machine-0162-draft-off-by-default).

**Why do I get above the limit although the guard is running?**
The guard can only lower what it may control, and only as fast as the devices and their readings react. The usual reasons: more is
running than can be switched off or throttled (cooker, oven, a heat pump that is not entered). A device is set to *Observe only*.
A wallbox is at its minimum current already. A command arrives late, or the device's power value comes through a cloud only every
few minutes. Or the distance to the limit is too small for this house. The log *Latest interventions* says what the guard tried
and what was not carried out. Even with a wallbox set up it can happen when the rest of the
house alone is already close to the limit: a wallbox can only be lowered down to its minimum current. If it happens regularly and
the reason is unclear, the button *Send feedback* helps (with a contact address if you want an answer).

**Can the guard switch the wallbox off completely when lowering the charging current is no longer enough?**
From 0.16.0 as a **beta, off by default**: the switch **May be paused as the last measure (Beta)** at the device *Wallbox* or *evcc loadpoint*. While it
is off, a wallbox is only **lowered to its minimum current and never stopped**, as before. With it on, the guard pauses the charging only when (1) the
wallbox already charges at its minimum current (three-phase with phase switching allowed: only after the switch to 1 phase), (2) every other device is
used up (switches, battery, settings, throttles) and (3) this lasts 2 minutes (with evcc only while its mode is known). How: with evcc the mode is set to *Off* and the mode from before is
remembered (also over a restart); another wallbox needs a **command that pauses** and one **that allows** charging again (button, switch, selection or
number, as in the charge plan). It is taken back **first** (reverse order) when the headroom fits the minimum current plus 0.5 kW, at the earliest after
the *Minimum duration of a pause* (0 = 5 minutes); after that no new pause before the *Pause after taking back* (0 = 5 minutes). A reload, a restart,
switching to *Observe* or *Off* and switching the field off allow charging again at once. If someone changed the evcc mode (or the pause switch)
meanwhile, it stays so, and the guard does not pause this wallbox for an hour. Every pause sends a message (with *Message on intervention*), counts as an
intervention and shows in the log ("… paused (… kW too much, the minimum current is not enough …)", "… allowed again"), in the bug report
(`eingriff_aktiv`, `pausiert`) and in the dashboard ("Wallbox paused by the guard", attribute `paused_by_guard` of the status sensor, e.g. for
Plugwhen). **Important:** not every car and not every wallbox charges again by itself after a pause (sometimes the plug has to be put in again). So test
it with **Observe only** first (then the log only says "would be paused", nothing is sent) and try it with your own car.
The earlier way still works, e.g. if you need more than a pause (or without the switch): a device of your own of the type **Script** (emergency action) with two small scripts, *Script: intervene*
(e.g. evcc mode to *Off* or pause the wallbox) and *Script after taking back* (set the old mode again), and the **lowest priority** (10 = only when nothing
else helps). The guard triggers it only when the wallbox, the battery and the other devices are not enough, and gives it back first, in reverse order.
Note: a stopped charge does not always restart by itself, depending on the car and the wallbox; try it with your own car first and use *Observe only*.

**The battery gives too much or steps in too hard. What decides how much it delivers?**
It depends on **what** the guard "releases" at the battery.
With a **minimum state of charge** (for example Victron ESS) set to a lower value the inverter may discharge as much as it can until that level is reached; the guard does not decide the output then. That is safe for the limit but uses more battery than needed.
With a **power** (for example maximum output power) as the value "for released" the battery delivers at most that power. If it is not enough, the grid import rises and the guard takes the next devices in turn; the value is not raised in that quarter hour.
The **expected relief** is an estimate for planning and for giving back: the guard gives the battery back only when the room to the limit is larger than this value. A value that is too high keeps the battery released for longer (up to the *maximum duration*), one that is too low makes the guard take more devices. Enter the power the battery really takes off at an intervention.
A stepless regulation that gives only what is missing up to the limit does not exist yet (noted as a candidate, not promised). Whether a second setting also limits the power depends on the device (with a Victron "Ess maxdischargepercentage" was in amperes and made no difference); test it with a real intervention.
If you always want **the wallbox first, then the battery**, choose *Strict order* and give the wallbox the **smaller** priority number.

**My wallbox charges on two phases. Is that calculated correctly?**
From **0.16.0** yes, when evcc (*phasesActive*) or the sensor *Phases in use* reports exactly **2**. Before, two phases were counted like three: the guard saw hardly any room at the wallbox (for example 0.3 instead of 1.6 kW at 9 A) and took other devices first. With two phases it only lowers to the minimum current and never switches to one phase. If the wallbox does not report the number of phases it counts as three.

**After the recharge the maximum charge current (e.g. Ess maxchargecurrent) still sits at the recharge value (e.g. 40 A) instead of the old value.**
In 0.15.0 this happens when the minimum SOC is changed **by hand during the recharge**: the guard then ends the following ("set differently") but did not
put the charge current back. **From 0.15.1 this is fixed** (the current goes back if it still holds the value the guard set). Until then: put the charge
current back by hand and do not change the minimum SOC during the recharge.

**I get no message on intervention although the switch is on.**
The message goes through the **notification services in the general settings** of the guard (cog of the integration, e.g. `notify.mobile_app_phone`). Without an
entered service nothing is sent; the switch alone is not enough. In observe mode and with *Observe only* at the device there is no message either. It is sent at
the **first real intervention** (at most every 30 minutes) and as a **summary** when everything is given back.

**I have guests or a party: how do I switch the guard off for a while?**
From 0.16.1 with the selection **Pause** (dashboard, *Settings*, right below the mode): 1, 2, 4, 8 or 24 hours. The guard gives back everything it changed at
once, does not intervene in that time (the charge plan pauses nothing either) and afterwards works as before by itself. You do not need to change the mode, and
you cannot forget the pause: longer than 24 hours is not possible. *None* ends it earlier. The status shows *Paused* with the end, a restart in between goes on
with the rest of the time. With *Message on intervention* a message comes at the start and at the end.
If Plugwhen 0.11 or later is installed, it pauses too (and a pause in Plugwhen pauses the guard); the last input counts for both, the message comes only from the side
where you entered it. Switch it off with *Link pause with Plugwhen*. If evcc is set up, the pause also covers evcc loadpoints: the guard gives them back
and sends nothing to evcc in that time.

**Plugwhen and the guard both set the charging current. Do they get in each other's way?**
No. Plugwhen lowers the current only inside its own window, the guard throttles only when a peak would come, and the guard reads
Plugwhen's value (it never writes to Plugwhen). After Plugwhen's window the guard gives back up to Plugwhen's real original, so the wallbox does not stay at the
lowered value. Without Plugwhen nothing changes. A pause counts for both (see the question about guests).

**The guard says "device not reachable since ...". What does it mean?**
The entity of that device (wallbox, socket, battery ...) has had no state in Home Assistant for more than 30 minutes (unavailable, deleted). Check the power supply,
Wi-Fi and the integration of the device. A short gap is not announced, and the time Home Assistant was off does not count. A device is announced at most once in 6
hours, and once more when it is back. The line is always in the log, as a message only with *Message on intervention*. It only says that no state comes, not
that the device is faulty; the *device check* is a different thing.

**Why does the device check show "still learning (0 of 3 charges)" for my wallbox although I have already charged?**
The check learns from charges that can be measured cleanly. A charge counts only if everything holds at the same time: the wallbox charges with **more than 1000 W**, the
guard **did not intervene** (no throttling, no pause), charging current and number of phases stay **the same for 10 minutes** (if the current changes, for example when
charging with surplus, also through evcc, the window starts again), the state of charge of the car is **below 85 %** (if known; above it the car limits by itself) and the
outdoor temperature is **at least 0 °C** (if known). Two everyday charges therefore often do not count yet. This is not a fault and not a broken device: the check judges
only after three such charges so that it gives no false hints, and reports nothing until then. You need not set anything; a charge with a fixed current (for example
10 A or 16 A, at least 10 minutes) and without an intervention speeds up the learning.

**What does the strategy change (*Strict order* or *Least loss of comfort*)?**
*Strict order* works like a fixed list: first use priority 1 completely, then 2, then 3. *Least loss of comfort* takes the cheapest combination (sum of the
priorities) that is enough. Example: 0.7 kW too much, pool priority 1, wallbox 3: only the pool goes off, the car keeps charging. It only makes a difference when several
devices would be needed; for the recharge and the release of a battery it changes nothing.

**Battery with recharge: the charge current stays at the recharge value (e.g. 30 A). What about the sun? Does the battery not recharge at once with a small gap?**
While the recharge runs, the maximum charge current of the battery is limited to the **recharge value**, **even when the sun shines**. When the state of charge reaches the
old minimum SOC (e.g. 30 %), the guard puts the current back to the old value (e.g. 70 A). With a gap of only 2 % that is after a short time. **Whether** the battery
recharges from the grid at once when the minimum SOC is higher than the state of charge is decided by the **inverter** (with Victron the ESS mode and BatteryLife, e.g.
the state *Sustain*), not by the guard. The guard only sets the minimum SOC and the charge current; the values are in the bug report (`mindest_ladestand_folgt`).

**I want a higher minimum state of charge for good (e.g. 40 instead of 30 %). Do I have to change it once myself? From the recharge time it does not charge to 40 %.**
Yes, once by hand: set the minimum SOC at the battery itself (e.g. Victron "ESS minimum SOC") to the new value, best during the day.
The guard never sets a new minimum SOC on its own. At a release it remembers the value that was set **before** and puts exactly that one
back. *Recharge from* only acts after a real release; without an intervention before, nothing happens at that time. From the next release on it
remembers the new value and recharges up to it from the recharge time.
- *Value while recharging* (e.g. `40`) is the value of the *setting while recharging*, usually the charge current in A, **not** percent.
- *Value that keeps the charge* only acts when a *setting that keeps the charge* is chosen above it; without one the value does nothing.
- If you change the minimum SOC while the guard is stepping it back up after a release, that counts as your decision: it stops for this
  round and also puts the charge current back. After that everything runs with the new value.

**Which power sensor do I enter for the wallbox?**
If possible one that comes straight from the wallbox and shows the **whole** charging power, not a single phase (L1) and not the
value from the car's cloud. A sensor of one phase shows a third while charging on three phases; a value that comes through a cloud
only every few minutes lets the guard see too late whether a command worked.

**A quarter hour was recorded wrong (e.g. a peak that never happened). How do I correct it?**
With the action `viertelstunden_waechter.correct_quarter` under **Developer tools > Actions** (administrators only): *Start* is
the local start of the quarter hour, e.g. `2026-11-16T06:15`. With a *Value* (kW from the meter) it is replaced; **without a
value it is taken out of the record** (when the real value is not known). The day's and the month's peak are worked out again, a
line goes to the log, and the CSV export then holds the new state.
From 0.15 the guard recognises the usual cause itself: if the import counter stood still for longer than a quarter hour (the meter
or its connection was away) and then brings everything at once, that quarter hour is not recorded as a peak.

**What does the advisor on the tab Week do? Does it change my settings?**
No. It only reads the stored data (daily peaks, log, interventions) and gives advice you enter yourself (*Suggestion: enter it
yourself*); *Test a limit* and *Choose a day* only change what it shows, never the real limit. It needs at least 14 days (time
pattern) or 28 days (Test a limit); amounts worked out from amperes are marked *estimated*. Everything stays in your Home
Assistant; the fleet comparison only appears with *Share anonymous data*. Details: MANUAL, section *Advisor*.

## Dashboard

**How do I add the dashboard?** (administrator account needed)

Video (1 min, Home Assistant 2026.11; [as MP4](videos/create_dashboard_en.mp4)):

![Create the dashboard](videos/create_dashboard_en.gif)

*Let the guard build it*
1. **Settings > Tools** (in older versions bottom left **Developer tools**), at the top the tab **Actions**.
2. Type "Create dashboard" in the field *Action*, pick **Viertelstunden-Wächter: Create dashboard**.
3. Bottom right **Perform action**.
4. The response appears below, a long text starting with `views:`. Copy all of it (copy icon or Ctrl+A, Ctrl+C).

*Add an empty dashboard*
1. **Settings > Dashboards**, bottom right **+ Add dashboard**.
2. **New dashboard from scratch**, enter a name (e.g. "Peak guard"), **Create**.
3. Open the new dashboard in the sidebar.

*Paste the text*
1. Top right the **pencil** (edit).
2. Top right **three dots > Raw configuration editor**.
3. Select all (Ctrl+A), delete, paste the copied text (Ctrl+V).
4. **Save**, close with the **X**, **Done**.

The dashboard then has three tabs: *Today* (for the phone), *Week* and *Settings*.

**It does not work.**
- **Error when saving, version 0.14.1 or older:** there the response holds the dashboard twice. Update to 0.14.2, or take the text
  from the notification (bell bottom left) without the lines with the three backticks.
- **"Entity … not found":** restart Home Assistant once after the update, then run the action again.
- **Action not in the list:** the guard is not set up yet, or Home Assistant was not restarted after the installation.
- **No "Raw configuration editor" in the menu:** click the pencil first. The menu only exists in edit mode.

**The graphics are too pale in my dark theme (or too light in a light one).** Configure → *Colour scheme of the graphics*:
*Dark theme* gives light text, *Light theme* dark text. The default *Mid tones* is the same as before. The images cannot read
the theme, so you choose once. For the sources graphic create the dashboard again.

**What is the card "From observing to intervening" on Today?** (from 0.16.2) Only in the mode *Observe only*: with a device set up
it tells in how many quarter hours of the last 7 days the guard would have intervened and the largest overshoot of the forecast
(from 3 days of observing and at least one such quarter hour); without any device, or with all devices on *Observe only*, it
shows what to do. The guard never switches
to *Active* by itself. *Hide this hint* on the card hides it (back via the device page, *Configuration*). The numbers stay in your
Home Assistant; with *Share anonymous data* only rough classes go out with the weekly statistics (see the manual, *Anonymous
usage statistics*). No card after the update? Create the dashboard again.

## evcc

**evcc can limit the grid import too, e.g. to 10 kW. What is the difference?**
evcc limits the power **at the moment**, and only at its charge points. Billed, however, is the **mean of the quarter hour**.
The guard works with this mean: it evens out short peaks (kettle, oven) without braking the car at once. It can also include any
device in Home Assistant, not only the wallbox.
With only evcc and one wallbox and a fixed limit, evcc is enough. Both work together too: the guard then only sets the ceiling in
evcc.

**The log often says "Grid import: your sensor shows 8.6 kW, evcc shows 4.1 kW", shortly after the other way round. Is something wrong?**
No. The guard always works with the sensor you chose as grid import in it. When the values jump back and forth like this, evcc reads
the grid import from another, delayed source (example from feedback: evcc from the Anker via the cloud, the guard directly from the
grid operator's smart meter). On a load jump one source already shows the new value, the other still the old one.
Fix: set the same meter as grid meter in evcc as in the guard; then both show the same.

## General

**Can I run the guard twice for a second meter point (a second house)?**
Not yet. The guard allows one entry per Home Assistant, and its services always address that one. For a second meter point either leave it out, or, if both are billed together (one peak for both), add the two powers in a template sensor and enter that as the grid power. Several meter points are planned for a later version (about February 2027, no promise).

**Does the guard need internet or AI?**
No. The control runs locally. Only the switch *News* (from 0.16.2) fetches texts from the internet, see below; without internet the
card simply stays empty.

**What does the switch *News* do?** (from 0.16.2, on by default)
While it is on, the guard fetches a small file with short texts from www.aiwhatelse.eu at most every 12 hours, for example a hint
about an update or a known problem. Only the product name "waechter" is sent along, no values and no ID; as with any request the web
server sees your IP address. Which texts fit you (wallbox, evcc, battery, PV, your version) is decided by the guard in your house.
They show on *Today* in a card of their own, only when there is something. The switch is independent of *Share anonymous data*.
Off (or the entity disabled in the entity list): nothing is fetched and the card is gone at once. For the card create the dashboard again after the update.
