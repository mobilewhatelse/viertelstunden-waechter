# Viertelstunden-Wächter: manual

The complete reference in English: how the guard decides, the grid measurement, every device type, forecast, charge plan,
dashboard and entities. For a short overview see the [README](../README.md). Deutsch: [ANLEITUNG.md](ANLEITUNG.md).

## What is this for?

- **Purpose:** Power-based grid tariffs (in Austria from 2027, elsewhere already) bill the highest
  quarter-hour average of the month. One evening with the car charging at 11 kW while the oven is on can set
  the price for the whole month.
- **For whom:** Home Assistant users with a wallbox and/or switchable loads (pool pump, water heater, heat pump
  boost, home battery) and a grid meter in Home Assistant.
- **What you get:** a guard that works with an **energy budget per quarter hour** instead of a hard power cap:
  short peaks pass, the car keeps charging (never stopped, only throttled, if allowed down to 1 phase), other
  devices are paused by priority and given back stepwise. Every decision is logged with its reason.
- **What it is not:** no replacement for the fuses and the load management required by electrical codes, no
  tariff calculator, no cloud service. The control needs no internet and no AI; only the switch *News* (from 0.16.2,
  on by default) fetches short texts at most every 12 hours, see the [FAQ](FAQ.md).

## How it decides

Every 20 seconds:

```
E        energy imported so far in this quarter hour (meter counter, cross-checked)
allowed  = (target × 0.25 h − E) / remaining time
excess   = average import of the last minute − allowed
```

`target = limit − safety margin`. If there is an excess, the guard picks devices:

- **Least loss of comfort** (default): the cheapest set of devices (sum of priorities) that is enough.
  0.8 kW too much → the pool pump alone, if it is less important than the car.
- **Strict priority order:** like a fixed list, priority 1 first.

Giving back happens in reverse: the most important device first, only with headroom that held for two minutes
(cookers cycle), at most one step per minute, the wallbox stepwise. A switched-off device stays off at least
5 minutes and never longer than its *maximum off time*.

Safety:

- **Observe mode:** decides and logs, but switches nothing. Start with it.
- Readings missing for 90 s, guard switched off, condition off, Home Assistant restart or integration
  unloaded → everything the guard changed is given back.
- Only what the guard changed itself is restored; a device switched on again only if it is still off and its
  optional "switch on again only while" entity is on.
- A *lock entity* refuses active mode, e.g. while another guard still runs.
- Implausible counter jumps (after an outage) are ignored.
- **Confirmation:** every real intervention is checked in the readings (see *Confirmation of commands*).

> **Deutsche Anleitung:** [docs/ANLEITUNG.md](ANLEITUNG.md) – Einrichtung, Messung, Beispiele, Umstellen.

## Grid measurement: what the guard needs

**How fresh must the reading be?** The guard keeps the *running* quarter hour below the limit, so it needs a new value every few
seconds (every 10 to 30 s is fine). A sensor that only updates every 15 minutes or once an hour cannot be used for control: the guard
would see the quarter hour only when it is over. Therefore a reading that was not written for longer than the **maximum age**
(setting, default 2 minutes, 0 = off) counts as missing: no interventions, everything is given back after 90 seconds, status *no data*.
The attributes `grid_age_s` and `grid_stale` of the status sensor show it. Without a fast meter the guard still shows peaks, costs
and the forecast afterwards (observe mode); then use the car planner for the control of the charging.

Two sensors, from any integration (nothing from the Marketplace needed for them):

| Sensor | Unit | Required | Note |
|---|---|---|---|
| Grid import power | W or kW | yes | updated every few seconds; a net sensor (negative = export) also works, negative counts as 0 |
| Grid import energy counter | Wh, kWh or MWh | recommended | makes the quarter-hour energy exact after restarts |

Typical sources, all with integrations built into Home Assistant:

1. **The inverter's own meter** at the grid connection point (Fronius, SMA, Huawei, SolarEdge, …).
2. **The utility smart meter's customer interface** (in Austria: optical/M-Bus interface, key from the grid
   operator) with a reader via **ESPHome** or **MQTT**. About one value per second – the best source.
3. **A meter in the distribution board**, e.g. a 3-phase energy meter via its integration or **Modbus**.
4. **A template sensor you build yourself**, for example from the three phase values of a **Shelly 3EM Pro** (the sum of the phases, its
   positive part as import). Any sensor with the unit W or kW works, **a device class is not needed**: the dialog checks the unit, not the
   class (see [issue 1](https://github.com/mobilewhatelse/viertelstunden-waechter/issues/1)). This setup is covered by the installation test
   with an equivalent simulated sensor, and **confirmed by a user with a real Shelly 3EM Pro** (template sensor for the import: set-up and
   24 h of operation, 0.13.3, November 2026, [issue 1](https://github.com/mobilewhatelse/viertelstunden-waechter/issues/1)).

**Not suitable:** the grid operator's web portal. Its 15-minute values arrive the next day – fine for
statistics, far too late for control.

### Grid import from evcc (since 0.14, optional)

If [evcc](https://evcc.io) runs in your house, the guard can take the grid import from it: enter the **address of evcc** in the
general settings (for example `http://192.168.1.20:7070`; with the evcc add-on of Home Assistant the IP address of your Home
Assistant and port 7070, not the sidebar address). The connection and evcc's grid meter are checked when saving.

**Little to enter:** if evcc runs on the same machine as Home Assistant (add-on, or Docker on the host network), the guard finds it at
`http://localhost:7070` at set-up and in the settings and suggests the address (only if evcc reports a grid meter). It is saved only with
the form; clear the field if you do not want evcc. An evcc elsewhere on the network is entered with its address as before. The car planner
Plugwhen takes address and password from here, so they are entered once.

**Rule for two sources:** the sensor you entered **always wins**. evcc is used when no sensor is entered, or as a **reserve**
(switch *evcc as a reserve for the grid import*, default on) while your sensor has no usable value (missing or older than the
maximum age). The guard changes back by itself. The two values are **never averaged**. If both are fresh and the grid import differs clearly
(more than 0.3 kW and more than 15 %; export counts as 0 on both sides) for two minutes, a note is written once to the log; the guard keeps working with your
sensor. The status sensor shows `grid_source` (`sensor` or `evcc`), `grid_evcc_kw` and `sources_differ`.
Without a grid meter in evcc (evcc only needs one for solar charging) the address is refused.
With an evcc address the generated dashboard has a small card **Sources compared**: both values as bars, which one counts now,
and a warning line when they differ or a wallbox seems to be entered twice. Without evcc the card is not there.

### No solar plant, no inverter meter?

The guard needs **no solar plant**. It only needs the grid import power; solar is used only by the optional charge
plan. If all you have is the meter of the grid operator (in Austria the smart meter of the *Netzbetreiber*, which
is not the electricity supplier), you have two ways:

- **Easiest start: your own meter in the distribution board.** A clamp-on or DIN-rail 3-phase energy meter (for
  example a Shelly Pro 3EM or Shelly EM with current transformers, integration built into Home Assistant) gives the
  import every second or so. It needs nothing from the grid operator.
- **Best source: the customer interface of the smart meter.** The grid operator has to enable the interface and
  hand out the key; ask them (request form or e-mail, the way depends on the operator, in Austria it is free). Then
  a reader via ESPHome or MQTT delivers the values. An example for the Burgenland grid and the Landis+Gyr E450 is
  [smartmeter_homeassistant_burgenland](https://github.com/r00tat/smartmeter_homeassistant_burgenland), a general
  reader project is [esp-smartmeter-reader](https://github.com/aldadic/esp-smartmeter-reader), the adapter
  specification is [published by Österreichs Energie](https://oesterreichsenergie.at/fileadmin/user_upload/Datenblatt_Smart_Meter_Adapter_V7_20220808__2_.pdf).
  Not tested by the author; how often the meter delivers a value differs by meter type.

Either way, the guard works with import power in W or kW and, if you have it, the import counter (see the table above).

## Installation

Open **Settings → Marketplace** (called HACS before Home Assistant 2026.11), search for **Viertelstunden-Wächter**, download it, restart Home Assistant → Settings → Devices & services →
Add integration → *Viertelstunden-Wächter*.

If the search does not find it (a new entry can take some hours to reach the Marketplace), add it once as a custom repository:
Marketplace → ⋮ → Custom repositories → this repository, category *Integration*.

Then add the devices **on the integration page**: the buttons *Add wallbox / switchable device / emergency
action* create one entry per device; each entry has ⋮ → *Reconfigure* / *Delete*. The gear icon opens the
general settings. (Devices are config subentries; version 0.1 stored them in the options and migrates
automatically.)

The device types:

| Device type | What the guard does | Needs |
|---|---|---|
| Wallbox | lowers the current (3-phase down to the minimum, then optionally 1-phase) | charging power sensor, current setting (`number`, or since 0.14.3 a list `select`), optional phase selection (`select`) |
| Switchable device | switches off / on again | switch, optional power sensor |
| Battery | releases the home battery so it feeds the house (settings and values you enter, previous values are put back) | state of charge sensor, one or two settings (`number` / `select` / switch) |
| Change settings | changes one or two settings (block contact, operating mode ...) and puts them back | the settings (`switch`, `select`, `number`) and the value for "lowered" |
| Throttle power | lowers a `number` (percent, watts, amps) stepwise between a minimum and its normal value and gives it back stepwise | a number entity, optional power sensor |
| Emergency action | runs a script, a second script undoes it | scripts, for anything the other types cannot do |
| Vehicle (charge plan) | plans when the car should charge; optionally pauses/allows charging accordingly | state of charge sensor, departure time, see *Charge plan* |

Each device has a **priority** (1 = restricted first, 10 = only if nothing else helps), an optional
*intervention only while* entity, and for switches/scripts a maximum off time.

### Keeping a socket off in advance, e.g. a washing machine (0.16.2, draft, off by default)

Normally the guard acts on a switchable device only once it runs, and then switches it off - bad for a washing machine in the
middle of its program. With the field **Start power** it keeps the socket off **beforehand** instead: while the device does not
run and the headroom up to the limit is smaller than the start power, the socket stays **off** (the device cannot be started);
once the start has fitted for two minutes, it switches the socket **on** again.

| Field | Example | Meaning |
|---|---|---|
| Start power | 2 kW | 0 = off (as before). What the device needs soon after its start; for a washing machine its heating |
| Power sensor | `sensor.washing_machine_power` | the power of the socket itself, no second sensor; needed unless a running entity is set |
| Counts as running above | 5 W | just above standby: above it the device runs and is **never** switched off in advance |
| Running entity (optional) | program state of the machine | in addition to the power: the device runs when the entity is on **or** the power is above *counts as running above* |
| Rest after the run | 30 min | 5 to 120 min: locked at the earliest this long after the last run |
| Maximum duration | 30 min | the socket is never kept off in advance for longer |
| Minimum gap | 3 min | between off and on |
| Daily limit | 4 h | at most this long per day (0 = none) |

**Important:**

- **Choose the program at the machine beforehand.** While the socket is off you cannot start the washing machine. Preset the
  program (start time or remote start of the machine), then it starts when the socket comes back. This works only if your
  machine keeps the preset over a power cut or resumes its program (see its manual); otherwise start it once the socket is on
  again (log: "switched on again"; that line is written only once the guard really switched it on). The lock never lasts longer
  than the maximum duration.
- **Pauses in the program.** Above *counts as running above* (or with the running entity on) the precautionary lock never
  switches off. It also waits the **rest after the run** (default 30 min) after the last run: pauses in the program up to this
  length (soaking, pumping) are protected. If your program has longer pauses in which the power falls below *counts as running
  above*, the guard may switch the machine off in such a pause; then use a running entity (program state) or a longer rest, and
  check it first with *Observe only*. After a restart the rest counts from the start.
- **The normal control stays.** The precautionary lock never switches off a running device, but the **normal control** may still
  switch it off at a peak, as before; give the washing machine priority 10, then it is the last lever.
- **What was off stays off.** A socket that is off is never touched and never switched on by the guard. It switches on only
  what it switched off itself, only while it is still off and *Switch on again only while* allows it. While *Switch on again only
  while* is off it does not lock at all. If it is not known yet at the end of the lock (shortly after a restart), the guard waits
  up to 10 minutes for it; then the socket stays off.
- **An "off" during the lock is not seen.** During the lock the socket is off already. If you (or an automation, e.g. a schedule
  "off at night") switch it off in that time, nothing changes that the guard can see: at the release it switches it on all the
  same. If the socket was not reachable at the release, the guard switches it on later, once it is back and still off, but only
  within the maximum duration of the lock; after that a hint under *Repairs* asks. If you switch it on yourself meanwhile, the
  catch-up is done. For schedules set *Switch on again only while*.
- **Switched on by you:** if you switch the socket on during the lock, the same rest after the run holds: the guard does not
  switch it off again within it, so you have time to load and start the machine. Started in that time, it stays on. If it does
  not start and the headroom is still too small after it, the guard switches it off again.
- **What "only below 9 kW" looks like:** the guard uses the headroom of the quarter hour (headroom = the smaller of *allowed* and
  target, minus the grid import; target = limit − safety margin), not a fixed house power. With a 10 kW limit and 0.5 kW margin
  (target 9.5 kW) and a start power of 0.5 kW the socket stays off while more than about 9 kW flow. After that the heating (e.g.
  2 kW) may lift the quarter hour above the target; then the normal control acts. With the real heating power as start power it
  locks from about 7.5 kW; that is less likely, but not ruled out, as the lock checks only the start, not the whole program.
- **Back to 0.16.1:** set the start power of the socket to 0 first (then 0.16.2 frees it itself). A socket that is locked at the
  moment of the step back is not switched on again by 0.16.1.

Observe first (*Observe only* at the device): the log then says "would have been switched off ...". Details (German):
[draft: precautionary lock](ENTWURF_VORSORGLICHE_SPERRE.md).

The guard knows no brands, only roles. Any wallbox whose integration offers a settable charging current works
(phase switching optional); a home battery is controlled through two small scripts, because every battery is
controlled differently. Wallboxes that can only be started and stopped are not supported (the car is never
stopped).

### Battery

The device type **Battery** releases the home battery in an emergency, without scripts or helper templates:

| Field | Meaning |
|---|---|
| State of charge, minimum state of charge | released only at or above the minimum, given back if it falls below |
| Setting that releases the battery + value | e.g. a `number` "maximum output power" with value `800`, or a `select` "mode" with the option `on`; a second setting is optional. Since 0.16.2 both may stay empty if *Script at release* does the release |
| Script at release (0.16.2) | optional `script`, started when the guard releases the battery: in addition to the settings or alone (e.g. a battery that needs mode, timer and power at once, see the FAQ for the Marstek Venus E). Started once per release (a repetition of the check never starts it twice), only in a real release - in observe mode or with *Observe only* only a log line. The guard passes **no variables** to the script, it only starts it. Alone (without a setting) it needs *Script after taking back*, else a release would have no end |
| Expected relief (W) | how much the release lowers the import (planning, savings estimate) |
| Maximum duration | taken back after this time in any case (0 = no limit) |
| Put the previous values back | on: settings are restored to their values from before the release - **only those that still hold the release value**, so a value set meanwhile by another automation is left alone |
| Script after taking back | optional, e.g. to let your own automation set the battery (use it instead of restoring if your battery has its own control logic); required with *Script at release* alone |

The battery is offered as a measure only if at least one of its settings differs from the release value (it is
not "released" twice) and the state of charge allows it. With *Script at release* alone there is nothing to
compare: the guard remembers its own release and starts the script again only after it has taken the battery
back. It defaults to priority 10: last. Example: `number.battery_max_output_power` → `800` and
`select.battery_mode` → `on`.

**Script at release, what happens when** (0.16.2): the log says "script at release started". If the script is not
there (unavailable) or its start fails, the release did not happen: no setting is changed, the log says so, and the
guard leaves the battery alone for 10 minutes before it may try again. The guard only starts the script: Home
Assistant runs it in the background, so an error in one of its steps (e.g. an entity of the battery briefly not
reachable) does not reach the guard; the release then counts as done (see the Home Assistant log and the script's
trace), and the *Script after taking back* still runs later. With *Script at release* a *Script after taking back*
that cannot be started is not lost as long as the device stays set up that way: it is started as soon as it is
there again (also after a restart), at most once a minute; after 24 hours a log line asks you to set the battery
back by hand. If you delete the device or remove *Script at release* meanwhile, it is no longer done later; a log
line says so, and you set the battery back by hand. All other conditions (state of charge, maximum duration, *Only
while*, priority, observe mode) are the same as without the script. Without the field the battery works exactly as
in 0.16.1.

Good to know about the scripts:
- **A script done later runs blind.** The guard cannot see whether someone has set the battery differently in the
  meantime. A *Script after taking back* that is done later may run up to 24 hours after the release and then
  overwrites a setting you changed by hand. Write it so it may run more than once and at any time.
- **The script at release is not stopped.** When the guard takes the battery back, it only starts the *Script after
  taking back*; a *Script at release* with waiting times (`delay`, `wait_template`) that is still running is not
  stopped and may write after it, so the battery stays released without the guard knowing. Write it so it ends
  quickly (no long waits), or let it check the state itself before each further step.
- **Script plus settings without a script after taking back:** the guard only puts the settings back; what the
  script set in addition (timer, power) stays as the script left it.
- **Script alone:** with nothing to compare, the guard cannot tell whether the battery was already released by
  someone else; it then starts its script anyway and takes the battery back with the *Script after taking back*
  afterwards.

### Heat pumps and other devices with a power limit

Heat pumps are controlled in three ways in Home Assistant; the guard supports all three. **Tested in the
simulator only** (no heat pump was available) - try it in observe mode first.

| Your heat pump offers | Device type | Example |
|---|---|---|
| a **power limit** as a number (percent, watts, kilowatts; often via Modbus) | **Throttle power** | number `maximum compressor power` 100 → 30 in steps of 10 |
| a **block contact** (SG-Ready / utility block) as one or two switches | **Change settings** | block switch → `on` (SG-Ready mode 1: switch 1 `on`, switch 2 `off`) |
| an **operating mode** as a selection | **Change settings** | mode select → `Off` or `Eco` |
| only an on/off switch | switchable device | always with a *maximum off time* |
| a `climate` entity (setpoint) | emergency action (script) | a script lowers the setpoint, one restores it |

**Throttle power:** with a power sensor the new value is calculated from the real consumption (power follows the
value), without it the value is lowered by one step per cycle. The guard never goes below the *lowest value* and
gives the value back stepwise when there is headroom.

**Protecting the heat pump** (all optional, for *Throttle power* and *Change settings*):

- **Comfort sensor and comfort minimum:** a room or hot water temperature. While it is below the minimum the
  device is left alone, and an intervention that is running is ended.
- **Minimum duration:** an intervention is kept at least this long (default 5 minutes).
- **Pause after taking back:** wait this long before the next intervention - keeps the compressor from short
  cycles (switchable devices have this field too).
- **Maximum duration:** taken back after this time in any case.

*Change settings* restores the previous values after the intervention, but only those that still hold the changed
value (a value set meanwhile by another automation is left alone); switch off "put the previous values back" and
use the script field if your heat pump has its own control logic.

### Which actuators work

The guard can switch something **on/off**, **lower a current** (wallbox) or **run a script**. Whatever can be
reduced to one of these works.

| Actuator | Supported | How |
|---|---|---|
| Sockets, relays, pumps, boilers | yes | switchable device (`switch`, `input_boolean`, `light`, `fan`) |
| Wallbox with a settable charging current | yes | wallbox (current `number`, optional phase `select`) |
| Heat pump / heating element with a contact (e.g. SG-Ready), air conditioner with a switch | yes | switchable device |
| Home battery, inverter modes | yes | battery (settings and values), or an emergency action (two scripts) |
| Heat pump with power limit, block contact or operating mode | yes (simulator only) | throttle power / change settings, see above |
| Anything that is an action in Home Assistant (scene, automation, mode select) | yes | emergency action (script) |
| `climate` entities (setpoint) | via script only | one script lowers the setpoint, one restores it |
| Devices with an adjustable **power** (stepless heating element, heat pump percent, charge power) | yes | throttle power (stepwise) |
| Wallbox that can only be started and stopped | possible, not recommended | as a switchable device it would stop charging |
| Blinds, lights, locks | no | save no relevant power |

Requirements: the device needs a **state** in Home Assistant (on/off) so the guard knows whether it runs; a
power sensor is optional (otherwise the *assumed power* is used). The guard only touches what you configured.

### What is part of the integration, and what you provide yourself

**Inside the integration** (nothing else to install): the decision engine, the device list with priorities and
strategies, observe mode and the lock, the safety rules, the entities (mode, strategy, limit, margin, price
numbers, the four feature switches, all sensors), cost and savings, "use peak already reached as limit", the message on
intervention, the load forecast, diagnostics.

**Outside, in your own Home Assistant** (it depends on your home, so the integration cannot ship it):

| What | Why | Typical way |
|---|---|---|
| Grid import power sensor and optional import counter | measured by your inverter or meter | the integration of your inverter, ESPHome, Modbus … |
| The entities of your devices (wallbox current, switches, power sensors) | they belong to your hardware | the integrations of the devices |
| **Optional condition entities**: *only needed while*, *lock entity*, *intervene only while*, *switch on again only while* | rules of your household | any on/off entity: a template helper, an `input_boolean`, a schedule. Example: "switch the kitchen plug on again only while its own schedule wants it on" is a template helper that reads that schedule |
| Scripts for an emergency action | only for what the other device types cannot do | two small scripts (intervene / undo); a home battery needs none: use the device type *Battery* |
| A dashboard | your taste | the entities above; the German guide has a card for the configuration |

So the helper entities in an installation like the author's ("kitchen may switch on again", "battery emergency
possible") are **not** part of the integration: they are conditions and scripts you create for your own devices.
The integration only asks for them where you enter a device.

### evcc loadpoint (since 0.14, experimental)

A wallbox that evcc controls can be added as device type **evcc loadpoint**: address of evcc, number of the loadpoint
(1 = first), password only if evcc asks for one. Address and password are filled in when evcc is in the general settings (else an
evcc on the same machine is suggested). No other integration is needed. The guard sets evcc's **maximum current of the
loadpoint**, a ceiling: evcc keeps regulating below it (sun, plans, tariffs). It works with the current evcc offers right now (a
ceiling of 16 A does nothing while evcc offers 8 A) and gives back the **original** ceiling afterwards, also after a restart.
Charging is never stopped and the mode of evcc is not touched. Switching to 1 phase only if allowed and the charger can.

**Pause as the last measure (since 0.16.0, beta, off by default):** with the switch *May be paused as the last measure (Beta)* at a *Wallbox* or an
*evcc loadpoint*, the guard may pause the charging, but only when the wallbox already charges at its minimum current (with phase switching allowed:
only after the switch to 1 phase), every other device is used up and this lasts 2 minutes. evcc (only while its mode is known): the mode is set to *Off*
(`POST /api/loadpoints/{n}/mode/off`) and the remembered mode from before is set again (`.../mode/{old}`), also after a restart. Another wallbox needs two
commands as in the charge plan: *Command: pause charging* and *Command: allow charging* (button, switch, selection or number, with value). *Minimum
duration of a pause* and *Pause after taking back* (each 0 = 5 minutes) keep the car from being stopped and started every few minutes. It is taken back
first, as soon as the headroom fits the minimum current plus 0.5 kW, and at once on a reload, a restart, a switch to *Observe* and when the field is
switched off; a mode someone changed meanwhile stays theirs. Not every car charges again by itself: test it with *Observe only* first. The way with a
device of the type *Script* (emergency action, priority 10) still works (see the FAQ).

*Experimental:* tested against a demo evcc (0.319.0, simulated charger) in a fresh Home Assistant (installation test
`tests/install/itest_evcc.py`), not yet on real hardware. Do not enter the same wallbox a second time with its own integration.

### Wallbox controlled by services (since 0.16.2, experimental)

For a wallbox whose charging current has no number entity and can only be set through **services** of Home Assistant. The guard treats it
like a wallbox: it lowers the current step by step down to the minimum current, pauses only as the last measure (if allowed) and gives the
headroom back after 120 s. It never sends 0 A; a pause goes through its own pause service.

**Experimental, not tested on hardware.** The only wallbox known so far for this is the **KEBA P20/P30** with the `keba` integration of
Home Assistant. This rests on the documentation and source code of that integration and on a user's confirmation. If evcc controls your
wallbox today: keep evcc as a fall-back, but **never two controls on one wallbox at the same time**. Try it with *Observe only* first (evcc may
keep running then, the guard sends no limit). For a short test in mode *Active* switch the loadpoint in evcc *Off* or to a fixed current;
otherwise evcc sets the current again in every cycle, and the guard lets go or its lowering is overwritten. Never enter the same wallbox as
*evcc loadpoint* and as *Wallbox controlled by services* at the same time; if both charge with nearly the same power, the guard reports
*wallbox entered twice*.

The dialog first asks **Which wallbox?**: *KEBA (P20/P30)* fills in the services of the `keba` integration, with *Other* you enter
them yourself. The choice is only for troubleshooting and the statistics and changes nothing in the control. It is sent only with *Share
anonymous data* and the consent text of 0.15, and only as the class *KEBA* or *Other*, never the names of the services. There is no new
consent for it. Devices from before the choice count as *KEBA* when their service is one of the `keba` integration, else as *Other*; the
change dialog lets you adjust it.

| Field | Default | Meaning |
|---|---|---|
| Which wallbox? | KEBA | *KEBA (P20/P30)* or *Other*; only for troubleshooting and the statistics |
| Charging power | | required, sensor with the charging power |
| Set charging current (sensor) | | optional: with it the guard checks whether the box took the value and notices when someone else changes the current. **KEBA: leave it empty for now** (see below, from 0.16.3) |
| Wallbox reachable (online) | | optional: while it is off the guard controls nothing |
| Plug, Charging | | optional, recommended without an online sensor: the guard checks with them whether *allow charging* arrived (car plugged in and not charging = sent again) |
| Failsafe mode (binary sensor) | | optional: while it is off the box cannot fall back (a lower value is always a change by someone else); on alone is no proof of a fall-back |
| Fallback current of the wallbox | 0 (unknown) | optional: the current the box falls back to with its failsafe (KEBA: `keba.set_failsafe`) |
| Minimum / maximum current | 6 / 16 A | 6 to 62 A allowed; the guard never sets more than the maximum current. Without the sensor *Set charging current* the guard gives the maximum current back at a release, even if less was set before: enter the value the box normally has |
| Phases | 3 | how many phases the **car** charges with (a one-phase car: 1); this type cannot switch phases |
| Repeat the value every | 15 s | while the guard holds a limit (0 = never), see failsafe below |
| Service: set charging current / field for the current | `keba.set_current` / `current` (empty with *Other*) | required |
| Service: pause / allow charging | `keba.disable` / `keba.enable` (empty with *Other*) | optional, only both together; needed for *May be paused as the last measure* |

How the guard behaves:

- **Minimum gap:** at least 10 s between two changed commands, also for a repetition that brings another value. An earlier command waits
  and is sent then.
- **Failsafe:** a wallbox with a failsafe falls back to its fallback current when no current command arrives for a while. So while the guard
  holds a limit it sends the value again at the set interval. If the box falls back anyway (fallback current entered and shown, or the
  repetition failed or is overdue), the guard sends its value again and writes a line; it does not let go because of it. That holds **once
  per intervention**: if the value drops below the held one again afterwards, it counts as a change by someone else and the guard lets go.
  The sensor *Failsafe mode* only shows whether the failsafe is switched on: on alone is no proof of a fall-back, off rules it out. So the
  guard never keeps fighting an automation that sets a lower current.
  **After a release the guard sends nothing any more:** with an active failsafe the box then falls back to its fallback current after the
  failsafe time and stays there. Use the failsafe only when something else sends regularly, otherwise switch it off. The guard does not set
  up the failsafe itself.
- **Release:** it sets the current from before its intervention (sensor, else the value sent last), at most the maximum current; if none is
  known, the maximum current. Never 0. At a restart, when the integration is unloaded and when switching to *Observe only* it releases
  everything this way and allows a pause it set itself again. What others set is left alone.
- **Release checked:** about 30 s after the last release it checks with the sensor *Set charging current* whether the box shows the value.
  If it still shows the old one, the guard sends again (one line). Without that sensor it sends the release once more. *Allow charging* is
  checked with the sensors *Plug* and *Charging* or the power: if the box charges, it arrived; if the car is plugged in and does not charge
  90 s later, the guard sends it again, after 10 tries a line and a notification. Without these sensors it sends *allow charging* once more.
  Note: if someone disables the box in exactly these seconds (app, RFID, another automation), the guard allows charging again.
- **Pause not confirmed:** if the guard paused the box and no longer holds the pause (the control could not confirm it, restart, unload,
  *Observe only*), it allows charging again. If that does not work (box not reachable, command lost), it says so with a line and a
  notification; without an online sensor and without *Plug*/*Charging* it cannot reliably see a lost *allow charging*. If the wallbox is
  removed while the guard has it disabled or throttled, a line in the log says so: then allow charging at the box yourself. Before going back
  to 0.16.1 set the wallbox to *Observe only* and check that it charges.
- **Observe only:** no service calls for a limit, a pause or a repetition. Only a release still pending (allowing charging again, the current
  from before) still goes out.
- **Box not reachable** (online off or a sensor without a value): the guard controls nothing, writes the reason to the log once and does not
  retry in a loop. When the box is back it sends the current value again. A release that did not arrive is sent later, at most once a minute.
  Time while the box is gone or Home Assistant is off does not count. Only after 10 failed tries with the box reachable it gives up: a line and
  a notification (through the notify services entered) ask to check the box and to release the current or charging yourself. Afterwards the
  state counts as unknown.
- **Someone changes the current:** if the sensor shows a different value than the one sent after about 30 s (and no fall-back to the
  fallback current), the guard lets go of the wallbox, sets nothing back and leaves it alone for 10 minutes (no back and forth with another
  control). A pending release is sent only while the box still shows the throttled value.
- **Sensor does not show the command (from 0.16.3):** the guard judges the sensor *Set charging current* only once it has shown a command of
  the guard (the sensor changed to the value sent). Until then it works as without the sensor: the value sent counts, a release is sent once
  more, a change by someone else is not seen; a sensor value of 0 (no car, a full car) is no change by someone else then either. Once the
  sensor has shown the commands, 0 A during a limit (after about 30 s) is a change by someone else (e.g. Plugwhen's "0 A as stop"): the
  guard lets go and gives nothing back, as up to 0.16.2, but without the rest of 10 minutes: when the car charges again it limits at once.
  At 0 a release never counts as not taken.
- **Guard and Plugwhen at the same KEBA (not checked):** in Plugwhen enter the services for starting and stopping (`keba.enable`/
  `keba.disable`) instead of "0 A as stop". Otherwise the current of the box changes between 0 A (Plugwhen) and the guard's value, e.g.
  8 A. Keep the field *Set charging current* of the guard empty (see above). Reason: according to its source code the library `keba_kecontact` 1.3.0 sends the current as `currtime`; whether the
  sensor *Set charging current* of the KEBA integration shows that value is **not checked and not confirmed**. If it did not, the guard up to
  0.16.2 would have let go without giving the current back (the box stayed throttled), or reported *check the box* after 10 tries at the end
  of every charge under a limit. **Recommendation for KEBA:** leave the field *Set charging current* empty until it is confirmed on real
  hardware.
- **Car charging on one phase:** if *Phases* is 3 and the car charges with about one phase times the allowed current, the guard counts one
  phase. It estimates this only while charging, not in the 30 s after a changed current and (from 0.16.3) only with the sensor *Set charging
  current*; without it the phases set count. Limit: if the car takes less than the allowed
  current (e.g. box 32 A, one-phase car 16 A) it does not see it; then set *Phases* to 1 or the maximum current to the value of the car. If
  the car charged on three phases in this charge, it stays three-phase, also when it throttles strongly near the end. If a charge starts
  throttled already (e.g. an almost full battery), a three-phase car may count as one-phase until that charge ends; a lowering then has no
  effect and is reported as *not carried out*. The estimate is only for lowering: a pause always ends on the phases set (else allowing
  charging again would come too early).
- **Refused command:** if the box refuses a command, the service does not report this as an error according to the source code of the library 1.3.0. So the
  guard checks the effect with the sensor *Set charging current* and the power, as with other devices (*not carried out*). Without that
  sensor it only sees the power.

**Not checked** (statements according to the source code of the library `keba_kecontact` 1.3.0 that Home Assistant uses, not checked on
hardware): the library sends without waiting, retry or feedback; the reaction time of the box; how many commands the box accepts in a short
time; whether `keba.enable` is refused without a prior authorisation; whether the box accepts a current the library sends with a decimal
(e.g. "16000.0" instead of "16000"); which value the sensor *Set charging current* shows after a failsafe fall-back; whether that sensor
shows the current sent as `currtime` at all; whether two controls
(evcc and Home Assistant) can talk to the box at the same time. The guard always sends whole amps.

Other wallboxes with services can be entered by changing the service names. That is not checked.

*KEBA is a trademark of KEBA AG, no affiliation.*

**Observe only (every device, since 0.14):** a switch in each device. The guard then only writes to the log what it would do with
that device (*Observe only: Wallbox would be limited from 16 A to 12 A (−2.0 kW …)*, at most once per quarter hour), sends nothing to it and does not
count it as a lever, so it does not move on to other devices because of it. Good for trying a new device (for example an evcc
loadpoint) next to the running guard.

**A wallbox entered twice:** if a *Wallbox* device and an *evcc loadpoint* charge at the same time with nearly the same power (within
15 %, over 1 kW) for two minutes, the guard writes once to the log that it is probably the same wallbox and shows it in the
attribute `wallbox_twice` of the status sensor. It changes nothing; enter the wallbox only once (as evcc loadpoint if evcc
controls it).

### Wallbox compatibility

**Full list for wallboxes, batteries and heat pumps, with the test status of every integration (tested by us / entity types verified in the source / help wanted): [docs/COMPATIBILITY.md](COMPATIBILITY.md).** Nothing is marked "tested" for the new device types yet - reports are welcome (see the end of that page).

What the guard needs from a wallbox integration: a **charging power sensor** and a **settable charging current**
(`number`, A; since 0.14.3 also a list like "6 A", "8 A" …, e.g. Anker SOLIX V1). Checked in the integrations' source code on 2026-10-25; tried on real hardware: the Wattpilot
(authors) and the Anker SOLIX V1 (a user, 0.14.4). Entity names change between versions - look for them in your own installation.

| Integration | Charging current as `number` | Power sensor | Usable |
|---|---|---|---|
| Wattpilot (community, `wattpilot-HA`) | yes, "Max Charging Current" | yes | **yes** (tested; phase selection available) |
| Wallbox (Home Assistant core) | yes, "Maximum charging current" | yes (kW) | **yes** (no phase switching) |
| OpenEVSE (core) | yes, "Charge rate" (A) | yes | **yes** |
| Zaptec (community) | yes, "charger_max_current" | yes (W) | **yes** |
| OCPP (community, `lbbrhzn/ocpp`) | yes, "Maximum Current" | yes | **yes** (sets a charging profile; check how your charger reacts) |
| Alfen (community) | yes, several "max current" numbers | yes | **with care** - these are device settings; frequent writing was not checked |
| KEBA (core) | no, only the service `keba.set_current` | yes | **via helper** (below) |
| Easee (community) | no, only services (e.g. dynamic limit) | yes | **via helper** (below) |
| Ohme (core) | no (numbers are target percentage etc.) | yes | no |
| Blue Current (core) | no (only start/stop switch) | yes | no |
| myenergi (community) | no (minimum green level, priorities) | yes | no |
| evcc | own device type **evcc loadpoint** (REST, no integration needed): ceiling of the loadpoint | yes | **yes, experimental** (demo evcc 0.319.0, not on hardware) |
| go-e Charger (community, `marq24/ha-goecharger-api2`) | yes, number in A (6-32 A); phase mode `psm` as select | yes | **yes** (checked in the source, not tried on hardware; Gemini flex is named as supported) |
| openWB, Tesla Wall Connector, others | not checked | | unknown |

**Via helper** (charger sets the current only through a service): create an `input_number` helper (A, step 1,
your min/max) and an automation that calls the service with the helper's value when it changes. Enter the helper
as "charging current setting". The guard then changes the helper and the automation passes it on.

### Roadmap

Nothing in this list is built yet (done in 0.13: house and car apart, battery reserve, CSV export, AI explainer, English texts, the phone view *Today*).
The order is a proposal, not a promise.

**Planned**

1. **Feedback from other installations:** the integration is public and in the Marketplace (HACS default list, 0.13.2). The
   installation test on a fresh Home Assistant 2026.10.3 (Docker, `tests/install`) passed - config flow from scratch,
   devices, observe and active mode, release, services, restart - and hassfest and the HACS validation pass. What is
   still missing are real-world reports from other installations (see *Support and feedback*).
2. **Real-hardware tests** of *Throttle power* and *Change settings* (heat pumps) and of the battery release on other
   makes - until then they are simulator-tested only. Test reports are welcome (issue template *device test report*).
3. **Charge plan closer to the risk windows:** avoid forecast peaks when placing the charging quarters, and a *daily
   plan* that combines solar forecast, departure times and the learned load pattern.
4. **A smarter house forecast:** weather, outdoor temperature and the solar forecast as additional inputs of the
   learned load model (a colder week lifts the heating load, a sunny day lowers the grid import). The learned weekday x
   quarter-hour pattern stays the base, the weather only corrects it; without a weather entity nothing changes.
5. **Connectors (optional, opt-in):** the CSV export exists (0.13); where a platform offers a documented interface, a
   connector could send the data there (for example platforms for energy
   communities). A connector depends entirely on the other platform's interface and is a separate optional part:
   nothing leaves the installation unless the user sets it up.
6. **Dynamic tariffs:** charging by day-ahead price as one more input of the plan (only useful with such a tariff).

**AI features** (the explainer is built in 0.13, the others are planned; optional, **off by default and off after a restart**, with a daily cost limit). The AI is used
through Home Assistant's *AI task* entity, so every user chooses the model (cloud or local) and no key is built in.
**The rule: the AI explains, advises and plans - what is switched now is always decided by the fixed rules** (every 20
seconds, also without internet), and every AI proposal is checked against hard limits before it is used.

| Function | What it does | Risk |
|---|---|---|
| **Explainer** (built, 0.13) | Turns the day's interventions into a short text, optionally as a message ("Pool paused 12 min so the car is full by 7") | none, read only |
| **Weekly review with suggestions** | "Three tight quarter hours, all Sundays at 18:00 with oven and car. Suggestion: start charging at 20:00." Nothing changes without confirmation | low |
| **Set-up by conversation** | A sentence like "the pool does not matter, the freezer may be off 30 min at most" becomes a proposal for devices, priorities and maximum off time that the user confirms | low |
| **Ask the guard** | "Why was the wallbox throttled yesterday evening?" via Assist, chat or the Home Assistant MCP server | none |
| **Daily plan** | From solar forecast, weather, appointments and the learned load pattern a proposal (e.g. charge the car 11-15 h, battery reserve 30 %), validated by the rules before use | medium, therefore proposal only |

Learning of load patterns (the cooker cycles, the oven on Sundays) already needs no language model: the guard does it
locally with simple statistics (see *Load forecast*).

### Cost, savings and optional features

Four switches; three are **on by default**, the Beta switch *Use the saved budget of the quarter hour* is **off by default** (for all of them the last state is restored after a restart):

| Switch | What it does |
|---|---|
| **Use peak already reached as limit** | The tariff bills the highest quarter hour of the month. If a peak above the limit has already happened this month (say 12 kW), quarter hours below it cost nothing extra – the guard then works with that peak as its limit for the rest of the month (the limit number itself stays unchanged). Only helps after a peak above the limit; with a month peak below the limit nothing changes. The month peak counts from the moment the integration measures it. |
| **Use the saved budget of the quarter hour (Beta, more risk of peaks)** | From 0.16.2, **off by default**, on the settings card. Only the raising of a wallbox or throttle may use the budget saved earlier in the quarter hour, minus a cushion of 0.1 kWh. The gain is small, the risk of late peaks larger; keep it off with slow wallboxes (Wattpilot, cloud). Exclusions and numbers: [FAQ](FAQ.md). |
| **Message on intervention** | Via the notify services of the general settings: (1) at the first real intervention a message **with everything the guard did in that step** (e.g. "Wallbox 16 A -> 12 A (3-phasig, 1.6 kW zu viel)"), at most every 30 minutes; (2) when the guard has given everything back a **summary of all steps** with times (up to 15 lines). Not sent in observe mode. |
| **Calculate cost and savings** | Shows what the month's peak costs and what it would have cost without the guard. |

**Entering the costs:** the numbers *Demand charge up to the threshold* and *Demand charge above the threshold*
(EUR per kW and year) and *Price threshold* (kW, default 10) – from the tariff sheet of your grid operator. They
default to 0 (nothing is shown until you enter them). The monthly peak is billed with one twelfth of the annual
price; the part of the peak up to the threshold with the first price, the part above with the second:

```
cost = ( min(peak, threshold) × price_low + max(peak − threshold, 0) × price_high ) / 12
```

Sensors: *Demand charge this month*, *… without the guard (estimate)*, *Savings this month (estimate)*,
*Savings this year (estimate)* (attribute `months`), *Relief now (estimate)*.

**How the savings are estimated** (only in active mode, nothing is "saved" while only observing): for every quarter
hour the guard adds up what its interventions kept out of the grid import – wallbox: what its setting would have
allowed at the original current minus what it can draw now (never less than it really draws); switchable device:
the power it had when it was switched off, while it is off; emergency action: the configured expected reduction.
The highest of these "unguarded" quarter hours of the month is billed with the tariff. This is an estimate, not a
measurement.

### Confirmation of commands, early warning, weekly report

**Confirmation of commands (always on, nothing to set up).** A "done" from a service call proves nothing: a cloud
wallbox may accept the command and ignore it, a smart plug may be offline. The guard therefore reads the result
back about 60 seconds after every real intervention:

| Device | What must show |
|---|---|
| Wallbox | the current entity is at or below the new value, and after the phase pause the charging power is not clearly above what the new current allows |
| Switchable device | the switch is off |
| Throttle | the number has the new value |
| Battery / setting | the release value is set (nothing left to release) |

If not, the command is **repeated once**. If it still does not show, the guard logs it, sends one message per
device (at most every 30 minutes) and leaves that device alone for 10 minutes, so the **next lever of the order
is used** instead of waiting for a device that does not react. When the device follows later, it is used again.
Releases (giving back) are not checked: if one fails, the device simply stays limited and the guard tries again.
Observe mode does not check anything (nothing is sent). The count is the attribute `unconfirmed` and appears in the
weekly report; log lines read "no reaction ... repeating the command" and "command not carried out".

**Early warning** – switch *Early warning before an intervention*, **default off**. One message per quarter hour
when the forecast of the running quarter hour reaches 90 % of the limit while the guard has not yet intervened
(an intervention sends its own message). Useful in observe mode to see how often a quarter hour comes close.
Needs *notify services* in the general settings.

**Weekly report** – switch *Weekly report*, default on. On Monday from 07:00 the guard sends a short report of the
last full week (Monday to Sunday) via the notify services: highest quarter hour with day and time, days above the
limit, interventions (real, observed, not carried out), the month's peak and – if prices are entered – the month's
cost and the estimated saving. Nothing is sent for a week without measurements (e.g. a new installation). The last
report is the sensor *Weekly report* (state = week, attribute `text`) and shown at the end of the tab *Week*.
Service **Send weekly report** (`viertelstunden_waechter.send_week_report`, fields `current_week`, `push`) creates it
on demand, e.g. to see how it looks:

```yaml
action: viertelstunden_waechter.send_week_report
data:
  current_week: true   # the running week so far instead of the last full week
  push: false          # only create the sensor, send no message
```

### Language

Everything follows the language of Home Assistant: German for German installations, English for every other
language. That covers the set-up dialogs, entity names, services, the dashboard, the weekly report, the AI explainer and
(since 0.13) the log lines and messages of the guard ("Wallbox 16 A -> 12 A (3-phase, 1.7 kW too much)"). Lines that
are already in the log keep the language they were written in.

### House and car apart, battery reserve, export, AI explainer (0.13)

**House and car apart (automatic).** With a wallbox entry the guard learns two patterns from the same quarter hours:
the house without the wallbox (measured import minus the wallbox power) and the wallbox alone. The forecast normally
adds them up. If a vehicle entry says the car is **full** (state of charge at its target) or **not plugged in** (the
optional *connected* entity is off), and the wallbox is idle, the forecast leaves the car out: the usual evening charging
is then no risk window, *Throttle ahead* keeps no reserve for it and *Battery reserve* does not hold the battery for it.
The charge plan uses the house alone (it adds the car itself; before 0.13 it counted the car twice). Older data (history
import, months before the update) stay totals until they are replaced by new quarter hours (8 samples per slot).

**Battery reserve before a peak** (switch, **default off**). For a battery entry you can enter a *setting that keeps the
charge* and its value (for example the maximum output power set to a low value, or a mode such as standby) and how many
minutes before a forecast risk window it starts (default 60). With the switch on, the guard sets it before the window,
so the battery is not emptied for self-consumption and can still help in an emergency; after the window it puts back
the value it found. It only touches batteries with such a setting, does nothing while it has released the battery for an
emergency, logs every step ("Akku-Reserve: ... hält die Ladung ...") and only logs in observe mode. After a restart or
when the integration is unloaded a held battery is given back first. If your own automations change the same setting
(for example while the car charges), decide which one is in charge - the guard only puts a value back while it is still
the one it set.

**Freeze at the current state of charge (from 0.15).** If the setting is a minimum SOC (a number, e.g. at a Victron), enter
`soc` as the value. The guard then sets the minimum to the state of charge at that moment (from the battery's *state of
charge* sensor), rounded **down** to the setting's step: a minimum above the state of charge would make some inverters charge
from the grid, a new peak. It never sets a value below the one already set, so holding never releases the battery.

**Minimum SOC follows the charge back up (from 0.15, switch at the battery, default off).** When the guard releases a battery
through a minimum SOC (e.g. 30 → 15 %), it normally sets it back at once afterwards. With the battery at 20 % a Victron ESS then
charges from the grid to 30 % right away. With the switch the guard sets the minimum to the state of charge instead (rounded down,
never below the release value) and raises it every cycle while the battery charges, e.g. from PV: 20, 21, 22 … until the old value
is reached. If someone else changes the value it stops. In observe mode, when the switch is turned off and when the integration is
unloaded the old value comes back at once; after a restart it carries on. Only switch it on for minimum-SOC settings in percent,
not for power or mode settings; it needs the *state of charge* sensor.

**Step of the minimum SOC (from 0.15, optional).** The minimum follows in the steps the setting reports. Some integrations report
a coarse step although the battery takes every whole percent (e.g. Victron ESS reports 5 %). Enter the step you want in *Step of
the minimum SOC*, e.g. `1`; then it follows 20, 21, 22 … instead of 20, 25, 30. Try it once by hand first (developer tools >
actions > `number.set_value` with e.g. 22): if the value stays, the battery takes it. Works for any battery, not only Victron.

**Recharge from a time (from 0.15, optional, needs the switch above).** If PV has not brought the battery back to the old minimum
by the time *Recharge from* (e.g. 22:00), the guard sets it back and the battery charges from the grid. With *Setting while
recharging* and its value (e.g. the maximum charge current of an ESS at 40 A) it sets that **first**, so the battery charges
slowly, and puts it back as soon as the old value is reached. If a release ends after that time, recharging still starts (up to
12 hours after the time). If the battery is released again meanwhile, the setting comes back at once. If someone else changed it
meanwhile, it is left as it is. **From 0.16.3** the recharge from the grid starts only from the quarter hour after the take-back,
only while the guard holds no other device, and only with room for the expected charging power (*Expected relief*, or more if
*Power of the battery* measured more while recharging) plus 0.2 kW; until then the minimum SOC keeps following the charge. With
little room and no PV the battery is then recharged from the grid later or not at all. **Exception:** while the guard is not
needed (*Only needed while* is off or a pause runs) no room is asked for; the quarter hour after the take-back still holds. Also
**from 0.16.3** the recharge counts as done (setting put back as when the old value is reached) when the state of charge is at
most 3 percentage points below the old value and has not charged for 10 minutes (some batteries, e.g. a Victron ESS, do not
charge for a difference that small because of their own hysteresis); the minimum SOC then goes down to the state of charge
(rounded down) and follows it back up as after a release, and no second recharge starts in the same recharge window (the next
night it tries once more; review 18.12.2026). If the setting does not take that low a value, the old value stays. Since the review
of 15.12.2026:
- **Charged** means every new highest state of charge and, with *Power of the battery*, as long as that sensor shows at least
  50 W (either sign) and the state of charge does not fall. Without that sensor, after a rise was seen, the guard waits 1.5 times
  the time between two steps (10 to 30 minutes), so a slowly charging battery with a whole-percent state of charge does not count
  as "done" too early.
- **Expected charging power:** only the part from the grid is learned (a PV charge in the morning does not count). A recharge
  without a measurement that is released again raises it by at most 0.5 kW (never more than *Expected relief* plus 1 kW). The
  learned value expires after 24 hours and is replaced by the measurement of a recharge that ended undisturbed.
- **Several batteries:** a recharge of another battery that has just started counts as load for 2 minutes, until the average
  shows it; two batteries do not start against the same room.

**CSV export** (service `viertelstunden_waechter.export_csv`). Writes the quarter-hour load profile (kept 120 days:
start, end, import kW and kWh, estimate without the guard, wallbox kW) or the daily peaks (400 days) to
`config/viertelstunden_waechter/export/` - not a public folder. Format `standard` (comma, decimal point) or `excel_de`
(semicolon, decimal comma). Small files are also returned in the service response.

```yaml
action: viertelstunden_waechter.export_csv
data:
  kind: quarters      # or days
  days: 31
  format: excel_de
```

**AI explainer** (switch, **default off and off after every restart**). Choose an *AI task* entity in the general
settings (Settings > Devices > AI tasks; you pick the model, cloud or local - the guard has no key of its own). Every
evening at 21:00 the explainer turns the day's log into 2-4 plain sentences ("The wallbox was lowered from 16 to 12 A
at 16:45 while ..."), shows them in the sensor *Explanation of the day* and the tab *Today* and sends them via the
notify services. On a day without interventions no AI is asked (a fixed sentence instead). At most 4 AI calls per day;
the AI only writes text - it never decides or switches anything. Service `viertelstunden_waechter.explain_today`
(field `push`) asks on demand.

### Load forecast

Switch **Learn and show the load forecast** (default on). The guard learns the typical grid import for every
weekday and quarter hour of the day: each finished quarter hour adds a sample to its slot (what the import would
have been without the guard), a slot keeps the latest 8 samples. Per slot: *typical* = median, *high* = second
highest sample (the highest if fewer than four samples). A quarter hour is a **risk** if its *high* exceeds the
current target and at least two samples exist.

On the first start the model is filled from the **hourly statistics of the import counter** (up to 12 weeks, so
the forecast is useful right away). An hourly mean is a lower bound for its four quarter hours, so peaks are
underestimated at first and become accurate with the live samples. Needs the counter in the general settings and
the recorder.

Sensors:

- *Typical import now (forecast)* – attributes `high_kw`, `samples_here`, `samples_total`, `learned_slots`
- *Expected peak in 24 h (forecast)* – attributes `windows` (risk windows with start, end, `high_kw`) and `hours`
  (hourly `typical` / `high`, for charts and cards)
- *Next peak risk* – timestamp of the next or running risk window (attributes `until`, `high_kw`)

The forecast is displayed and feeds the charge plan. It changes what the guard does only if you switch on
**Throttle ahead using the forecast** (below).

#### Weather correction (0.14, switch *Weather correction of the forecast*, default on)

Heating in winter and air conditioning in summer change the load, so the plain weekday pattern is too low on a
cold or hot day. In the general settings choose a **weather entity** (forecast of the outdoor temperature) and
optionally an **outdoor temperature sensor**. Without them nothing changes.

- Every learned sample also remembers the outdoor temperature at that time.
- From whole days (house load against mean temperature, after removing the weekday habit) the guard fits two slopes:
  extra kW per kelvin **below 15 °C** (heating) and **above 22 °C** (cooling). A slope is only fitted if the days
  really show cold or hot weather, is never negative, and needs at least 14 days. Until then the forecast is the old one.
- For a forecast quarter hour every sample is moved to the expected temperature (hourly forecast of the weather
  entity, or the daily mean if it has none). Samples without a temperature stay as they are.
- With an outdoor temperature sensor with long-term statistics the temperatures of the last 12 weeks are read once,
  so the correction can start at once; without it the guard learns the temperature from now on (about two weeks).
- The attribute `weather` of *Typical import now (forecast)* shows what is learned: slopes, days used, fit quality (`r2`).

Limits: the model describes the **grid import**. On a sunny day a solar plant lowers the import, so a hot and sunny
day can show less cooling load than a hot and cloudy one; the solar forecast as a further input is planned. The
correction is a mean over the day, not a daily curve of the heating. With a wallbox the car is excluded from the fit
(house without wallbox) once the guard measures it live; the first import from the statistics still contains the car.

#### Charge plan of a car planner (optional)

In the general settings you simply **choose the car planner** (for example *Plugwhen*; it is suggested if exactly one is installed):
the guard then finds the charge plans of all its vehicles by itself, also vehicles added later. Another planner can be connected
with the field *Other charge plan sensors*. A plan sensor needs the attributes `windows` (start, end, `energy_kwh`, `peak_kw`) and
`departure`, and a state of `planned`, `not_needed` or `infeasible`.

- Until the departure the forecast is the house alone **plus what the plan says the car takes** in each quarter hour (average
  for *typical*, peak for *high*). The learned wallbox pattern does not count there: the plan knows better when the car really charges.
- A plan with no windows (*not needed*) means no car load until the departure. After the departure the usual view applies.
- Several cars add up. The attribute `car_plan` of *Typical import now (forecast)* shows whether a plan is used.
- **Without a plan sensor, or when it is unavailable or its state is something else, nothing changes.**

- **Only an executed plan replaces the learned wallbox pattern.** If the planner says with the attribute `executed: false` that it only
  recommends and nobody switches the wallbox by the plan (Plugwhen in learn mode), the **higher** of the plan and the learned pattern counts:
  the car may charge anyway as soon as it is plugged in. (Before, a plan "not needed" took the car out of the forecast; in one house the
  expected peak was 2.5 kW, the real one 9.1 kW.) The attribute `car_plan.executed` shows it. A plan without the attribute counts as executed.

#### The guard and a car planner together

The two have different jobs and each works on its own:

| | Peak guard (this integration) | Car planner (for example Plugwhen) |
|---|---|---|
| Question | Is the running quarter hour going above the limit? | When should the car charge so that it is ready at departure? |
| Time | every few seconds, in real time | ahead, for the whole parking time |
| Acts | throttles the wallbox, switches loads, gives everything back | plans (sun first, the rest spread at low power), warns if the car will not be ready |
| Needs | the grid import in W | state of charge, departure, wallbox power |

- **The guard always has the last word.** A plan never lifts the limit: if a peak would come anyway (cooker, oven, a car that
  starts by itself), the guard throttles as usual. It only lowers, the smaller value wins.
- **The planner learns of a throttle by itself.** It compares what really arrived with its plan and spreads the rest again; the
  guard is not changed for that and sends nothing.
- **Use one charge plan, not two.** The device type *Vehicle (charge plan)* of the guard is a simple planner for installations
  without a car planner. With a car planner chosen, switch the guard's own plan off (*Calculate the charge plan*), otherwise two
  plans that may disagree are shown (for example a fixed 80 % target against the planner's reserve-based target).
- **The dashboard follows the choice** (service *Create dashboard*, see *Dashboard*): with a car planner chosen in the general
  settings, the charge plan card shows **the planner's plan** - per vehicle the plan sensor, *Ready for departure* if the planner
  has one, the windows with energy, highest power and the share from the sun - plus the line *Car plan in the forecast*
  (connected, how many windows, until when). **Either the planner or the guard:** with a car planner the guard's own plan and its
  two switches are not on the dashboard at all (they stay on the device page; switch *Calculate the charge plan* off there).
  Without a car planner the card is the guard's own plan as before.
- Both integrations stay fully usable alone: the guard without a planner, the planner without the guard (then it has no load
  forecast and plans on its own data).

#### Throttling ahead by the forecast (switch, default off)

Normally the guard reacts when the running quarter hour heads above the target. With the switch **Throttle ahead using
the forecast** it uses the learned weekday pattern as well: in a **risk quarter hour** (the forecast `high` is above
the target, at least 3 samples) it keeps a **reserve** free: the usual spike on top of the typical value
(`high - typical`, at most 3 kW, ignored below 0.5 kW). It then acts as if the target were that much lower - but only with
the *smooth* levers:

- the **wallbox current** is lowered (never to 0, never below your minimum),
- **throttles** (for example a heat pump in percent) are lowered stepwise,
- **no device is switched off** and **no phase switch** happens because of a forecast (that pauses charging);
  those remain reserved for a real excess.

Release is the other way round: when the risk quarter hour is over the reserve is zero and the usual stepwise
give-back follows. The log lines start with "Vorausschauend (laut Prognose Spitzen bis ... kW, typisch ... kW):", so you
can see why it acted; the status attribute `forecast_reserve_kw` shows the reserve of the running quarter hour.

**For Plugwhen (and other planners), status sensor attributes** (display only, the control does not use them):

- `predictive`: the switch *Throttle ahead using the forecast* (true/false).
- `paused`: a pause is running (`pause_until` as before).
- `reserve_plan`: one entry `{"start", "reserve_kw", "target_kw"}` per quarter hour of the next 24 hours, from the current one,
  ascending; `start` in ISO 8601 with time zone, `reserve_kw` the reserve the guard would apply there (the same calculation as in
  the cycle), `target_kw` = effective limit minus margin for that quarter hour. **Empty** with the switch off, during a pause,
  outside the mode *Active* and while the lock entity is on (the guard acts on nothing then). Without the load forecast every reserve is 0.
- `reserve_plan_computed_at`: when the list was worked out (once per quarter hour, at once after a change of switch, pause, mode,
  limit or margin).

`reserve_plan` and `reserve_plan_computed_at` are not written to the recorder.

**Plugwhen's lowered charging current (read by the guard).** Plugwhen can lower the charging current of the wallbox to its
planned power in a grid window (*charging current to plan*, e.g. 16 A -> 10 A) and gives its original back at the window's end.
If the guard throttles in such a window, the value at the start of its intervention is Plugwhen's (10 A), not the real original.
So that 10 A does not stay on the wallbox, the guard reads, **only while it holds a wallbox current or a throttle number**, the
attribute `current` of Plugwhen's charge plan sensors (unique_id ending with `_charge_plan`, looked up every 10 minutes):

- `entity`: the current entity Plugwhen wrote to; must be the guard's *charging current setting* (wallbox) or *number* (throttle).
- `written_a`: Plugwhen's value. Only if it is the guard's original of the intervention is `orig_a` taken.
- `orig_a`: the real original. It is kept with the intervention (also over a restart), so it stays when Plugwhen forgets its value.
- `window_until`, `why`: while the window runs (`window_until` later than now, or unknown, and `why` not `restore_pending`; a `why`
  that only comes in a running window, `set`, `same`, `too_soon`, `waiting`, `foreign` or `below_max`, always counts as running)
  the guard gives back only to Plugwhen's value, as before, and Plugwhen gives back its own original at the window's end. After it,
  the guard gives back up to `orig_a` (never above the device's maximum), stepwise as usual, or at once if the car stopped
  charging, at a pause, a change of mode or a restart. The window's end is kept with the intervention: when the attribute is
  missing (a restart of Home Assistant or a reload of Plugwhen before its first run, its sensor gone for a moment) the guard gives
  back only to Plugwhen's value until that end, also at a pause or a change of mode; without a kept end it stays at that value.

Nothing is written at Plugwhen. Without Plugwhen, with another entity or without the attribute, everything stays as before. The
control itself does not change; only the value it gives back to.

**Charging current together with Plugwhen.** Both can set the charging current of the same wallbox, so they hand it over in
turn and never write at once. Plugwhen only lowers it inside its own window (*charging current to plan*); the guard only
throttles when the peak would otherwise come. The guard reads Plugwhen's value (see above), never writes to Plugwhen, and in the
end the wallbox is back at the real original, not at the lowered value. Without Plugwhen nothing of this is used.

**Device not reachable.** A device whose entity has no state (unavailable, deleted) for longer than 30 minutes is announced once
("... not reachable since 20:00.") and once more when it is back. A short gap says nothing; the time Home Assistant itself was off
does not count; one device is announced at most once in 6 hours (the status still shows it). It always goes to the log, as a
message only with *Message on intervention*, and not in the mode *Off*. The status attribute `unreachable` lists the names (only
while there is one, not recorded); the dashboard shows it under *What is going on*. This is not the device check: it only says
whether Home Assistant gets a state at all, not whether the device works as it should.

Needs *Learn and show the load forecast* (on) and enough samples: the history import fills the profile at first with
hourly means (peaks underestimated), the live quarter hours make it accurate within a few weeks. In **observe mode**
it only logs what it would do. Recommended: switch it on after a few days, once the weekly profile looks right.

### Charge plan for the car

Device type **Vehicle (charge plan)**. It plans in which quarter hours the car should charge so that it reaches its
target by the next departure, and shows the plan. **Carrying it out is a separate switch, off by default.**

**What you enter:** the car's state of charge (sensor, %), the target (fixed percentage, optionally from a sensor, a number or since 0.14.3 a list
such as the car's charge limit, e.g. "80%" with Fordpass), the battery capacity (kWh), the next departure (a *time* entity - the next
occurrence is used - or a date-time entity / `input_datetime` / timestamp sensor), the highest and lowest charging
power of the wallbox, the house base load and charging efficiency, optionally a "car plugged in" entity, and optionally the commands to
**allow** and **pause** charging (a button, switch, selection or number).

**How it plans** (`plan.py`, tested):

1. Energy needed = (target - state of charge) x capacity / 0.9 (charging losses).
2. **Sun first:** if a solar forecast exists, quarter hours with PV surplus (forecast minus house base load, at least
   the lowest charging power) are filled first - charging from the sun costs no grid energy.
3. **Then the quietest quarter hours**: the learned expected grid import (the *high* value of the load forecast)
   decides; a quarter hour is only used as far as *expected import + what the car takes from the grid* stays below
   the peak target.
4. If the target cannot be reached by departure the state is **Target not reachable** and the missing kWh are shown.
   The plan never pretends.

**Setting up the solar forecast:** Settings > Dashboards > **Energy** > edit your solar panels > switch on
**"Forecast production"** > choose the forecast integration (e.g. *Forecast.Solar*, set up beforehand under Settings >
Devices & services) > Save. Without this step the plan does not know the sun, even if the forecast integration is
installed.

**The solar forecast is optional and comes from the Energy dashboard.** The plan uses the solar forecast that is set
up there (Settings > Dashboards > Energy > Solar panels > *forecast*; integrations that provide one include
Forecast.Solar and Solcast). **Without one the plan still works**, but only on the expected grid import, and the
sensor shows a hint (`solar_used: false`). The hourly forecast is spread over its four quarter hours.

**Carrying it out** (switch *Also carry out the charge plan*, **off by default and always off after a restart**):
outside the planned windows the *pause* command is sent, inside them the *allow* command. It needs a pause command
(without it the plan stays advice). **The plan does not set the charging current:** inside a window the car charges with
what the wallbox is set to, even if the plan reckons with less. Only the guard lowers the current, and only when a peak
threatens. Safety rules:

- only while the plan can reach the target (state *Planned*) and the car is plugged in (if you entered that entity);
- if the plan is not feasible, not needed, has no departure, the switch is turned off, the integration unloads or
  Home Assistant restarts, the *allow* command is sent so that the car charges normally;
- at most one command per five minutes while the plan runs; resuming is never delayed;
- if a device answers slower than 15 s (e.g. a car through its cloud), the command goes on and counts as sent; if it really
  fails, a pause is tried again after five minutes, resuming after one minute (from 0.14.4);
- the peak guard still works on top of it and, as always, never stops the car by itself.

**Limits:** only the first vehicle entry is used; the plan is advice based on habits (the load forecast) and a
forecast, not a guarantee; the car may behave differently (it can end a session by itself); it has **not been tried on
real hardware yet** - start with the switch off and compare the plan with what you would do.

Sensor *Charge plan* (states: off, no vehicle, state of charge missing, no departure time, not needed, planned,
target not reachable) with the attributes `windows`, `text`, `needed_kwh`, `planned_kwh`, `solar_kwh`, `grid_kwh`,
`shortfall_kwh`, `ready_at`, `latest_start`, `departure`, `soc`, `target_soc`, `solar_used`, `paused_by_plan`, `hint`.

### Dashboard

Service **Create dashboard** (`viertelstunden_waechter.create_dashboard`) builds a ready-made dashboard with the
entities of *your* installation (whatever the device is called, in German or English) in three tabs, in the same design as
Plugwhen: **Today**, **Week** and **Settings**. The paths stay `heute`, `statistik` and `waechter`, so links and a home
screen of the app keep working. Graphics instead of tables and lists: the sensors draw them (attributes `chart` and
`chart_alt`, 400 px wide, no text below 13 px, a status never by colour alone), the cards only show them. Only standard
cards are used. With a car planner chosen in the general settings the charge plan card shows the planner's plan instead of
the guard's own (see *The guard and a car planner together*); create the dashboard again after choosing or removing a planner.

**How to use it** (administrators only): Developer tools → Actions → *Create dashboard*, run it, and copy the whole
response (or the YAML from the notification it shows). Then Settings → Dashboards → Add dashboard, open it, three dots → Edit →
three dots → Raw configuration editor, paste, save. The service **never writes into an existing dashboard**; it only
returns the YAML. All services of the integration (`create_dashboard`, `import_history`, `send_week_report`, `export_csv`,
`explain_today`) can only be called by administrators (or by automations and scripts).

**Today** (made for the phone), top to bottom:

- **What is going on**: one headline from the status (for example *All within the limit* or *The guard intervenes*), below it
  the mode and the effective limit; the status, the **grid import now** (when a grid sensor is set) and the **mode** as a
  narrow tile to switch between *Off*, *Observe only* and *Active* on the go; then **this quarter hour**: the forecast as a
  large number with a bar, the target as a triangle, the limit as a dashed line and the status in words with its sign.
- **Today's quarter hours**: tiles with the peak today, the peak this month and the interventions today, below them one bar
  per finished quarter hour (red with a ✕ above the limit). Right after midnight: *No finished quarter hour today yet*.
- **The next 24 hours** (only with the load forecast on): the next risk window and one bar per hour (solid = typical, light =
  highest expected value, red with a ✕ above the target). While the forecast learns, the card says so.
- **Latest interventions** as a timeline (an observed one with a dashed mark) and the explanation of the day when the AI
  explainer is on.
- **Device check** (small, only while the sensor is there): one line with the number of devices checked and a pill with the
  worst result (*✓ All fine*, *⚠ 1 warning*, *ⓘ 2 notes*), the devices with a finding first with their sentence, a chip per device
  that is fine, devices that still learn only as a number (*2 devices still learning*), and for a device with *no check* the
  reason (for example *Power too uneven (changing devices on this socket)*, with the hint that one device per socket gives a
  check). Without *Share anonymous data* one quiet line says how to switch it on. The long card with every device stays on
  **Settings**.

**Week**: the highest quarter hour per day of the last 6 weeks (red with a ✕ above the effective limit; values from the
history import are hourly means, a lower bound), the typical week as two heat maps (*typical* and *highest values*, only
with the load forecast), the peak per month (dashed outline = estimate without the guard) with cost and savings when the
cost calculation is on, and the last weekly report as tiles with its text below.

**Settings**: every setting and feature as a full-width tile (mode, strategy, limit, safety margin, prices ...) with the
effective limit and its reason, forecast and weather correction, the charge plan, the sources (with evcc), the device check
(with the reason for every *no check*) and the feedback.

A graphic without data yet is left out or the card says it is still learning; that is normal on a fresh installation. The
quarter hours come from the attribute `today_quarters` of the sensor *Last quarter hour*. If images are not shown, reload the
dashboard (clear the frontend cache in the app).

**Colour scheme of the graphics** (general settings, Configure): the graphics are images and cannot follow the theme of Home
Assistant. *Mid tones* (default, as before) read on light and dark; *Dark theme* draws light text (titles and numbers almost
white, labels light grey) for a dark theme, *Light theme* dark text for a light one, each with a contrast of at least 4.5:1.
The status colours stay the same. The sensors draw again at once; for the sources graphic on Settings create the dashboard again.

### Advisor (peak advisor, stage 1)

At the top of the tab **Week**. The advisor only reads what the guard stores anyway (daily peaks, log, interventions, quarter
hours) and **never changes a setting itself**; it does not touch the control. Every piece of advice ends with *Suggestion: enter it
yourself* and names the setting (for example *Throttle ahead* or the order of the devices in the guard's options). A priority is
only ever a suggestion.

**How to read it:**

- **Advice** as tiles: ➜ *Suggestion* (something you can set) or ⓘ *Finding* (for information), with value, reason and number of
  days. Without advice yet the card says why (which data is still missing).
- **Peak clock**: a 24-hour circle (0 at the top), the ring coloured by time of day: *Night* 22-6, *Morning* 6-12, *Day* 12-18,
  *Evening* 18-22. Each circle is one of your highest days, the direction shows the time of the peak; the higher the peak, the
  redder, bigger and farther out. The most frequent 6-hour window is an arc in the accent colour, the middle names it with the
  number of days in it. With 60 % or more in it (a clear cluster) the arc is strong, its days have a thick rim and the line
  below starts with ➜. Below that the arc stays pale and the clock says "Most often between …, no clear cluster yet", as a
  finding without advice.
- **Test a limit**: choose a trial limit with *Test a limit (advisor)*. The graphic shows the daily peaks of the last 56 days
  (✕ = above the trial limit), the trial limit as a solid and your real limit as a dashed line, and the demand charge. It is
  worked out **with your past peaks, without working out the effect of the guard again**. The real limit stays as it is; after a
  restart the slider shows the real limit again.
- **Your day in detail**: choose one of your highest days of the last 90 days with *Choose a day (advisor)*; the card shows its
  quarter hours, interventions and log lines. When something is missing (the log keeps only the last 200 lines) it says so.
- **Fleet comparison**: see below.

**Minimum data** (below it there is no advice, only "still learning"): time pattern from **14 days** with the time of the daily
peak (days from the history import have no time and do not count for it), Test a limit from **28 days** with daily peaks, an
evaluation of interventions from **5 interventions**, a mean amount from **3 amounts**.

**What "estimated" means:** the amount of an intervention is only in the log text. Where it is given in W or kW it is taken over;
where a charging current was lowered in amperes the advisor works out amperes × phases × voltage and marks it *estimated*.
Interventions in *Observe only* are counted apart from real ones.

**Privacy:** the advisor works only inside your Home Assistant and sends nothing. The **fleet comparison** is only there with
*Share anonymous data* switched on (tab *Settings* → card *Feedback and data sharing* or *Device check* → switch *Share anonymous data*, or in the
last step of the setup). Until there is enough data it says "Comparison follows once there is enough data". Without sharing
the card shows how to switch it on instead; your advice stays either way.

The **weekly report** gets one line with the most important advice, and on **Today** one line says how much advice there is.
After the update restart Home Assistant and **create the dashboard again**, otherwise the cards are missing.

### Importing earlier measurements

Service **Import history** (`viertelstunden_waechter.import_history`) seeds the day and month peaks from an earlier
measurement (a spreadsheet, an older script) so that statistics, the monthly cost and the "use peak already reached as limit"
function know the past. It only raises values (a day or month that already has a higher peak keeps it); values taken
from hourly data are lower bounds.

```yaml
action: viertelstunden_waechter.import_history
data:
  days: [{date: "2026-10-01", kw: 7.8, at: "18:15"}]   # at is optional
  months: [{month: "2026-10", peak_kw: 9.1}]
```

The daily peaks of the last 400 days are available as the attribute `peaks_by_day` ({date: kW}) of the sensor *Peak
today*, for other automations and scripts. Large attributes (profile, hours, windows, days, months, ...) are excluded
from the database to keep it small.

### Seeing what is configured

- The **integration page** lists all devices; the gear icon holds the general settings.
- The status sensor carries the attribute `configuration` (for a dashboard card, example in the German guide).
- ⋮ → **Download diagnostics**: configuration, current values, interventions and the recent log.

### From observe to active

1. Run a few evenings in **Observe only** and read the status attribute `today` (lines marked "observed").
2. If an older guard or automation still controls the same devices, set it as *lock entity*: active mode is
   refused while it is on.
3. Switch the old one off, set **Active** (see [Safety and liability](#safety-and-liability)), watch one evening with
   the car charging and the cooker on.
4. Back: set **Observe only** – everything the guard changed is given back immediately.

For a few hours without the guard (a party, guests who charge) choose **Pause** (1 to 24 hours) instead of changing the mode: it gives everything
back at once and works as before by itself when the time is over. If Plugwhen 0.11 or later is installed, it pauses too and the other way round (switch *Link
pause with Plugwhen*, on by default); if evcc is set up, the pause also covers the evcc loadpoints. Create the dashboard again after the update.

#### Switch-over hint on the dashboard (from 0.16.2)

Only in the mode **Observe only** the guard counts in your Home Assistant in how many quarter hours it would have intervened
(status "Would intervene now" because of a device that is not on *Observe only*, each quarter hour once) and by how much the
forecast went over the limit at most (per day these two numbers, for 30 days). For the classes of *Share anonymous data* it also
keeps locally per day in how many quarter hours it really intervened in the mode *Active* and in how many the import was above the
effective limit as it was at the start of the quarter hour (both for 7 days, "above the limit" also while observing), whether it
ever ran in *Active* and whether the card was shown. Only the list of rough classes is sent, and only with *Share anonymous data*
(see *Anonymous usage statistics*). From that the tab *Today* shows a card right below *What is going on*:

- **At least one device set up:** "The guard would have intervened in N quarter hours in the last 7 days (largest overshoot X kW).
  To let it intervene, set the mode to *Active*." Only from 3 days of observing and at least one such quarter hour, else no card.
- **No device set up:** "No device set up yet: this way the guard cannot control anything." with the way to the integration page
  (*Add wallbox*, *Add switchable device* …). A car for the charge plan does not count as a device. If all devices are on
  *Observe only*, the card says so and asks to switch off *Observe only* at one device. With a car planner chosen (e.g. Plugwhen)
  it adds to check the device list first, as the wallbox may already be set up.

The guard **never** switches to *Active* by itself; there is no notification and no repair. The switch **Hide this hint** on the
card hides it; to bring it back: *Settings → Devices & services → Viertelstunden-Wächter → device → Configuration → Hide the
switch-over hint*. In the mode *Active* or *Off* there is no card and the quarter hours "would have intervened" are not
counted. A device with *Observe only* never counts as an intervention, in any mode. The card comes with a new dashboard; the sensor *Switch-over hint* shows the state without it too
(`none`, `suggest_active`, `no_device`).

## Entities

| Entity | Meaning |
|---|---|
| `select` Mode | Off / Observe only / Active |
| `select` Strategy | Least loss of comfort / Strict priority order |
| `select` Pause | None / 1 / 2 / 4 / 8 / 24 hours: the guard does not intervene, then works as before by itself (0.16.1); attributes `pause_until`, `pause_set_at`, `pause_source` (0.16.1) |
| `switch` Link pause with Plugwhen | on by default: the pause of the guard and of Plugwhen belong together, the last input wins (0.16.1; the partner side comes with Plugwhen 0.11) |
| `number` Limit, Safety margin | kW |
| `sensor` Status | with attributes `interventions`, `recent`, `today` (log lines with reasons), `configuration` |
| `sensor` Quarter-hour energy so far, forecast, allowed import now | running quarter hour |
| `sensor` Last quarter hour | kW, with long-term statistics, attribute `today_quarters` (finished quarter hours of today) |
| `sensor` Peak today | kW, attribute `days`: peak per day of the last 31 days with time |
| `sensor` Peak this month | kW |
| `sensor` Interventions today | count, attribute `observed` for observe mode |
| `number` Demand charge up to / above the threshold, Price threshold | EUR/kW/year and kW |
| `switch` Use peak already reached as limit, Message on intervention, Calculate cost and savings | default on |
| `sensor` Demand charge this month, … without the guard, Savings this month / this year, Relief now | EUR and kW, estimates |
| `switch` Learn and show the load forecast | default on |
| `switch` Throttle ahead using the forecast (default off), Early warning before an intervention (default off), Weekly report (default on) | optional |
| `switch` Battery reserve before a peak (default off), AI explainer (default off, off after restart) | optional |
| `sensor` Explanation of the day | state = date, attributes `text`, `source` (ai / rule / none), `error` |
| `sensor` Weekly report | state = week, attribute `text`, `peak_kw`, `days_over`, `interventions`, `unconfirmed` |
| `sensor` Typical import now, Expected peak in 24 h, Next peak risk | forecast, attributes `windows`, `hours`, `profile` |
| `sensor` Charge plan | states and attributes see *Charge plan* |
| `switch` Calculate the charge plan (default on), Also carry out the charge plan (always off after a restart) | |

## Development

```
python -m unittest discover tests      # engine tests and house simulation, no Home Assistant needed
# tests/install: installation test with a fresh Home Assistant in Docker, see tests/install/README.md
python tests/sim.py                    # one simulated evening: car + cooker + pool + water heater
```

`engine.py` contains all decisions and has no Home Assistant imports.

## Anonymous usage statistics (voluntary) and feedback

**Usage statistics, off unless you switch them on.** The last step of the set-up asks; afterwards the switch *Share anonymous
usage statistics* on the integration's device. While it is on, once a week this goes to `aiwhatelse.eu`:

| Sent | Never sent |
|---|---|
| a random id that changes every month (not traceable to you) | names, entity ids, addresses, location |
| version of the integration and of Home Assistant, country and language of Home Assistant | exact measurements, consumption, peaks, trips |
| roughly how long the guard has been running (0–1, 1–3, 3–6, more than 6 months) | |
| from 0.15 with the new text: the peak of the last month with and without the guard and the interventions of the last 30 days, only as rough classes (e.g. "8-11" kW, "6-20") | |
| from 0.16.2, also only with the text of 0.15, only as rough classes (`einrichtung.nutzung`): how many days observed (`0`, `1-3`, `4-14`, `>14`), in how many quarter hours of the last 7 days the guard would have intervened, really intervened and the import was above the effective limit at the start of the quarter hour (each `0`, `1-5`, `6-20`, `>20`), whether it ever ran in *Active* (yes/no) and whether the switch-over hint was never shown, shown or hidden | times, dates, power and consumption values, the exact numbers |
| from 0.16.2, also only with the text of 0.15 (`einrichtung.wallbox_dienst`): for a *Wallbox controlled by services* only how many are chosen as *KEBA* and how many as *Other* (for troubleshooting and the statistics) | the names of the services and anything you enter there |
| which kinds of devices are set up and how many (e.g. 1 wallbox, 2 switches) | passwords, tokens, evcc address |
| which integrations their entities come from (e.g. `shelly`, `fronius`) | |
| which features are used (e.g. evcc, solar forecast, mode) | |

No IP address is stored. Switching it off sends a request to delete the data of each id still remembered (this month and the
one before); the service deletes it after 60 days anyway. The fixed id of older versions is deleted once after the update.
Why: to see which wallboxes, meters and cars are used, so that they are tested first; published summaries and summaries passed
on to research or partners, always from at least 10 installations, never single households.

**Feedback.** Write into the text field *Feedback* on the integration's device and press *Send feedback*, or use the action
`send_feedback` (longer texts, an optional contact address, with or without the setup overview above). It goes to the author,
nothing else is sent.

**Bug report (from 0.15).** If the guard acts wrongly or not at all, press *Send bug report* (a text in the field *Feedback* goes
along but is not needed). It holds the mode, the limit, the values of the running quarter hour, per device its kind, whether it is
being reduced, per setting its integration, model, firmware and current value, how fast and reliably the commands arrived, whether
the sensors deliver values, the last log entries (only as a distance, e.g. "vor 2.0 h") and the last warnings. Names, entity ids,
addresses and identifiers are removed. Afterwards a notification shows exactly what was sent. Independent of *Share anonymous data*;
only the choice *Which wallbox?* (KEBA/Other, from 0.16.2) goes along, as in the weekly statistics, only with *Share anonymous data*
and the text of 0.15.

## Support and feedback

Bug reports and questions go to the [issues](https://github.com/mobilewhatelse/viertelstunden-waechter/issues) (templates
*Bug report* and *Device test report*). Please add the integration version, your Home Assistant version and the
guard's log (the *Status* sensor and the log on the device page); remove personal data first. This is a spare-time
project: answers can take a few days, and there is no guarantee. For commercial support see [LICENSING.md](../LICENSING.md).

## Safety and liability

The guard switches real devices: it throttles the wallbox and switches loads off and on again. It is a free
hobby project and comes **without any warranty**, as stated in sections 15 and 16 of the AGPL-3.0. It can be
wrong, switch late or not at all, and devices do not always react as expected.

- Before **Active**, check that every device copes with being switched off and on, and that no protective
  function depends on it: frost protection, the legionella cycle of a water heater, or rules of the maker or the
  grid operator. Never connect safety-relevant loads.
- Start in **Observe only** and switch to **Active** only when what the guard would do looks right to you.
- Your installation stays your responsibility. Liability that the law does not allow to be excluded (for
  example for intent or gross negligence) is not affected.

## Licence

Dual-licensed: **AGPL-3.0** for free use (see [LICENSE](../LICENSE)), or a **commercial licence** for use in
products and services without the AGPL obligations. Details in [LICENSING.md](../LICENSING.md).
