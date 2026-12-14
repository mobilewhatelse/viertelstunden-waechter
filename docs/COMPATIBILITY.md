# Compatibility: wallboxes, batteries, heat pumps

The guard knows no brands, only roles (see the README). Whether **your** device works depends on which entities
its Home Assistant integration offers. This page lists what we checked and what still needs help from the
community. *State of the check: 2026-10-25, integration version 0.12.0 (the Wattpilot test ran on 0.11.0).*

## Status legend

| Symbol | Meaning |
|---|---|
| ✅ | **Tested.** At least one evening in the mode *Active* with a real intervention and the real take-back observed, on real hardware, reported with the version number (see below). |
| ⚠️ | **Under review.** Intervened and took back on real hardware in the mode *Active*, but the effect on the power is not clearly shown yet (for example because a cloud reports the power only rarely). |
| 🟡 | **In use by the authors.** Their hardware, observe mode with this integration (the release path was not yet triggered in real operation), or the same entities are used by the authors' own automations / the predecessor script. |
| 🔍 | **Entity types verified in the source code** of the integration (version in the Home Assistant release 2026.10). *Not* tested on hardware; whether your model or firmware supports the function is open. |
| ❔ | **Not checked / help wanted.** The integration has the platforms (`number`, `select`, `switch`), but the entities are generated from device definitions or were not looked at. Please test and report. |
| ❌ | **No suitable entity found** in the source check (nothing writable that lowers power or changes the mode). Use a script or an on/off switch. |

**"Tested" means:** at least one evening in the mode **Active** with a real intervention *and* the real take-back
observed, on real hardware, reported with the version number. So far the Wattpilot (by the authors, 2026-10-25), the Anker SOLIX V1 and the Anker Solarbank 3 Pro
(both by a user, 2026-11-15) have reached this level; the other device types - throttle power, change settings - have not.
Please report your device - see "How to report a test" below.

## In use by others (from the voluntary statistic)

Users who switched on *Share anonymous data* send which integrations their grid sensors and devices come from
(only the name of the integration, nothing else). As of 2026-11-21, from 73 installations (63 in Austria, 8 in Germany, 1 each in Switzerland and Slovenia; 64 of them observing, 9 intervening), these are in use with
the guard. **In use does not mean tested:** we do not know whether the guard intervened there, only that it was set up.

- **Inverters and meters:** Fronius, Huawei Solar, Shelly (also Shelly Cloud DIY), SolarEdge Modbus (also Multi), Kostal Plenticore, GoodWe, Victron GX, HomeWizard, Tibber, FoxESS Modbus, SolaX Modbus, SunSpec, Solar Manager, EcoTracker, Powerfox, EDL21 (smart-meter reader)
- **Wallboxes:** Fronius Wattpilot, go-e Charger (`goecharger_api2` and `goecharger_mqtt`), Charge Amps, NRGkick, openWB (MQTT), Tuya EV charger, and any wallbox through **evcc** (the most used way, also with the evcc integration `evcc_intg`)
- **Home batteries:** sonnenBatterie, Anker Solix (also the official integration), Jackery
- **Cars:** FordPass, Mercedes (`mbapi2020`), MySkoda and Škoda, VW group (`vag_connect`), BYD, Tesla Fleet
- **Other:** Tuya Local, Sonoff, Matter

General building blocks (template, MQTT, utility meter, integration, min/max, group) are left out. Running the guard with
one of these? A short report in the issues helps everyone, see "How to report a test" below.

## Wallboxes (device type *Wallbox*)

Needs a charging power sensor and a settable charging current (`number`, A).

| Integration | Charging current | Status |
|---|---|---|
| Wattpilot (community, `wattpilot-HA`) | `number` "Max Charging Current", phase selection | ✅ authors, 2026-10-25, 0.11.0: car charging with 11 kW, cooker and oven added; lowered 16 → 12 → 10 → 8 → 6 A in steps, raised again step by step, "back to 16 A" logged; charging never stopped, the quarter hour stayed below the target. Not yet seen: 1-phase switching |
| Anker SOLIX V1 Smart EV Charger (community, Anker Solix) | charging current as a list ("6 A", "8 A" …), since 0.14.3 | ✅ user, 2026-11-15, 0.14.4: car charging, oven, water heater and heat pump added; throttled to 8 A, back to 9 A when there was room again, "free again (9 A)" logged, so exactly the value before the intervention; the current changes in the app. Confirmed again 2026-11-20 (user: "works", version not stated): 12 A to 10 A (three-phase, 0.7 kW too much) and back to 12 A after four minutes ("free again"). **Note:** the power comes through the Anker cloud, which without MQTT updates only every 60 to 300 seconds. From 0.15 the guard measures this interval and waits accordingly before it reports "not carried out" |
| Wallbox (core) | `number` "Maximum charging current" | 🔍 |
| OpenEVSE (core) | `number` "Charge rate" (A) | 🔍 |
| Zaptec (community) | `number` "charger_max_current" | 🔍 |
| OCPP (community, `lbbrhzn/ocpp`) | `number` "Maximum Current" (charging profile) | 🔍 |
| Alfen (community) | several "max current" numbers (device settings, frequent writes not checked) | 🔍 with care |
| Tesla Fleet (core), car charging current | `number` "charge current request" (the car, not a wallbox) | 🔍 |
| KEBA P20/P30 (core, integration `keba`) | only services, no number. From 0.16.2 own device type *Wallbox controlled by services*: defaults `keba.set_current` (field `current`, 6 to 62 A), `keba.disable` to pause, `keba.enable` to allow. Based on the documentation and source of the HA integration and a user's confirmation. **Experimental, not tested on hardware.** According to the source code of the library `keba_kecontact` 1.3.0 that HA uses (not checked on hardware) the service does not report a refused command as an error; not checked are the reaction time of the box, whether `keba.enable` is refused without a prior authorisation and whether the box accepts a current with a decimal ("16000.0"; the guard sends whole amps). Also not checked and not confirmed is whether the sensor *Set charging current* shows the current sent (the library sends it as `currtime`): **leave that field empty for now**; from 0.16.3 the guard judges the sensor only once it has shown a command of the guard. If evcc controls the box today: try with *Observe only* first, for a short test in *Active* switch the loadpoint in evcc off - never two controls at the same time | 🔍 experimental |
| Easee (community) | only a service, no number | 🔍 via helper (`input_number` + automation); not checked with the *Wallbox controlled by services* |
| Ohme, Blue Current (core), myenergi | no current number | ❌ |
| evcc (any wallbox evcc controls) | own device type *evcc loadpoint*: the guard sets the loadpoint's maximum current over evcc's REST API (no integration needed). Tested 2026-11-09 against a demo evcc 0.319.0 with a simulated charger, not on hardware | 🔍 experimental |
| go-e Charger (community, `marq24/ha-goecharger-api2`; Gemini, Gemini flex, HOMEfix) | `number` in A (6-32 A, step 1); phase mode as `select` `psm`. Checked in the source 2026-11-05. Confirmed by a user on 2026-11-19 (feedback from the voluntary statistic, version 0.14.4, mode *Active*, `goecharger_api2`): "positive practical test". **Note from the user:** the number of phases has to be worked out with an own helper from the phase currents | ✅ |
| openWB, Tesla Wall Connector, others | | ❔ |

## Home batteries and inverters (device type *Battery*, or *Change settings*)

The guard releases the battery in an emergency: it sets one or two settings to a value that lets the battery feed
the house (maximum output / discharge power, operating mode) and puts them back. Needs a state-of-charge sensor.

| Integration | Writable entities found | Idea for "released" | Status |
|---|---|---|---|
| Jackery (the authors' installation) | `select` auto standby mode, `number` maximum output power (on-grid), `sensor` battery SOC | mode `on`, power `800` | 🟡 |
| Anker Solarbank 3 Pro (community, Anker Solix) | settings of the Solarbank | release output to the house | ✅ user, 2026-11-15, 0.14.4: "battery released (1.4 kW too much, charge 30 %)", after 14 minutes "back as before" logged; the output limit went from 100 to 350 W and back (seen by the user in the app, confirmed 2026-11-17). Again on 2026-11-20 (user: "works"): three releases within an hour, each given back after two to three minutes, the output went from 100 to 350 W. As a balcony-solar storage it delivers at most 800 W, so its effect against a peak is small |
| Fronius (core) | `number` battery discharge power limit (+ enable switch), charge power limit, minimum reserve, AC power limit; `switch` battery grid charging | raise the discharge limit, or lower the minimum reserve; device *Battery*, minimum reserve as the release setting (example in the [FAQ](FAQ.md)), not tested | 🔍 |
| Kostal Plenticore (core) | `number` battery min SOC, battery min home consumption, active power limitation; `select` battery charge | lower min SOC / set min home consumption | 🔍 |
| GoodWe (core) | `number` battery discharge depth, charge current, grid export limit; `select` operation mode | operation mode / discharge depth | 🔍 Reported by a tester (GW10KN-ET with smart meter, BYD HVS), not yet tested with the guard: operation mode with the options general, off grid, backup, eco, peak shaving. **Note:** "Active Power" is **negative** while importing from the grid; as the grid import use a template with the sign flipped, or evcc. |
| Growatt (core, cloud) | `number` battery discharge power limit, discharge power, charge limits; `switch` AC charge | raise the discharge power (cloud delay) | 🔍 |
| Enphase Envoy (core) | `select` storage mode; `number` reserve SOC; `switch` charge from grid | storage mode / lower reserve | 🔍 |
| Powerwall via Tesla Fleet (core) | `number` backup reserve percent | lower the backup reserve (cloud delay) | 🔍 |
| SolarEdge Modbus (core) | `number` discharge limit, charge limit, backup reserve; `select` storage control / default / command mode | storage command mode / discharge limit | 🔍 |
| HomeWizard battery (core) | `select` battery group mode | the mode that discharges | 🔍 |
| Imeon (core) | `select` manager inverter mode | the discharging mode | 🔍 |
| Sigenergy local Modbus (community) | `number` ESS max discharging limit; `select` remote EMS control mode | raise the discharge limit | 🔍 |
| Huawei SUN2000, SolaX Modbus, EcoFlow, Zendure, Victron Modbus, AlphaESS, Anker Solix (other models), SolarEdge Modbus Multi (community) | platforms exist, entities generated from device definitions | | ❔ |
| SMA, SolarEdge (cloud), Powerwall, Victron GX, Solarman, Solax, Bluetti Modbus, KACO Modbus (core) | nothing writable that lowers power found | | ❌ |

Cloud-based integrations (Growatt, Tesla, EcoFlow, ...) react with a delay of seconds to minutes; a guard working
on 15-minute averages can live with that, but test it.

## Heat pumps (device types *Throttle power*, *Change settings*, *Switchable device*)

Three kinds of control exist (see the README): a **power limit** as a number, a **block contact / SG-Ready** as
switches, an **operating mode** as a selection.

| Integration | Writable entities found | Use | Status |
|---|---|---|---|
| NIBE Modbus (core) | number / select / switch generated from the writable registers of the pump model | model dependent: power limit, mode, block | ❔ promising |
| Viessmann ViCare (core) | `select` DHW operating mode; `number` heating curve shift and slope, DHW and room temperatures; `switch` quick mode | no power limit: mode or temperature offsets (comfort trade-off) | 🔍 |
| MELCloud (core) | `select` operation mode; `number` flow temperature | operation mode | 🔍 |
| MELCloud Home (core) | `switch` standby, frost / overheat protection; `number` protection temperatures | standby switch | 🔍 |
| LG ThinQ (core) | `select` operation mode; `switch` operation power | mainly appliances / air conditioners | 🔍 |
| Midea (core) | `switch` power, auxiliary heating ...; `select` mode | mainly air conditioners | 🔍 |
| Daikin (core) | `switch` zone / toggle; climate | on/off only | ❌ for power, 🔍 for on/off |
| Modbus (core, generic) | any register you define as `number` / `switch` / `select` | if your heat pump documents a power-limit, mode or block register | 🔍 principle |
| SG-Ready via two relays (e.g. Shelly) | two `switch` entities | *Change settings*: switch 1 `on`, switch 2 `off` = mode 1 (block) | 🔍 principle |
| Ariston, Stiebel Eltron, Weheat, Wolf SmartSet, BSB-LAN, ATAG, Mitsubishi Comfort, Hisense, Fujitsu (core); Luxtronik, myVaillant, Daikin Altherma, NIBE (community) | not checked in detail | | ❔ |

Heat pumps need extra care: use the *comfort sensor*, *minimum duration*, *pause after taking back* and
*maximum duration* fields, and start in observe mode.

## How to report a test

Open an issue titled "Device test: <integration> <model>" with:

1. Integration (core or community integration from the Marketplace, version) and device model / firmware
2. Device type used (wallbox / switchable device / battery / change settings / throttle power) and the entities
3. Mode used (observe or active), number of evenings, and what the guard did (the `today` lines of the status
   sensor, the diagnostics download without private data)
4. Did the take-back work? Anything surprising (delays, values that snapped back, error messages)?

Reports that reach the level "tested" are added to the table above with the integration version.
