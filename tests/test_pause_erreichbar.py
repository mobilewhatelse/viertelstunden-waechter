"""E6 pause for some hours and E7 'device not reachable' (ideas from the comparison with Emilia, 30.11.2026): pure logic."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

import sim  # noqa: F401  (puts the integration folder on sys.path)
from erreichbar import DELAY, Reach
from pause import OPTIONS, Pause, until_for

TZ = timezone(timedelta(hours=1))
T0 = datetime(2027, 1, 4, 20, 0, tzinfo=TZ)


class PauseTests(unittest.TestCase):
    def test_options_are_hours(self):
        self.assertEqual(OPTIONS["off"], 0)
        self.assertEqual([OPTIONS[k] for k in ("1h", "2h", "4h", "8h", "24h")], [1, 2, 4, 8, 24])

    def test_until(self):
        self.assertIsNone(until_for(T0, "off"))
        self.assertEqual(until_for(T0, "2h"), T0 + timedelta(hours=2))
        self.assertIsNone(until_for(T0, "unknown"))

    def test_active_until_the_time_then_ends_once(self):
        p = Pause()
        p.start(T0, "1h")
        self.assertTrue(p.active(T0 + timedelta(minutes=59)))
        self.assertIsNone(p.expire(T0 + timedelta(minutes=59)))
        self.assertFalse(p.active(T0 + timedelta(hours=1)))
        self.assertEqual(p.expire(T0 + timedelta(hours=1, seconds=5)), "expired")
        self.assertIsNone(p.expire(T0 + timedelta(hours=2)))   # only once
        self.assertFalse(p.active(T0 + timedelta(hours=2)))

    def test_end_by_hand(self):
        p = Pause()
        p.start(T0, "4h")
        self.assertTrue(p.cancel())
        self.assertFalse(p.active(T0))
        self.assertFalse(p.cancel())   # nothing to end

    def test_restart_goes_on(self):
        p = Pause()
        p.start(T0, "4h")
        q = Pause.from_dict(p.to_dict())
        self.assertTrue(q.active(T0 + timedelta(hours=3)))
        self.assertFalse(q.active(T0 + timedelta(hours=5)))
        self.assertEqual(q.expire(T0 + timedelta(hours=5)), "expired")

    def test_broken_store(self):
        for bad in (None, {}, {"until": "x"}, {"until": 5}, "text"):
            self.assertFalse(Pause.from_dict(bad).active(T0))

    def test_remaining_minutes(self):
        p = Pause()
        self.assertIsNone(p.remaining_min(T0))
        p.start(T0, "2h")
        self.assertEqual(p.remaining_min(T0 + timedelta(minutes=30)), 90)

    def test_option_shown(self):
        p = Pause()
        self.assertEqual(p.option, "off")
        p.start(T0, "8h")
        self.assertEqual(p.option, "8h")


class ReachTests(unittest.TestCase):
    def test_short_gap_says_nothing(self):
        r = Reach()
        self.assertEqual(r.step(T0, {"wb": ("Wallbox", False)}), [])
        self.assertEqual(r.step(T0 + DELAY - timedelta(seconds=1), {"wb": ("Wallbox", False)}), [])
        self.assertEqual(r.step(T0 + timedelta(minutes=5), {"wb": ("Wallbox", True)}), [])   # back before the delay: nothing
        self.assertEqual(r.names(), [])

    def test_lost_after_the_delay_once(self):
        r = Reach()
        r.step(T0, {"wb": ("Wallbox", False)})
        ev = r.step(T0 + DELAY, {"wb": ("Wallbox", False)})
        self.assertEqual([(e[0], e[1]) for e in ev], [("lost", "Wallbox")])
        self.assertEqual(ev[0][2], T0)   # since when
        self.assertEqual(r.step(T0 + DELAY + timedelta(hours=3), {"wb": ("Wallbox", False)}), [])
        self.assertEqual(r.names(), ["Wallbox"])

    def test_back_after_a_message_says_so(self):
        r = Reach()
        r.step(T0, {"wb": ("Wallbox", False)})
        r.step(T0 + DELAY, {"wb": ("Wallbox", False)})
        ev = r.step(T0 + timedelta(hours=2), {"wb": ("Wallbox", True)})
        self.assertEqual([(e[0], e[1]) for e in ev], [("back", "Wallbox")])
        self.assertEqual(ev[0][2], T0)
        self.assertEqual(r.names(), [])
        self.assertEqual(r.step(T0 + timedelta(hours=3), {"wb": ("Wallbox", True)}), [])

    def test_two_devices_independent(self):
        r = Reach()
        r.step(T0, {"a": ("A", False), "b": ("B", True)})
        ev = r.step(T0 + DELAY, {"a": ("A", False), "b": ("B", False)})
        self.assertEqual([e[1] for e in ev], ["A"])
        self.assertEqual(r.names(), ["A"])

    def test_deleted_device_is_forgotten(self):
        r = Reach()
        r.step(T0, {"a": ("A", False)})
        r.step(T0 + DELAY, {"a": ("A", False)})
        self.assertEqual(r.step(T0 + timedelta(hours=1), {}), [])
        self.assertEqual(r.names(), [])

    def test_restart_does_not_repeat_the_message(self):
        r = Reach()
        r.step(T0, {"a": ("A", False)})
        r.step(T0 + DELAY, {"a": ("A", False)})
        q = Reach.from_dict(r.to_dict())
        self.assertEqual(q.step(T0 + timedelta(hours=1), {"a": ("A", False)}), [])
        self.assertEqual(q.names(), ["A"])

    def test_broken_store(self):
        for bad in (None, {}, {"gone": "x"}, {"gone": {"a": 5}}, "text"):
            Reach.from_dict(bad)   # must not raise


if __name__ == "__main__":
    unittest.main()
