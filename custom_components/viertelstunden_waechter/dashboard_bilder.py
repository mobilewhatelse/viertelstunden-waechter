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
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

try:  # inside Home Assistant the module lives in a package, the tests import it flat
    from . import ui_bausteine as ui
    from .messages import OBSERVED_PREFIXES
except ImportError:  # pragma: no cover
    import ui_bausteine as ui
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

        iv_title="Letzte Eingriffe heute", iv_obs="beobachtet", iv_real="geschaltet",
        w_learn="Wetterkorrektur lernt", w_from="gelernt aus {a} Tagen mit Temperatur", w_on_title="Wetterkorrektur wirkt", w_days="{a} von {b} Tagen mit Temperatur",
        w_heat="Heizen", w_cool="Kühlen", w_fit="Güte", w_out="außen", w_wait="wirkt ab 14 Tagen",
        w_alt="Wetterkorrektur: {d} von 14 Tagen gelernt{rest}",
        c_ok="alles gut", c_learn="lernt noch", c_none="kein Check", c_warn="Warnung", c_hint="Hinweis",
        c_of="{a} von {b} {what}", c_alt="Geräte-Check: {list}",
        c_charges="gemessenen Ladungen", c_swings="Ladehüben ab 40 %", c_runs="Läufen ab 10 Minuten",
        c_heat="Heiztagen unter 15 °C", c_days="Tagen mit Verbrauch",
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

        iv_title="Latest interventions today", iv_obs="observed", iv_real="switched",
        w_learn="Weather correction learns", w_from="learned from {a} days with temperature", w_on_title="Weather correction works", w_days="{a} of {b} days with temperature",
        w_heat="Heating", w_cool="Cooling", w_fit="Fit", w_out="outdoor", w_wait="works from 14 days",
        w_alt="Weather correction: {d} of 14 days learned{rest}",
        c_ok="all fine", c_learn="still learning", c_none="no check", c_warn="warning", c_hint="note",
        c_of="{a} of {b} {what}", c_alt="Device check: {list}",
        c_charges="measured charges", c_swings="charge swings of 40 %+", c_runs="runs of 10 min+",
        c_heat="heating days below 15 °C", c_days="days with use",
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
    body.append(f"<circle cx='14' cy='{y + 40:.1f}' r='10' fill='{farbe}' fill-opacity='0.85'/>")
    body.append(ui.text(14, y + 44.5, zeichen, "middle", fill="#fafafa", weight="700"))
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


def eingriffe(lines: Any, lang: str | None, n: int = 6) -> tuple[str | None, str | None]:
    """The latest entries of today's log as a timeline. An entry is `(stamp, text, shadow)` (the sensor hands the `shadow`
    mark of the log through) or a line as coordinator.log_lines writes it ('HH:MM:SS  text', an observed one with
    '(beobachtet) ' / '(observed) ' in front, see messages.log_line)."""
    t = _t(lang)
    stages = []
    for line in (lines or [])[:n]:
        if isinstance(line, (tuple, list)) and len(line) == 3:
            stamp, text, observed = str(line[0] or ""), str(line[1] or ""), bool(line[2])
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
        title, rest = _split(text, ui.S_TEXT + 1, ui.BREITE - 4 - 136 - 6, True)
        stages.append({"main": stamp[:5], "sub": t["iv_obs"] if observed else t["iv_real"], "title": title, "line": rest,
                       "colour": ui.TEXT_LEISE if observed else ui.AKZENT, "filled": not observed, "dashed": observed,
                       "_alt": f"{stamp[:5]} {text}"})
    if not stages:
        return None, None
    alt = t["iv_title"] + ": " + "; ".join(x.pop("_alt") for x in stages)
    return ui.zeitstrahl(t["iv_title"], stages, alt), alt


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
    title = t["w_on_title"] if active else t["w_learn"]
    body = [ui.text(4, 22, title, weight="700", size=ui.S_TITEL, fill=ui.TEXT_STARK)]
    temp = _f(w.get("temperature_now"))
    if temp is not None:
        body.append(ui.text(R, 22, f"{_n(temp, t)} °C {t['w_out']}", "end", weight="700", size=ui.S_TITEL, fill=ui.TEXT_STARK))
    body.append(ui.fortschritt(4, 36, R - 4, [(min(days, 14), ui.OK if active else ui.AKZENT)], maximum=14))
    body.append(ui.text(4, 72, t["w_from"].format(a=days) if active else t["w_days"].format(a=days, b=14) + " · " + t["w_wait"]))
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
    alt = (t["w_from"].format(a=days) if active else t["w_alt"].format(d=days, rest="")) + rest
    return ui.svg(y + 10, alt, "".join(body)), alt


# ------------------------------------------------------------------------------------------------------------- device check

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


def geraete(devices: Any, lang: str | None) -> tuple[str | None, str | None]:
    """One row per device: the name and a status pill with its sign; learning: a bar 'have of need'; found: its sentences."""
    t = _t(lang)
    rows = [d for d in (devices or []) if isinstance(d, dict) and d.get("name")]
    if not rows:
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
            farbe, label = ui.FLAECHE, t["c_none"]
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
            for k in range(3):   # up to three lines, the rest cut (whole in the alt text)
                line, rest = _split(rest, ui.MIN_SCHRIFT, R - 24)
                body.append(ui.text(22, y + 4, ui.fit(line + (" " + rest if k == 2 and rest else ""), ui.MIN_SCHRIFT, R - 22),
                                    fill=ui.TEXT_STARK))
                if not rest:
                    break
                y += 18
            y += 22
            alt += f"; {f['text']}"
        y += 8
        alts.append(alt)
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
