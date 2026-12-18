"""Review 18.12.2026, finding W1: after a recharge that ended "close enough" (37 % at an old minimum SOC of 40 %, Victron
hysteresis, field case 15.12.) the minimum SOC stayed at 40 %, above the state of charge, and the guard stopped following the
battery. Since the fix the minimum goes down to the state of charge and follows the charge back up; no second recharge starts
in the same recharge window (forecast.recharge_ended_near), the next night it tries once more.
The coordinator side: tests/install/coord_step_test.py (RechargeNearFollowTests, needs Home Assistant).
Also W3: the log text no longer says "for 10 minutes" (the still time is 10 to 30 minutes).
"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import sim  # noqa: F401  (puts the integration folder on sys.path)
import forecast
from messages import Messages

TZ = timezone(timedelta(hours=1))
NEAR = datetime(2026, 12, 15, 22, 21, tzinfo=TZ)   # the recharge from 22:00 ended close below at 22:21


def ended(now, at="22:00", near=NEAR):
    return forecast.recharge_ended_near(now, at, near.isoformat() if isinstance(near, datetime) else near)


class RechargeEndedNearTests(unittest.TestCase):
    def test_same_window_blocks(self):
        self.assertTrue(ended(NEAR + timedelta(minutes=1)))
        self.assertTrue(ended(NEAR + timedelta(minutes=19)))                   # 22:40
        self.assertTrue(ended(datetime(2026, 12, 16, 9, 59, tzinfo=TZ)))     # still the same window (12 hours)

    def test_next_window_allows(self):
        self.assertFalse(ended(datetime(2026, 12, 16, 22, 0, tzinfo=TZ)))
        self.assertFalse(ended(datetime(2026, 12, 16, 22, 15, tzinfo=TZ)))

    def test_outside_the_window_nothing_to_block(self):
        self.assertFalse(ended(datetime(2026, 12, 16, 10, 0, tzinfo=TZ)))
        self.assertFalse(ended(datetime(2026, 12, 16, 15, 0, tzinfo=TZ)))

    def test_window_across_midnight(self):
        near = datetime(2026, 12, 16, 0, 10, tzinfo=TZ)
        self.assertTrue(ended(datetime(2026, 12, 16, 1, 0, tzinfo=TZ), at="23:30", near=near))
        self.assertFalse(ended(datetime(2026, 12, 16, 23, 31, tzinfo=TZ), at="23:30", near=near))

    def test_ended_before_the_window_does_not_block(self):
        # an end close below in the morning (the window of the night before) does not block the next night
        self.assertFalse(ended(datetime(2026, 12, 16, 22, 5, tzinfo=TZ), near=datetime(2026, 12, 16, 9, 0, tzinfo=TZ)))

    def test_nothing_or_bad_values_do_not_block(self):
        now = NEAR + timedelta(minutes=5)
        self.assertFalse(ended(now, near=None))
        self.assertFalse(ended(now, near="kaputt"))
        self.assertFalse(ended(now, at="kaputt"))
        self.assertFalse(ended(now, near=datetime(2026, 12, 15, 22, 21)))   # naive and aware mixed


class RechargeNearTextTests(unittest.TestCase):
    def test_text_names_the_new_minimum_and_no_fixed_time(self):
        for lang, gone in (("de", "10 Minuten"), ("en", "10 minutes")):
            text = Messages(lang)("recharge_near", name="Victron", soc=37.0, target="40", value="37")
            self.assertIn("37 %", text)
            self.assertIn("40 %", text)
            self.assertNotIn(gone, text)                                       # W3: the still time is 10 to 30 minutes
            self.assertEqual(text.count("37 %"), 2, text)                       # the state of charge and the new minimum

    def test_same_placeholders_in_both_languages(self):
        import re
        src = (Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter" / "messages.py").read_text(
            encoding="utf-8")
        found = re.findall(r'"recharge_near": "([^"]*)"', src)
        self.assertEqual(len(found), 2)
        self.assertEqual(*(sorted(re.findall(r"\{(\w+)", t)) for t in found))
        self.assertIn("value", found[0])


if __name__ == "__main__":
    unittest.main()
