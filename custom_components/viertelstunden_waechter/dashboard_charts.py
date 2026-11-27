"""The one graphic of the dashboard that is still built by the template (pure Python, no Home Assistant imports).

The card 'Sources compared' reads the grid sensor of the set-up live (its unit too), which no sensor of the guard holds, so it
stays a template. Since the dashboard in the design of Plugwhen it is 400 px wide, with no text below 13 px and the colours of
`ui_bausteine.py` (accent petrol). Every other graphic is drawn at the sensors (dashboard_bilder.py).
"""

from __future__ import annotations

try:
    from . import ui_bausteine as ui
except ImportError:  # imported as a plain module (tests)
    import ui_bausteine as ui


def _fill(template: str, **values: str) -> str:
    for key, value in values.items():
        template = template.replace(f"@{key}@", value)
    return template.strip()


def sources(ids: dict[str, str], title: str, own: str, evcc: str, counts: str, reserve: str, differ: str, twice: str, down: str) -> str:
    """The grid import from your sensor and from evcc as two bars (the source that counts in the accent), which source counts
    now, and warnings. Export counts as 0."""
    return _fill(
        "{% set a = states['@ST@'].attributes if states['@ST@'] else {} %}"
        "{% set src = a.get('grid_source') %}{% set e = a.get('grid_evcc_kw') %}"
        "{% set s = states('@GP@') | float(none) if '@GP@' else none %}{% set su = state_attr('@GP@', 'unit_of_measurement') if '@GP@' else none %}"
        "{% if s is not none and su == 'W' %}{% set s = s / 1000 %}{% elif s is not none and su == 'MW' %}{% set s = s * 1000 %}{% endif %}"
        "{% set sv = [s or 0, 0] | max %}{% set ev = [e or 0, 0] | max %}{% set vmax = [[sv, ev] | max * 1.2, 1] | max %}"
        "{% set L = 100 %}{% set bw = 210 %}"
        "{% set g = \"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 400 84' width='400' font-family='sans-serif'>"
        "<title>@TITLE@</title>"
        "<text x='4' y='27' fill='@STARK@' font-size='14' font-weight='700'>@OWN@</text>"
        "<rect x='\" ~ L ~ \"' y='14' width='\" ~ bw ~ \"' height='16' rx='8' fill='@FL@' fill-opacity='0.16'/>"
        "<rect x='\" ~ L ~ \"' y='14' width='\" ~ ([sv / vmax * bw, 4] | max if s is not none else 0) ~ \"' height='16' rx='8' fill='\" ~ ('@AK@' if src == 'sensor' else '@FL@') ~ \"'/>"
        "<text x='396' y='27' text-anchor='end' fill='@STARK@' font-size='14' font-weight='700'>\" ~ (('%.2f' | format(sv)) ~ ' kW' if s is not none else '–') ~ \"</text>"
        "<text x='4' y='67' fill='@STARK@' font-size='14' font-weight='700'>@EVCC@</text>"
        "<rect x='\" ~ L ~ \"' y='54' width='\" ~ bw ~ \"' height='16' rx='8' fill='@FL@' fill-opacity='0.16'/>"
        "<rect x='\" ~ L ~ \"' y='54' width='\" ~ ([ev / vmax * bw, 4] | max if e is not none else 0) ~ \"' height='16' rx='8' fill='\" ~ ('@AK@' if src == 'evcc' else '@FL@') ~ \"'/>"
        "<text x='396' y='67' text-anchor='end' fill='@STARK@' font-size='14' font-weight='700'>\" ~ (('%.2f' | format(ev)) ~ ' kW' if e is not none else '–') ~ \"</text>"
        "</svg>\" %}"
        "**@TITLE@** · @COUNTS@: {{ '@OWN@' if src == 'sensor' else ('@EVCC@ (@RESERVE@)' if src == 'evcc' and '@GP@' else ('@EVCC@' if src == 'evcc' else '–')) }}\n\n"
        "![](data:image/svg+xml;utf8,{{ g | urlencode }})"
        "{% if e is none %}\n\nⓘ @DOWN@{% endif %}"
        "{% if a.get('sources_differ') %}\n\n⚠️ @DIFFER@{% endif %}"
        "{% if a.get('wallbox_twice') %}\n\n⚠️ @TWICE@ ({{ a.get('wallbox_twice') }}){% endif %}",
        ST=ids["status"], GP=ids.get("grid_power_sensor", ""), TITLE=title, OWN=own, EVCC=evcc, COUNTS=counts, RESERVE=reserve,
        DIFFER=differ, TWICE=twice, DOWN=down, STARK=ui.TEXT_STARK, FL=ui.FLAECHE, AK=ui.AKZENT,
    )
