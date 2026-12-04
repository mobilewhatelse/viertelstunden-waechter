"""E6 pause for some hours and E7 'device not reachable' (ideas from the comparison with Emilia, 30.11.2026): pure logic."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

import sim  # noqa: F401  (puts the integration folder on sys.path)
from erreichbar import DELAY, Reach
from pause import OPTIONS, Pause, find_partner, follow, until_for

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
        self.assertTrue(p.cancel(T0))
        self.assertFalse(p.active(T0))
        self.assertFalse(p.cancel(T0))   # nothing to end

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


    def test_input_time_and_source(self):
        p = Pause()
        self.assertEqual((p.set_at, p.source), (None, None))
        p.start(T0, "2h")
        self.assertEqual((p.set_at, p.source), (T0, "hand"))
        later = T0 + timedelta(minutes=10)
        p.cancel(later)
        self.assertEqual((p.until, p.set_at, p.source), (None, later, "hand"))

    def test_expiry_is_no_input(self):
        p = Pause()
        p.start(T0, "1h")
        p.expire(T0 + timedelta(hours=2))
        self.assertEqual((p.until, p.set_at, p.source), (None, T0, "hand"))

    def test_store_keeps_input_time_and_source(self):
        p = Pause()
        p.start(T0, "4h")
        q = Pause.from_dict(p.to_dict())
        self.assertEqual((q.until, q.set_at, q.source, q.option), (p.until, T0, "hand", "4h"))
        self.assertEqual(p.to_dict()["set_at"], T0.isoformat())
        self.assertEqual(p.to_dict()["source"], "hand")

    def test_old_store_without_the_new_fields(self):
        q = Pause.from_dict({"until": (T0 + timedelta(hours=2)).isoformat(), "option": "2h"})
        self.assertTrue(q.active(T0))
        self.assertEqual((q.set_at, q.source), (None, None))
        for bad in ({"set_at": "x", "source": 5}, {"set_at": 3, "source": "other"}, {"until": None, "set_at": None}):
            r = Pause.from_dict(bad)
            self.assertEqual((r.set_at, r.source), (None, None), bad)

    def test_take_over(self):
        p = Pause()
        p.take(T0 + timedelta(hours=2), T0, "partner")
        self.assertTrue(p.active(T0 + timedelta(minutes=30)))
        self.assertEqual((p.set_at, p.source, p.option), (T0, "partner", "2h"))
        p.take(None, T0 + timedelta(minutes=5), "partner")
        self.assertEqual((p.until, p.option, p.source), (None, "off", "partner"))
        p.take(T0 + timedelta(hours=3, minutes=7), T0, "partner")   # no exact option: the nearest one is shown
        self.assertEqual(p.option, "4h")


H = "hand"
P = "partner"


def _iso(dt):
    return dt.isoformat() if dt else None


class FollowTests(unittest.TestCase):
    """The rule of the coupling (concept section 3), the same cases as on the Plugwhen side."""

    def test_partner_set_later_is_followed(self):
        own = (None, None, None)
        partner = (_iso(T0 + timedelta(hours=2)), _iso(T0), H)
        self.assertEqual(follow(own, partner), (T0 + timedelta(hours=2), T0, P))

    def test_partner_set_later_than_an_own_input(self):
        own = (None, T0 - timedelta(hours=1), H)   # ended here an hour before
        self.assertEqual(follow(own, (_iso(T0 + timedelta(hours=1)), _iso(T0), H)), (T0 + timedelta(hours=1), T0, P))

    def test_partner_set_earlier_nothing(self):
        own = (T0 + timedelta(hours=2), T0, H)
        self.assertIsNone(follow(own, (_iso(T0 + timedelta(hours=8)), _iso(T0 - timedelta(minutes=1)), H)))

    def test_same_input_time_nothing_no_echo(self):
        own = (T0 + timedelta(hours=2), T0, H)
        self.assertIsNone(follow(own, (_iso(T0 + timedelta(hours=2)), _iso(T0), P)))
        self.assertIsNone(follow(own, (_iso(T0 + timedelta(hours=5)), _iso(T0), H)))   # even with another end

    def test_no_echo_after_following(self):
        own = (None, None, None)
        partner = (_iso(T0 + timedelta(hours=2)), _iso(T0), H)
        res = follow(own, partner)
        self.assertIsNone(follow(res, partner), "this side does not follow again")
        back = (_iso(res[0]), _iso(res[1]), res[2])
        self.assertIsNone(follow(partner, back), "the partner does not follow back")

    def test_partner_ended_is_followed(self):
        own = (T0 + timedelta(hours=4), T0, P)
        later = T0 + timedelta(minutes=40)
        self.assertEqual(follow(own, (None, _iso(later), H)), (None, later, P))
        self.assertEqual(follow(own, ("", _iso(later), H)), (None, later, P))

    def test_own_pause_running_partner_newer_with_another_end(self):
        own = (T0 + timedelta(hours=8), T0, H)
        newer = T0 + timedelta(hours=1)
        self.assertEqual(follow(own, (_iso(newer + timedelta(hours=2)), _iso(newer), H)), (newer + timedelta(hours=2), newer, P))

    def test_partner_missing_or_coupling_off(self):
        self.assertIsNone(follow((None, None, None), None))
        self.assertIsNone(follow((T0, T0, H), None))

    def test_invalid_or_empty_times(self):
        own = (None, None, None)
        for partner in ((_iso(T0), None, H), (_iso(T0), "", H), (_iso(T0), "gestern", H), (_iso(T0), 5, H),
                        ("bald", _iso(T0), H), (7, _iso(T0), H), (_iso(T0), "2027-13-40T00:00:00", H), "text", (1, 2), {}):
            self.assertIsNone(follow(own, partner), partner)

    def test_mixed_naive_and_aware_times_never_raise(self):
        own = (None, T0, H)
        self.assertIsNone(follow(own, (None, T0.replace(tzinfo=None).isoformat(), H)))

    def test_datetimes_and_objects_as_well(self):
        own = Pause()
        partner = Pause()
        partner.start(T0, "2h")
        self.assertEqual(follow(own, partner), (T0 + timedelta(hours=2), T0, P))
        self.assertEqual(follow((None, None, None), (T0 + timedelta(hours=2), T0, H)), (T0 + timedelta(hours=2), T0, P))

    def test_both_end_at_the_same_time(self):
        a, b = Pause(), Pause()
        a.start(T0, "2h")
        b.take(*follow(b, a))
        self.assertEqual(a.until, b.until)
        end = T0 + timedelta(hours=2)
        self.assertEqual((a.expire(end), b.expire(end)), ("expired", "expired"))
        self.assertIsNone(follow(a, b))
        self.assertIsNone(follow(b, a))

    def test_restart_keeps_the_followed_state(self):
        b = Pause()
        b.take(T0 + timedelta(hours=2), T0, P)
        q = Pause.from_dict(b.to_dict())
        self.assertEqual((q.until, q.set_at, q.source), (T0 + timedelta(hours=2), T0, P))
        self.assertIsNone(follow(q, (_iso(T0 + timedelta(hours=2)), _iso(T0), H)))


class FindPartnerTests(unittest.TestCase):
    def test_the_pause_select_of_plugwhen(self):
        rows = [("sensor.pw_status", "sensor", "abc_status", False), ("select.pw_mode", "select", "abc_mode", False),
                ("select.irgendwas", "select", "abc_pause", False)]
        self.assertEqual(find_partner(rows), "select.irgendwas")

    def test_none_without_one(self):
        self.assertIsNone(find_partner([]))
        self.assertIsNone(find_partner([("switch.x_pause", "switch", "abc_pause", False)]))
        self.assertIsNone(find_partner([("select.x", "select", "abc_pause", True)]), "disabled")
        self.assertIsNone(find_partner([("select.x", "select", "abc_pause_car", False)]))
        self.assertIsNone(find_partner([("select.x", "select", None, False)]))

    def test_first_by_name_when_there_are_two(self):
        rows = [("select.b", "select", "2_pause", False), ("select.a", "select", "1_pause", False)]
        self.assertEqual(find_partner(rows), "select.a")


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
        for bad in (None, {}, {"gone": "x"}, {"gone": {"a": 5}}, "text", {"last": "x"}, {"last": {"a": 5}}):
            Reach.from_dict(bad)   # must not raise
            Reach.from_dict(bad, T0)

    def test_the_time_home_assistant_was_off_does_not_count(self):
        # review 2 (01.12.2026), guard fund 3 (review fund 4): the wallbox was gone shortly before the shutdown at 17:50, Home
        # Assistant was off for 35 minutes. Before: "not reachable since 17:50" in the first cycle, "back" a minute later
        r = Reach()
        r.step(T0, {"wb": ("Wallbox", False)})
        start = T0 + timedelta(minutes=40)
        q = Reach.from_dict(r.to_dict(), start)
        self.assertEqual(q.step(start, {"wb": ("Wallbox", False)}), [])
        self.assertEqual(q.step(start + timedelta(minutes=1), {"wb": ("Wallbox", True)}), [])
        q = Reach.from_dict(r.to_dict(), start)
        q.step(start, {"wb": ("Wallbox", False)})
        ev = q.step(start + DELAY, {"wb": ("Wallbox", False)})
        self.assertEqual([(e[0], e[1], e[2]) for e in ev], [("lost", "Wallbox", start)])   # counted from the start

    def test_a_flickering_device_is_announced_once_in_six_hours(self):
        r, said = Reach(), []
        for i in range(4):   # gone 35 minutes, then back, four times in 2.2 hours
            t = T0 + i * timedelta(minutes=35)
            said += r.step(t, {"wb": ("Wallbox", False)})
            said += r.step(t + DELAY, {"wb": ("Wallbox", False)})
            said += r.step(t + DELAY + timedelta(minutes=1), {"wb": ("Wallbox", True)})
        self.assertEqual([e[0] for e in said], ["lost", "back"])
        q = Reach.from_dict(r.to_dict(), T0 + timedelta(hours=3))   # the limit survives a restart
        q.step(T0 + timedelta(hours=3), {"wb": ("Wallbox", False)})
        self.assertEqual(q.step(T0 + timedelta(hours=3) + DELAY, {"wb": ("Wallbox", False)}), [])
        self.assertEqual(q.names(), ["Wallbox"])                    # the status shows it all the same
        q.step(T0 + timedelta(hours=7), {"wb": ("Wallbox", True)})
        q.step(T0 + timedelta(hours=7), {"wb": ("Wallbox", False)})
        self.assertEqual([e[0] for e in q.step(T0 + timedelta(hours=7) + DELAY, {"wb": ("Wallbox", False)})], ["lost"])


if __name__ == "__main__":
    unittest.main()


class DropCountTests(unittest.TestCase):
    """02.12.2026: the wallbox was "unavailable" for a second five times in an evening; the 30 minute rule says nothing about
    that. The drops are counted per device and day (kept over a restart) for the device check."""

    def test_every_short_gap_is_counted(self):
        r = Reach()
        r.step(T0 - timedelta(minutes=1), {"wb": ("Wallbox", True)})   # seen reachable first (review 4: no gap from the start)
        t = T0
        for i in range(3):
            r.step(t, {"wb": ("Wallbox", False)})
            r.step(t + timedelta(seconds=1), {"wb": ("Wallbox", True)})
            t += timedelta(minutes=5)
        self.assertEqual(r.drops_today(t), {"wb": 3})
        self.assertEqual(r.names(), [])                      # still no "not reachable" message: the gaps were short

    def test_a_long_gap_counts_once_and_only_today(self):
        r = Reach()
        r.step(T0 - timedelta(minutes=1), {"wb": ("Wallbox", True)})
        r.step(T0, {"wb": ("Wallbox", False)})
        r.step(T0 + timedelta(hours=1), {"wb": ("Wallbox", False)})
        self.assertEqual(r.drops_today(T0 + timedelta(hours=1)), {"wb": 1})
        self.assertEqual(r.drops_today(T0 + timedelta(days=1)), {})

    def test_kept_over_a_restart(self):
        r = Reach()
        r.step(T0 - timedelta(minutes=1), {"wb": ("Wallbox", True)})
        r.step(T0, {"wb": ("Wallbox", False)})
        r.step(T0 + timedelta(seconds=1), {"wb": ("Wallbox", True)})
        r2 = Reach.from_dict(r.to_dict(), T0 + timedelta(minutes=1))
        self.assertEqual(r2.drops_today(T0 + timedelta(minutes=1)), {"wb": 1})
