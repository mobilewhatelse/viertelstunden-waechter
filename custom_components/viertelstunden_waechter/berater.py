"""Spitzen-Berater, Stufe 1 (pure Python, no Home Assistant imports).

The advisor reads what the guard has stored anyway (daily peaks with their time, the log of interventions and their counts, the
months, the quarter hours, the local forecast log) and turns it into a few suggestions with numbers and one sentence why. It only
reads and suggests: it never changes a setting, never calls a service and never takes part in the control. Every
suggestion says which setting it means; the user enters it himself ("Vorschlag: trage es selbst ein").

* `zeit_muster`: when the highest days of the last 8 weeks had their peak (a cluster on the 24-hour clock), from 14 days on.
* `eingriffe_auswerten`: which device the guard used first and how much it brought on average (estimated from the log texts),
  real and observed interventions apart, from 5 interventions on.
* `grenze_testen`: what-if for a limit X from the own peaks (days above X, the demand charge with the formula of pricing.py),
  from 28 days on; the effect of the guard is not worked out again.
* `tage_auswahl` / `tag_detail`: the highest days to choose and what is stored about the chosen one.
* `flotten_vergleich`: the structure of the fleet comparison (only with *Share anonymous data*); in stage 1 without data.
* `berater`: everything together, as the sensor *Advisor* shows it; `wochen_zeile`: the line for the weekly report.

Nothing here is sent anywhere.
"""

from __future__ import annotations

import math
import re
from datetime import date, datetime, timedelta
from typing import Any, Callable

try:  # inside Home Assistant the module lives in a package, the tests import it flat
    from .pricing import monthly_cost
except ImportError:  # pragma: no cover
    from pricing import monthly_cost

MUSTER_FENSTER = 56        # time pattern: the last 8 weeks ...
MUSTER_MIN = 14            # ... with at least 14 days that have the time of their peak (else no advice)
MUSTER_TOP = 14            # the highest 14 days (with fewer than 28 days: half of them, at least 7)
MUSTER_ANTEIL = 0.6        # a cluster: at least 60 % of them ...
MUSTER_MAX_SLOTS = 24      # ... within at most 6 hours (24 quarter hours)
GRENZE_FENSTER = 56        # limit test: days above X within the last 8 weeks ...
GRENZE_MIN = 28            # ... with at least 28 days (concept: 28 days for limit and margin)
MONATE = 12                # cost: the last 12 months
JAHR_AB_MONATEN = 3        # a projection over the year only from 3 months on
EINGRIFF_MIN = 5           # interventions: at least 5 (real, or else observed) ...
EPISODE_LUECKE_S = 15 * 60  # ... lines closer than 15 minutes belong to one intervention
MENGE_MIN = 3              # a mean amount only from 3 lines with an amount
ZAEHL_TAGE = 30            # the counts of the last 30 days
PRIO_FAKTOR = 2.0          # priority hint: the other device brings at least twice as much ...
PRIO_PLUS_KW = 1.0         # ... and at least 1 kW more
PRIO_ANTEIL = 0.5          # ... and the first one came first in at least half of the interventions
TAG_FENSTER = 90           # days to choose: the highest of the last 90 days ...
TAG_ANZAHL = 10            # ... at most 10
TAG_LOG = 6                # lines of the log shown for a day
FLOTTE_MIN = 10            # a fleet comparison only from 10 households (like every published summary)

TEXTS: dict[str, dict[str, str]] = {
    "de": {
        "tp_title": "Zeit-Muster deiner Spitzen", "tp_value": "{n} von {of}", "tp_unit": "Tage",
        "tp_reason": "Deine {of} höchsten Tagesspitzen der letzten {w} Wochen lagen zu {n} von {of} zwischen {a} und {b} "
                     "({d} Tage mit Uhrzeit).",
        "tp_sugg_pred": "Vorschlag: Schalte „Vorausschauend drosseln“ ein (Reiter Einstellungen) oder lege große Verbraucher "
                        "aus dieser Zeit; trage es selbst ein.",
        "tp_set_pred": "Vorausschauend drosseln",
        "tp_sugg_start": "Vorschlag: Lege den Start großer Verbraucher (etwa den Ladebeginn der Wallbox, mit Plugwhen oder in der "
                         "Wallbox) aus dieser Zeit; trage es selbst ein.",
        "tp_set_start": "Startzeit des Geräts (außerhalb des Wächters)",
        "fd_title": "Zuerst herangezogen", "fd_value": "{k} von {e}", "fd_unit": "Eingriffe",
        "fd_reason": "{name} wurde bei {k} von {e} {art} Eingriffen zuerst herangezogen{kw}.",
        "fd_kw": " und brachte im Mittel geschätzt {kw} kW",
        "real": "echten", "observed": "beobachteten",
        "pr_title": "Priorität prüfen", "pr_unit": "kW geschätzt",
        "pr_reason": "{a} kam bei {k} von {e} Eingriffen zuerst, brachte im Mittel aber nur geschätzt {akw} kW, {b} bringt im "
                     "Mittel geschätzt {bkw} kW.",
        "pr_sugg": "Vorschlag: Ist dir {b} weniger wichtig als {a}, gib {b} eine kleinere Priorität (jetzt {pb}, {a} hat {pa}); "
                   "trage es selbst ein.",
        "pr_set": "Konfigurieren → Gerät {b} → Priorität",
        "st_pattern": "Zeit-Muster: braucht {min} Tage mit Uhrzeit der Tagesspitze in den letzten {w} Wochen, bisher {d}.",
        "st_no_window": "Zeit-Muster: die höchsten Tage liegen über den ganzen Tag verteilt, keine klare Häufung.",
        "st_best": "Zeit-Muster: am häufigsten zwischen {a} und {b} ({n} von {of} Tagen), noch keine klare Häufung.",
        "st_iv": "Eingriffe: braucht {min} Eingriffe im Protokoll, bisher {r} echte und {o} beobachtete.",
        "lt_note": "Mit deinen bisherigen Spitzen, ohne die Wirkung des Wächters neu zu rechnen.",
        "day_peak_only": "Von diesem Tag ist nur die Spitze bekannt (etwa aus dem Verlaufsimport). Details gibt es für Tage seit "
                         "der Aufzeichnung durch den Wächter.",
        "day_missing": "Für diesen Tag nicht gespeichert: {parts}.",
        "day_no_time": "die Uhrzeit der Spitze",
        "day_no_quarters": "die Viertelstunden (der Wächter hält sie 120 Tage)",
        "day_no_protocol": "das Prognose-Protokoll (seit Version 0.15.1)",
        "day_no_log": "die Zeilen im Protokoll (es hält die letzten 200)",
        "and": "und",
        "peak_only": "nur Spitze",
        "day_unknown": "Für diesen Tag ist keine Tagesspitze gespeichert.",
        "about_advice": "Was steckt dahinter: deine Tagesspitzen der letzten {w} Wochen (die Spitzen-Uhr ab {md} Tagen mit "
                        "Uhrzeit) und das Protokoll der Eingriffe (ab {me} Eingriffen). Der Berater schlägt nur vor, eintragen "
                        "tust du selbst.",
        "about_limit": "Was steckt dahinter: deine Tagesspitzen der letzten {w} Wochen (ab {md} Tagen) und, mit "
                       "Leistungspreisen, die Monatsspitzen der letzten {m} Monate.",
        "about_day": "Hier stehen die {n} höchsten Tage der letzten {d} Tage. Wähle einen, dann siehst du, was an dem Tag los "
                     "war. Mehr als die Spitze kennt der Wächter nur von Tagen, die er selbst aufgezeichnet hat.",
        "about_day_alt": "Zur Auswahl: die {n} höchsten Tage der letzten {d} Tage.",
        "about_fleet": "Was steckt dahinter: deine Monatsspitze neben der von ähnlichen Haushalten, die auch anonym teilen; "
                       "erst ab {h} Haushalten.",
        "week": "Rat des Beraters: {title}: {reason}",
        "fleet_wait": "Vergleich folgt, sobald genug Daten da sind.",
    },
    "en": {
        "tp_title": "Time pattern of your peaks", "tp_value": "{n} of {of}", "tp_unit": "days",
        "tp_reason": "Of your {of} highest daily peaks of the last {w} weeks, {n} lay between {a} and {b} ({d} days with a time).",
        "tp_sugg_pred": "Suggestion: switch on \"Throttle ahead using the forecast\" (tab Settings) or move big consumers out of "
                        "this time; enter it yourself.",
        "tp_set_pred": "Throttle ahead using the forecast",
        "tp_sugg_start": "Suggestion: move the start of big consumers (for example the start of charging, with Plugwhen or in the "
                         "wallbox) out of this time; enter it yourself.",
        "tp_set_start": "Start time of the device (outside the guard)",
        "fd_title": "Used first", "fd_value": "{k} of {e}", "fd_unit": "interventions",
        "fd_reason": "{name} was used first in {k} of {e} {art} interventions{kw}.",
        "fd_kw": " and brought an estimated {kw} kW on average",
        "real": "real", "observed": "observed",
        "pr_title": "Check the priority", "pr_unit": "kW estimated",
        "pr_reason": "{a} came first in {k} of {e} interventions but brought only an estimated {akw} kW on average, {b} brings an "
                     "estimated {bkw} kW on average.",
        "pr_sugg": "Suggestion: if {b} matters less to you than {a}, give {b} a smaller priority (now {pb}, {a} has {pa}); "
                   "enter it yourself.",
        "pr_set": "Configure → device {b} → Priority",
        "st_pattern": "Time pattern: needs {min} days with the time of the daily peak in the last {w} weeks, so far {d}.",
        "st_no_window": "Time pattern: the highest days are spread over the whole day, no clear cluster.",
        "st_best": "Time pattern: most often between {a} and {b} ({n} of {of} days), no clear cluster yet.",
        "st_iv": "Interventions: needs {min} interventions in the log, so far {r} real and {o} observed.",
        "lt_note": "With your peaks so far, without working out the effect of the guard again.",
        "day_peak_only": "Of this day only the peak is known (for example from the history import). Details exist for days since "
                         "the guard records them.",
        "day_missing": "Not stored for this day: {parts}.",
        "day_no_time": "the time of the peak",
        "day_no_quarters": "the quarter hours (the guard keeps them for 120 days)",
        "day_no_protocol": "the forecast log (since version 0.15.1)",
        "day_no_log": "the lines of the log (it keeps the last 200)",
        "and": "and",
        "peak_only": "peak only",
        "day_unknown": "No daily peak is stored for this day.",
        "about_advice": "Behind it: your daily peaks of the last {w} weeks (the peak clock from {md} days with a time) and the "
                        "log of the interventions (from {me} interventions). The advisor only suggests; you enter it yourself.",
        "about_limit": "Behind it: your daily peaks of the last {w} weeks (from {md} days) and, with demand charges, the month "
                       "peaks of the last {m} months.",
        "about_day": "Here are the {n} highest days of the last {d} days. Choose one to see what went on that day. The guard "
                     "knows more than the peak only of days it recorded itself.",
        "about_day_alt": "To choose: the {n} highest days of the last {d} days.",
        "about_fleet": "Behind it: your month peak next to that of similar households that share anonymously too; only from "
                       "{h} households.",
        "week": "Advisor: {title}: {reason}",
        "fleet_wait": "Comparison follows once there is enough data.",
    },
}


def _lang(lang: str | None) -> str:
    return "de" if str(lang or "").lower().startswith("de") else "en"


def text(lang: str | None, key: str, **kw: Any) -> str:
    s = TEXTS[_lang(lang)][key]
    return s.format(**kw) if kw else s


def erklaerung(lang: str | None, card: str) -> str:
    """One short sentence per advisor card: where its numbers come from, which period, from how much data (field 28.11.2026).
    `card`: advice, limit, day, day_alt or fleet; the numbers are the constants above."""
    return text(lang, f"about_{card}", w=MUSTER_FENSTER // 7, md=MUSTER_MIN if card == "advice" else GRENZE_MIN, me=EINGRIFF_MIN,
                m=MONATE, n=TAG_ANZAHL, d=TAG_FENSTER, h=FLOTTE_MIN)


def _num(v: float, lang: str | None, nd: int = 1) -> str:
    s = f"{v:.{nd}f}"
    return s.replace(".", ",") if _lang(lang) == "de" else s


def _f(v: Any) -> float | None:
    """A finite float or None (a broken value never raises)."""
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _kw(v: Any) -> float | None:
    """A power of 0 kW or more, else None (an export or a broken value is no peak)."""
    x = _f(v)
    return x if x is not None and x >= 0 else None


def _tag(s: Any) -> date | None:
    try:
        return date.fromisoformat(str(s)[:10]) if len(str(s)) == 10 else None
    except ValueError:
        return None


def _slot(at: Any) -> int | None:
    """'HH:MM' (local time, start of the quarter hour, as the guard stores it) as quarter hour 0..95, else None."""
    s = str(at or "")
    if "T" in s:
        s = s[s.index("T") + 1:]
    if len(s) < 5 or s[2] != ":":
        return None
    try:
        h, m = int(s[0:2]), int(s[3:5])
    except ValueError:
        return None
    return h * 4 + m // 15 if 0 <= h < 24 and 0 <= m < 60 else None


def _hhmm(slot: int) -> str:
    slot %= 96
    return f"{slot // 4:02d}:{slot % 4 * 15:02d}"


def _peaks(day_peaks: Any, start: date, end: date) -> list[tuple[date, float, Any]]:
    """(day, kW, stored time) of the days from `start` to `end`; broken entries are left out."""
    out = []
    for d, v in (day_peaks.items() if isinstance(day_peaks, dict) else []):
        dd = _tag(d)
        if dd is None or not start <= dd <= end or not isinstance(v, dict):
            continue
        kw = _kw(v.get("kw"))
        if kw is not None:
            out.append((dd, kw, v.get("at")))
    return out


# ---------------------------------------------------------------------------------------------------------------- time pattern

def zeit_muster(day_peaks: Any, heute: date) -> dict[str, Any]:
    """The highest days of the last 8 weeks on the 24-hour clock: the window of at most 6 hours that holds the most of them,
    cut to the first and the last peak in it. A cluster only with at least 60 % of the highest days. Days without a stored time
    (the history import has none) are counted, but not used."""
    rows, ohne = [], 0
    for d, kw, at in _peaks(day_peaks, heute - timedelta(days=MUSTER_FENSTER - 1), heute):
        s = _slot(at)
        if s is None:
            ohne += 1
        else:
            rows.append((d, kw, s))
    res: dict[str, Any] = {"days": len(rows), "without_time": ohne, "window_days": MUSTER_FENSTER, "min_days": MUSTER_MIN,
                           "enough": len(rows) >= MUSTER_MIN, "top": [], "window": None, "best": None}
    if not res["enough"]:
        return res
    n = min(MUSTER_TOP, max(7, len(rows) // 2))
    top = sorted(rows, key=lambda r: (-r[1], r[0]))[:n]
    res["top"] = [{"date": d.isoformat(), "kw": round(kw, 2), "at": _hhmm(s), "slot": s} for d, kw, s in top]
    best: tuple[int, int, int] | None = None          # (count, -span, first slot)
    for start in range(96):
        offs = sorted((r[2] - start) % 96 for r in top if (r[2] - start) % 96 < MUSTER_MAX_SLOTS)
        if not offs:
            continue
        key = (len(offs), -(offs[-1] - offs[0]), -((start + offs[0]) % 96))
        if best is None or key > best:
            best = key
    count, span, first = best[0], -best[1], -best[2]
    # the most frequent window is always named (a finding); only from 60 % on it is a cluster that gives advice
    res["best"] = {"start": _hhmm(first), "end": _hhmm(first + span + 1), "from_slot": first, "slots": span + 1,
                   "n": count, "of": n}
    if count >= math.ceil(MUSTER_ANTEIL * n):
        res["window"] = dict(res["best"])
    return res


# ---------------------------------------------------------------------------------------------------------------- interventions

_AHEAD = re.compile(r"^(?:Vorausschauend|Ahead) \([^)]*\): ")
_WATCH = ("Nur beobachten: ", "Observe only: ")
_REDUCTION = re.compile(r"zu viel|too much")
# 0.16.2: German lines are written with a decimal comma ("um 1,5 kW gesenkt"), lines from before with a point: both are read
_W = re.compile(r"\((\d+(?:[.,]\d+)?) W, ")
_KW = (re.compile(r"um (\d+(?:[.,]\d+)?) kW gesenkt"), re.compile(r"lowered by (\d+(?:\.\d+)?) kW"),
       re.compile(r"\(−(\d+(?:[.,]\d+)?) kW,"), re.compile(r"(?:vorher|before) (\d+(?:[.,]\d+)?) kW\)"))
_AMPS = re.compile(r"(\d+) A -> (\d+) A \(([123])-(?:phasig|phase)")


def _menge(rest: str, voltage: float = 230.0) -> tuple[float | None, bool]:
    """How much a log line says the device brought (kW) and whether it is worked out (estimated) rather than written in it.
    Only lines that name it: watts of a switched device, kW of an observed or paused one, amps x phases x voltage of a wallbox
    step. A battery, a setting or a throttle line has no amount (None)."""
    m = _W.search(rest)
    if m:
        return float(m.group(1).replace(",", ".")) / 1000.0, False
    for rx in _KW:
        m = rx.search(rest)
        if m:
            return float(m.group(1).replace(",", ".")), False
    m = _AMPS.search(rest)
    if m:
        cur, new, ph = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if cur > new:
            return (cur - new) * ph * float(voltage or 230.0) / 1000.0, True
    return None, False


def _zeit(t: Any) -> float | None:
    try:
        return datetime.fromisoformat(str(t)).timestamp()
    except (TypeError, ValueError):
        return None


def _names(devices: Any) -> list[str]:
    return sorted({str(d["name"]) for d in (devices or []) if isinstance(d, dict) and d.get("name")}, key=len, reverse=True)


def _reductions(log: Any, names: list[str], voltage: float) -> list[tuple[float, str, bool, float | None, bool, str]]:
    """The lines of the log in which the guard reduced a device (they say how much was too much), oldest first:
    (time, device, observed, kW or None, estimated, day). Observed: the guard was in observe mode (`shadow`) or the device has
    *Observe only*. Lines of devices that are no longer set up are left out."""
    out = []
    for e in log or []:
        if not isinstance(e, dict):
            continue
        ts, body = _zeit(e.get("t")), e.get("text")
        if ts is None or not isinstance(body, str) or not _REDUCTION.search(body):
            continue
        observed = bool(e.get("shadow"))
        body = _AHEAD.sub("", body)
        for p in _WATCH:
            if body.startswith(p):
                observed, body = True, body[len(p):]
                break
        name = next((n for n in names if body.startswith(n)), None)
        if name is None:
            continue
        kw, est = _menge(body[len(name):], voltage)
        out.append((ts, name, observed, kw, est, str(e.get("t"))[:10]))
    return sorted(out, key=lambda r: r[0])


def eingriffe_auswerten(log: Any, counts: Any, devices: Any, heute: date, voltage: float = 230.0) -> dict[str, Any]:
    """Per device: how often the guard used it first (real and observed interventions apart) and how much it brought on
    average, as far as the log texts say it (always an estimate). Plus the counts of the last 30 days."""
    names = _names(devices)
    lines = _reductions(log, names, voltage)
    stats = {n: {"name": n, "first_real": 0, "first_observed": 0, "lines_real": 0, "lines_observed": 0, "samples": 0,
                 "mean_kw": None, "estimated": False, "_sum": 0.0} for n in names}
    episodes = {False: 0, True: 0}
    last: dict[bool, float | None] = {False: None, True: None}
    for ts, name, observed, kw, est, _ in lines:
        s = stats[name]
        s["lines_observed" if observed else "lines_real"] += 1
        if last[observed] is None or ts - last[observed] > EPISODE_LUECKE_S:
            episodes[observed] += 1
            s["first_observed" if observed else "first_real"] += 1
        last[observed] = ts
        if kw is not None and kw > 0:
            s["samples"] += 1
            s["_sum"] += kw
            s["estimated"] = s["estimated"] or est
    for s in stats.values():
        s["mean_kw"] = round(s["_sum"] / s["samples"], 3) if s["samples"] >= MENGE_MIN else None
        del s["_sum"]
    real, obs = 0, 0
    first_day = heute - timedelta(days=ZAEHL_TAGE - 1)
    for d, c in (counts.items() if isinstance(counts, dict) else []):
        dd = _tag(d)
        if dd is None or not first_day <= dd <= heute or not isinstance(c, dict):
            continue
        real += int(_f(c.get("real")) or 0)
        obs += int(_f(c.get("shadow")) or 0)
    basis = "real" if episodes[False] >= EINGRIFF_MIN else "observed"
    return {"episodes_real": episodes[False], "episodes_observed": episodes[True], "basis": basis,
            "enough": max(episodes.values()) >= EINGRIFF_MIN, "min": EINGRIFF_MIN,
            "since": lines[0][5] if lines else None, "devices": list(stats.values()),
            "counts": {"real": real, "observed": obs, "days": ZAEHL_TAGE}}


# ---------------------------------------------------------------------------------------------------------------- advice

def ratschlaege(muster: dict[str, Any], eingriffe: dict[str, Any], devices: Any, predictive: bool, lang: str | None) -> list[dict[str, Any]]:
    """The suggestions, each with a title, a number, one sentence why and the setting it means (entered by the user himself).
    Not enough data or no clear finding: no advice."""
    out: list[dict[str, Any]] = []
    w = (muster or {}).get("window")
    if (muster or {}).get("enough") and w:
        out.append({
            "id": "time_pattern", "level": "suggestion", "title": text(lang, "tp_title"),
            "value": text(lang, "tp_value", n=w["n"], of=w["of"]), "unit": text(lang, "tp_unit"),
            "reason": text(lang, "tp_reason", of=w["of"], w=MUSTER_FENSTER // 7, n=w["n"], a=w["start"], b=w["end"], d=muster["days"]),
            "suggestion": text(lang, "tp_sugg_start" if predictive else "tp_sugg_pred"),
            "setting": text(lang, "tp_set_start" if predictive else "tp_set_pred"),
            "days": muster["days"], "estimated": False, "window": dict(w),
        })
    e = eingriffe or {}
    if e.get("enough"):
        basis = e.get("basis", "real")
        key = "first_observed" if basis == "observed" else "first_real"
        total = e["episodes_observed"] if basis == "observed" else e["episodes_real"]
        devs = [d for d in e.get("devices", []) if d.get(key)]
        if devs and total:
            first = max(devs, key=lambda d: (d[key], d["name"]))
            kw = first.get("mean_kw")
            out.append({
                "id": "first_device", "level": "info", "title": text(lang, "fd_title"),
                "value": text(lang, "fd_value", k=first[key], e=total), "unit": text(lang, "fd_unit"),
                "reason": text(lang, "fd_reason", name=first["name"], k=first[key], e=total, art=text(lang, basis),
                               kw=text(lang, "fd_kw", kw=_num(kw, lang, 2)) if kw is not None else ""),
                "suggestion": None, "setting": None, "days": None, "estimated": kw is not None, "basis": basis,
            })
            prio = {str(d.get("name")): _f(d.get("priority")) for d in (devices or []) if isinstance(d, dict) and d.get("name")}
            others = [d for d in e.get("devices", []) if d["name"] != first["name"] and d.get("mean_kw") is not None]
            pa = prio.get(first["name"])
            if kw is not None and pa is not None and first[key] >= PRIO_ANTEIL * total and others:
                other = max(others, key=lambda d: d["mean_kw"])
                pb = prio.get(other["name"])
                if (pb is not None and pb >= pa and other["mean_kw"] >= PRIO_FAKTOR * kw
                        and other["mean_kw"] >= kw + PRIO_PLUS_KW):
                    out.append({
                        "id": "priority", "level": "suggestion", "title": text(lang, "pr_title"),
                        "value": _num(other["mean_kw"], lang), "unit": text(lang, "pr_unit"),
                        "reason": text(lang, "pr_reason", a=first["name"], k=first[key], e=total, akw=_num(kw, lang, 2),
                                       b=other["name"], bkw=_num(other["mean_kw"], lang, 2)),
                        "suggestion": text(lang, "pr_sugg", a=first["name"], b=other["name"], pa=f"{pa:g}", pb=f"{pb:g}"),
                        "setting": text(lang, "pr_set", b=other["name"]), "days": None, "estimated": True, "basis": basis,
                    })
    return out


def status_zeilen(muster: dict[str, Any], eingriffe: dict[str, Any], lang: str | None) -> list[str]:
    """Why a part has no advice yet (shown while there is none)."""
    out = []
    if not muster.get("enough"):
        out.append(text(lang, "st_pattern", min=MUSTER_MIN, w=MUSTER_FENSTER // 7, d=muster.get("days", 0)))
    elif not muster.get("window"):
        bw = muster.get("best")
        out.append(text(lang, "st_best", a=bw["start"], b=bw["end"], n=bw["n"], of=bw["of"]) if bw else text(lang, "st_no_window"))
    if not eingriffe.get("enough"):
        out.append(text(lang, "st_iv", min=EINGRIFF_MIN, r=eingriffe.get("episodes_real", 0), o=eingriffe.get("episodes_observed", 0)))
    return out


# ---------------------------------------------------------------------------------------------------------------- limit test

def _preise(prices: Any) -> tuple[float, float, float] | None:
    try:
        low, high, thr = (_f(x) for x in prices)
    except (TypeError, ValueError):
        return None
    if low is None or high is None or thr is None or (low <= 0 and high <= 0):
        return None
    return low, high, thr


def grenze_testen(day_peaks: Any, test_kw: Any, limit_kw: Any, heute: date, months: Any = None, prices: Any = None) -> dict[str, Any]:
    """What-if for the limit X: on how many of the last 56 days the peak was above X (against the set limit), and the demand
    charge of the last 12 months if the month peak had been at most X, with the formula of the guard (pricing.monthly_cost). The
    peak a month needed is the larger of the measured one and the guard's own estimate without it (`ug`, like the cost
    sensors). Counted with the peaks so far: whether the guard could hold X, and with how many interventions, is not worked
    out. A broken X counts as the set limit."""
    limit = _kw(limit_kw)
    limit = limit if limit else None
    x = _kw(test_kw)
    x = x if x else limit
    rows = sorted(_peaks(day_peaks, heute - timedelta(days=GRENZE_FENSTER - 1), heute))
    res: dict[str, Any] = {"test_kw": x, "limit_kw": limit, "days": len(rows), "window_days": GRENZE_FENSTER,
                           "min_days": GRENZE_MIN, "enough": len(rows) >= GRENZE_MIN and x is not None,
                           "over_test": None, "over_limit": None, "series": [[d.isoformat(), round(kw, 2)] for d, kw, _ in rows],
                           "months": [], "cost": None}
    if not res["enough"]:
        return res
    res["over_test"] = sum(1 for _, kw, _ in rows if kw > x)
    res["over_limit"] = sum(1 for _, kw, _ in rows if kw > limit) if limit is not None else None
    first = date(heute.year - (1 if heute.month < MONATE else 0), (heute.month - MONATE) % 12 + 1, 1)
    need: dict[str, float] = {}
    if isinstance(months, dict) and months:
        for m, v in months.items():
            if isinstance(v, dict) and len(str(m)) == 7 and _tag(f"{m}-01") and first <= _tag(f"{m}-01") <= heute:
                p = max(_kw(v.get("kw")) or 0.0, _kw(v.get("ug")) or 0.0)
                if p > 0:
                    need[str(m)] = p
    else:
        for d, kw, _ in _peaks(day_peaks, first, heute):
            m = d.strftime("%Y-%m")
            need[m] = max(need.get(m, 0.0), kw)
    p = _preise(prices)
    sums = {"test": 0.0, "limit": 0.0, "actual": 0.0}
    for m in sorted(need):
        row: dict[str, Any] = {"month": m, "peak_kw": round(need[m], 2)}
        if p is not None:
            c_t, c_a = monthly_cost(min(need[m], x), *p), monthly_cost(need[m], *p)
            c_l = monthly_cost(min(need[m], limit), *p) if limit is not None else c_a
            row.update(cost_test=round(c_t, 2), cost_limit=round(c_l, 2))
            sums["test"] += c_t
            sums["limit"] += c_l
            sums["actual"] += c_a
        res["months"].append(row)
    if p is not None and need:
        diff = sums["test"] - sums["limit"]
        res["cost"] = {"test": round(sums["test"], 2), "limit": round(sums["limit"], 2), "difference": round(diff, 2),
                       "months": len(need), "per_year": round(diff / len(need) * 12, 2) if len(need) >= JAHR_AB_MONATEN else None}
    return res


# ---------------------------------------------------------------------------------------------------------------- one day

def _label(d: date, kw: float, lang: str | None, details: bool = True) -> str:
    s = (f"{d:%d.%m.%Y} · {_num(kw, lang)} kW" if _lang(lang) == "de" else f"{d.isoformat()} · {_num(kw, lang)} kW")
    return s if details else f"{s} · {text(lang, 'peak_only')}"


def _option(d: date, kw: float, at: Any, lang: str | None, extra: Any) -> dict[str, Any]:
    details = _slot(at) is not None or d.isoformat() in (extra or ())
    return {"date": d.isoformat(), "kw": round(kw, 2), "label": _label(d, kw, lang, details), "details": details}


def tage_auswahl(day_peaks: Any, heute: date, lang: str | None = "de", n: int = TAG_ANZAHL,
                 with_data: Any = None) -> list[dict[str, Any]]:
    """The highest days of the last 90 days (at most 10), highest first, each with a label for the selection. `details`: the
    guard has more of that day than its peak (the time of the peak, or a day in `with_data`: quarter hours, counts, log lines,
    forecast log); a day without (from the history import) says "peak only" in its label and stays choosable."""
    rows = sorted(_peaks(day_peaks, heute - timedelta(days=TAG_FENSTER - 1), heute), key=lambda r: (-r[1], r[0]))[:n]
    return [_option(d, kw, at, lang, with_data) for d, kw, at in rows]


def _tage_mit_daten(quarters: Any, log: Any, counts: Any) -> set[str]:
    """The days of which the guard keeps more than the peak: quarter hours, counts of interventions or lines of the log."""
    out = {str(d) for d, c in (counts.items() if isinstance(counts, dict) else []) if isinstance(c, dict)}
    for r in quarters or []:
        try:
            out.add(str(r[0])[:10])
        except (TypeError, IndexError, KeyError):
            continue
    for e in log or []:
        if isinstance(e, dict) and e.get("t"):
            out.add(str(e["t"])[:10])
    return out


def _und(parts: list[str], lang: str | None) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + f" {text(lang, 'and')} " + parts[-1]


def tag_detail(day: Any, day_peaks: Any, quarters: Any, log: Any, protokoll_rows: Any, limit_kw: Any, lang: str | None = "de",
               names: list[str] | None = None, voltage: float = 230.0, counts: Any = None) -> dict[str, Any]:
    """What is stored about one day: its peak and time, its quarter hours (the guard keeps 120 days), the lines of the log of that
    day and the forecast log (since 0.15.1). The interventions of the day come from the counts (kept 40 days), else from the log.
    What is missing is named in `missing` in one sentence (only the peak known: that sentence; else the parts that are not
    stored). `details`: more than the peak is stored; without, the interventions are unknown (None, not 0). A repeated hour at
    the change of the clock: per quarter hour the higher value."""
    dd = _tag(day)
    info = day_peaks.get(str(day)) if isinstance(day_peaks, dict) and dd else None
    info = info if isinstance(info, dict) else {}
    kw, slot = _kw(info.get("kw")), _slot(info.get("at"))
    res: dict[str, Any] = {"date": dd.isoformat() if dd else None, "known": kw is not None, "peak_kw": kw,
                           "at": _hhmm(slot) if slot is not None else None, "limit_kw": _kw(limit_kw), "quarters": [],
                           "quarters_stored": False, "log": [], "interventions": {"real": 0, "observed": 0},
                           "protocol": {"stored": False, "rows": 0, "flagged": 0, "peak": None}, "missing": [], "details": False}
    if dd is None:
        res["missing"].append(text(lang, "day_unknown"))
        return res
    per: dict[int, float] = {}
    for r in quarters or []:
        try:
            stamp, v = str(r[0]), _kw(r[1])
        except (TypeError, IndexError, KeyError):
            continue
        s = _slot(stamp[11:16]) if stamp[:10] == res["date"] and len(stamp) >= 16 else None
        if s is not None and v is not None:
            per[s] = max(per.get(s, 0.0), v)
    res["quarters"] = [[_hhmm(s), round(v, 3)] for s, v in sorted(per.items())]
    res["quarters_stored"] = bool(per)
    for e in log or []:
        if isinstance(e, dict) and str(e.get("t") or "").startswith(res["date"]) and isinstance(e.get("text"), str):
            if len(res["log"]) < TAG_LOG:
                res["log"].append([str(e["t"])[11:16], e["text"], bool(e.get("shadow"))])
    c = counts.get(res["date"]) if isinstance(counts, dict) else None
    if isinstance(c, dict):
        res["interventions"] = {"real": int(_f(c.get("real")) or 0), "observed": int(_f(c.get("shadow")) or 0)}
    else:
        for _, _, observed, _, _, d in _reductions(log, names if names is not None else _all_names(log), voltage):
            if d == res["date"]:
                res["interventions"]["observed" if observed else "real"] += 1
    rows = [r for r in (protokoll_rows or []) if isinstance(r, dict) and isinstance(r.get("slot"), int)]
    if rows:
        flagged = sum(1 for r in rows if int(_f(r.get("flags")) or 0) & 1)
        at_peak = [r for r in rows if r["slot"] == slot] if slot is not None else []
        peak = max(at_peak, key=lambda r: _f(r.get("ende")) or 0.0) if at_peak else None
        res["protocol"] = {"stored": True, "rows": len(rows), "flagged": flagged,
                           "peak": {k: peak.get(k) for k in ("zeit", "m1", "m3", "m5", "m10", "typ", "hoch", "ende")} if peak else None}
    # one sentence for the situation (field 28.11.2026: four hints for an imported day were not understood)
    counted = isinstance(c, dict)
    res["details"] = bool(slot is not None or res["quarters_stored"] or res["log"] or counted or res["protocol"]["stored"])
    if kw is None:
        res["missing"].append(text(lang, "day_unknown"))
    if not res["details"]:
        res["interventions"] = {"real": None, "observed": None}        # unknown, not 0
        if kw is not None:
            res["missing"].append(text(lang, "day_peak_only"))
        return res
    parts = []
    if kw is not None and slot is None:
        parts.append(text(lang, "day_no_time"))
    if not res["quarters_stored"]:
        parts.append(text(lang, "day_no_quarters"))
    if not res["log"] and (res["interventions"]["real"] or res["interventions"]["observed"]):
        parts.append(text(lang, "day_no_log"))            # a day without interventions has no line: nothing is missing then
    if not res["protocol"]["stored"]:
        parts.append(text(lang, "day_no_protocol"))
    if parts:
        res["missing"].append(text(lang, "day_missing", parts=_und(parts, lang)))
    return res


def _all_names(log: Any) -> list[str]:
    """Without the device list: the first word of every reduction line counts as the device (only for counting a day)."""
    out = set()
    for e in log or []:
        if isinstance(e, dict) and isinstance(e.get("text"), str) and _REDUCTION.search(e["text"]):
            body = _AHEAD.sub("", e["text"])
            for p in _WATCH:
                if body.startswith(p):
                    body = body[len(p):]
            if body.split():
                out.add(body.split()[0].rstrip(":"))
    return sorted(out, key=len, reverse=True)


# ---------------------------------------------------------------------------------------------------------------- fleet

def flotten_vergleich(shared: bool, your_peak_kw: Any, data: Any = None) -> dict[str, Any]:
    """The fleet comparison: only for those who share anonymous data. Stage 1 has no fleet values (the service has none yet):
    the structure is there, the values are None, the card says the comparison follows. Later only `data` is needed (median and
    quartiles of the month peak of similar households, from at least 10)."""
    d = data if isinstance(data, dict) and shared else {}
    households = int(_f(d.get("households")) or 0) if d else None
    median = _kw(d.get("median_kw"))
    available = bool(shared and median is not None and (households or 0) >= FLOTTE_MIN)
    return {"shared": bool(shared), "available": available, "your_peak_kw": _kw(your_peak_kw),
            "median_kw": median if available else None, "p25_kw": _kw(d.get("p25_kw")) if available else None,
            "p75_kw": _kw(d.get("p75_kw")) if available else None, "households": households if available else None,
            "min_households": FLOTTE_MIN}


# ---------------------------------------------------------------------------------------------------------------- together

def berater(day_peaks: Any, log: Any, counts: Any, devices: Any, heute: date, limit_kw: Any = None, test_kw: Any = None,
            day: Any = None, lang: str | None = "de", shared: bool = False, month_peak_kw: Any = None, months: Any = None,
            prices: Any = None, quarters: Any = None, protokoll_rows: Callable[[str], Any] | None = None,
            predictive: bool = False, voltage: float = 230.0, fleet: Any = None) -> dict[str, Any]:
    """Everything the sensor *Advisor* shows. `day`: the chosen day ('YYYY-MM-DD'); None or a day without a stored peak: the
    highest. `protokoll_rows(day)` gives the rows of the forecast log of a day. Reads only; the inputs stay as they were."""
    muster = zeit_muster(day_peaks, heute)
    eingriffe = eingriffe_auswerten(log, counts, devices, heute, voltage)
    advice = ratschlaege(muster, eingriffe, devices, predictive, lang)
    with_data = _tage_mit_daten(quarters, log, counts)
    if protokoll_rows:
        for o in tage_auswahl(day_peaks, heute, lang, with_data=with_data):
            if not o["details"]:
                try:
                    if protokoll_rows(o["date"]):
                        with_data.add(o["date"])
                except Exception:  # noqa: BLE001 - the local log must never break the advisor
                    pass
    days = tage_auswahl(day_peaks, heute, lang, with_data=with_data)
    # a valid chosen day stays; else the highest day with data (field 28.11.2026: not an imported day), else the highest
    chosen = str(day) if day and isinstance(day_peaks, dict) and isinstance(day_peaks.get(str(day)), dict) \
        and _kw(day_peaks[str(day)].get("kw")) is not None else \
        next((o["date"] for o in days if o["details"]), days[0]["date"] if days else None)
    if chosen and chosen not in [o["date"] for o in days]:
        dd = _tag(chosen)
        if dd is not None:
            days.append(_option(dd, _kw(day_peaks[chosen].get("kw")), day_peaks[chosen].get("at"), lang, with_data))
    detail = None
    if chosen:
        try:
            rows = protokoll_rows(chosen) if protokoll_rows else None
        except Exception:  # noqa: BLE001 - the local log must never break the advisor
            rows = None
        detail = tag_detail(chosen, day_peaks, quarters, log, rows, limit_kw, lang, _names(devices) or None, voltage, counts)
    return {"advice": advice, "pattern": muster, "interventions": eingriffe,
            "limit_test": grenze_testen(day_peaks, test_kw, limit_kw, heute, months, prices), "days": days, "day": detail,
            "fleet": flotten_vergleich(shared, month_peak_kw, fleet), "status": status_zeilen(muster, eingriffe, lang)}


def wochen_zeile(advice: Any, lang: str | None) -> str | None:
    """One line for the weekly report: the most important advice (a suggestion before a mere finding), else None."""
    items = [a for a in (advice or []) if isinstance(a, dict) and a.get("title")]
    if not items:
        return None
    best = next((a for a in items if a.get("level") == "suggestion"), items[0])
    return text(lang, "week", title=best["title"], reason=best.get("reason") or "")
