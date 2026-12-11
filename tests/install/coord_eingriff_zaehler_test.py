"""0.16.3: "limit cannot be held" (`limit_lost`, kind notify) and "command not carried out" (`unconfirmed`) switch nothing, so they
are no intervention: the daily counts (`counts` real/shadow) stay as they are, and with them everything that reads them (week report,
`eingriffe_30_tage` of the statistics, the advisor, the AI explainer). A real switch still counts; an unconfirmed command keeps its
own count `miss`. Needs Home Assistant installed, so it runs in its Docker image:

docker run --rm -v "$PWD:/w" -w /w --entrypoint python ghcr.io/home-assistant/home-assistant:stable tests/install/coord_eingriff_zaehler_test.py
"""

from __future__ import annotations

import asyncio
import sys
import unittest
from datetime import timedelta
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2]))

from homeassistant.util import dt as dt_util  # noqa: E402

from custom_components.viertelstunden_waechter import coordinator as co  # noqa: E402
from custom_components.viertelstunden_waechter.engine import Action  # noqa: E402
from custom_components.viertelstunden_waechter.messages import Messages  # noqa: E402


def make():
    w = object.__new__(co.Waechter)
    w.t = Messages("de")
    w.log, w.counts, w.executed = [], {}, []
    w.executing = True

    async def exec_(a):
        w.executed.append(a.kind)

    w._exec = exec_
    return w


def today(w):
    return w.counts.get(dt_util.now().strftime("%Y-%m-%d"), {})


class EingriffZaehlerTests(unittest.TestCase):
    def acts(self, w):
        return [Action("", "notify", 10.4, w.t("limit_lost", fc=10.4, limit=10.0)),           # as the engine builds it
                Action("wb", "unconfirmed", None, w.t("miss", name="Wallbox", problem="16 A", min=10), False)]

    def test_limit_lost_and_unconfirmed_are_no_intervention(self):
        for execute in (True, False):
            with self.subTest(execute=execute):
                w = make()
                asyncio.run(w._run(self.acts(w), execute))
                c = today(w)
                self.assertEqual((c.get("real", 0), c.get("shadow", 0)), (0, 0), c)
                self.assertEqual(c.get("miss", 0), 1 if execute else 0)     # its own count stays
                self.assertEqual(len(w.log), 2)                               # both lines are still in the log
                if execute:
                    self.assertEqual(w.executed, ["notify", "unconfirmed"])   # the message still goes out

    def test_a_real_switch_still_counts(self):
        w = make()
        asyncio.run(w._run([Action("wb", "set_current", 10, "Wallbox 16 A -> 10 A")], True))
        asyncio.run(w._run([Action("wb", "set_current", 8, "Wallbox 10 A -> 8 A")], False))
        c = today(w)
        self.assertEqual((c.get("real"), c.get("shadow")), (1, 1))

    def test_the_readers_see_no_intervention(self):
        w = make()
        asyncio.run(w._run(self.acts(w), True))
        w.months = {}
        self.assertEqual(w.usage_classes(dt_util.now())["klassen"]["eingriffe_30_tage"], "0")
        from custom_components.viertelstunden_waechter import berater as b
        e = b.eingriffe_auswerten(w.log, w.counts, [], dt_util.now().date())
        self.assertEqual((e["counts"]["real"], e["counts"]["observed"]), (0, 0))
        start = (dt_util.now() - timedelta(days=6)).date()
        from custom_components.viertelstunden_waechter.report import week_report
        rep = week_report({}, w.counts, 10.0, start, 7, lang="de")
        self.assertEqual(rep.get("interventions", 0), 0)


if __name__ == "__main__":
    unittest.main()
