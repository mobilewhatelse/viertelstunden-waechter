"""Switch-over hint "observe -> active" and the voluntary effect counts (0.16.2). Pure Python, no Home Assistant imports.

Part A, local only (nothing of it is sent): in the mode *Observe* the guard counts per day in how many quarter hours it would have
intervened (`viertel`, each quarter hour once) and the largest forecast overshoot of the limit (`max_ueber_kw`, to 0.1 kW), kept
30 days in the store `usage` under `beobachtet`. From that the dashboard card (`karte`): case 1 with a device set up, from 3 days
of observing and at least 1 such quarter hour in the last 7 days; case 2 without any device. The guard never switches itself to
*Active*.

Part B, only with *Share anonymous data*: `nutzung` gives rough classes of these counts for the weekly statistics (key
`einrichtung.nutzung`), never a value, a time or a date. Kept for it (7 days, under `wirkung`): per day the quarter hours in
which the guard really intervened in the mode *Active* (`eingriffe`) and the finished quarter hours above the limit (`ueber`).

Store keys (all in `usage`, an older version keeps them untouched and ignores them): `beobachtet`, `wirkung`, `gezaehlt` (the
last counted quarter hour per counter, so a restart in the middle of a quarter hour does not count it twice), `schon_aktiv`,
`hinweis_gezeigt`.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

TAGE_BEOBACHTET = 30     # days kept of the observe counts
TAGE_WIRKUNG = 7         # days kept of the counts for part B, and the window "last 7 days"
MIN_TAGE = 3             # case 1 of the card: at least this many days observed ...
MIN_VIERTEL = 1          # ... and at least this many "would have intervened" quarter hours in the last 7 days

# the only keys of `einrichtung.nutzung` (a test checks that nothing else is ever sent)
ERLAUBT = frozenset({"tage_beobachtet", "haette_eingegriffen_7d", "eingriffe_7d", "ueber_grenze_7d", "schon_aktiv_gewesen", "hinweis"})
TAGE_KLASSEN = ((0, "0"), (3, "1-3"), (14, "4-14"))          # up to n -> class, above ">14"
VIERTEL_KLASSEN = ((0, "0"), (5, "1-5"), (20, "6-20"))       # up to n -> class, above ">20"


def _tag(t: datetime) -> str:
    return t.strftime("%Y-%m-%d")


def viertel(t: datetime) -> datetime:
    """Start of the quarter hour of `t`."""
    return t.replace(minute=(t.minute // 15) * 15, second=0, microsecond=0)


def _int(v: Any) -> int:
    try:
        return max(0, int(v))
    except (TypeError, ValueError):
        return 0


def _float(v: Any) -> float:
    try:
        return max(0.0, float(v))
    except (TypeError, ValueError):
        return 0.0


def _tage(usage: dict[str, Any], key: str) -> dict[str, dict[str, Any]]:
    """The per-day dict under `key`, repaired: a broken store starts again (never an error in the cycle)."""
    d = usage.get(key)
    if not isinstance(d, dict):
        d = {}
    d = {str(k): v for k, v in d.items() if isinstance(v, dict)}
    usage[key] = d
    return d


def _kuerzen(d: dict[str, Any], now: datetime, tage: int) -> None:
    erste = _tag(now - timedelta(days=tage - 1))
    for k in [k for k in d if k < erste]:
        del d[k]


def _neues_viertel(usage: dict[str, Any], zaehler: str, q: datetime) -> bool:
    """Is quarter hour `q` not yet counted for `zaehler`? Then it is marked as counted."""
    g = usage.get("gezaehlt")
    if not isinstance(g, dict):
        g = usage["gezaehlt"] = {}
    iso = q.isoformat()
    if g.get(zaehler) == iso:
        return False
    g[zaehler] = iso
    return True


def beobachten(usage: dict[str, Any], now: datetime, wuerde_eingreifen: bool, ueber_kw: float | None) -> bool:
    """One cycle in the mode *Observe*: the day counts as observed; with "would intervene" the quarter hour counts once and the
    overshoot (forecast minus limit, 0 if below) keeps the largest of the day. Returns whether the store changed."""
    tage = _tage(usage, "beobachtet")
    tag = _tag(now)
    alt = tage.get(tag)
    e = {"viertel": _int((alt or {}).get("viertel")), "max_ueber_kw": round(_float((alt or {}).get("max_ueber_kw")), 1)}
    if wuerde_eingreifen:
        if _neues_viertel(usage, "beobachtet", viertel(now)):
            e["viertel"] += 1
        e["max_ueber_kw"] = max(e["max_ueber_kw"], round(_float(ueber_kw), 1))
    changed = alt != e
    tage[tag] = e
    _kuerzen(tage, now, TAGE_BEOBACHTET)
    return changed


def _wirkung_plus(usage: dict[str, Any], tag_von: datetime, feld: str) -> None:
    tage = _tage(usage, "wirkung")
    e = tage.setdefault(_tag(tag_von), {})
    e[feld] = _int(e.get(feld)) + 1
    _kuerzen(tage, tag_von, TAGE_WIRKUNG)


def eingriff(usage: dict[str, Any], now: datetime, greift_ein: bool) -> bool:
    """One cycle in the mode *Active*: a quarter hour in which the guard really intervenes counts once."""
    if not greift_ein or not _neues_viertel(usage, "eingriff", viertel(now)):
        return False
    _wirkung_plus(usage, now, "eingriffe")
    return True


def ueber_grenze(usage: dict[str, Any], start: datetime, kw: float, grenze_kw: float) -> bool:
    """A finished quarter hour (its start `start`): counts once when its import was above the limit."""
    if not kw > grenze_kw or not _neues_viertel(usage, "ueber", viertel(start)):
        return False
    _wirkung_plus(usage, start, "ueber")
    return True


def aktiv_merken(usage: dict[str, Any]) -> bool:
    """The guard ran in the mode *Active* (kept for good, also after switching back to *Observe*)."""
    if usage.get("schon_aktiv") is True:
        return False
    usage["schon_aktiv"] = True
    return True


def schon_aktiv(usage: dict[str, Any]) -> bool:
    return usage.get("schon_aktiv") is True


def _summe(usage: dict[str, Any], key: str, feld: str, now: datetime) -> int:
    erste = _tag(now - timedelta(days=TAGE_WIRKUNG - 1))
    d = usage.get(key)
    if not isinstance(d, dict):
        return 0
    return sum(_int(v.get(feld)) for k, v in d.items() if isinstance(v, dict) and erste <= str(k) <= _tag(now))


def _max_ueber(usage: dict[str, Any], now: datetime) -> float:
    erste = _tag(now - timedelta(days=TAGE_WIRKUNG - 1))
    d = usage.get("beobachtet")
    if not isinstance(d, dict):
        return 0.0
    return max([round(_float(v.get("max_ueber_kw")), 1) for k, v in d.items()
                if isinstance(v, dict) and erste <= str(k) <= _tag(now)] or [0.0])


def tage_beobachtet(usage: dict[str, Any], now: datetime) -> int:
    """Days observed within the last 30 days (also when nothing was counted since, e.g. after switching to *Active*)."""
    erste = _tag(now - timedelta(days=TAGE_BEOBACHTET - 1))
    d = usage.get("beobachtet")
    return sum(1 for k, v in d.items() if isinstance(v, dict) and erste <= str(k) <= _tag(now)) if isinstance(d, dict) else 0


def karte(usage: dict[str, Any], now: datetime, beobachtet: bool, geraete: int, angelegt: int = 0) -> dict[str, Any] | None:
    """What the dashboard card shows, or None. Only in the mode *Observe*. `geraete`: devices the guard can act on (not on
    *Observe only*), `angelegt`: all devices set up (review 4, fund 2). Case 2 ("kein_geraet"): none to act on; with devices that
    are all on *Observe only* it carries `nur_beobachten`. Case 1 ("aktiv_vorschlag"): from MIN_TAGE days observed and MIN_VIERTEL
    quarter hours in the last 7 days."""
    if not beobachtet:
        return None
    if geraete <= 0:
        return {"fall": "kein_geraet", "nur_beobachten": True} if angelegt > 0 else {"fall": "kein_geraet"}
    n, tage = _summe(usage, "beobachtet", "viertel", now), tage_beobachtet(usage, now)
    if tage < MIN_TAGE or n < MIN_VIERTEL:
        return None
    return {"fall": "aktiv_vorschlag", "viertel": n, "max_ueber_kw": _max_ueber(usage, now), "tage": tage}


def hinweis_merken(usage: dict[str, Any], k: dict[str, Any] | None, ausgeblendet: bool) -> bool:
    """The card was shown (its conditions held while the switch *Hide the hint* was off): kept for the class `hinweis`."""
    if k is None or ausgeblendet or usage.get("hinweis_gezeigt") is True:
        return False
    usage["hinweis_gezeigt"] = True
    return True


def _klasse(n: int, klassen: tuple[tuple[int, str], ...], darueber: str) -> str:
    for bis, name in klassen:
        if n <= bis:
            return name
    return darueber


def klasse_tage(n: int) -> str:
    return _klasse(n, TAGE_KLASSEN, ">14")


def klasse_viertel(n: int) -> str:
    return _klasse(n, VIERTEL_KLASSEN, ">20")


def nutzung(usage: dict[str, Any], now: datetime, ausgeblendet: bool) -> dict[str, Any]:
    """The rough classes for the weekly statistics (only with *Share anonymous data*): exactly the keys of ERLAUBT."""
    return {
        "tage_beobachtet": klasse_tage(tage_beobachtet(usage, now)),
        "haette_eingegriffen_7d": klasse_viertel(_summe(usage, "beobachtet", "viertel", now)),
        "eingriffe_7d": klasse_viertel(_summe(usage, "wirkung", "eingriffe", now)),
        "ueber_grenze_7d": klasse_viertel(_summe(usage, "wirkung", "ueber", now)),
        "schon_aktiv_gewesen": schon_aktiv(usage),
        "hinweis": "ausgeblendet" if ausgeblendet else "gezeigt" if usage.get("hinweis_gezeigt") is True else "nie",
    }
