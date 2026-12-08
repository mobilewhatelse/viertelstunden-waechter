"""The pause coupled with Plugwhen (0.16.1) and the pause with evcc, in the coordinator (concept KONZEPT_PAUSE_KOPPLUNG, cases 3, 5, 8,
10, 11 on the side of the guard): finds the pause select of Plugwhen in the entity registry (unique_id ends with `_pause`), follows on
a state change and in the cycle, never calls a service at Plugwhen, removes its listener when unloaded; messages only on the side of
the input; the whole cycle in a pause (everything given back with the reason pause, nothing sent to evcc, the mode stays, afterwards
as before); without evcc no access to evcc at all. The coordinator's own methods with a fake Home Assistant and a fake evcc. Needs
Home Assistant installed, so it runs in its Docker image:

docker run --rm -v "$PWD:/w" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:stable tests/install/coord_pause_couple_test.py
"""

from __future__ import annotations

import asyncio
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2]))

from custom_components.viertelstunden_waechter import coordinator as co  # noqa: E402
from custom_components.viertelstunden_waechter.engine import STRATEGY_ORDER, DeviceConfig, Guard  # noqa: E402
from custom_components.viertelstunden_waechter.erreichbar import Reach  # noqa: E402
from custom_components.viertelstunden_waechter.evcc import parse_loadpoint  # noqa: E402
from custom_components.viertelstunden_waechter.messages import Messages  # noqa: E402
from custom_components.viertelstunden_waechter.pause import Pause  # noqa: E402

T0 = datetime(2027, 1, 4, 20, 0, tzinfo=timezone(timedelta(hours=1)))
PARTNER = "select.plugwhen_pause_irgendwie"


def run(coro):
    return asyncio.run(coro)


class Ent:
    def __init__(self, entity_id, unique_id, domain=None, disabled_by=None):
        self.entity_id, self.unique_id, self.disabled_by = entity_id, unique_id, disabled_by
        self.domain = domain or entity_id.split(".")[0]


class FakeRegistry:
    """Patches the entity registry and the state listener of the coordinator module (restored in tearDown)."""

    def __init__(self, test, plugwhen: list[Ent] | None):
        self.ents = {"pw1": plugwhen or []}
        self.listeners: list[list] = []
        self.removed = 0
        from homeassistant.helpers import entity_registry as er

        self.er = er
        self._old = (er.async_get, er.async_entries_for_config_entry, co.async_track_state_change_event)
        er.async_get = lambda hass: "registry"
        er.async_entries_for_config_entry = lambda reg, entry_id: list(self.ents.get(entry_id, []))

        def track(hass, ids, cb):
            self.listeners.append([ids, cb])

            def unsub():
                self.removed += 1
            return unsub

        co.async_track_state_change_event = track
        test.addCleanup(self.restore)

    def restore(self):
        self.er.async_get, self.er.async_entries_for_config_entry, co.async_track_state_change_event = self._old


def make(test, plugwhen=True, notify=True, evcc=False):
    w = object.__new__(co.Waechter)
    w.t = Messages("de")
    w.notify_intervention = notify
    w.pause, w.reach, w.src_reach, w.grid_drops = Pause(), Reach(), Reach(), {}
    w.pause_coupled = True
    w.raw_devices = {}
    w._partner_id, w._partner_scanned, w._partner_unsub = None, None, None
    w.states = {}
    w.service_calls, w.sent, w.lines, w.tasks = [], [], [], []
    entries = [types.SimpleNamespace(entry_id="pw1", state=types.SimpleNamespace(value="loaded"))] if plugwhen else []

    async def async_call(*a, **k):
        w.service_calls.append(a)

    def create_task(coro):
        w.tasks.append(coro)
        coro.close()

    w.hass = types.SimpleNamespace(
        states=types.SimpleNamespace(get=lambda eid: w.states.get(eid)),
        services=types.SimpleNamespace(async_call=async_call),
        config_entries=types.SimpleNamespace(async_entries=lambda domain: entries if domain == "plugwhen" else []),
        config=types.SimpleNamespace(language="de"), async_create_task=create_task)
    w.reg = FakeRegistry(test, [Ent("select.pw_mode", "x_mode"), Ent(PARTNER, "x_pause"), Ent("switch.pw_pause", "x_pause")]
                         if plugwhen else None)
    w._log = lambda act, shadow, **_: w.lines.append(act.text)

    async def call(domain, service, data):
        w.sent.append(data.get("message"))

    w._call = call
    w.cfg = {"notify_services": "notify.handy"}
    w.saved = 0

    def delay_save(fn, s):
        w.saved += 1

    w._store = types.SimpleNamespace(async_delay_save=delay_save)
    w.entry = types.SimpleNamespace(title="Wächter", entry_id="w1")
    w._unsub = None
    return w


def partner_state(w, until=None, set_at=None, source="hand", option="off"):
    w.states[PARTNER] = types.SimpleNamespace(state=option, attributes={
        "pause_until": until.isoformat() if until else None, "pause_set_at": set_at.isoformat() if set_at else None,
        "pause_source": source})


class NowPatch(unittest.TestCase):
    def setUp(self):
        self._now = co.dt_util.now
        co.dt_util.now = lambda: T0

    def tearDown(self):
        co.dt_util.now = self._now


class FindTests(NowPatch):
    def test_found_by_the_unique_id_and_watched(self):
        w = make(self)
        self.assertEqual(w._pause_partner(T0), PARTNER)
        self.assertEqual(len(w.reg.listeners), 1)
        self.assertEqual(w.reg.listeners[0][0], [PARTNER])
        self.assertEqual(w._pause_partner(T0 + timedelta(minutes=5)), PARTNER, "not looked up again within 10 minutes")
        self.assertEqual(len(w.reg.listeners), 1)
        self.assertTrue(w.pause_linked())

    def test_without_plugwhen_nothing_and_no_listener(self):
        w = make(self, plugwhen=False)
        self.assertIsNone(w._pause_partner(T0))
        self.assertEqual(w.reg.listeners, [])
        w._couple_step(T0)
        self.assertEqual((w.pause.until, w.lines, w.service_calls), (None, [], []))
        self.assertFalse(w.pause_linked())

    def test_plugwhen_removed_later_the_listener_goes(self):
        w = make(self)
        w._pause_partner(T0)
        w.reg.ents["pw1"] = []
        self.assertIsNone(w._pause_partner(T0 + timedelta(minutes=11)))
        self.assertEqual(w.reg.removed, 1)
        self.assertFalse(w.pause_linked())

    def test_unload_removes_the_listener(self):
        w = make(self)
        w._pause_partner(T0)
        w._partner_forget()
        self.assertEqual(w.reg.removed, 1)
        self.assertIsNone(w._partner_unsub)
        w._partner_forget()   # twice: no error
        self.assertEqual(w.reg.removed, 1)

    def test_a_state_change_starts_a_cycle_only_when_running_and_coupled(self):
        w = make(self)
        w._partner_changed(None)
        self.assertEqual(w.tasks, [], "not started")
        w._unsub = object()
        w._partner_changed(None)
        self.assertEqual(len(w.tasks), 1)
        w.pause_coupled = False
        w._partner_changed(None)
        self.assertEqual(len(w.tasks), 1)


class FollowTests(NowPatch):
    def test_follows_and_never_writes_at_plugwhen(self):
        w = make(self)
        partner_state(w, T0 + timedelta(hours=2), T0, option="2h")
        w._couple_step(T0 + timedelta(seconds=5))
        self.assertTrue(w.pause.active(T0 + timedelta(hours=1)))
        self.assertEqual((w.pause.source, w.pause.option), ("partner", "2h"))
        self.assertEqual(w.service_calls, [])
        self.assertEqual(w.sent, [], "only the side of the input sends a message")
        self.assertEqual(len(w.lines), 1)
        w._couple_step(T0 + timedelta(seconds=25))
        self.assertEqual(len(w.lines), 1, "no echo")

    def test_switch_off_nothing(self):
        w = make(self)
        w.pause_coupled = False
        partner_state(w, T0 + timedelta(hours=2), T0)
        w._couple_step(T0)
        self.assertIsNone(w.pause.until)

    def test_own_input_wins_until_a_later_one_in_plugwhen(self):
        w = make(self)
        partner_state(w, T0 + timedelta(hours=8), T0 - timedelta(hours=1), option="8h")
        run(w.async_set_pause("1h"))
        w._couple_step(T0)
        self.assertEqual((w.pause.until, w.pause.source), (T0 + timedelta(hours=1), "hand"))
        self.assertEqual(len(w.sent), 1)
        partner_state(w, None, T0 + timedelta(minutes=10))   # ended in Plugwhen
        w._couple_step(T0 + timedelta(minutes=11))
        self.assertIsNone(w.pause.until)
        self.assertEqual(len(w.sent), 1, "the end entered in Plugwhen is pushed by Plugwhen")
        self.assertIn("Pause in Plugwhen beendet", w.lines[-1])

    def test_end_by_itself_pushed_only_on_the_side_of_the_input(self):
        w = make(self)
        partner_state(w, T0 + timedelta(hours=1), T0, option="1h")
        w._couple_step(T0)
        run(w._pause_step(T0 + timedelta(hours=1, seconds=1)))
        self.assertEqual(w.sent, [])
        self.assertIn("Pause vorbei", w.lines[-1])
        w2 = make(self)
        run(w2.async_set_pause("1h"))
        run(w2._pause_step(T0 + timedelta(hours=1, seconds=1)))
        self.assertEqual(len(w2.sent), 2)

    def test_restart_keeps_the_followed_pause(self):
        w = make(self)
        partner_state(w, T0 + timedelta(hours=4), T0, option="4h")
        w._couple_step(T0)
        again = Pause.from_dict(w.pause.to_dict())
        self.assertEqual((again.until, again.set_at, again.source), (T0 + timedelta(hours=4), T0, "partner"))


# ---------- the whole cycle in a pause, with and without evcc ----------

def evcc_state(mode="pv", charging=True, amps=16):
    return {"loadpoints": [{"title": "eGolf", "mode": mode, "connected": True, "charging": charging,
                            "chargePower": 690 * amps if charging else 0, "maxCurrent": amps, "minCurrent": 6, "offeredCurrent": amps,
                            "phasesActive": 3, "phasesConfigured": 3, "chargerPhases1p3p": False}]}


class FakeClient:
    def __init__(self, w):
        self.w = w
        self.calls: list[tuple] = []
        self.reads = 0

    async def state(self):
        self.reads += 1
        return self.w.evcc

    async def set_mode(self, lp, mode):
        self.calls.append(("mode", lp, mode))
        lp0 = self.w.evcc["loadpoints"][0]
        lp0["mode"], lp0["charging"] = mode, mode != "off"
        lp0["chargePower"] = 690 * lp0["maxCurrent"] if mode != "off" else 0

    async def set_max_current(self, lp, amps):
        self.calls.append(("maxcurrent", lp, amps))
        lp0 = self.w.evcc["loadpoints"][0]
        lp0["maxCurrent"] = lp0["offeredCurrent"] = amps
        if lp0["charging"]:
            lp0["chargePower"] = 690 * amps

    async def set_phases(self, lp, phases):
        self.calls.append(("phases", lp, phases))


STUBS = ("_quarter_done", "_wb_accumulate", "_watch_wallbox_twice", "_usage_step", "_protokoll_step", "_maybe_bootstrap", "_update_forecast",
         "_wirkung_step")   # 0.16.2: the switch-over counts have tests of their own (coord_wirkung_test.py)
ASTUBS = ("_check_step", "_prewarning", "_weekly_due", "_update_plan", "_execute_plan", "_battery_step", "_restore_step", "_battery_reserve_step",
          "_explain_due", "_push_intervention", "_news_step")   # 0.16.2: the news tile has tests of its own


def make_cycle(test, evcc=True, grid=12.0):
    w = make(test, plugwhen=False)
    w.mode = "active"
    dev = {"id": "egolf", "kind": "evcc", "name": "eGolf", "priority": 1, "min_current": 6, "max_current": 16,
           "evcc_url": "http://evcc.local:7070", "evcc_loadpoint": 1, "evcc_one_phase": False, "may_pause": True}
    other = {"id": "wp", "kind": "switch", "name": "Wärmepumpe", "priority": 2, "switch_entity": "switch.wp", "power_entity": "sensor.wp"}
    w.raw_devices = {"egolf": dev} if evcc else {"wp": other}
    w.cfg = {"notify_services": "notify.handy"}
    w.evcc = evcc_state()
    w.client = FakeClient(w)
    w.evcc_clients_made = 0

    def client(url, pw):
        w.evcc_clients_made += 1
        return w.client

    w._evcc_client = client
    w._evcc_lp, w._evcc_orig, w._evcc_down, w._pw_seen = {}, {}, set(), {}
    w.grid_evcc_kw = None
    w.states.update({"switch.wp": types.SimpleNamespace(state="on", attributes={}, last_changed=T0),
                     "sensor.wp": types.SimpleNamespace(state="2000", attributes={"unit_of_measurement": "W"}, last_changed=T0)})
    w.guard = Guard([DeviceConfig.from_dict(w._engine_dict(d)) for d in w.raw_devices.values()], STRATEGY_ORDER, 230.0, "de")
    w.executing = False
    w._lock = asyncio.Lock()
    w.predictive = w.forecast_enabled = w.weather_enabled = w.saved_budget = False
    w.grid = grid
    w._grid_reading = lambda now: w.grid
    w._energy_kwh = lambda eid: None
    w.effective_limit = lambda now: 10.0
    w.margin_kw = 0.5
    w.last_quarter_kw = None
    w.set_calls = []
    w.counts, w._session, w._last_push, w.log = {}, [], None, []

    async def set_entity(eid, value):
        w.set_calls.append((eid, value))

    w._set_entity = set_entity
    for name in STUBS:
        setattr(w, name, lambda *a, **k: None)

    async def anop(*a, **k):
        return None

    for name in ASTUBS:
        setattr(w, name, anop)
    w._data = lambda: {}
    return w


class CycleTests(unittest.TestCase):
    def setUp(self):
        self._now = co.dt_util.now
        self.clock = [T0]
        co.dt_util.now = lambda: self.clock[0]
        self._send = co.async_dispatcher_send
        co.async_dispatcher_send = lambda hass, signal: None

    def tearDown(self):
        co.dt_util.now = self._now
        co.async_dispatcher_send = self._send

    def ticks(self, w, n, step=20):
        for _ in range(n):
            run(w._tick())
            self.clock[0] += timedelta(seconds=step)

    def test_evcc_given_back_in_a_pause_nothing_sent_during_it_and_normal_afterwards(self):
        w = make_cycle(self)
        self.ticks(w, 30)
        self.assertTrue(w.executing)
        self.assertTrue(any(c[0] == "maxcurrent" for c in w.client.calls), w.lines)
        self.assertTrue(w.guard.interventions, "the guard reduced the car")
        self.assertTrue(w._evcc_orig, "the current from before is kept")
        w.client.calls.clear()
        run(w.async_set_pause("1h"))   # cycle runs only when started; the next tick gives back
        self.ticks(w, 1)
        self.assertEqual(w.status, "paused")
        self.assertEqual(w.mode, "active", "the mode stays")
        self.assertFalse(w.executing)
        self.assertEqual(w.guard.interventions, {})
        self.assertEqual(w._evcc_orig, {}, "the evcc current is given back completely")
        self.assertIn(("maxcurrent", 1, 16), w.client.calls)
        self.assertTrue(any("Pause" in ln for ln in w.lines))
        w.client.calls.clear()
        self.ticks(w, 60)   # 20 minutes of a high grid import in the pause
        self.assertEqual(w.client.calls, [], "nothing is sent to evcc during a pause")
        self.assertEqual(w.status, "paused")
        self.clock[0] = T0 + timedelta(hours=1, minutes=1)
        self.ticks(w, 30)
        self.assertNotEqual(w.status, "paused")
        self.assertTrue(w.executing)
        self.assertTrue(any(c[0] == "maxcurrent" for c in w.client.calls), "after the pause the guard intervenes again")

    def test_a_car_paused_by_the_guard_gets_its_mode_back_in_a_pause(self):
        w = make_cycle(self, grid=14.5)
        self.ticks(w, 60)
        self.assertIn(("mode", 1, "off"), w.client.calls, w.lines)
        w.client.calls.clear()
        run(w.async_set_pause("2h"))
        self.ticks(w, 1)
        self.assertIn(("mode", 1, "pv"), w.client.calls)
        self.assertEqual(w._evcc_orig, {})
        self.assertEqual(w.paused_names(), [])

    def test_cycle_in_a_pause_like_mode_off_and_back_afterwards(self):
        """Concept case 3: execute false, everything back with the reason pause, no prewarning, no predictive reserve, the mode
        stays, status paused; after the end as before."""
        w = make_cycle(self, evcc=False)
        w.predictive = w.forecast_enabled = True
        warned, reserved = [], []

        async def prewarning(now, needed):
            warned.append(needed)

        w._prewarning = prewarning
        w._view_now = lambda: None
        w._temp_at = lambda now: None
        old = co.reserve_kw

        def reserve(*a, **k):
            reserved.append(a[1])
            return 0.0, None

        co.reserve_kw = reserve
        self.addCleanup(setattr, co, "reserve_kw", old)
        self.ticks(w, 3)
        self.assertTrue(warned[-1] and reserved, "before the pause: prewarning asked and the reserve computed")
        run(w.async_set_pause("2h"))
        warned.clear(), reserved.clear()
        self.ticks(w, 10)
        self.assertEqual((w.status, w.mode, w.executing), ("paused", "active", False))
        self.assertEqual(set(warned), {False}, "no prewarning in a pause")
        self.assertEqual(reserved, [], "no predictive reserve in a pause")
        self.clock[0] = T0 + timedelta(hours=2, minutes=1)
        warned.clear()
        self.ticks(w, 3)
        self.assertNotEqual(w.status, "paused")
        self.assertTrue(w.executing and warned[-1] and reserved, "afterwards as before")

    def test_everything_given_back_with_the_reason_pause(self):
        w = make_cycle(self)
        self.ticks(w, 30)
        self.assertTrue(w.guard.interventions)
        run(w.async_set_pause("1h"))
        self.ticks(w, 1)
        self.assertIn("Alles freigegeben: Pause", w.lines)

    def test_messages_only_with_the_switch_the_log_always(self):
        """Concept case 5: start, end and end by hand are pushed only with *Message on intervention*; the log always."""
        w = make(self, plugwhen=False, notify=False)
        run(w.async_set_pause("1h"))
        run(w._pause_step(T0 + timedelta(hours=1, seconds=1)))
        run(w.async_set_pause("2h"))
        run(w.async_set_pause("off"))
        self.assertEqual(w.sent, [])
        self.assertEqual([ln.split(":")[0] for ln in w.lines], ["Pause bis 21", "Pause vorbei", "Pause bis 22", "Pause beendet"])

    def test_without_evcc_the_pause_never_touches_evcc(self):
        w = make_cycle(self, evcc=False)
        self.ticks(w, 10)
        run(w.async_set_pause("1h"))
        self.ticks(w, 10)
        self.clock[0] = T0 + timedelta(hours=2)
        self.ticks(w, 5)
        self.assertEqual((w.evcc_clients_made, w.client.reads, w.client.calls), (0, 0, []))
        self.assertFalse(any("evcc" in ln.lower() for ln in w.lines), w.lines)


if __name__ == "__main__":
    unittest.main()
