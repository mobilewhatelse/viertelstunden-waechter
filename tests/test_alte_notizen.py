"""0.16.3: stored log entries from before 0.16.2 without the mark `note`, whose text is "not reachable", "reachable again", a pause line,
"limit cannot be held" or "command not carried out" (German and English, the patterns of messages.py), get `note: true` when the log
is loaded. Real switch lines and observed lines stay as they are; the counts are not touched."""

from __future__ import annotations

import copy
import re
import unittest
from datetime import datetime
from pathlib import Path

import sim  # noqa: F401  (puts the integration folder on sys.path)
import messages as m

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "viertelstunden_waechter"
SINCE = datetime(2026, 12, 9, 14, 5)


def texts(lang):
    t = m.Messages(lang)
    return [t("lost", name="Wallbox", since=SINCE), t("back", name="Pool", since=SINCE),
            t("pause_start", until="18:00"), t("pause_end"), t("pause_cancel"), t("pause_follow", until="morgen 06:00"),
            t("pause_follow_end"), t("limit_lost", fc=11.2, limit=10.0),
            t("miss", name="Wallbox", problem="Ladestrom bleibt 16 A", min=10),
            t("svc_down", name="KEBA", why="offline"), t("svc_back", name="KEBA")]


def entry(text, **kw):
    return {"t": "2026-12-09T14:05:00+01:00", "text": text, "shadow": False, **kw}


class AlteNotizenTests(unittest.TestCase):
    def test_old_notices_get_the_mark(self):
        for lang in ("de", "en"):
            for text in texts(lang):
                for old in (entry(text), entry(text, note=False)):    # without the key (up to 0.16.0) or false (0.16.1)
                    with self.subTest(lang=lang, text=text, old=old):
                        self.assertTrue(m.mark_old_notes([old])[0]["note"])

    def test_switches_and_observed_lines_stay(self):
        log = [entry("Wallbox 16 A -> 10 A (3-phasig, 4,1 kW zu viel)"), entry("Pool aus (750 W, 0,6 kW zu viel)", note=False),
               entry("Wallbox wieder 16 A"), entry("Pool switched on again"),
               entry(m.Messages("de")("limit_lost", fc=11.2, limit=10.0), shadow=True, note=False),   # observed stays observed
               entry("Netzbezug: Dein Sensor liefert wieder")]                                       # read by its prefix as before
        before = copy.deepcopy(log)
        self.assertEqual(m.mark_old_notes(log), before)

    def test_marked_entries_and_odd_entries_are_left_alone(self):
        log = [entry("Pause vorbei: Der Wächter arbeitet wieder wie vorher.", note=True), {"t": "x"}, "kaputt", None,
               entry(None), entry(12)]
        self.assertEqual(m.mark_old_notes(copy.deepcopy(log)), log)
        self.assertEqual(m.mark_old_notes(None), [])

    def test_the_coordinator_marks_the_log_when_loading(self):
        src = (PKG / "coordinator.py").read_text(encoding="utf-8")
        self.assertRegex(src, re.escape('self.log = mark_old_notes(data.get("log", []))'))
        self.assertIn('self.counts = data.get("counts", {})', src)


if __name__ == "__main__":
    unittest.main()
