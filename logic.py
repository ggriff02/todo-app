"""
Plain helper functions (no database, no Shiny): dates, labels, follow-up rules, colors.
"""
import colorsys
import math
import re
from datetime import date, timedelta

from htmltools import HTML

# ------------------------------------------------------------------ palette & categories
CATEGORY_COLORS = {
    "#D89684": "Terracotta",
    "#597B60": "Fern",
    "#96AB88": "Sage",
    "#CFC49D": "Khaki",
    "#40534D": "Forest",
    "#B5715F": "Clay",
    "#9C9468": "Olive",
}
NO_CAT_COLOR = "#B8B2A2"
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

# How each shade in a color family differs from the category color (lightness, dark -> light).
# Index 2 is the category color itself.
SHADE_STEPS = [-0.17, -0.085, 0.0, 0.07, 0.135, 0.19]


def _hex_to_hls(hex_color):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return colorsys.rgb_to_hls(r, g, b)


def _hls_to_hex(h, l, s):
    r, g, b = colorsys.hls_to_rgb(h, l, s)
    return "#{:02X}{:02X}{:02X}".format(round(r * 255), round(g * 255), round(b * 255))


def color_family(base_hex: str):
    """Six related shades of a category color, darkest to lightest."""
    h, l, s = _hex_to_hls(base_hex)
    out = []
    for step in SHADE_STEPS:
        if step == 0:
            out.append(base_hex.upper())
            continue
        light = min(max(l + step, 0.18), 0.86)
        sat = s * (1 - max(step, 0) * 0.35)       # lighter shades a little softer, like ink washes
        out.append(_hls_to_hex(h, light, sat))
    return out


def ink(hex_color: str) -> str:
    """A deeper version of a pale color, for thin lines (check circles) that must stay visible."""
    h, l, s = _hex_to_hls(hex_color)
    return hex_color if l <= 0.66 else _hls_to_hex(h, 0.58, min(1.0, s * 1.1))


def project_color(project, cat):
    if not cat:
        return NO_CAT_COLOR
    if not project:
        return cat["color"]
    return color_family(cat["color"])[max(0, min(project["shade"], 5))]

# ------------------------------------------------------------------ dates
def parse_day(value):
    """'YYYY-MM-DD' -> date, or None if empty/invalid."""
    try:
        return date.fromisoformat(value) if value else None
    except (TypeError, ValueError):
        return None


def week_start(d: date) -> date:
    """Monday of the week containing d."""
    return d - timedelta(days=d.weekday())


def short(d, today: date) -> str:
    """'Dec 4', with the year only when it isn't this year."""
    d = parse_day(d) if isinstance(d, str) else d
    if not d:
        return ""
    return f"{d:%b} {d.day}" + (f", {d.year}" if d.year != today.year else "")


def due_label(due: date, today: date):
    """Friendly deadline text plus a style class: overdue / today / soon / later."""
    days = (due - today).days
    if days < 0:
        return f"Overdue · {due:%b} {due.day}", "overdue"
    if days == 0:
        return "Due today", "today"
    if days == 1:
        return "Due tomorrow", "soon"
    if days < 7:
        return f"Due {due:%a}", "soon"
    return f"Due {short(due, today)}", "later"


# ------------------------------------------------------------------ colors & small graphics
def text_on(hex_color: str) -> str:
    """Pick dark or cream text so labels stay readable on any category color."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#2F3D38" if (0.299 * r + 0.587 * g + 0.114 * b) / 255 > 0.55 else "#FDF1DB"


def ring(progress: int, target: int, color: str):
    """Small circular progress meter."""
    r = 20
    circ = 2 * math.pi * r
    frac = min(progress / target, 1) if target else 0
    check = ('<path d="M18 27 l6 6 l11 -13" fill="none" stroke="{c}" stroke-width="3.2" '
             'stroke-linecap="round" stroke-linejoin="round"/>').format(c=color) if frac >= 1 else ""
    arc = (f'<circle cx="26" cy="26" r="{r}" fill="none" stroke="{color}" stroke-width="5" '
           f'stroke-linecap="round" stroke-dasharray="{circ * frac:.1f} {circ:.1f}" '
           f'transform="rotate(-90 26 26)"/>') if frac > 0 else ""
    return HTML(
        '<svg class="ring" width="52" height="52" viewBox="0 0 52 52" aria-hidden="true">'
        f'<circle cx="26" cy="26" r="{r}" fill="none" stroke="#EADFC4" stroke-width="5"/>'
        f'{arc}{check}</svg>'
    )


# ------------------------------------------------------------------ companies
def company_names(tasks):
    """Companies you've used on tasks, for the type-ahead suggestions."""
    names = {}
    for t in tasks:
        n = (t.get("company") or "").strip()
        if n and n.lower() not in names:
            names[n.lower()] = n
    return sorted(names.values(), key=str.lower)
