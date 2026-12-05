"""The graphics of the dashboard (pure Python, no Home Assistant imports), drawn at the sensors with the shared building blocks.

Each function gets the numbers a sensor already has and returns `(svg, alt)`: a whole image 400 px wide (no text below 13 px,
colours of docs/DESIGN_DASHBOARD.md in the Plugwhen repository, accent petrol) and a text with the numbers for a screen reader. Without data
it returns `(None, None)`: the card then says "still learning" or stays away. Display only: nothing here decides or switches.

* `jetzt`: the forecast of the running quarter hour against the target and the limit (status by colour and sign).
* `viertelstunden`: the finished quarter hours of today with four tiles above.
* `prognose`: the next 24 hours (typical, highest, the part above the target red).
* `tagesspitzen`: the highest quarter hour per day of the last six weeks.
* `profil`: the usual week as two heat maps (typical, highest values).
* `monate`: the peak per month, the estimate without the guard as an outline.
* `eingriffe`: the latest interventions of today as a timeline (an observed one with a dashed mark, from the `shadow` mark).
* `wetter`: the weather correction: learned days as a bar to 14, the learned slopes as tiles.
* `geraete`: the device check, one row per device with its status sign and what is still learned as a bar.
* `wochenbericht`: the last weekly report as tiles (peak, days above the limit, interventions).
* advisor (berater.py): `spitzen_uhr` (the highest days on a 24-hour clock), `grenze_test` (what-if for a limit),
  `tag_im_detail` (the chosen day), `ratschlaege` (one tile per advice) and `flotte` (the fleet comparison, only when sharing).
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any

try:  # inside Home Assistant the module lives in a package, the tests import it flat
    from . import ui_bausteine as ui
    from .berater import erklaerung as berklaerung, text as btext
    from .messages import OBSERVED_PREFIXES
except ImportError:  # pragma: no cover
    import ui_bausteine as ui
    from berater import erklaerung as berklaerung, text as btext
    from messages import OBSERVED_PREFIXES

W = ui.BREITE
L = 30                     # room for the values on the left
R = W - 4                  # right edge of a plot
HELL = ui.AKZENT + "59"    # the accent with 35 % (#rrggbbaa): the highest expected value

T = {
    "de": dict(
        wd=["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"],
        mon=["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"],
        now_title="Diese Viertelstunde", target="Ziel {v} kW", limit="Grenze {v} kW",
        now_ok="im Rahmen", now_close="knapp: über dem Ziel", now_over="über der Grenze",
        now_alt="Prognose dieser Viertelstunde {f} kW, {z}, {g}: {s}",
        peak_today="Spitze heute", peak_month="Spitze im Monat", iv_today="Eingriffe heute",
        quarter="Viertelstunde", over_n="über der Grenze ({n})",
        q_alt="Viertelstunden von heute: {n} fertig, höchste {m} kW um {at}, {o} über der Grenze{g}",
        q_over_1="1 Viertelstunde", q_over_n="{n} Viertelstunden",
        typical="typisch", highest="höchstens",
        f_alt="Prognose 24 Stunden: höchstens {m} kW um {h} Uhr{z}, {n} über dem Ziel",
        f_h_1="1 Stunde", f_h_n="{n} Stunden",
        d_high="höchste ¼ h", d_over="über der Grenze", days="Tage", day_peak="Tagesspitze",
        d_alt="Höchste Viertelstunde je Tag, letzte 6 Wochen: höchstens {m} kW am {d}, {n} Tage über der Grenze{g}",
        p_typ="Typisch", p_high="Höchste Werte", p_low="wenig", p_much="viel", p_over="über dem Ziel",
        p_alt="Wochenprofil: {parts}{z}", p_alt_t="typisch bis {t} kW", p_alt_h="höchste Werte bis {h} kW ({d} {hh} Uhr)",
        hour="Uhr", m_peak="Spitze", m_without="ohne Wächter (Schätzung)", m_alt="Spitze je Monat: {list}{g}",

        iv_title="Letzte Eingriffe heute", iv_obs="beobachtet", iv_real="geschaltet", iv_note="Hinweis",
        w_learn="Wetterkorrektur lernt", w_from="gelernt aus {a} Tagen mit Temperatur", w_on_title="Wetterkorrektur wirkt", w_days="{a} von {b} Tagen mit Temperatur",
        w_heat="Heizen", w_cool="Kühlen", w_fit="Güte", w_out="außen", w_wait="wirkt ab 14 Tagen",
        w_alt="Wetterkorrektur: {d} von 14 Tagen gelernt{rest}",
        w_flat_title="Wetterkorrektur: nichts zu korrigieren", w_flat="{a} Tage gelernt, kein Einfluss der Temperatur erkennbar",
        w_flat_alt="Wetterkorrektur: {d} Tage gelernt, keine Abhängigkeit von der Temperatur erkennbar, keine Korrektur nötig",
        w_wx_title="Wetterkorrektur: wartet auf Temperatur", w_wx="{a} Tage gelernt, gerade keine Temperatur für die nächsten Stunden",
        w_wx_alt="Wetterkorrektur: {d} Tage gelernt, wartet auf die Temperatur, wirkt wieder, sobald eine kommt",
        c_ok="alles gut", c_learn="lernt noch", c_none="kein Check", c_pend="wird geprüft", c_pend_why="Die erste Prüfung läuft noch, das dauert bis zu einer Stunde.", c_warn="Warnung", c_hint="Hinweis",
        c_of="{a} von {b} {what}", c_alt="Geräte-Check: {list}",
        c_unsteady="Leistung zu unterschiedlich (wechselnde Geräte an dieser Steckdose).",
        c_tip="Ein Gerät je Steckdose gibt einen Check.", c_none_why="Zu unterschiedlich oder nichts zu prüfen.",
        c_fail_why="Der Check-Dienst war gerade nicht erreichbar. Der Wächter versucht es in einigen Stunden wieder.",
        h_ok="Alles gut", h_warn_1="{n} Warnung", h_warn_n="{n} Warnungen", h_hint_1="{n} Hinweis", h_hint_n="{n} Hinweise",
        h_checked_1="{n} Gerät geprüft", h_checked_n="{n} Geräte geprüft", h_nothing="Kein Gerät geprüft",
        h_learn_1="{n} Gerät lernt noch", h_learn_n="{n} Geräte lernen noch", h_more="+{n} weitere",
        c_charges="gemessenen Ladungen", c_swings="Ladehüben ab 40 %", c_runs="Läufen ab 10 Minuten",
        c_heat="Heiztagen unter 15 °C", c_days="Tagen mit Verbrauch",
        k_name="Autoakku", k_ok="{pct} % vom Ausgangswert", k_learn="lernt noch, {n} von {b}",
        k_note="Schätzung, jahreszeitabhängig.", k_learn_note="Zählt Ladungen ab 40 Prozentpunkten (Werte von Plugwhen).",
        k_hint_note="Dein Autoakku nimmt seit Längerem deutlich weniger auf als am Anfang.",
        r_peak="höchste ¼ h", r_over="über der Grenze", r_iv="Eingriffe", r_days="Tage",
        r_alt="Wochenbericht {w}: höchste Viertelstunde {p} kW, {o} Tage über der Grenze, {i} Eingriffe",
    ),
    "en": dict(
        wd=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        mon=["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        now_title="This quarter hour", target="target {v} kW", limit="limit {v} kW",
        now_ok="within the limit", now_close="close: above the target", now_over="above the limit",
        now_alt="Forecast of this quarter hour {f} kW, {z}, {g}: {s}",
        peak_today="Peak today", peak_month="Peak this month", iv_today="Actions today",
        quarter="quarter hour", over_n="above the limit ({n})",
        q_alt="Quarter hours of today: {n} finished, highest {m} kW at {at}, {o} above the limit{g}",
        q_over_1="1 quarter hour", q_over_n="{n} quarter hours",
        typical="typical", highest="highest",
        f_alt="Forecast 24 hours: up to {m} kW at {h}:00{z}, {n} above the target",
        f_h_1="1 hour", f_h_n="{n} hours",
        d_high="highest ¼ h", d_over="above the limit", days="days", day_peak="daily peak",
        d_alt="Highest quarter hour per day, last 6 weeks: up to {m} kW on {d}, {n} days above the limit{g}",
        p_typ="Typical", p_high="Highest values", p_low="low", p_much="high", p_over="above the target",
        p_alt="Weekly profile: {parts}{z}", p_alt_t="typically up to {t} kW", p_alt_h="highest values up to {h} kW ({d} {hh}:00)",
        hour="h", m_peak="peak", m_without="without the guard (estimate)", m_alt="Peak per month: {list}{g}",

        iv_title="Latest interventions today", iv_obs="observed", iv_real="switched", iv_note="Notice",
        w_learn="Weather correction learns", w_from="learned from {a} days with temperature", w_on_title="Weather correction works", w_days="{a} of {b} days with temperature",
        w_heat="Heating", w_cool="Cooling", w_fit="Fit", w_out="outdoor", w_wait="works from 14 days",
        w_alt="Weather correction: {d} of 14 days learned{rest}",
        w_flat_title="Weather correction: nothing to correct", w_flat="{a} days learned, no effect of the temperature found",
        w_flat_alt="Weather correction: {d} days learned, no dependence on the temperature found, no correction needed",
        w_wx_title="Weather correction: waiting for temperature", w_wx="{a} days learned, no temperature for the next hours right now",
        w_wx_alt="Weather correction: {d} days learned, waiting for the temperature, works again as soon as one comes in",
        c_ok="all fine", c_learn="still learning", c_none="no check", c_pend="checking", c_pend_why="The first check is still running, this can take up to an hour.", c_warn="warning", c_hint="note",
        c_of="{a} of {b} {what}", c_alt="Device check: {list}",
        c_unsteady="Power too uneven (changing devices on this socket).",
        c_tip="One device per socket gives a check.", c_none_why="Too varied or nothing to check.",
        c_fail_why="The check service was not reachable just now. The guard tries again in a few hours.",
        h_ok="All fine", h_warn_1="{n} warning", h_warn_n="{n} warnings", h_hint_1="{n} note", h_hint_n="{n} notes",
        h_checked_1="{n} device checked", h_checked_n="{n} devices checked", h_nothing="No device checked",
        h_learn_1="{n} device still learning", h_learn_n="{n} devices still learning", h_more="+{n} more",
        c_charges="measured charges", c_swings="charge swings of 40 %+", c_runs="runs of 10 min+",
        c_heat="heating days below 15 °C", c_days="days with use",
        k_name="Car battery", k_ok="{pct} % of its start value", k_learn="still learning, {n} of {b}",
        k_note="Estimate, depends on the season.", k_learn_note="Counts charges of 40 percentage points or more (values from Plugwhen).",
        k_hint_note="Your car battery has taken clearly less than at the start for a while.",
        r_peak="highest ¼ h", r_over="above the limit", r_iv="interventions", r_days="days",
        r_alt="Weekly report {w}: highest quarter hour {p} kW, {o} days above the limit, {i} interventions",
    ),
}


def _t(lang: str | None) -> dict[str, Any]:
    return T["de" if (lang or "").lower().startswith("de") else "en"]


def _de(t: dict[str, Any]) -> bool:
    return t["wd"][0] == "Mo"


def _n(x: float | None, t: dict[str, Any], nd: int = 1) -> str:
    """A number for a text: one decimal, a decimal comma in German."""
    s = f"{float(x or 0):.{nd}f}"
    return s.replace(".", ",") if _de(t) else s


def _f(v: Any) -> float | None:
    """A float or None (a broken value never raises)."""
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x and abs(x) != float("inf") else None


def _dashed(x0: float, x1: float, y: float) -> str:
    """The limit or the target across a plot: dashed, in the strong text colour (not red: red is for 'above the limit')."""
    return (f"<line x1='{x0:.1f}' y1='{y:.1f}' x2='{x1:.1f}' y2='{y:.1f}' stroke='{ui.TEXT_STARK}' stroke-width='1.5' "
            f"stroke-dasharray='3 2'/>")


def _scale(top: float, ph: float, vmax: float, t: dict[str, Any]) -> str:
    """Two faint grid lines (half and full) with their values on the left (below 5 kW with one decimal: 1 and 1 read alike)."""
    out = []
    for k in (0.5, 1.0):
        y = top + ph - ph * k
        out.append(f"<line x1='{L}' y1='{y:.1f}' x2='{R}' y2='{y:.1f}' stroke='{ui.FLAECHE}' stroke-opacity='0.25'/>")
        out.append(ui.text(L - 4, y + 4, _n(vmax * k, t) if vmax < 5 else f"{vmax * k:.0f}", "end"))
    out.append(f"<line x1='{L}' y1='{top + ph:.1f}' x2='{R}' y2='{top + ph:.1f}' stroke='{ui.FLAECHE}' stroke-opacity='0.45'/>")
    return "".join(out)


def _vmax(values: list[float], *refs: float | None) -> float:
    m = max([v for v in values if v is not None] + [0.0])
    r = max([x for x in refs if x is not None] + [0.0])
    return max(m * 1.1, r * 1.15, 1.0)


def _legend_y(y: float, entries: list[tuple[str, str, str]]) -> tuple[str, float]:
    """The legend at `y` and the height it takes (one or two lines)."""
    return ui.legende(4, y, entries), y + (22 if ui.legende_zeilen(4, entries) > 1 else 0)


# ---------------------------------------------------------------------------------------------------------- this quarter hour

def jetzt(prognose_kw: Any, ziel_kw: Any, grenze_kw: Any, lang: str | None) -> tuple[str | None, str | None]:
    """The forecast of the running quarter hour as the main number and a bar with the target (triangle) and the limit (dashed)."""
    t = _t(lang)
    f, z, g = _f(prognose_kw), _f(ziel_kw), _f(grenze_kw)
    if f is None:
        return None, None
    f = max(0.0, f)
    if g is not None and f > g:
        farbe, status = ui.FEHLER, t["now_over"]
    elif z is not None and f > z:
        farbe, status = ui.WARNUNG, t["now_close"]
    else:
        farbe, status = ui.OK, t["now_ok"]
    zeichen = ui.STATUS_ZEICHEN[farbe]
    vmax = _vmax([f], z, g)
    zahl = f"{_n(f, t)} kW"
    body = [ui.text(4, 22, t["now_title"], weight="700", size=ui.S_TITEL, fill=ui.TEXT_STARK),
            ui.text(R, 40, zahl, "end", weight="700", size=30, fill=ui.TEXT_STARK)]
    # the line below the title: what the triangle and the dashed line mean, with their values
    x = 4.0
    if z is not None:
        body.append(f"<path d='M{x:.1f} 37 L{x + 12:.1f} 37 L{x + 6:.1f} 45 Z' fill='{ui.TEXT_STARK}'/>")
        lab = t["target"].format(v=_n(z, t))
        body.append(ui.text(x + 16, 47, lab))
        x += 16 + ui.breite_von(lab, ui.MIN_SCHRIFT) + 12
    if g is not None:
        body.append(f"<line x1='{x + 5:.1f}' y1='35' x2='{x + 5:.1f}' y2='49' stroke='{ui.TEXT_STARK}' stroke-width='1.5' "
                    f"stroke-dasharray='3 2'/>")
        body.append(ui.text(x + 14, 47, ui.fit(t["limit"].format(v=_n(g, t)), ui.MIN_SCHRIFT, R - 130 - x)))
    y = 72.0
    body.append(ui.fortschritt(4, y, R - 4, [(f, farbe)], ziel=z, maximum=vmax, h=18))
    if g is not None:
        xg = 4 + (R - 4) * min(g, vmax) / vmax
        body.append(f"<line x1='{xg:.1f}' y1='{y - 6:.1f}' x2='{xg:.1f}' y2='{y + 24:.1f}' stroke='{ui.TEXT_STARK}' "
                    f"stroke-width='1.5' stroke-dasharray='3 2'/>")
    # the status in words with its sign (never by colour alone)
    body.append(ui.satter_kreis(14, y + 40, 10, farbe, zeichen)
                or f"<circle cx='14' cy='{y + 40:.1f}' r='10' fill='{farbe}' fill-opacity='0.85'/>"
                + ui.text(14, y + 44.5, zeichen, "middle", fill="#fafafa", weight="700"))
    body.append(ui.text(32, y + 45, status, size=ui.S_TEXT, weight="700", fill=ui.TEXT_STARK))
    parts = [p for p in (t["target"].format(v=_n(z, t)) if z is not None else "",
                         t["limit"].format(v=_n(g, t)) if g is not None else "") if p]
    alt = t["now_alt"].format(f=_n(f, t), z=parts[0] if parts else "", g=parts[1] if len(parts) > 1 else "",
                              s=f"{zeichen} {status}").replace(", , ", ", ").replace(", :", ":")
    return ui.svg(y + 58, alt, "".join(body)), alt


# ------------------------------------------------------------------------------------------------------------- today's quarters

def _slot(hhmm: Any) -> int | None:
    try:
        h, m = int(str(hhmm)[0:2]), int(str(hhmm)[3:5])
    except (TypeError, ValueError):
        return None
    return h * 4 + m // 15 if 0 <= h < 24 and 0 <= m < 60 else None


def viertelstunden(quarters: Any, grenze_kw: Any, lang: str | None, spitze_heute: Any = None, spitze_monat: Any = None,
                   eingriffe: Any = None) -> tuple[str | None, str | None]:
    """The finished quarter hours of today (0-24 h) with three tiles above (four were cut on a phone: a label needs about
    110 px at 13 px). No finished quarter hour yet: no graphic."""
    t = _t(lang)
    g = _f(grenze_kw)
    rows = []
    for q in quarters or []:
        try:
            s, v = _slot(q[0]), _f(q[1])
        except (TypeError, IndexError):
            continue
        if s is not None and v is not None:
            rows.append((s, max(0.0, v), str(q[0])[:5]))
    if not rows:
        return None, None
    tiles = [(_n(_f(spitze_heute), t) if _f(spitze_heute) is not None else None, "kW", t["peak_today"]),
             (_n(_f(spitze_monat), t) if _f(spitze_monat) is not None else None, "kW", t["peak_month"]),
             (str(int(_f(eingriffe))) if _f(eingriffe) is not None else None, "", t["iv_today"])]
    body = [ui.kacheln(4, tiles)]
    top = 86.0 if body[0] else 16.0
    ph = 110.0
    vmax = _vmax([v for _, v, _ in rows], g)
    body.append(_scale(top, ph, vmax, t))
    bw = (R - L) / 96
    over = 0
    runs: list[list[tuple[int, float]]] = []     # red quarter hours one after the other: one cross above each run
    for s, v, _ in rows:
        hh = max(2.0, v / vmax * ph)
        c = ui.FEHLER if g is not None and v > g else ui.AKZENT
        over += c == ui.FEHLER
        body.append(f"<rect x='{L + s * bw:.1f}' y='{top + ph - hh:.1f}' width='{bw - 0.6:.2f}' height='{hh:.1f}' rx='1' fill='{c}'/>")
        if c == ui.FEHLER:
            if runs and runs[-1][-1][0] == s - 1:
                runs[-1].append((s, hh))
            else:
                runs.append([(s, hh)])
    for run in runs:
        cx = L + (run[0][0] + run[-1][0] + 1) / 2 * bw
        body.append(ui.text(cx, top + ph - max(h for _, h in run) - 4, "✕", "middle", fill=ui.FEHLER, weight="700"))
    if g is not None:
        body.append(_dashed(L, R, top + ph - g / vmax * ph))
    for h in (0, 6, 12, 18, 24):
        body.append(ui.text(L + h * 4 * bw, top + ph + 18, str(h), "end" if h == 24 else ("start" if h == 0 else "middle")))
    leg = [("quadrat", ui.AKZENT, t["quarter"])]
    if over:
        leg.append(("quadrat", ui.FEHLER, "✕ " + t["over_n"].format(n=over)))
    if g is not None:
        leg.append(("strich", ui.TEXT_STARK, t["limit"].format(v=_n(g, t))))
    lg, yl = _legend_y(top + ph + 44, leg)
    body.append(lg)
    best = max(rows, key=lambda r: r[1])
    alt = t["q_alt"].format(n=len(rows), m=_n(best[1], t), at=best[2],
                            o=t["q_over_1"] if over == 1 else t["q_over_n"].format(n=over),
                            g=f" ({t['limit'].format(v=_n(g, t))})" if g is not None else "")
    return ui.svg(yl + 10, alt, "".join(body)), alt


# --------------------------------------------------------------------------------------------------------------- next 24 hours

def prognose(hours: Any, ziel_kw: Any, lang: str | None) -> tuple[str | None, str | None]:
    """The next 24 hours: per hour the typical import (solid) and the highest expected value (light); above the target red."""
    t = _t(lang)
    z = _f(ziel_kw)
    z = z if z and z > 0 else None      # a target of 0 or below is no target (and would give a rectangle of negative height)
    rows = []
    for h in (hours or [])[:24]:
        if not isinstance(h, dict):
            continue
        hi, ty = _f(h.get("high")), _f(h.get("typical"))
        hour = str(h.get("t") or "")[11:13]
        if hi is None and ty is None:
            continue
        rows.append((hour if hour.isdigit() else "", max(0.0, hi or 0.0), max(0.0, ty or 0.0)))
    if not rows:
        return None, None
    top, ph = 12.0, 130.0
    vmax = _vmax([max(a, b) for _, a, b in rows], z)
    body = [_scale(top, ph, vmax, t)]
    bw = (R - L) / 24
    over = 0

    def column(x: float, v: float, below: str, above: str) -> None:
        if v <= 0:
            return
        y0 = top + ph
        cut = v if z is None else min(v, z)
        hb = cut / vmax * ph
        body.append(f"<rect x='{x:.1f}' y='{y0 - hb:.1f}' width='{bw - 3:.1f}' height='{hb:.1f}' rx='2' fill='{below}'/>")
        if z is not None and v > z:
            ha = (v - z) / vmax * ph
            body.append(f"<rect x='{x:.1f}' y='{y0 - hb - ha:.1f}' width='{bw - 3:.1f}' height='{ha:.1f}' rx='2' fill='{above}'/>")

    for i, (hour, hi, ty) in enumerate(rows):
        x = L + i * bw + 1.5
        column(x, hi, HELL, ui.FEHLER + "73")
        column(x, ty, ui.AKZENT, ui.FEHLER)
        if z is not None and hi > z:
            over += 1
            body.append(ui.text(x + (bw - 3) / 2, top + ph - max(hi, ty) / vmax * ph - 4, "✕", "middle", fill=ui.FEHLER,
                                weight="700"))
        if hour and int(hour) % 3 == 0:
            body.append(ui.text(x + (bw - 3) / 2, top + ph + 18, hour, "middle"))
    if z is not None:
        body.append(_dashed(L, R, top + ph - z / vmax * ph))
    leg = [("quadrat", ui.AKZENT, t["typical"]), ("quadrat", HELL, t["highest"])]
    if over:
        leg.append(("quadrat", ui.FEHLER, "✕ " + t["p_over"]))
    if z is not None:
        leg.append(("strich", ui.TEXT_STARK, t["target"].format(v=_n(z, t))))
    lg, yl = _legend_y(top + ph + 44, leg)
    body.append(lg)
    best = max(rows, key=lambda r: r[1])
    alt = t["f_alt"].format(m=_n(best[1], t), h=best[0] or "–", z=f", {t['target'].format(v=_n(z, t))}" if z is not None else "",
                            n=t["f_h_1"] if over == 1 else t["f_h_n"].format(n=over))
    return ui.svg(yl + 10, alt, "".join(body)), alt


# ---------------------------------------------------------------------------------------------------------------- daily peaks

def tagesspitzen(peaks_by_day: Any, grenze_kw: Any, heute: date, lang: str | None, tage: int = 42) -> tuple[str | None, str | None]:
    """The highest quarter hour per day of the last `tage` days; above the limit red with a cross, the Mondays labelled."""
    t = _t(lang)
    g = _f(grenze_kw)
    peaks = peaks_by_day if isinstance(peaks_by_day, dict) else {}
    days = [heute - timedelta(days=tage - 1 - i) for i in range(tage)]
    vals = [_f(peaks.get(d.isoformat())) for d in days]
    have = [(d, v) for d, v in zip(days, vals) if v is not None]
    if not have:
        return None, None
    over = sum(1 for _, v in have if g is not None and v > g)
    best = max(have, key=lambda x: x[1])
    fmt = "%d.%m." if _de(t) else "%m/%d"
    tiles = [(_n(best[1], t), "kW", f"{t['d_high']} ({best[0].strftime(fmt)})"),
             (str(over) if g is not None else None, t["days"], t["d_over"])]
    body = [ui.kacheln(4, tiles)]
    top, ph = 96.0, 110.0
    vmax = _vmax([v for _, v in have], g)
    body.append(_scale(top, ph, vmax, t))
    bw = (R - L) / tage
    for i, (d, v) in enumerate(zip(days, vals)):
        x = L + i * bw
        if v is not None:
            hh = max(2.0, v / vmax * ph)
            red = g is not None and v > g
            body.append(f"<rect x='{x + 1:.1f}' y='{top + ph - hh:.1f}' width='{bw - 2:.1f}' height='{hh:.1f}' rx='2' "
                        f"fill='{ui.FEHLER if red else ui.AKZENT}'/>")
            if red:
                body.append(ui.text(x + bw / 2, top + ph - hh - 4, "✕", "middle", fill=ui.FEHLER, weight="700"))
        if d.weekday() == 0:
            lab = d.strftime(fmt)
            half = ui.breite_von(lab, ui.MIN_SCHRIFT) / 2
            if x + bw / 2 - half >= 0 and x + bw / 2 + half <= W:
                body.append(ui.text(x + bw / 2, top + ph + 18, lab, "middle"))
    if g is not None:
        body.append(_dashed(L, R, top + ph - g / vmax * ph))
    leg = [("quadrat", ui.AKZENT, t["day_peak"])]
    if over:
        leg.append(("quadrat", ui.FEHLER, "✕ " + t["d_over"]))
    if g is not None:
        leg.append(("strich", ui.TEXT_STARK, t["limit"].format(v=_n(g, t))))
    lg, yl = _legend_y(top + ph + 44, leg)
    body.append(lg)
    alt = t["d_alt"].format(m=_n(best[1], t), d=best[0].strftime(fmt), n=over,
                            g=f" ({t['limit'].format(v=_n(g, t))})" if g is not None else "")
    return ui.svg(yl + 10, alt, "".join(body)), alt


# ------------------------------------------------------------------------------------------------------------- weekly profile

def profil(profile: Any, ziel_kw: Any, lang: str | None) -> tuple[str | None, str | None]:
    """The usual week: rows = weekdays, columns = hours, two panels (typical, highest values). Colour from petrol (little) to
    yellow (much), each panel on its own maximum; above the target red."""
    t = _t(lang)
    z = _f(ziel_kw)
    rows = [d for d in (profile or []) if isinstance(d, dict) and isinstance(d.get("day"), int) and 0 <= d["day"] < 7]

    def values(d: dict, key: str) -> list[float | None]:
        v = d.get(key) if isinstance(d.get(key), list) else []
        return [_f(x) for x in (v + [None] * 24)[:24]]

    panels = [("typical", t["p_typ"]), ("high", t["p_high"])]
    maxima = []
    for key, _ in panels:
        vs = [v for d in rows for v in values(d, key) if v is not None]
        maxima.append(max(vs) if vs else None)
    if maxima[0] is None and maxima[1] is None:
        return None, None
    rh, cw, ph = 20.0, (R - L) / 24, 7 * 20.0
    body, y = [], 0.0
    over = False
    for (key, title), pm in zip(panels, maxima):
        body.append(ui.text(4, y + 18, title, weight="700", size=ui.S_TITEL, fill=ui.TEXT_STARK))
        y0 = y + 28
        for d in range(7):
            body.append(ui.text(4, y0 + d * rh + 15, t["wd"][d]))
        for d in rows:
            for h, v in enumerate(values(d, key)):
                x, yy = L + h * cw, y0 + d["day"] * rh
                if v is None:
                    body.append(f"<rect x='{x:.1f}' y='{yy:.1f}' width='{cw - 1:.1f}' height='{rh - 2:.0f}' rx='2' fill='{ui.FLAECHE}' fill-opacity='0.08'/>")
                    continue
                if z is not None and v > z:
                    c, op = ui.FEHLER, 1.0
                    over = True
                else:
                    # little to middle: petrol getting stronger; much (top third): yellow (a mixed colour looked olive)
                    k = max(v, 0.0) / pm if pm else 0.0
                    c, op = (ui.AKZENT, 0.35 + 0.65 * k / 0.67) if k < 0.67 else (ui.WARNUNG, 0.55 + 0.45 * (k - 0.67) / 0.33)
                body.append(f"<rect x='{x:.1f}' y='{yy:.1f}' width='{cw - 1:.1f}' height='{rh - 2:.0f}' rx='2' fill='{c}' fill-opacity='{op:.2f}'/>")
        y = y0 + ph + 8
    for h in (0, 6, 12, 18):
        body.append(ui.text(L + h * cw, y + 10, str(h)))
    body.append(ui.text(R, y + 10, t["hour"], "end"))
    leg = [("quadrat", ui.AKZENT, t["p_low"]), ("quadrat", ui.WARNUNG, t["p_much"])]
    if over:
        leg.append(("quadrat", ui.FEHLER, t["p_over"]))
    lg, yl = _legend_y(y + 36, leg)
    body.append(lg)
    # where the highest value is (for the alt text)
    best = (None, 0, 0)
    for d in rows:
        for h, v in enumerate(values(d, "high")):
            if v is not None and (best[0] is None or v > best[0]):
                best = (v, d["day"], h)
    parts = ([t["p_alt_t"].format(t=_n(maxima[0], t))] if maxima[0] is not None else []) + (
        [t["p_alt_h"].format(h=_n(maxima[1], t), d=t["wd"][best[1]], hh=best[2])] if maxima[1] is not None else [])
    alt = t["p_alt"].format(parts=", ".join(parts), z=f", {t['target'].format(v=_n(z, t))}" if z is not None else "")
    return ui.svg(yl + 10, alt, "".join(body)), alt


# ---------------------------------------------------------------------------------------------------------------------- months

def monate(months: Any, grenze_kw: Any, lang: str | None) -> tuple[str | None, str | None]:
    """The peak per month (up to 12) with its value; the estimate without the guard as a dashed outline; above the limit red
    with a cross."""
    t = _t(lang)
    g = _f(grenze_kw)
    rows = []
    for r in (months or [])[-12:]:
        if not isinstance(r, dict):
            continue
        m, v = str(r.get("month") or ""), _f(r.get("peak_kw"))
        if v is None or len(m) < 7 or not m[5:7].isdigit() or not 1 <= int(m[5:7]) <= 12:
            continue
        rows.append((m, max(0.0, v), _f(r.get("peak_without_kw"))))
    if not rows:
        return None, None
    top, ph = 40.0, 120.0
    vmax = _vmax([max(v, u or 0.0) for _, v, u in rows], g)
    body = [_scale(top, ph, vmax, t)]
    slot = (R - L) / len(rows)
    bw = min(40.0, slot - 6)
    outline = False
    for i, (m, v, u) in enumerate(rows):
        cx = L + i * slot + slot / 2
        x = cx - bw / 2
        red = g is not None and v > g
        if u is not None and u > v + 0.05:
            uh = u / vmax * ph
            outline = True
            body.append(f"<rect x='{x:.1f}' y='{top + ph - uh:.1f}' width='{bw:.1f}' height='{uh:.1f}' rx='3' fill='none' "
                        f"stroke='{ui.TEXT_LEISE}' stroke-width='1.5' stroke-dasharray='4 3'/>")
        hh = max(2.0, v / vmax * ph)
        body.append(f"<rect x='{x:.1f}' y='{top + ph - hh:.1f}' width='{bw:.1f}' height='{hh:.1f}' rx='3' "
                    f"fill='{ui.FEHLER if red else ui.AKZENT}'/>")
        hh = max(hh, (u / vmax * ph) if u is not None and u > v + 0.05 else 0.0)   # the value above the outline too
        lab = _n(v, t)
        size, bold = ui.MIN_SCHRIFT, slot >= 40
        if ui.breite_von(lab, size, bold) + 4 > slot:     # twelve months: the values would touch, whole kW then (the alt keeps it)
            lab = f"{v:.0f}"
        body.append(ui.text(cx, top + ph - hh - 5, lab, "middle", weight="700" if bold else "400", size=size,
                            fill=ui.FEHLER if red else ui.TEXT_STARK))
        if red:
            body.append(ui.text(cx, top + ph - hh - 21, "✕", "middle", fill=ui.FEHLER, weight="700"))
        body.append(ui.text(cx, top + ph + 18, t["mon"][int(m[5:7]) - 1], "middle"))
    if g is not None:
        body.append(_dashed(L, R, top + ph - g / vmax * ph))
    leg = [("quadrat", ui.AKZENT, t["m_peak"])]
    if outline:
        leg.append(("ring", ui.TEXT_LEISE, t["m_without"]))
    if g is not None:
        leg.append(("strich", ui.TEXT_STARK, t["limit"].format(v=_n(g, t))))
    lg, yl = _legend_y(top + ph + 44, leg)
    body.append(lg)
    alt = t["m_alt"].format(list=", ".join(f"{t['mon'][int(m[5:7]) - 1]} {m[:4]}: {_n(v, t)} kW" for m, v, _ in rows),
                            g=f" ({t['limit'].format(v=_n(g, t))})" if g is not None else "")
    return ui.svg(yl + 10, alt, "".join(body)), alt


# ------------------------------------------------------------------------------------------------------------- interventions

def _split(text: str, size: float, room: float, bold: bool = False) -> tuple[str, str]:
    """A text in two lines by words: the first fits into `room`, the rest follows (cut later with … where needed)."""
    first, rest = "", ""
    for w in text.split():
        if rest or (first and ui.breite_von(f"{first} {w}", size, bold) > room):
            rest = f"{rest} {w}".strip()
        else:
            first = f"{first} {w}".strip()
    return first, rest


IV_LINES = 5          # lines of text per entry (a phone must be able to read the whole message; cut with … only after that)
IV_X_TIME, IV_X_MARK, IV_X_TEXT = 4, 84, 106     # as the message timeline of Plugwhen (charts.chart_messages): time, centre of the marker, text
IV_INK = "#0f172a"                                # dark strokes on every marker colour
IV_NOTE, IV_GREY = "#f0883e", "#8a94a6"           # notice (orange, as the warnings of Plugwhen), observed (grey)
# symbols around (0, 0) inside a marker of 28 px; paths only, no emoji or font
IV_SYMBOLS = {
    "switch": "<path d='M1.5 -7L-4.5 1.5H-0.5L-1.5 7L4.5 -1.5H0.5Z' fill='INK' stroke='none'/>",
    "note": "<path d='M0 -7.5L7.5 5.5H-7.5Z'/><path d='M0 -2V1.5'/><circle cx='0' cy='3.6' r='0.9' fill='INK' stroke='none'/>",
    "observed": "<circle cx='0' cy='-5' r='1.4' fill='INK' stroke='none'/><path d='M0 -1.5V6'/>",
}


def _iv_marker(kind: str, cy: float) -> str:
    """The marker of an entry like in the Plugwhen timeline: a rounded square on the line with a drawn symbol; a switch in the
    accent colour (filled), a notice orange (filled), an observed one grey with a dashed outline."""
    sym = IV_SYMBOLS[kind].replace("INK", IV_INK if kind != "observed" else ui.TEXT_STARK)
    x = IV_X_MARK - 14
    if kind == "observed":
        box = (f"<rect x='{x}' y='{cy - 14:.1f}' width='28' height='28' rx='8' fill='none' stroke='{IV_GREY}' stroke-width='2' "
               f"stroke-dasharray='3 2'/>")
        ink = ui.TEXT_STARK
    else:
        box = f"<rect x='{x}' y='{cy - 14:.1f}' width='28' height='28' rx='8' fill='{ui.AKZENT if kind == 'switch' else IV_NOTE}'/>"
        ink = IV_INK
    return (box + f"<g transform='translate({IV_X_MARK} {cy:.1f}) scale(1.15)' fill='none' stroke='{ink}' stroke-width='1.9' "
            f"stroke-linecap='round' stroke-linejoin='round'>{sym}</g>")


def eingriffe(lines: Any, lang: str | None, n: int = 6) -> tuple[str | None, str | None]:
    """The latest entries of today's log as a timeline in the style of Plugwhen's message timeline: time on the left, a rounded
    marker with a symbol on the line, a pill with the kind (switched, observed, notice) and the text below it on up to IV_LINES
    lines (02.12.2026: on a phone it was cut after one line). An entry is `(stamp, text, shadow)` or `(stamp, text, shadow, note)`
    (`note` = a message of the guard, not a switch: a notice) or a line as coordinator.log_lines writes it ('HH:MM:SS  text', an
    observed one with '(beobachtet) ' / '(observed) ' in front, see messages.log_line)."""
    t = _t(lang)
    room = ui.BREITE - 4 - IV_X_TEXT
    body = [ui.text(4, 20, ui.fit(t["iv_title"], ui.S_TITEL, ui.BREITE - 8, True), weight="700", size=ui.S_TITEL, fill=ui.TEXT_STARK)]
    y, marks, kinds, alts = 40.0, [], [], []
    for line in (lines or [])[:n]:
        note = False
        if isinstance(line, (tuple, list)) and len(line) in (3, 4):
            stamp, text, observed = str(line[0] or ""), str(line[1] or ""), bool(line[2])
            note = bool(line[3]) if len(line) == 4 else False
        else:
            stamp, _, text = str(line or "").partition("  ")
            observed = False
        if not text.strip() or len(stamp) < 5:
            continue
        text = text.strip()
        for p in OBSERVED_PREFIXES:
            if text.startswith(p):
                observed, text = True, text[len(p):].strip()
                break
        kind = "note" if note else ("observed" if observed else "switch")
        word = t["iv_note"] if note else (t["iv_obs"] if observed else t["iv_real"])
        wrapped = _wrap(text, ui.S_TEXT + 1, room, IV_LINES)
        marks.append(y + 11)
        kinds.append(kind)
        body.append(ui.text(IV_X_TIME, y + 16, stamp[:5], weight="700", size=ui.S_TEXT + 1, fill=ui.TEXT_STARK))
        pw = ui.breite_von(word, ui.MIN_SCHRIFT, True) + 16
        pill = {"switch": ui.AKZENT, "note": IV_NOTE, "observed": IV_GREY}[kind]
        body.append(f"<rect x='{IV_X_TEXT}' y='{y:.1f}' width='{pw:.1f}' height='22' rx='11' fill='{pill}'/>"
                    + ui.text(IV_X_TEXT + pw / 2, y + 16, word, "middle", weight="700", size=ui.MIN_SCHRIFT, fill=IV_INK))
        base = y + 22 + 6 + 14
        for i, w in enumerate(wrapped):
            body.append(ui.text(IV_X_TEXT, base + 20 * i, w, size=ui.S_TEXT + 1, fill=ui.TEXT_STARK))
        y = base + 20 * (len(wrapped) - 1) + 18
        alts.append(f"{stamp[:5]} {text}")
    if not alts:
        return None, None
    line_el = (f"<line x1='{IV_X_MARK}' y1='{marks[0]:.1f}' x2='{IV_X_MARK}' y2='{marks[-1]:.1f}' stroke='{ui.FLAECHE}' "
               f"stroke-opacity='0.45' stroke-width='2'/>") if len(marks) > 1 else ""
    alt = t["iv_title"] + ": " + "; ".join(alts)
    out = body[0] + line_el + "".join(body[1:]) + "".join(_iv_marker(k, cy) for k, cy in zip(kinds, marks))
    return ui.svg(y - 6, alt, out), alt


# ------------------------------------------------------------------------------------------------------- weather correction

def wetter(weather: Any, lang: str | None) -> tuple[str | None, str | None]:
    """Only when the weather correction is set up and switched on: how far it has learned (a bar to 14 days), the outdoor
    temperature and, once it works, the learned slopes as tiles."""
    t = _t(lang)
    w = weather if isinstance(weather, dict) else {}
    if not w.get("configured") or not w.get("enabled"):
        return None, None
    days = max(0, int(_f(w.get("days")) or 0))
    active = bool(w.get("active"))
    # 0.16.1: from 14 days the fit is done; a slope of 0 then means "no effect found" (feedback 01.12.2026: "learns 74 of 14 days").
    # `active` is also False when a learned slope gets no temperature now (no forecast, sensor gone; review 04.12.2026): that waits.
    sloped = bool(_f(w.get("heat_kw_per_k")) or _f(w.get("cool_kw_per_k")))
    flat = not active and days >= 14 and not sloped
    wait = not active and days >= 14 and sloped
    title = t["w_on_title"] if active else (t["w_flat_title"] if flat else t["w_wx_title"] if wait else t["w_learn"])
    body = [ui.text(4, 22, title, weight="700", size=ui.S_TITEL, fill=ui.TEXT_STARK)]
    temp = _f(w.get("temperature_now"))
    if temp is not None:
        body.append(ui.text(R, 22, f"{_n(temp, t)} °C {t['w_out']}", "end", weight="700", size=ui.S_TITEL, fill=ui.TEXT_STARK))
    body.append(ui.fortschritt(4, 36, R - 4, [(min(days, 14), ui.OK if active else ui.AKZENT)], maximum=14))
    body.append(ui.text(4, 72, t["w_from"].format(a=days) if active else (
        t["w_flat"].format(a=days) if flat else t["w_wx"].format(a=days) if wait else
        t["w_days"].format(a=days, b=14) + " · " + t["w_wait"])))
    y, rest = 72.0, ""
    if active:
        heat, cool, fit = _f(w.get("heat_kw_per_k")), _f(w.get("cool_kw_per_k")), _f(w.get("r2"))
        tiles = [(_n(heat, t, 2) if heat is not None else None, "kW/K", t["w_heat"]),
                 (_n(cool, t, 2) if cool is not None else None, "kW/K", t["w_cool"]),
                 (_n(fit, t, 2) if fit is not None else None, "", t["w_fit"])]
        k = ui.kacheln(86, tiles)
        if k:
            body.append(k)
            y = 86 + 58
        shown = [f"{lab} {v} {u}".strip() for v, u, lab in tiles if v is not None]
        rest = "; " + ", ".join(shown) if shown else ""
    alt = (t["w_from"].format(a=days) if active else (
        t["w_flat_alt"].format(d=days) if flat else t["w_wx_alt"].format(d=days) if wait else
        t["w_alt"].format(d=days, rest=""))) + rest
    return ui.svg(y + 10, alt, "".join(body)), alt


# ------------------------------------------------------------------------------------------------------------- device check

FOUND_LINES = 10   # a finding of the device check in at most this many lines: room for every sentence there is (0.16.2)


def _what(d: dict, t: dict[str, Any]) -> str | None:
    """What the check counts while it learns, named per device (user 21.11.2026: '0/15' was read as days)."""
    art, kind = d.get("art"), d.get("kind")
    if art == "heat_pump":
        return t["c_heat"]
    if art == "water_heater":
        return t["c_days"]
    if kind in ("wallbox", "evcc"):
        return t["c_charges"]
    if kind == "battery":
        return t["c_swings"]
    if kind in ("switch", "setting", "throttle", "script"):
        return t["c_runs"]
    return None


def geraete(devices: Any, lang: str | None, cars: Any = None) -> tuple[str | None, str | None]:
    """One row per device: the name and a status pill with its sign; learning: a bar 'have of need'; found: its sentences.
    `cars`: the car battery from Plugwhen (autoakku.py) at the end, as on the tab Today."""
    t = _t(lang)
    rows = [d for d in (devices or []) if isinstance(d, dict) and d.get("name")]
    car_items = _car_items(cars, t)
    if not rows and not car_items:
        return None, None
    body, y, alts = [], 0.0, []
    for d in rows:
        found = [f for f in (d.get("found") or []) if isinstance(f, dict) and f.get("text")]
        lern = d.get("learning") if isinstance(d.get("learning"), list) and len(d.get("learning")) == 2 else None
        if found:
            farbe = ui.WARNUNG if any(f.get("level") == "warn" for f in found) else ui.INFO
            label = t["c_warn"] if farbe == ui.WARNUNG else t["c_hint"]
        elif d.get("status") == "learning" and lern:
            farbe, label = ui.AKZENT, t["c_learn"]
        elif d.get("status") == "ok":
            farbe, label = ui.OK, t["c_ok"]
        else:
            farbe, label = ui.FLAECHE, t["c_pend"] if _pending(d) else t["c_none"]
        pill = f"{ui.STATUS_ZEICHEN.get(farbe, '')} {label}".strip()
        pw = ui.breite_von(pill, ui.MIN_SCHRIFT, True) + 16
        body.append(ui.text(4, y + 22, ui.fit(d["name"], ui.S_TEXT + 1, R - pw - 12, True), weight="700", size=ui.S_TEXT + 1,
                            fill=ui.TEXT_STARK))
        body.append(ui.marke(R, y + 22, pill, farbe))
        y += 34
        alt = f"{d['name']}: {label}"
        if not found and d.get("status") == "learning" and lern:
            a, b = (_f(lern[0]) or 0.0), (_f(lern[1]) or 0.0)
            what = _what(d, t)
            txt = t["c_of"].format(a=int(a), b=int(b), what=what) if what else f"{int(a)}/{int(b)}"
            if b > 0:
                body.append(ui.fortschritt(4, y, R - 4, [(min(a, b), ui.AKZENT)], maximum=b, h=10))
                y += 28
            body.append(ui.text(4, y, ui.fit(txt, ui.MIN_SCHRIFT, R - 4)))
            y += 10
            alt += f" ({txt})"
        for f in found:
            s_farbe = ui.WARNUNG if f.get("level") == "warn" else ui.INFO
            body.append(ui.text(4, y + 4, ui.STATUS_ZEICHEN[s_farbe], fill=s_farbe, weight="700"))
            rest = str(f["text"])
            for k in range(FOUND_LINES):   # the whole sentence (0.16.2: it was cut after three lines)
                line, rest = _split(rest, ui.MIN_SCHRIFT, R - 24)
                last = k == FOUND_LINES - 1
                body.append(ui.text(22, y + 4, ui.fit(line + (" " + rest if last and rest else ""), ui.MIN_SCHRIFT, R - 22),
                                    fill=ui.TEXT_STARK))
                if not rest:
                    break
                y += 18
            y += 22
            alt += f"; {f['text']}"
        if not found and d.get("status") != "ok" and not (d.get("status") == "learning" and lern):
            why = _why_none(d, t)
            for line in _why_lines(d, t, R - 4):
                body.append(ui.text(4, y + 4, line))
                y += 18
            alt += f"; {why}"
        y += 8
        alts.append(alt)
    if car_items:
        part, y, car_alts = _car_block(car_items, y)
        body += part
        alts += car_alts
    alt = t["c_alt"].format(list="; ".join(alts))
    return ui.svg(y + 4, alt, "".join(body)), alt


def _why_parts(d: dict, t: dict[str, Any]) -> list[str]:
    """Why a device has 'no check': the reason of the service (`values.grund`) and a hint what helps, else the general sentence."""
    v = d.get("values") if isinstance(d.get("values"), dict) else {}
    if v.get("grund") == "pending":
        return [t["c_pend_why"]]
    if v.get("grund") == "failed":   # 0.16.2: no more "being checked" after a failed try
        return [t["c_fail_why"]]
    if v.get("grund") == "unsteady":
        return [t["c_unsteady"], t["c_tip"]]
    return [t["c_none_why"]]


def _pending(d: dict) -> bool:
    v = d.get("values") if isinstance(d.get("values"), dict) else {}
    return v.get("grund") == "pending"


def _why_none(d: dict, t: dict[str, Any]) -> str:
    return " ".join(_why_parts(d, t))


def _why_lines(d: dict, t: dict[str, Any], room: float) -> list[str]:
    """The reason in its lines: each sentence of its own, so a single word never hangs alone on a line."""
    return [ln for part in _why_parts(d, t) for ln in _wrap(part, ui.MIN_SCHRIFT, room, 2)]


def _wrap(text: str, size: float, room: float, n: int) -> list[str]:
    """A text in at most `n` lines by words; what does not fit into the last one is cut with … (the whole text is in the alt)."""
    out, rest = [], text
    for k in range(n):
        line, rest = _split(rest, size, room)
        if k == n - 1 and rest:
            line = f"{line} {rest}"
        out.append(ui.fit(line, size, room))
        if not rest:
            break
    return out


def _count(n: int, one: str, many: str) -> str:
    return (one if n == 1 else many).format(n=n)


def _status_chip(x: float, y: float, label: str, farbe: str) -> str:
    """A chip with the status sign in front of the name (`ui.chips` draws symbols of its own); y = top."""
    w = _chip_w(label)
    s = ui.satt(farbe)
    if s:
        rect = f"<rect x='{x:.1f}' y='{y:.1f}' width='{w:.1f}' height='{ui.CHIP_H}' rx='7' fill='{s[0]}'/>"
    else:
        rect = (f"<rect x='{x:.1f}' y='{y:.1f}' width='{w:.1f}' height='{ui.CHIP_H}' rx='7' fill='{farbe}' fill-opacity='0.14' "
                f"stroke='{farbe}' stroke-opacity='0.5' stroke-width='1'/>")
    return rect + ui.text(x + 9, y + 18.5, label, size=ui.MIN_SCHRIFT, weight="700", fill=s[1] if s else ui.TEXT_STARK)


def _chip_w(label: str) -> float:
    return ui.breite_von(label, ui.MIN_SCHRIFT, True) + 18


def _car_items(cars: Any, t: dict[str, Any]) -> list[tuple[str, str, str, list[str]]]:
    """The car battery rows (autoakku.py, from Plugwhen): (name, chip text with its sign, colour, notes). Only a trend against
    the car's own starting value, never kWh; learning: 'n of 3'."""
    rows = [c for c in (cars or []) if isinstance(c, dict) and c.get("level") in ("learning", "ok", "hint")]
    out = []
    for c in rows:
        name = t["k_name"] + (f" {c['name']}" if len(rows) > 1 and c.get("name") else "")
        pct = c.get("pct")
        if c["level"] == "learning" or not isinstance(pct, (int, float)):
            n, b = int(_f(c.get("hubs")) or 0), int(_f(c.get("need")) or 3)
            out.append((name, t["k_learn"].format(n=min(n, b), b=b), ui.AKZENT, [t["k_learn_note"], t["k_note"]]))
        elif c["level"] == "hint":
            out.append((name, f"{ui.STATUS_ZEICHEN[ui.INFO]} " + t["k_ok"].format(pct=int(round(pct))), ui.INFO,
                        [t["k_hint_note"], t["k_note"]]))
        else:
            out.append((name, f"{ui.STATUS_ZEICHEN[ui.OK]} " + t["k_ok"].format(pct=int(round(pct))), ui.OK, [t["k_note"]]))
    return out


def _row_line(y: float) -> str:
    """A thin separator between two rows of the device check."""
    return f"<line x1='4' y1='{y:.1f}' x2='{R}' y2='{y:.1f}' stroke='{ui.FLAECHE}' stroke-opacity='0.35' stroke-width='1'/>"


def _car_block(items: list[tuple[str, str, str, list[str]]], y: float) -> tuple[list[str], float, list[str]]:
    """One line per car: 'Car battery' on the left, a saturated chip on the right (as the chips of the devices), the notes
    below. Returns (svg parts, new y, alt parts)."""
    body, alts = [], []
    for name, label, farbe, notes in items:
        body.append(_row_line(y - 4))
        lab = ui.fit(label, ui.MIN_SCHRIFT, 230, True)
        w = _chip_w(lab)
        body.append(ui.text(4, y + 18.5, ui.fit(name, ui.S_TEXT + 1, R - w - 16, True), weight="700", size=ui.S_TEXT + 1,
                            fill=ui.TEXT_STARK))
        body.append(_status_chip(R - w, y, lab, farbe))
        y += ui.CHIP_H + 4
        for note in notes:
            for line in _wrap(note, ui.MIN_SCHRIFT, R - 4, 2):
                body.append(ui.text(4, y + 12, line))
                y += 18
        y += 12
        alts.append(f"{name}: {label}, " + " ".join(notes))
    return body, y, alts


def geraete_heute(devices: Any, lang: str | None, cars: Any = None) -> tuple[str | None, str | None]:
    """The device check small, for the tab Today: one line (how many devices were checked, a pill with the worst result), the
    devices with a finding first (name and sentence), a chip per device that is fine, a line per device without a check (with
    the reason); devices that still learn only as a number. The long card stays under Settings. `cars`: the car battery
    from Plugwhen (autoakku.py, local only) as a line with a chip at the end, also without devices (then without the head line)."""
    t = _t(lang)
    rows = [d for d in (devices or []) if isinstance(d, dict) and d.get("name")]
    car_items = _car_items(cars, t)
    finds, oks, nones, learn = [], [], [], 0
    for d in rows:
        found = [f for f in (d.get("found") or []) if isinstance(f, dict) and f.get("text")]
        if found:
            finds.append((d, found))
        elif d.get("status") == "learning" and isinstance(d.get("learning"), list) and len(d.get("learning")) == 2:
            learn += 1
        elif d.get("status") == "ok":
            oks.append(d)
        else:
            nones.append(d)
    if not rows and not car_items:
        return None, None
    if not rows:   # only the car battery (sharing off or no device): no head line about devices
        body, y, alts = _car_block(car_items, 4.0)
        alt = t["c_alt"].format(list="; ".join(alts))
        return ui.svg(y, alt, "".join(body)), alt
    finds.sort(key=lambda e: 0 if any(f.get("level") == "warn" for f in e[1]) else 1)
    warn = sum(1 for _, f in finds if any(x.get("level") == "warn" for x in f))
    hint = len(finds) - warn + sum(1 for c in car_items if c[2] == ui.INFO)
    checked = len(finds) + len(oks)
    pills = []
    if warn:
        pills.append((ui.WARNUNG, _count(warn, t["h_warn_1"], t["h_warn_n"])))
    if hint:
        pills.append((ui.INFO, _count(hint, t["h_hint_1"], t["h_hint_n"])))
    if not pills and checked:
        pills.append((ui.OK, t["h_ok"]))
    body, xr, used = [], R, 0.0
    for farbe, label in pills:
        pill = f"{ui.STATUS_ZEICHEN[farbe]} {label}"
        body.append(ui.marke(xr, 22, pill, farbe))
        w = ui.breite_von(pill, ui.MIN_SCHRIFT, True) + 16 + 6
        xr -= w
        used += w
    if checked:
        head = _count(checked, t["h_checked_1"], t["h_checked_n"])
    elif learn:
        head = _count(learn, t["h_learn_1"], t["h_learn_n"])
    else:
        head = t["h_nothing"]
    body.append(ui.text(4, 22, ui.fit(head, ui.S_TITEL, R - 4 - used - 6, True), weight="700", size=ui.S_TITEL, fill=ui.TEXT_STARK))
    alts = [", ".join([label for _, label in pills] + [head])]
    y = 34.0
    if checked and learn:
        line = _count(learn, t["h_learn_1"], t["h_learn_n"])
        body.append(ui.text(4, y + 12, line))
        alts.append(line)
        y += 24
    for d, found in finds:
        farbe = ui.WARNUNG if any(f.get("level") == "warn" for f in found) else ui.INFO
        body.append(ui.text(4, y + 16, ui.STATUS_ZEICHEN[farbe], fill=farbe, weight="700", size=ui.S_TEXT + 1))
        body.append(ui.text(24, y + 16, ui.fit(d["name"], ui.S_TEXT + 1, R - 24, True), weight="700", size=ui.S_TEXT + 1,
                            fill=ui.TEXT_STARK))
        y += 20
        sentence = " ".join(str(f["text"]) for f in found)
        for line in _wrap(sentence, ui.MIN_SCHRIFT, R - 22, FOUND_LINES):   # 0.16.2: whole, not cut after three lines
            body.append(ui.text(22, y + 12, line, fill=ui.TEXT_STARK))
            y += 18
        y += 8
        alts.append(f"{d['name']}: {sentence}")
    if oks:
        xx, row, cut = 4.0, 0, 0
        for k, d in enumerate(oks):
            label = ui.fit(f"{ui.STATUS_ZEICHEN[ui.OK]} {d['name']}", ui.MIN_SCHRIFT, 170, True)
            w = _chip_w(label)
            if xx > 4 and xx + w > R:
                row, xx = row + 1, 4.0
            if row >= 2:
                cut = len(oks) - k
                row = 1
                break
            body.append(_status_chip(xx, y + row * (ui.CHIP_H + 6), label, ui.OK))
            xx += w + 6
        if cut:
            more = t["h_more"].format(n=cut)
            if xx + ui.breite_von(more, ui.MIN_SCHRIFT) > R:
                row, xx = row, max(4.0, R - ui.breite_von(more, ui.MIN_SCHRIFT))
            body.append(ui.text(xx, y + row * (ui.CHIP_H + 6) + 18.5, more))
        y += (row + 1) * (ui.CHIP_H + 6) + 4
        alts.append(f"{t['c_ok']}: " + ", ".join(str(d["name"]) for d in oks))
    for d in nones:
        # the same row as the car battery (_car_block): name left, a chip of the same shape right, the reason below, a thin line
        # between the rows (02.12.2026: round pill here, square chip there, text running into the pill: untidy)
        body.append(_row_line(y - 4))
        pill = f"{ui.STATUS_ZEICHEN.get(ui.FLAECHE, '')} {t['c_pend'] if _pending(d) else t['c_none']}".strip()
        w = _chip_w(pill)
        body.append(ui.text(4, y + 18.5, ui.fit(d["name"], ui.S_TEXT + 1, R - w - 16, True), weight="700", size=ui.S_TEXT + 1,
                            fill=ui.TEXT_STARK))
        body.append(_status_chip(R - w, y, pill, ui.FLAECHE))
        y += ui.CHIP_H + 4
        why = _why_none(d, t)
        for line in _why_lines(d, t, R - 4):
            body.append(ui.text(4, y + 12, line))
            y += 18
        y += 12
        alts.append(f"{d['name']}: {t['c_pend'] if _pending(d) else t['c_none']}, {why}")
    if car_items:
        part, y, car_alts = _car_block(car_items, y)
        body += part
        alts += car_alts
    alt = t["c_alt"].format(list="; ".join(alts))
    return ui.svg(y + 4, alt, "".join(body)), alt


# ------------------------------------------------------------------------------------------------------------- weekly report

def wochenbericht(report: Any, lang: str | None) -> tuple[str | None, str | None]:
    """The last weekly report as three tiles (its text stays below, as it was sent)."""
    t = _t(lang)
    r = report if isinstance(report, dict) else {}
    p = _f(r.get("peak_kw"))
    if p is None:
        return None, None
    o, i = _f(r.get("days_over")), _f(r.get("interventions"))
    tiles = [(_n(p, t), "kW", t["r_peak"]), (str(int(o)) if o is not None else None, t["r_days"], t["r_over"]),
             (str(int(i)) if i is not None else None, "", t["r_iv"])]
    alt = t["r_alt"].format(w=r.get("week") or "", p=_n(p, t), o=int(o or 0), i=int(i or 0)).replace("  ", " ")
    return ui.svg(66, alt, ui.kacheln(4, tiles)), alt


# ================================================================================================ advisor (Spitzen-Berater, stage 1)
# The numbers come from berater.py (pure functions); here they are only drawn. Display only, nothing decides or switches.

TB = {
    "de": dict(
        clock="Spitzen-Uhr", clock_sub="{n} höchste Tage", in_window="im Fenster", arc="häufigstes Fenster",
        higher="höhere Spitze = röter, weiter außen", parts=("Nacht", "Morgen", "Tag", "Abend"),
        clock_explain=("Kreis = einer deiner {n} höchsten Tage", "Richtung = Uhrzeit der Spitze (0 Uhr oben)",
                       "Farbe und Abstand = Höhe der Spitze"),
        window_line="{n} von {of} Tagen zwischen {a} und {b}", no_cluster="keine klare Häufung",
        best_line="Am häufigsten zwischen {a} und {b} ({n} von {of} Tagen), noch keine klare Häufung.",
        clock_alt="Spitzen-Uhr: die {of} höchsten Tage der letzten {w} Wochen; {what}. Höchste: {kw} kW um {at}.",
        clock_parts="Nach Tageszeit: {list}.", clock_what="{n} von {of} zwischen {a} und {b}", clock_mid="{n} von {of} Tagen",
        lt_title="Grenze testen", lt_over="über {v} kW", lt_days="Tage", lt_test="Test {v} kW", lt_limit="Grenze {v} kW",
        lt_same="Test = Grenze {v} kW", lt_of="von {n} Tagen",
        lt_cost="Leistungspreis, {m} Monate: {t} mit {x} kW statt {l} mit {g} kW ({d}).",
        lt_year="Aufs Jahr hochgerechnet geschätzt {d}.", lt_none_cost="Ohne Leistungspreise (Einstellungen) keine Kosten.",
        lt_alt="Grenze testen: an {o} von {n} Tagen über {x} kW, mit der eingestellten Grenze {g} kW an {ol} Tagen.",
        day_title="Dein Tag: {d}", day_peak="Spitze", day_at="Spitze um {at}", day_real="echt", day_obs="beobachtet",
        day_iv="Eingriffe", day_proto="Prognose-Protokoll {at}: nach 5 Min. {m5}, typisch {typ}, hoch {hoch}, Ende {ende} kW",
        day_proto_some="Prognose-Protokoll: {n} Viertelstunden, {k} mit Eingriff",
        day_alt="Dein Tag {d}: Spitze {kw} kW{at}, {r} echte und {o} beobachtete Eingriffe", obs_prefix="(beobachtet)",
        day_alt_short="Dein Tag {d}: Spitze {kw} kW{at}, Eingriffe unbekannt",
        adv_sugg="Vorschlag", adv_info="Befund", adv_setting="Einstellung: {s}", adv_none="Noch kein Rat", adv_alt="Berater: {list}",
        fleet_title="Flotten-Vergleich", fleet_you="deine Monatsspitze", fleet_wait="Vergleich folgt, sobald genug Daten da sind.",
        fleet_follows="Flotte: folgt", fleet_mid="Mitte {v} kW", fleet_band="mittlere Hälfte der Flotte", fleet_from="aus {n} Haushalten",
        fleet_alt="Flotten-Vergleich: deine Monatsspitze {y} kW; {rest}",
        fleet_alt_data="Flotte Mitte {m} kW, mittlere Hälfte {a} bis {b} kW, aus {n} Haushalten", you="du",
    ),
    "en": dict(
        clock="Peak clock", clock_sub="{n} highest days", in_window="in the window", arc="most frequent window",
        higher="higher peak = redder, further out", parts=("Night", "Morning", "Day", "Evening"),
        clock_explain=("Circle = one of your {n} highest days", "Direction = time of the peak (0 at the top)",
                       "Colour and distance = height of the peak"),
        window_line="{n} of {of} days between {a} and {b}", no_cluster="no clear cluster",
        best_line="Most often between {a} and {b} ({n} of {of} days), no clear cluster yet.",
        clock_alt="Peak clock: the {of} highest days of the last {w} weeks; {what}. Highest: {kw} kW at {at}.",
        clock_parts="By time of day: {list}.", clock_what="{n} of {of} between {a} and {b}", clock_mid="{n} of {of} days",
        lt_title="Test a limit", lt_over="above {v} kW", lt_days="days", lt_test="test {v} kW", lt_limit="limit {v} kW",
        lt_same="test = limit {v} kW", lt_of="of {n} days",
        lt_cost="Demand charge, {m} months: {t} with {x} kW instead of {l} with {g} kW ({d}).",
        lt_year="Projected over a year, estimated {d}.", lt_none_cost="Without demand charges (Settings) no cost.",
        lt_alt="Test a limit: on {o} of {n} days above {x} kW, with the set limit {g} kW on {ol} days.",
        day_title="Your day: {d}", day_peak="Peak", day_at="Peak at {at}", day_real="real", day_obs="observed",
        day_iv="Interventions", day_proto="Forecast log {at}: after 5 min {m5}, typical {typ}, high {hoch}, end {ende} kW",
        day_proto_some="Forecast log: {n} quarter hours, {k} with an intervention",
        day_alt="Your day {d}: peak {kw} kW{at}, {r} real and {o} observed interventions", obs_prefix="(observed)",
        day_alt_short="Your day {d}: peak {kw} kW{at}, interventions unknown",
        adv_sugg="Suggestion", adv_info="Finding", adv_setting="Setting: {s}", adv_none="No advice yet", adv_alt="Advisor: {list}",
        fleet_title="Fleet comparison", fleet_you="your month peak", fleet_wait="Comparison follows once there is enough data.",
        fleet_follows="Fleet: follows", fleet_mid="middle {v} kW", fleet_band="middle half of the fleet", fleet_from="from {n} households",
        fleet_alt="Fleet comparison: your month peak {y} kW; {rest}",
        fleet_alt_data="fleet middle {m} kW, middle half {a} to {b} kW, from {n} households", you="you",
    ),
}


def _tb(lang: str | None) -> dict[str, str]:
    return TB["de" if (lang or "").lower().startswith("de") else "en"]


def _zeilen(s: str, size: float, room: float, n: int = 3, bold: bool = False) -> list[str]:
    """A text in up to `n` lines by words; the last one cut with … when there is more (the whole text is in the alt text)."""
    out, rest = [], str(s or "").strip()
    while rest and len(out) < n:
        line, rest = _split(rest, size, room, bold)
        if not line:                       # one word longer than the line
            line, rest = rest, ""
        if len(out) == n - 1 and rest:
            line, rest = line + " " + rest, ""
        out.append(ui.fit(line, size, room, bold))
    return out


def _signed(v: float, t: dict[str, Any], cur: str) -> str:
    return f"{'+' if v > 0 else '−' if v < 0 else '±'}{_n(abs(v), t, 2)} {cur}"


def _cur(currency: str | None) -> str:
    return "€" if (currency or "EUR").upper() == "EUR" else str(currency)


def _info_zeichen(y: float) -> str:
    """The info sign in front of a line (baseline y): a circle with ⓘ, never colour alone."""
    return (ui.satter_kreis(12, y - 5, 8, ui.INFO, ui.STATUS_ZEICHEN[ui.INFO])
            or f"<circle cx='12' cy='{y - 5:.1f}' r='8' fill='{ui.INFO}' fill-opacity='0.85'/>"
            + ui.text(12, y - 0.5, ui.STATUS_ZEICHEN[ui.INFO], "middle", fill="#ffffff", weight="700"))


# ------------------------------------------------------------------------------------------------------------- peak clock

UHR_CX, UHR_CY, UHR_R = W / 2, 170.0, 112.0     # centre and radius of the coloured ring (no text is ever drawn on it)
# the day parts on the ring (user 28.11.2026: "more colour, not quite clear"): index of the word, from, to (hours), colour.
# Each part has its word next to it, the colour never stands alone.
TAGESZEITEN = ((0, 22, 6, "#5c6bc0"), (1, 6, 12, "#9ccc65"), (2, 12, 18, ui.SONNE), (3, 18, 22, "#fb8c00"))
# the height of a day: low yellow, middle orange, high red (the status colours), each step a bigger circle and farther out
UHR_HOEHE = (ui.WARNUNG, "#ef712f", ui.FEHLER)
UHR_GROESSE = (5.0, 6.5, 8.0)


def _uhr_pt(slot: float, rad: float) -> tuple[float, float]:
    """A point of the clock: slot 0 (00:00) at the top, clockwise, 96 quarter hours around."""
    a = slot / 96 * 2 * math.pi - math.pi / 2
    return UHR_CX + rad * math.cos(a), UHR_CY + rad * math.sin(a)


def _bogen(a0: float, a1: float, rad: float) -> str:
    """The path of an arc from slot a0 to slot a1 (a1 > a0, clockwise)."""
    s, e = _uhr_pt(a0, rad), _uhr_pt(a1, rad)
    return f"M{s[0]:.1f} {s[1]:.1f} A{rad:.1f} {rad:.1f} 0 {1 if a1 - a0 > 48 else 0} 1 {e[0]:.1f} {e[1]:.1f}"


def _tageszeit(slot: int) -> int:
    h = slot // 4
    return next(k for k, von, bis, _ in TAGESZEITEN if (von <= h < bis if von < bis else h >= von or h < bis))


def spitzen_uhr(pattern: Any, lang: str | None) -> tuple[str | None, str | None]:
    """A 24-hour clock (0 at the top, clockwise) with the day parts in colour on its ring (night, morning, day, evening, each
    with its word). Every one of the highest days is a circle at the time of its peak: higher = redder, bigger and farther out.
    The most frequent 6-hour window is an arc in the accent inside the ring, in full colour with ➜ in the line when it is a
    clear cluster (60 % or more; its days then get a thick rim), else pale. The middle names the window and how many days lie in
    it; three short lines below say how to read it."""
    t, x = _t(lang), _tb(lang)
    p = pattern if isinstance(pattern, dict) else {}
    top = []
    for r in (p.get("top") if isinstance(p.get("top"), list) else []):
        if isinstance(r, dict) and isinstance(r.get("slot"), int) and 0 <= r["slot"] < 96 and _f(r.get("kw")) is not None:
            top.append((r["slot"], max(0.0, _f(r["kw"])), str(r.get("at") or ""), str(r.get("date") or "")))
    if not top:
        return None, None
    w = p.get("window") if isinstance(p.get("window"), dict) else None
    bw = p.get("best") if isinstance(p.get("best"), dict) else None
    fenster = w or bw                                     # the arc: the cluster, else the most frequent window
    cx, cy, rr = UHR_CX, UHR_CY, UHR_R

    def inside(slot: int) -> bool:
        return bool(w) and (slot - int(w["from_slot"])) % 96 < int(w["slots"])

    body = [ui.text(4, 20, x["clock"], weight="700", size=ui.S_TITEL, fill=ui.TEXT_STARK),
            ui.text(R, 20, x["clock_sub"].format(n=len(top)), "end")]
    # the day parts on the ring, their words outside it
    for k, von, bis, farbe in TAGESZEITEN:
        body.append(f"<path d='{_bogen(von * 4, bis * 4 + (96 if bis < von else 0), rr)}' fill='none' stroke='{farbe}' "
                    f"stroke-width='10'/>")
        mitte = ((von + bis + (24 if bis < von else 0)) / 2 % 24) * 4
        px, py = _uhr_pt(mitte, rr + 22)
        anchor = "start" if px > cx + 5 else "end" if px < cx - 5 else "middle"
        body.append(ui.text(px, py + 5, x["parts"][k], anchor, weight="700", fill=ui.TEXT_STARK))
    body.append(f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='54' fill='none' stroke='{ui.FLAECHE}' stroke-opacity='0.25' stroke-width='1'/>")
    for h in range(0, 24, 3):
        a, b2 = _uhr_pt(h * 4, rr - 7), _uhr_pt(h * 4, rr + 7)
        body.append(f"<line x1='{a[0]:.1f}' y1='{a[1]:.1f}' x2='{b2[0]:.1f}' y2='{b2[1]:.1f}' stroke='{ui.TEXT_LEISE}' stroke-width='1.5'/>")
    for h, anchor, dx, dy in ((0, "middle", 0, -14), (6, "start", 14, 5), (12, "middle", 0, 26), (18, "end", -14, 5)):
        px, py = _uhr_pt(h * 4, rr)
        body.append(ui.text(px + dx, py + dy, str(h), anchor, weight="700", fill=ui.TEXT_STARK))
    # the most frequent window as an arc inside the ring: a clear cluster in full colour, else pale (a finding)
    if fenster:
        a0 = int(fenster["from_slot"])
        a1 = a0 + max(1, int(fenster["slots"]))
        stil = "stroke-width='8'" if w else "stroke-width='6' stroke-opacity='0.5'"
        body.append(f"<path d='{_bogen(a0, a1, rr - 15)}' fill='none' stroke='{ui.AKZENT}' {stil} stroke-linecap='round'/>")
    # the days: colour, size and distance by the height (the highest ones drawn last, on top)
    kws = [k for _, k, _, _ in top]
    lo, hi = min(kws), max(kws)
    for slot, kw, _, _ in sorted(top, key=lambda r: (inside(r[0]), r[1])):
        k = (kw - lo) / (hi - lo) if hi > lo else 1.0
        st = 0 if k < 1 / 3 else 1 if k < 2 / 3 else 2
        px, py = _uhr_pt(slot + 0.5, 64 + 20 * k)
        rand = "stroke-width='2.5'" if inside(slot) else "stroke-width='1' stroke-opacity='0.6'"
        body.append(f"<circle cx='{px:.1f}' cy='{py:.1f}' r='{UHR_GROESSE[st]:g}' fill='{UHR_HOEHE[st]}' stroke='{ui.TEXT_STARK}' {rand}/>")
    # the middle: the window and how many days lie in it
    if fenster:
        body.append(ui.text(cx, cy - 3, f"{fenster['start']}–{fenster['end']}", "middle", weight="700", size=ui.S_TEXT,
                            fill=ui.TEXT_STARK))
        body.append(ui.text(cx, cy + 15, x["clock_mid"].format(n=fenster["n"], of=fenster["of"]), "middle", fill=ui.TEXT_STARK))
    else:
        body.append(ui.text(cx, cy + 8, "–", "middle", weight="700", size=ui.S_GROSS, fill=ui.TEXT_STARK))
    # the line with the window (bold), the legend and three short lines how to read it
    y = cy + rr + 54
    if w:
        what = x["clock_what"].format(n=w["n"], of=w["of"], a=w["start"], b=w["end"])
        line = "➜ " + x["window_line"].format(n=w["n"], of=w["of"], a=w["start"], b=w["end"])
    elif bw:
        line = x["best_line"].format(a=bw["start"], b=bw["end"], n=bw["n"], of=bw["of"])
        what = line.rstrip(".")
    else:
        line = what = x["no_cluster"]
    lines = _zeilen(line, ui.S_TEXT, R - 4, 2, True)
    for k, ln in enumerate(lines):
        body.append(ui.text(4, y + k * 20, ln, size=ui.S_TEXT, weight="700", fill=ui.TEXT_STARK))
    y += (len(lines) - 1) * 20 + 26
    xx = 4.0
    for farbe, r in zip(UHR_HOEHE, UHR_GROESSE):
        body.append(f"<circle cx='{xx + r:.1f}' cy='{y - 4:.1f}' r='{r:g}' fill='{farbe}' stroke='{ui.TEXT_STARK}' "
                    f"stroke-width='1' stroke-opacity='0.6'/>")
        xx += 2 * r + 4
    body.append(ui.text(xx + 2, y, ui.fit(x["higher"], ui.MIN_SCHRIFT, R - xx - 2)))
    leg = []
    if w:
        leg = [("ring", ui.TEXT_STARK, x["in_window"]), ("quadrat", ui.AKZENT, x["arc"])]
    elif fenster:
        leg = [("quadrat", ui.AKZENT + "80", x["arc"])]
    yl = y
    if leg:
        lg, yl = _legend_y(y + 22, leg)
        body.append(lg)
    explain = [ln.format(n=len(top)) for ln in x["clock_explain"]]
    yy = yl + 4
    for ln in explain:
        yy += 18
        body.append(ui.text(4, yy, ui.fit(ln, ui.MIN_SCHRIFT, R - 4)))
    teile = [0, 0, 0, 0]
    for slot, _, _, _ in top:
        teile[_tageszeit(slot)] += 1
    best = max(top, key=lambda r: r[1])
    alt = x["clock_alt"].format(of=len(top), w=int(_f(p.get("window_days")) or 56) // 7, what=what, kw=_n(best[1], t), at=best[2])
    alt += " " + x["clock_parts"].format(list=", ".join(f"{x['parts'][k]} {n}" for k, n in enumerate(teile)))
    alt += " " + ". ".join(explain) + "."
    return ui.svg(yy + 10, alt, "".join(body)), alt


# ------------------------------------------------------------------------------------------------------------- limit test

def grenze_test(limit_test: Any, lang: str | None, currency: str | None = "EUR") -> tuple[str | None, str | None]:
    """What-if for a limit: tiles (days above the test limit, days above the set one), the daily peaks of the last 8 weeks as bars
    (above the test limit red with a cross), the test limit as a solid line and the set one dashed, each with its label; below
    it the demand charge and the note how it was counted."""
    t, x = _t(lang), _tb(lang)
    g = limit_test if isinstance(limit_test, dict) else {}
    xt, lim = _f(g.get("test_kw")), _f(g.get("limit_kw"))
    if not g.get("enough") or xt is None:
        return None, None
    rows = []
    for r in g.get("series") or []:
        try:
            rows.append((str(r[0]), max(0.0, _f(r[1]) or 0.0)))
        except (TypeError, IndexError):
            continue
    if not rows:
        return None, None
    n, o, ol = len(rows), int(_f(g.get("over_test")) or 0), g.get("over_limit")
    tiles = [(str(o), x["lt_days"], x["lt_over"].format(v=_n(xt, t)))]
    if lim is not None and ol is not None:
        tiles.append((str(int(ol)), x["lt_days"], x["lt_over"].format(v=_n(lim, t))))
    body = [ui.text(4, 20, x["lt_title"], weight="700", size=ui.S_TITEL, fill=ui.TEXT_STARK),
            ui.text(R, 20, x["lt_of"].format(n=n), "end"), ui.kacheln(32, tiles)]
    top, ph = 124.0, 110.0
    vmax = _vmax([v for _, v in rows], xt, lim)
    body.append(_scale(top, ph, vmax, t))
    bw = (R - L) / n
    for i, (_, v) in enumerate(rows):
        hh, red, bx = max(2.0, v / vmax * ph), v > xt, L + i * bw
        body.append(f"<rect x='{bx + 0.5:.1f}' y='{top + ph - hh:.1f}' width='{max(1.0, bw - 1.5):.1f}' height='{hh:.1f}' rx='1.5' "
                    f"fill='{ui.FEHLER if red else ui.AKZENT}'/>")
        if red:
            body.append(ui.text(bx + bw / 2, top + ph - hh - 4, "✕", "middle", fill=ui.FEHLER, weight="700"))
    yx = top + ph - xt / vmax * ph
    body.append(f"<line x1='{L}' y1='{yx:.1f}' x2='{R}' y2='{yx:.1f}' stroke='{ui.TEXT_STARK}' stroke-width='2.5'/>")
    same = lim is None or abs(lim - xt) < 0.05
    if not same:
        body.append(_dashed(L, R, top + ph - lim / vmax * ph))
    # the two lines named below the plot (a label on the plot would cover the bars): solid = test, dashed = the set limit
    y = top + ph + 40
    xx = 4.0
    lab = x["lt_same"].format(v=_n(xt, t)) if lim is not None and same else x["lt_test"].format(v=_n(xt, t))
    body.append(f"<line x1='{xx:.1f}' y1='{y - 4:.1f}' x2='{xx + 18:.1f}' y2='{y - 4:.1f}' stroke='{ui.TEXT_STARK}' stroke-width='2.5'/>")
    body.append(ui.text(xx + 24, y, lab, weight="700", fill=ui.TEXT_STARK))
    xx += 24 + ui.breite_von(lab, ui.MIN_SCHRIFT, True) + 16
    if not same:
        body.append(f"<line x1='{xx:.1f}' y1='{y - 4:.1f}' x2='{xx + 18:.1f}' y2='{y - 4:.1f}' stroke='{ui.TEXT_STARK}' "
                    f"stroke-width='1.5' stroke-dasharray='3 2'/>")
        body.append(ui.text(xx + 24, y, ui.fit(x["lt_limit"].format(v=_n(lim, t)), ui.MIN_SCHRIFT, R - xx - 24), fill=ui.TEXT_STARK))
    lg, y = _legend_y(y + 24, [("quadrat", ui.AKZENT, t["day_peak"]), ("quadrat", ui.FEHLER, "✕ " + x["lt_over"].format(v=_n(xt, t)))])
    body.append(lg)
    y += 30
    cost = g.get("cost") if isinstance(g.get("cost"), dict) else None
    cur = _cur(currency)
    lines: list[str] = []
    if cost and lim is not None:
        lines.append(x["lt_cost"].format(m=cost.get("months"), t=f"{_n(_f(cost.get('test')), t, 2)} {cur}", x=_n(xt, t),
                                         l=f"{_n(_f(cost.get('limit')), t, 2)} {cur}", g=_n(lim, t),
                                         d=_signed(_f(cost.get("difference")) or 0.0, t, cur)))
        if _f(cost.get("per_year")) is not None:
            lines.append(x["lt_year"].format(d=_signed(_f(cost["per_year"]), t, cur)))
    elif not cost:
        lines.append(x["lt_none_cost"])
    for s in lines:
        for ln in _zeilen(s, ui.MIN_SCHRIFT, R - 4, 2):
            body.append(ui.text(4, y, ln, fill=ui.TEXT_STARK))
            y += 18
    note = btext(lang, "lt_note")
    y += 6
    body.append(_info_zeichen(y))
    for ln in _zeilen(note, ui.MIN_SCHRIFT, R - 28, 2):
        body.append(ui.text(26, y, ln))
        y += 18
    alt = x["lt_alt"].format(o=o, n=n, x=_n(xt, t), g=_n(lim, t) if lim is not None else "–", ol=ol if ol is not None else "–")
    alt = " ".join([alt, *lines, note])
    return ui.svg(y, alt, "".join(body)), alt


# ------------------------------------------------------------------------------------------------------------- one day

def tag_im_detail(day: Any, lang: str | None) -> tuple[str | None, str | None]:
    """The chosen day: tiles (peak, real and observed interventions), its quarter hours as bars (above the limit red, the peak
    with a cross), up to four lines of the log of that day, the forecast log at the peak; what is not stored is named with an
    info sign."""
    t, x = _t(lang), _tb(lang)
    d = day if isinstance(day, dict) else {}
    try:
        dd = date.fromisoformat(str(d.get("date")))
    except (TypeError, ValueError):
        return None, None
    lim, kw, at = _f(d.get("limit_kw")), _f(d.get("peak_kw")), d.get("at")
    iv = d.get("interventions") if isinstance(d.get("interventions"), dict) else {}
    # no data of the day (only its peak): the interventions are unknown, shown as "–", never as 0
    real = int(_f(iv.get("real"))) if _f(iv.get("real")) is not None else None
    obs = int(_f(iv.get("observed"))) if _f(iv.get("observed")) is not None else None
    label = f"{t['wd'][dd.weekday()]} {dd:%d.%m.%Y}" if _de(t) else f"{t['wd'][dd.weekday()]} {dd.isoformat()}"
    tiles = [(_n(kw, t) if kw is not None else None, "kW", x["day_at"].format(at=at) if at else x["day_peak"]),
             (str(real) if real is not None else "–", "", f"{x['day_iv']} {x['day_real']}"),
             (str(obs) if obs is not None else "–", "", x["day_obs"])]
    body = [ui.text(4, 20, x["day_title"].format(d=label), weight="700", size=ui.S_TITEL, fill=ui.TEXT_STARK), ui.kacheln(32, tiles)]
    y = 98.0
    rows = []
    for q in d.get("quarters") or []:
        try:
            s, v = _slot(q[0]), _f(q[1])
        except (TypeError, IndexError):
            continue
        if s is not None and v is not None:
            rows.append((s, max(0.0, v)))
    if rows:
        top, ph = y + 8, 90.0
        vmax = _vmax([v for _, v in rows], lim)
        body.append(_scale(top, ph, vmax, t))
        bw = (R - L) / 96
        best = max(rows, key=lambda r: r[1])
        for s, v in rows:
            hh = max(2.0, v / vmax * ph)
            red = lim is not None and v > lim
            body.append(f"<rect x='{L + s * bw:.1f}' y='{top + ph - hh:.1f}' width='{bw - 0.6:.2f}' height='{hh:.1f}' rx='1' "
                        f"fill='{ui.FEHLER if red else ui.AKZENT}'/>")
            if (s, v) == best:
                body.append(ui.text(L + s * bw + bw / 2, top + ph - hh - 4, "✕" if red else "▲", "middle",
                                    fill=ui.FEHLER if red else ui.TEXT_STARK, weight="700"))
        if lim is not None:
            body.append(_dashed(L, R, top + ph - lim / vmax * ph))
        for h in (0, 6, 12, 18, 24):
            body.append(ui.text(L + h * 4 * bw, top + ph + 18, str(h), "end" if h == 24 else ("start" if h == 0 else "middle")))
        leg = [("quadrat", ui.AKZENT, t["quarter"])] + ([("strich", ui.TEXT_STARK, t["limit"].format(v=_n(lim, t)))] if lim is not None else [])
        lg, y = _legend_y(top + ph + 44, leg)
        body.append(lg)
        y += 6
    alts = []
    for line in (d.get("log") or [])[:4]:
        try:
            stamp, txt, shadow = str(line[0]), str(line[1]), bool(line[2])
        except (TypeError, IndexError):
            continue
        y += 20
        body.append(ui.text(4, y, stamp[:5], weight="700", fill=ui.TEXT_STARK))
        body.append(ui.text(52, y, ui.fit((x["obs_prefix"] + " " if shadow else "") + txt, ui.MIN_SCHRIFT, R - 52)))
        alts.append(f"{stamp[:5]} {txt}")
    proto = d.get("protocol") if isinstance(d.get("protocol"), dict) else {}
    pk = proto.get("peak") if isinstance(proto.get("peak"), dict) else None
    ptxt = ""
    if pk:
        def v(k: str) -> str:
            return _n(_f(pk.get(k)), t) if _f(pk.get(k)) is not None else "–"
        ptxt = x["day_proto"].format(at=pk.get("zeit") or "", m5=v("m5"), typ=v("typ"), hoch=v("hoch"), ende=v("ende"))
    elif proto.get("stored"):
        ptxt = x["day_proto_some"].format(n=int(_f(proto.get("rows")) or 0), k=int(_f(proto.get("flagged")) or 0))
    if ptxt:
        y += 8
        for ln in _zeilen(ptxt, ui.MIN_SCHRIFT, R - 4, 2):
            y += 18
            body.append(ui.text(4, y, ln, fill=ui.TEXT_STARK))
        alts.append(ptxt)
    missing = [str(m) for m in (d.get("missing") or []) if m]
    for m in missing:
        y += 26
        body.append(_info_zeichen(y))
        for k, ln in enumerate(_zeilen(m, ui.MIN_SCHRIFT, R - 28, 2)):
            if k:
                y += 18
            body.append(ui.text(26, y, ln))
    alt = x["day_alt" if real is not None and obs is not None else "day_alt_short"].format(
        d=f"{dd:%d.%m.%Y}" if _de(t) else dd.isoformat(), kw=_n(kw, t) if kw is not None else "–", at=f" ({at})" if at else "",
        r=real, o=obs)
    alt = "; ".join([alt, *alts, *missing]).rstrip(".") + ". " + berklaerung(lang, "day_alt")
    return ui.svg(y + 12, alt, "".join(body)), alt


# ------------------------------------------------------------------------------------------------------------- advice tiles

def ratschlaege(advice: Any, status: Any, lang: str | None) -> tuple[str | None, str | None]:
    """One tile per advice: a pill (suggestion or finding, with its sign), the title, the number with its unit, the reason in one
    sentence, the suggestion and the setting it means. Without advice: why not yet, one line per part."""
    x = _tb(lang)
    items = [a for a in advice if isinstance(a, dict) and a.get("title") and a.get("reason")] if isinstance(advice, list) else []
    reasons = [str(s) for s in status if s] if isinstance(status, list) else []
    if not items and not reasons:
        return None, None
    body: list[str] = []
    if not items:
        body.append(ui.text(4, 20, x["adv_none"], weight="700", size=ui.S_TITEL, fill=ui.TEXT_STARK))
        y = 26.0
        for s in reasons:
            y += 26
            body.append(_info_zeichen(y))
            for k, ln in enumerate(_zeilen(s, ui.MIN_SCHRIFT, R - 28, 3)):
                if k:
                    y += 18
                body.append(ui.text(26, y, ln, fill=ui.TEXT_STARK))
        alt = x["adv_none"] + ": " + " ".join(reasons)
        return ui.svg(y + 12, alt, "".join(body)), alt
    y, alts = 0.0, []
    for a in items:
        sugg = a.get("level") == "suggestion"
        farbe = ui.AKZENT if sugg else ui.INFO
        pill = ("➜ " + x["adv_sugg"]) if sugg else (ui.STATUS_ZEICHEN[ui.INFO] + " " + x["adv_info"])
        y0, yy, inner = y, y + 26, []
        pw = ui.breite_von(pill, ui.MIN_SCHRIFT, True) + 16
        # 0.16.2: a title too long for one line next to the pill goes on in a second line ("Time pattern of your pea…")
        title = _zeilen(a["title"], ui.S_TITEL, R - pw - 30, 2, True)
        inner.append(ui.text(16, yy, title[0] if title else "", weight="700", size=ui.S_TITEL, fill=ui.TEXT_STARK))
        inner.append(ui.marke(R - 8, yy, pill, farbe))
        for ln in title[1:]:
            yy += ui.S_TITEL + 6
            inner.append(ui.text(16, yy, ln, weight="700", size=ui.S_TITEL, fill=ui.TEXT_STARK))
        val, unit = str(a.get("value") or ""), str(a.get("unit") or "")
        if val:
            yy += 32
            vw = ui.breite_von(val, ui.S_GROSS, True)
            inner.append(ui.text(16, yy, val, weight="700", size=ui.S_GROSS, fill=ui.TEXT_STARK))
            inner.append(ui.text(22 + vw, yy, ui.fit(unit, ui.MIN_SCHRIFT, R - 40 - vw)))
            yy += 4
        for ln in _zeilen(a["reason"], ui.MIN_SCHRIFT, R - 30, 4):
            yy += 18
            inner.append(ui.text(16, yy, ln))
        if a.get("suggestion"):
            yy += 6
            for ln in _zeilen(a["suggestion"], ui.MIN_SCHRIFT, R - 30, 4, True):
                yy += 18
                inner.append(ui.text(16, yy, ln, weight="700", fill=ui.TEXT_STARK))
        if a.get("setting"):
            for ln in _zeilen(x["adv_setting"].format(s=a["setting"]), ui.MIN_SCHRIFT, R - 30, 2):
                yy += 18
                inner.append(ui.text(16, yy, ln))
        h = yy - y0 + 14
        body.append(f"<rect x='4' y='{y0:.1f}' width='{R - 4:.1f}' height='{h:.1f}' rx='12' fill='{ui.FLAECHE}' fill-opacity='0.10'/>"
                    f"<rect x='4' y='{y0:.1f}' width='5' height='{h:.1f}' rx='2.5' fill='{farbe}'/>")
        body.extend(inner)
        y = y0 + h + 10
        alts.append(" ".join(str(s) for s in (pill, a["title"] + ":", val, unit, a["reason"], a.get("suggestion") or "",
                                              x["adv_setting"].format(s=a["setting"]) if a.get("setting") else "") if s))
    alt = x["adv_alt"].format(list=" | ".join(alts))
    return ui.svg(y, alt, "".join(body)), alt


# ------------------------------------------------------------------------------------------------------------- fleet

def flotte(fleet: Any, lang: str | None) -> tuple[str | None, str | None]:
    """The fleet comparison, only for those who share anonymous data. Without fleet values (stage 1): the own month peak and a
    dashed, empty bar 'fleet: follows'. With values: the middle half of the fleet as a band, its middle as a mark and the own
    peak as a point, each labelled."""
    t, x = _t(lang), _tb(lang)
    f = fleet if isinstance(fleet, dict) else {}
    if not f.get("shared"):
        return None, None
    you = _f(f.get("your_peak_kw"))
    body = [ui.text(4, 20, x["fleet_title"], weight="700", size=ui.S_TITEL, fill=ui.TEXT_STARK),
            ui.kacheln(32, [(_n(you, t) if you is not None else None, "kW", x["fleet_you"])])]
    y = 124.0 if you is not None else 44.0
    med, a, b = _f(f.get("median_kw")), _f(f.get("p25_kw")), _f(f.get("p75_kw"))
    if f.get("available") and med is not None:
        vmax = max(v for v in (you, med, a, b, 1.0) if v is not None) * 1.15
        x0, x1 = 8.0, R - 8

        def px(v: float) -> float:
            return x0 + (x1 - x0) * max(0.0, min(vmax, v)) / vmax

        body.append(f"<rect x='{x0:.1f}' y='{y:.1f}' width='{x1 - x0:.1f}' height='14' rx='7' fill='{ui.FLAECHE}' fill-opacity='0.16'/>")
        if a is not None and b is not None and b > a:
            body.append(f"<rect x='{px(a):.1f}' y='{y:.1f}' width='{px(b) - px(a):.1f}' height='14' rx='7' fill='{ui.FLAECHE}' fill-opacity='0.45'/>")
        body.append(f"<rect x='{px(med) - 1.5:.1f}' y='{y - 6:.1f}' width='3' height='26' fill='{ui.TEXT_STARK}'/>")
        lab = x["fleet_mid"].format(v=_n(med, t))
        half = ui.breite_von(lab, ui.MIN_SCHRIFT, True) / 2
        body.append(ui.text(min(max(px(med), 4 + half), R - half), y + 40, lab, "middle", weight="700", fill=ui.TEXT_STARK))
        if you is not None:
            body.append(f"<circle cx='{px(you):.1f}' cy='{y + 7:.1f}' r='8' fill='{ui.AKZENT}' stroke='#ffffff' stroke-width='1.5'/>")
            lab = f"{x['you']} {_n(you, t)} kW"
            half = ui.breite_von(lab, ui.MIN_SCHRIFT, True) / 2
            body.append(ui.text(min(max(px(you), 4 + half), R - half), y - 12, lab, "middle", weight="700", fill=ui.TEXT_STARK))
        n = int(_f(f.get("households")) or 0)
        lg, yl = _legend_y(y + 70, [("quadrat", ui.FLAECHE, x["fleet_band"]), ("kreis", ui.AKZENT, x["you"])])
        body.append(lg)
        body.append(ui.text(4, yl + 22, x["fleet_from"].format(n=n)))
        rest = x["fleet_alt_data"].format(m=_n(med, t), a=_n(a, t) if a is not None else "–", b=_n(b, t) if b is not None else "–", n=n)
        y = yl + 32
    else:
        body.append(f"<rect x='8' y='{y:.1f}' width='{R - 16:.1f}' height='14' rx='7' fill='none' stroke='{ui.TEXT_LEISE}' "
                    f"stroke-width='1.5' stroke-dasharray='4 3'/>")
        body.append(ui.text(W / 2, y + 36, x["fleet_follows"], "middle", weight="700", fill=ui.TEXT_STARK))
        body.append(_info_zeichen(y + 64))
        body.append(ui.text(26, y + 64, ui.fit(x["fleet_wait"], ui.MIN_SCHRIFT, R - 28)))
        rest = x["fleet_wait"]
        y += 78
    alt = x["fleet_alt"].format(y=_n(you, t) if you is not None else "–", rest=rest)
    return ui.svg(y, alt, "".join(body)), alt
