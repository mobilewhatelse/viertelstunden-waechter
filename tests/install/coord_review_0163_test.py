"""0.16.3: the findings of the review of 14.12.2026 in the coordinator (the pure parts: tests/test_review_0163.py).
Needs Home Assistant installed, so it runs in its Docker image:

docker run --rm -v "$PWD:/w" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:stable tests/install/coord_review_0163_test.py

W1  a sensor *set current* that stays at 16 while the box charges with the guard's value: the guard keeps its limit and gives 16 A
    back in the end (before: "free" without a give-back, the box stayed throttled)
K1  a failing service after the box is back: one warning per disturbance, not one every 5 s
K3  a refused service (homeassistant.restart as *Pause*) is never called
M2  with a limit of 90 kW a quarter hour of 80 kW is learned by the load forecast
"""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.append(str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parents[2]))

from coord_wallbox_dienst_test import CURRENT, ONLINE, POWER, Base, make, run  # noqa: E402
from custom_components.viertelstunden_waechter import coordinator as co  # noqa: E402
from custom_components.viertelstunden_waechter import wallbox_dienst as wd  # noqa: E402
from custom_components.viertelstunden_waechter.forecast import LoadModel  # noqa: E402
from custom_components.viertelstunden_waechter.messages import Messages  # noqa: E402


def stuck(w, value="16"):
    """The box takes the commands, the sensor keeps showing `value`."""
    inner = w._call

    async def call(domain, service, data):
        await inner(domain, service, data)
        w.states[CURRENT] = value

    w._call = call


class StuckSensorTests(Base):
    def test_limit_kept_and_given_back(self):
        w = make(self.clock, mirrored=False)   # a new device: the sensor never showed a command yet
        stuck(w)
        self.cycle(w, 14.0, 30)
        self.assertIn(6, self.amps(w), w.lines)
        self.assertIn("keba", w.guard.interventions, "\n".join(w.lines))
        self.assertFalse([x for x in w.lines if "anderer" in x or "fremd" in x.lower()], w.lines)
        self.cycle(w, 1.0, 40)
        self.assertNotIn("keba", w.guard.interventions)
        self.assertEqual(self.amps(w)[-1], 16, w.lines)


class PlugwhenZeroStopTests(Base):
    """Round 2, B1: Plugwhen 0.11.0 stops with 0 A while the guard throttles the box (its sensor showed the guard's commands):
    the guard lets go without a give-back and never sends its value or 16 A over the stop."""

    def test_zero_stop_while_throttled(self):
        w = make(self.clock)   # a sensor that shows the commands
        self.cycle(w, 14.0, 10)
        self.assertIn("keba", w.guard.interventions)
        self.assertTrue(w._svc["keba"].mirrored)
        n = len(w.calls)
        w.states[CURRENT] = "0"   # Plugwhen: 0 A as stop
        w.states[POWER] = "0"
        self.cycle(w, 3.0, 10)
        self.assertNotIn("keba", w.guard.interventions)
        self.assertEqual(self.amps(w)[n:], [], w.lines)
        self.assertTrue(any("0" in ln for ln in w.lines[-12:]), w.lines)

    def test_zero_stop_then_start_throttled_at_once(self):
        """Round 3 (M2): no rest of 10 min after 0 A from outside; no commands while the car does not charge."""
        w = make(self.clock)
        self.cycle(w, 14.0, 10)
        w.states[CURRENT], w.states[POWER] = "0", "0"
        self.cycle(w, 8.0, 6)    # 2 min, house load high, the car does not charge
        self.assertNotIn("keba", w.guard.interventions)
        n = len(w.calls)
        self.cycle(w, 8.0, 3)
        self.assertEqual(w.calls[n:], [], w.lines)
        w.states[CURRENT], w.states[POWER] = "16", "11000"   # Plugwhen starts with 16 A
        self.cycle(w, 19.0, 3)
        self.assertIn("keba", w.guard.interventions, w.lines)
        self.assertLess(self.amps(w)[-1], 16, w.lines)

    def test_phases_only_with_a_mirrored_sensor(self):
        """Round 2, B3: a sensor that never showed a command gives no estimate (a three-phase car at 4.1 kW stays three-phase)."""
        w = make(self.clock, mirrored=False)
        w.states[POWER], w.states[CURRENT] = "4140", "16"
        self.assertEqual(w._readings()["keba"].phases, 3)
        w._svc["keba"].mirrored = True
        w.states[POWER] = "3680"
        self.assertEqual(w._readings()["keba"].phases, 1)

    def test_sensor_id_stored(self):
        """Round 2, B2: the link knows the sensor entered and stores it with `mirrored`."""
        w = make(self.clock)
        self.assertEqual(w._svc["keba"].to_dict().get("sensor_id"), CURRENT)


class FailingServiceTests(Base):
    def test_one_warning_per_disturbance(self):
        w = make(self.clock)
        self.cycle(w, 14.0, 10)
        self.assertIn("keba", w.guard.interventions)
        w.states[ONLINE] = "off"
        self.cycle(w, 14.0, 2)
        w.fail = RuntimeError("keba.set_current failed")
        w.states[ONLINE] = "on"
        with mock.patch.object(co._LOGGER, "warning") as warn:
            for _ in range(15):   # 75 s of the short timer
                self.clock.add(5)
                run(w._svc_step(self.clock.now))
        self.assertLessEqual(warn.call_count, 1, warn.call_args_list)


class BlockedServiceTests(Base):
    def test_restart_as_pause_never_called(self):
        w = make(self.clock, may_pause=True, service_pause="homeassistant.restart")
        try:
            run(w._svc_send("keba", w.raw_devices["keba"], wd.DISABLE, None, True))
        except Exception:  # noqa: BLE001
            pass
        self.assertFalse([c for c in w.calls if c[0].startswith("homeassistant.")], w.calls)


class ForecastHighLimitTests(unittest.TestCase):
    def test_80_kw_learned_at_limit_90(self):
        w = object.__new__(co.Waechter)
        w.t = Messages("de")
        w.limit_kw, w.paid_peak, w.months = 90.0, False, {}
        w.forecast_enabled, w.weather_enabled = True, False
        w._wb_last = None
        w._has_wallbox = lambda: False
        w.model, w.wb_model = LoadModel(), LoadModel()
        w._day_add = lambda *a: None
        w._model_store = w._quarters_store = mock.MagicMock()
        w.quarters, w.month_peak, w.day_peaks = [], {}, {}
        w._wirkung_quarter = lambda *a: None
        w._quarter_done(80.0, None, datetime(2027, 1, 12, 17, 15, tzinfo=timezone.utc))
        self.assertEqual(w.model.samples, 1, "a quarter hour of 80 kW at a limit of 90 kW is real load")
        w.limit_kw = 10.0
        w._quarter_done(80.0, None, datetime(2027, 1, 12, 17, 30, tzinfo=timezone.utc))
        self.assertEqual(w.model.samples, 1, "at 10 kW it stays a counter jump, as before")


if __name__ == "__main__":
    unittest.main()
