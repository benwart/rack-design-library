"""Unified v2.2.0 mm-accurate SVG vector glyphs for all 50 standard PortConnectors.

Ported directly from ``rack-design/packages/core/src/render/port-icons.ts`` (v2.3.0+)
using concrete hex colors (safe for ``resvg_py`` rasterization) and strict
``ALLOWED_SVG_TAGS`` / ``ALLOWED_SVG_ATTRIBUTES`` (only ``data-gender`` for gendered
connectors; no CSS vars).
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET

from rack_design_library.logic.port_standards import get_port_standard, resolve_port_gender
from rack_design_library.models import (
    AudioSignalLevel,
    AvProtocol,
    CableCategory,
    PortDirection,
    PortGender,
    PortRotationDeg,
    default_cable_category,
    downcast_connector,
)

SVG_NS = "http://www.w3.org/2000/svg"

_DEFAULT_FILL = "#090d16"
_CATEGORY_STROKE: dict[str, str] = {
    "power": "#f97316",
    "av": "#eab308",
    "video": "#eab308",
    "audio": "#eab308",
    "lighting": "#eab308",
    "data": "#38bdf8",
}
_VALID_ROTATIONS: frozenset[int] = frozenset({0, 90, 180, 270})


def _fmt(value: float) -> str:
    formatted = f"{value:.3f}".rstrip("0").rstrip(".")
    return "0" if formatted in ("", "-0") else formatted


def _el(
    parent: ET.Element,
    tag: str,
    attrib: dict[str, str] | None = None,
) -> ET.Element:
    return ET.SubElement(parent, f"{{{SVG_NS}}}{tag}", attrib or {})


def _default_stroke_for_connector(connector: str, category: str | None = None) -> str:
    resolved_cat = category or default_cable_category(connector)
    return _CATEGORY_STROKE.get(resolved_cat, "#38bdf8")


def _draw_d_series_flange(
    parent: ET.Element,
    cx: float,
    cy: float,
    w: float,
    h: float,
    stroke: str,
    fill: str,
) -> None:
    """Shared Neutrik D-series mounting flange (26.0 x 31.0 mm) with diagonal screw holes."""
    screw_dx = w / 2.0 - 3.5
    screw_dy = h / 2.0 - 3.5
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": "2",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "0.9",
        },
    )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx - screw_dx),
            "cy": _fmt(cy - screw_dy),
            "r": "1.4",
            "fill": "none",
            "stroke": stroke,
            "stroke-width": "0.75",
        },
    )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx + screw_dx),
            "cy": _fmt(cy + screw_dy),
            "r": "1.4",
            "fill": "none",
            "stroke": stroke,
            "stroke-width": "0.75",
        },
    )


def _draw_d_series_release_latch(parent: ET.Element, cx: float, cy: float, stroke: str) -> None:
    """Upper-right push-release latch tab on female Neutrik D-series (clears diagonal screws)."""
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx + 4.8),
            "y": _fmt(cy - 13.6),
            "width": "4.4",
            "height": "5.2",
            "rx": "0.9",
            "fill": stroke,
        },
    )


def _draw_d_sub_flange(
    parent: ET.Element,
    cx: float,
    cy: float,
    w: float,
    h: float,
    stroke: str,
    fill: str,
) -> None:
    """Shared D-sub mounting flange (DE-15/DE-9 30.8x12.55 mm, DB-25 53.05x12.55 mm)."""
    mount_offset = w / 2.0 - 3.0
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": "2.2",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "0.85",
        },
    )
    for sign in (-1.0, 1.0):
        _el(
            parent,
            "circle",
            {
                "cx": _fmt(cx + sign * mount_offset),
                "cy": _fmt(cy),
                "r": "1.5",
                "fill": fill,
                "stroke": stroke,
                "stroke-width": "0.8",
            },
        )


def _draw_rj45(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    hw, hh = w / 2.0, h / 2.0
    x_l, x_r = _fmt(cx - hw), _fmt(cx + hw)
    x_nl, x_nr = _fmt(cx - w * 0.23), _fmt(cx + w * 0.23)
    y_top, y_step, y_bot = _fmt(cy - hh), _fmt(cy - hh + h * 0.24), _fmt(cy + hh)
    d = (
        f"M {x_nl} {y_top} L {x_nr} {y_top} L {x_nr} {y_step} "
        f"L {x_r} {y_step} L {x_r} {y_bot} L {x_l} {y_bot} "
        f"L {x_l} {y_step} L {x_nl} {y_step} Z"
    )
    _el(
        parent,
        "path",
        {"d": d, "fill": fill, "stroke": stroke, "stroke-width": "1", "stroke-linejoin": "round"},
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx - hw + 2.2),
            "y1": _fmt(cy + hh - 2.2),
            "x2": _fmt(cx + hw - 2.2),
            "y2": _fmt(cy + hh - 2.2),
            "stroke": stroke,
            "stroke-width": "0.9",
            "stroke-dasharray": "0.9 0.9",
        },
    )


def _draw_sfp(
    parent: ET.Element,
    cx: float,
    cy: float,
    w: float,
    h: float,
    stroke: str,
    fill: str,
    *,
    is_qsfp: bool,
) -> None:
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": "0.8",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx - w / 2.0 + 1.6),
            "y1": _fmt(cy - h * 0.16),
            "x2": _fmt(cx + w / 2.0 - 1.6),
            "y2": _fmt(cy - h * 0.16),
            "stroke": stroke,
            "stroke-width": "0.8",
        },
    )
    if is_qsfp:
        _el(
            parent,
            "line",
            {
                "x1": _fmt(cx),
                "y1": _fmt(cy - h / 2.0 + 1.0),
                "x2": _fmt(cx),
                "y2": _fmt(cy + h / 2.0 - 1.0),
                "stroke": stroke,
                "stroke-width": "0.8",
            },
        )
    else:
        _el(
            parent,
            "rect",
            {
                "x": _fmt(cx - 2.4),
                "y": _fmt(cy + 0.8),
                "width": "4.8",
                "height": "2",
                "fill": stroke,
            },
        )


def _draw_sfp28(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": "0.8",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx - w / 2.0 + 1.6),
            "y1": _fmt(cy - 1.5),
            "x2": _fmt(cx + w / 2.0 - 1.6),
            "y2": _fmt(cy - 1.5),
            "stroke": stroke,
            "stroke-width": "0.8",
        },
    )
    for dx in (-2.8, 2.8):
        _el(
            parent,
            "line",
            {
                "x1": _fmt(cx + dx),
                "y1": _fmt(cy - h / 2.0),
                "x2": _fmt(cx + dx),
                "y2": _fmt(cy - 1.5),
                "stroke": stroke,
                "stroke-width": "0.8",
            },
        )
    _el(
        parent,
        "rect",
        {"x": _fmt(cx - 2.4), "y": _fmt(cy + 0.8), "width": "4.8", "height": "2", "fill": stroke},
    )


def _draw_qsfp_plus(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    body_h = h - 1.2
    top_y = cy - h / 2.0
    bot_y = top_y + body_h
    pull_tab = (
        f"M {_fmt(cx - 3.2)} {_fmt(bot_y)} L {_fmt(cx - 2.2)} {_fmt(cy + h / 2.0)} "
        f"L {_fmt(cx + 2.2)} {_fmt(cy + h / 2.0)} L {_fmt(cx + 3.2)} {_fmt(bot_y)}"
    )
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(top_y),
            "width": _fmt(w),
            "height": _fmt(body_h),
            "rx": "0.8",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx - w / 2.0 + 1.8),
            "y1": _fmt(top_y + body_h * 0.38),
            "x2": _fmt(cx + w / 2.0 - 1.8),
            "y2": _fmt(top_y + body_h * 0.38),
            "stroke": stroke,
            "stroke-width": "0.8",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx),
            "y1": _fmt(top_y + 1.0),
            "x2": _fmt(cx),
            "y2": _fmt(bot_y - 1.0),
            "stroke": stroke,
            "stroke-width": "0.8",
        },
    )
    _el(
        parent,
        "path",
        {
            "d": pull_tab,
            "fill": "none",
            "stroke": stroke,
            "stroke-width": "0.9",
            "stroke-linejoin": "round",
        },
    )


def _draw_qsfp28(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": "0.8",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx - w / 2.0 + 1.8),
            "y1": _fmt(cy - 1.3),
            "x2": _fmt(cx + w / 2.0 - 1.8),
            "y2": _fmt(cy - 1.3),
            "stroke": stroke,
            "stroke-width": "0.8",
        },
    )
    for dx in (-3.2, 3.2):
        _el(
            parent,
            "line",
            {
                "x1": _fmt(cx + dx),
                "y1": _fmt(cy - h / 2.0 + 1.0),
                "x2": _fmt(cx + dx),
                "y2": _fmt(cy + h / 2.0 - 1.0),
                "stroke": stroke,
                "stroke-width": "0.85",
            },
        )


def _draw_qsfp_dd(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": "0.9",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx),
            "y1": _fmt(cy - h / 2.0 + 0.9),
            "x2": _fmt(cx),
            "y2": _fmt(cy + h / 2.0 - 0.9),
            "stroke": stroke,
            "stroke-width": "0.8",
        },
    )
    for dy in (-1.7, 1.7):
        _el(
            parent,
            "line",
            {
                "x1": _fmt(cx - w / 2.0 + 2.0),
                "y1": _fmt(cy + dy),
                "x2": _fmt(cx + w / 2.0 - 2.0),
                "y2": _fmt(cy + dy),
                "stroke": stroke,
                "stroke-width": "0.9",
                "stroke-dasharray": "1.2 1.0",
            },
        )


def _draw_duplex_fiber(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    pad_x = max(1.4, w * 0.1)
    gap = max(1.2, w * 0.08)
    sock_w = (w - pad_x * 2.0 - gap) / 2.0
    sock_h = h * 0.54
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": "0.9",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
        },
    )
    for sx in (cx - w / 2.0 + pad_x, cx + gap / 2.0):
        _el(
            parent,
            "rect",
            {
                "x": _fmt(sx),
                "y": _fmt(cy - sock_h / 2.0),
                "width": _fmt(sock_w),
                "height": _fmt(sock_h),
                "rx": "0.5",
                "fill": "none",
                "stroke": stroke,
                "stroke-width": "0.9",
            },
        )


def _draw_hdmi(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    hw, hh, chamfer = w / 2.0, h / 2.0, 2.0
    points = " ".join(
        [
            f"{_fmt(cx - hw)},{_fmt(cy - hh)}",
            f"{_fmt(cx + hw)},{_fmt(cy - hh)}",
            f"{_fmt(cx + hw)},{_fmt(cy + hh - chamfer)}",
            f"{_fmt(cx + hw - chamfer)},{_fmt(cy + hh)}",
            f"{_fmt(cx - hw + chamfer)},{_fmt(cy + hh)}",
            f"{_fmt(cx - hw)},{_fmt(cy + hh - chamfer)}",
        ]
    )
    _el(
        parent,
        "polygon",
        {
            "points": points,
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "0.95",
            "stroke-linejoin": "round",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx - hw + 2.4),
            "y1": _fmt(cy),
            "x2": _fmt(cx + hw - 2.4),
            "y2": _fmt(cy),
            "stroke": stroke,
            "stroke-width": "0.95",
        },
    )


def _draw_displayport(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    hw, hh, chamfer = w / 2.0, h / 2.0, 2.4
    points = " ".join(
        [
            f"{_fmt(cx - hw)},{_fmt(cy - hh)}",
            f"{_fmt(cx + hw)},{_fmt(cy - hh)}",
            f"{_fmt(cx + hw)},{_fmt(cy + hh - chamfer)}",
            f"{_fmt(cx + hw - chamfer)},{_fmt(cy + hh)}",
            f"{_fmt(cx - hw)},{_fmt(cy + hh)}",
        ]
    )
    _el(
        parent,
        "polygon",
        {
            "points": points,
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "0.95",
            "stroke-linejoin": "round",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx - hw + 2.2),
            "y1": _fmt(cy),
            "x2": _fmt(cx + hw - 2.8),
            "y2": _fmt(cy),
            "stroke": stroke,
            "stroke-width": "0.95",
        },
    )


def _draw_vga(
    parent: ET.Element,
    cx: float,
    cy: float,
    w: float,
    h: float,
    cutout_w: float,
    stroke: str,
    fill: str,
    gender: PortGender = "female",
) -> None:
    sh_top = cutout_w / 2.0
    sh_bot = sh_top - 1.6
    sh_h = (h - 2.8) / 2.0
    points = " ".join(
        [
            f"{_fmt(cx - sh_top)},{_fmt(cy - sh_h)}",
            f"{_fmt(cx + sh_top)},{_fmt(cy - sh_h)}",
            f"{_fmt(cx + sh_bot)},{_fmt(cy + sh_h)}",
            f"{_fmt(cx - sh_bot)},{_fmt(cy + sh_h)}",
        ]
    )
    _draw_d_sub_flange(parent, cx, cy, w, h, stroke, fill)
    _el(
        parent,
        "polygon",
        {
            "points": points,
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
            "stroke-linejoin": "round",
        },
    )
    is_female = gender == "female"
    outer_row_offsets = (-5.2, -2.6, 0.0, 2.6, 5.2)
    mid_row_offsets = (-4.55, -1.95, 0.65, 3.25, 5.85)
    for dy, offsets in (
        (-2.1, outer_row_offsets),
        (0.0, mid_row_offsets),
        (2.1, outer_row_offsets),
    ):
        for dx in offsets:
            if is_female:
                _el(
                    parent,
                    "circle",
                    {
                        "cx": _fmt(cx + dx),
                        "cy": _fmt(cy + dy),
                        "r": "0.6",
                        "fill": fill,
                        "stroke": stroke,
                        "stroke-width": "0.55",
                    },
                )
            else:
                _el(
                    parent,
                    "circle",
                    {
                        "cx": _fmt(cx + dx),
                        "cy": _fmt(cy + dy),
                        "r": "0.5",
                        "fill": stroke,
                    },
                )


def _draw_db9(
    parent: ET.Element,
    cx: float,
    cy: float,
    w: float,
    h: float,
    cutout_w: float,
    stroke: str,
    fill: str,
    gender: PortGender = "male",
) -> None:
    sh_top = cutout_w / 2.0
    sh_bot = sh_top - 1.6
    sh_h = (h - 2.8) / 2.0
    points = " ".join(
        [
            f"{_fmt(cx - sh_top)},{_fmt(cy - sh_h)}",
            f"{_fmt(cx + sh_top)},{_fmt(cy - sh_h)}",
            f"{_fmt(cx + sh_bot)},{_fmt(cy + sh_h)}",
            f"{_fmt(cx - sh_bot)},{_fmt(cy + sh_h)}",
        ]
    )
    _draw_d_sub_flange(parent, cx, cy, w, h, stroke, fill)
    _el(
        parent,
        "polygon",
        {
            "points": points,
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
            "stroke-linejoin": "round",
        },
    )
    is_female = gender == "female"
    for dy, offsets in (
        (-1.6, (-5.4, -2.7, 0.0, 2.7, 5.4)),
        (1.6, (-4.05, -1.35, 1.35, 4.05)),
    ):
        for dx in offsets:
            if is_female:
                _el(
                    parent,
                    "circle",
                    {
                        "cx": _fmt(cx + dx),
                        "cy": _fmt(cy + dy),
                        "r": "0.8",
                        "fill": fill,
                        "stroke": stroke,
                        "stroke-width": "0.65",
                    },
                )
            else:
                _el(
                    parent,
                    "circle",
                    {"cx": _fmt(cx + dx), "cy": _fmt(cy + dy), "r": "0.65", "fill": stroke},
                )


_DB25_TOP_OFFSETS: tuple[float, ...] = (
    -16.5,
    -13.75,
    -11.0,
    -8.25,
    -5.5,
    -2.75,
    0.0,
    2.75,
    5.5,
    8.25,
    11.0,
    13.75,
    16.5,
)
_DB25_BOTTOM_OFFSETS: tuple[float, ...] = (
    -15.125,
    -12.375,
    -9.625,
    -6.875,
    -4.125,
    -1.375,
    1.375,
    4.125,
    6.875,
    9.625,
    12.375,
    15.125,
)


def _draw_db25(
    parent: ET.Element,
    cx: float,
    cy: float,
    w: float,
    h: float,
    cutout_w: float,
    stroke: str,
    fill: str,
    gender: PortGender = "female",
) -> None:
    sh_top = cutout_w / 2.0
    sh_bot = sh_top - 1.8
    sh_h = (h - 2.8) / 2.0
    points = " ".join(
        [
            f"{_fmt(cx - sh_top)},{_fmt(cy - sh_h)}",
            f"{_fmt(cx + sh_top)},{_fmt(cy - sh_h)}",
            f"{_fmt(cx + sh_bot)},{_fmt(cy + sh_h)}",
            f"{_fmt(cx - sh_bot)},{_fmt(cy + sh_h)}",
        ]
    )
    _draw_d_sub_flange(parent, cx, cy, w, h, stroke, fill)
    _el(
        parent,
        "polygon",
        {
            "points": points,
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
            "stroke-linejoin": "round",
        },
    )
    is_female = gender == "female"
    for dy, offsets in ((-1.6, _DB25_TOP_OFFSETS), (1.6, _DB25_BOTTOM_OFFSETS)):
        for dx in offsets:
            if is_female:
                _el(
                    parent,
                    "circle",
                    {
                        "cx": _fmt(cx + dx),
                        "cy": _fmt(cy + dy),
                        "r": "0.7",
                        "fill": fill,
                        "stroke": stroke,
                        "stroke-width": "0.6",
                    },
                )
            else:
                _el(
                    parent,
                    "circle",
                    {"cx": _fmt(cx + dx), "cy": _fmt(cy + dy), "r": "0.55", "fill": stroke},
                )


def _draw_usb_a(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": "0.6",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "0.95",
        },
    )
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0 + 1.3),
            "y": _fmt(cy - h / 2.0 + 1.0),
            "width": _fmt(w - 2.6),
            "height": "1.7",
            "fill": stroke,
        },
    )


def _draw_usb_c(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": _fmt(h / 2.0),
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "0.85",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx - w / 2.0 + 1.8),
            "y1": _fmt(cy),
            "x2": _fmt(cx + w / 2.0 - 1.8),
            "y2": _fmt(cy),
            "stroke": stroke,
            "stroke-width": "0.8",
        },
    )


def _draw_sata(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    l_key = (
        f"M {_fmt(cx - w / 2.0 + 1.8)} {_fmt(cy - 0.8)} "
        f"L {_fmt(cx + w / 2.0 - 2.4)} {_fmt(cy - 0.8)} "
        f"L {_fmt(cx + w / 2.0 - 2.4)} {_fmt(cy + 1.3)}"
    )
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": "0.6",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "0.95",
        },
    )
    _el(parent, "path", {"d": l_key, "fill": "none", "stroke": stroke, "stroke-width": "0.95"})


def _draw_mini_sas(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    hw, hh, notch = w / 2.0, h / 2.0, 1.6
    d = " ".join(
        [
            f"M {_fmt(cx - hw)} {_fmt(cy - hh)}",
            f"L {_fmt(cx + hw)} {_fmt(cy - hh)}",
            f"L {_fmt(cx + hw)} {_fmt(cy - 1.8)}",
            f"L {_fmt(cx + hw - notch)} {_fmt(cy - 1.8)}",
            f"L {_fmt(cx + hw - notch)} {_fmt(cy + 1.8)}",
            f"L {_fmt(cx + hw)} {_fmt(cy + 1.8)}",
            f"L {_fmt(cx + hw)} {_fmt(cy + hh)}",
            f"L {_fmt(cx - hw)} {_fmt(cy + hh)}",
            "Z",
        ]
    )
    _el(
        parent,
        "path",
        {"d": d, "fill": fill, "stroke": stroke, "stroke-width": "1", "stroke-linejoin": "round"},
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx - hw + 2.4),
            "y1": _fmt(cy),
            "x2": _fmt(cx + hw - 3.2),
            "y2": _fmt(cy),
            "stroke": stroke,
            "stroke-width": "0.9",
        },
    )


def _draw_iec_c8(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    fx = w * 0.42
    fy = h * 0.38
    waist_y = fy * 0.55
    d = " ".join(
        [
            f"M {_fmt(cx - fx * 0.46)} {_fmt(cy - fy)}",
            (
                f"C {_fmt(cx - fx)} {_fmt(cy - fy)}, "
                f"{_fmt(cx - fx)} {_fmt(cy + fy)}, "
                f"{_fmt(cx - fx * 0.46)} {_fmt(cy + fy)}"
            ),
            (
                f"C {_fmt(cx - fx * 0.18)} {_fmt(cy + fy)}, "
                f"{_fmt(cx - fx * 0.12)} {_fmt(cy + waist_y)}, "
                f"{_fmt(cx)} {_fmt(cy + waist_y)}"
            ),
            (
                f"C {_fmt(cx + fx * 0.12)} {_fmt(cy + waist_y)}, "
                f"{_fmt(cx + fx * 0.18)} {_fmt(cy + fy)}, "
                f"{_fmt(cx + fx * 0.46)} {_fmt(cy + fy)}"
            ),
            (
                f"C {_fmt(cx + fx)} {_fmt(cy + fy)}, "
                f"{_fmt(cx + fx)} {_fmt(cy - fy)}, "
                f"{_fmt(cx + fx * 0.46)} {_fmt(cy - fy)}"
            ),
            (
                f"C {_fmt(cx + fx * 0.18)} {_fmt(cy - fy)}, "
                f"{_fmt(cx + fx * 0.12)} {_fmt(cy - waist_y)}, "
                f"{_fmt(cx)} {_fmt(cy - waist_y)}"
            ),
            (
                f"C {_fmt(cx - fx * 0.12)} {_fmt(cy - waist_y)}, "
                f"{_fmt(cx - fx * 0.18)} {_fmt(cy - fy)}, "
                f"{_fmt(cx - fx * 0.46)} {_fmt(cy - fy)}"
            ),
            "Z",
        ]
    )
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": "1.5",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "0.85",
        },
    )
    _el(
        parent,
        "path",
        {"d": d, "fill": fill, "stroke": stroke, "stroke-width": "1", "stroke-linejoin": "round"},
    )
    for sign in (-1.0, 1.0):
        _el(
            parent,
            "circle",
            {"cx": _fmt(cx + sign * fx * 0.45), "cy": _fmt(cy), "r": "1.4", "fill": stroke},
        )


def _draw_iec_c13(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    in_w = w - 4.0
    in_h = h - 4.0
    ihw, ihh = in_w / 2.0, in_h / 2.0
    bevel = 4.2
    points = " ".join(
        [
            f"{_fmt(cx - ihw + bevel)},{_fmt(cy - ihh)}",
            f"{_fmt(cx + ihw - bevel)},{_fmt(cy - ihh)}",
            f"{_fmt(cx + ihw)},{_fmt(cy - ihh + bevel)}",
            f"{_fmt(cx + ihw)},{_fmt(cy + ihh)}",
            f"{_fmt(cx - ihw)},{_fmt(cy + ihh)}",
            f"{_fmt(cx - ihw)},{_fmt(cy - ihh + bevel)}",
        ]
    )
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": "1.4",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "0.9",
        },
    )
    _el(
        parent,
        "polygon",
        {
            "points": points,
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1.05",
            "stroke-linejoin": "round",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx),
            "y1": _fmt(cy - ihh + 2.4),
            "x2": _fmt(cx),
            "y2": _fmt(cy - 0.8),
            "stroke": stroke,
            "stroke-width": "1.1",
        },
    )
    for dx in (-5.6, 5.6):
        _el(
            parent,
            "line",
            {
                "x1": _fmt(cx + dx),
                "y1": _fmt(cy + 0.4),
                "x2": _fmt(cx + dx),
                "y2": _fmt(cy + ihh - 2.4),
                "stroke": stroke,
                "stroke-width": "1.1",
            },
        )


def _draw_iec_c19(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    in_w = w - 4.6
    in_h = h - 4.6
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": "1.6",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "0.9",
        },
    )
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - in_w / 2.0),
            "y": _fmt(cy - in_h / 2.0),
            "width": _fmt(in_w),
            "height": _fmt(in_h),
            "rx": "1.2",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1.05",
        },
    )
    for x1, x2, y in ((-3.0, 3.0, -4.4), (-10.0, -4.0, 3.4), (4.0, 10.0, 3.4)):
        _el(
            parent,
            "line",
            {
                "x1": _fmt(cx + x1),
                "y1": _fmt(cy + y),
                "x2": _fmt(cx + x2),
                "y2": _fmt(cy + y),
                "stroke": stroke,
                "stroke-width": "1.1",
            },
        )


def _draw_nema_5_15(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": "2.5",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
        },
    )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(min(w, h) * 0.4),
            "fill": "none",
            "stroke": stroke,
            "stroke-width": "0.75",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx - 5.2),
            "y1": _fmt(cy - 6.8),
            "x2": _fmt(cx - 5.2),
            "y2": _fmt(cy + 0.8),
            "stroke": stroke,
            "stroke-width": "1.1",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx + 5.2),
            "y1": _fmt(cy - 6.0),
            "x2": _fmt(cx + 5.2),
            "y2": _fmt(cy + 0.8),
            "stroke": stroke,
            "stroke-width": "1.1",
        },
    )
    _el(parent, "circle", {"cx": _fmt(cx), "cy": _fmt(cy + 6.0), "r": "2.1", "fill": stroke})


def _draw_nema_5_20(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": "2.5",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
        },
    )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(min(w, h) * 0.4),
            "fill": "none",
            "stroke": stroke,
            "stroke-width": "0.75",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx - 4.8),
            "y1": _fmt(cy - 6.8),
            "x2": _fmt(cx - 4.8),
            "y2": _fmt(cy + 0.8),
            "stroke": stroke,
            "stroke-width": "1.1",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx - 8.6),
            "y1": _fmt(cy - 3.0),
            "x2": _fmt(cx - 4.8),
            "y2": _fmt(cy - 3.0),
            "stroke": stroke,
            "stroke-width": "1.1",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx + 5.2),
            "y1": _fmt(cy - 6.0),
            "x2": _fmt(cx + 5.2),
            "y2": _fmt(cy + 0.8),
            "stroke": stroke,
            "stroke-width": "1.1",
        },
    )
    _el(parent, "circle", {"cx": _fmt(cx), "cy": _fmt(cy + 6.0), "r": "2.1", "fill": stroke})


def _arc_path(cx: float, cy: float, radius: float, start_deg: float, end_deg: float) -> str:
    a1 = math.radians(start_deg)
    a2 = math.radians(end_deg)
    x1 = cx + radius * math.cos(a1)
    y1 = cy + radius * math.sin(a1)
    x2 = cx + radius * math.cos(a2)
    y2 = cy + radius * math.sin(a2)
    return f"M {_fmt(x1)} {_fmt(y1)} A {_fmt(radius)} {_fmt(radius)} 0 0 1 {_fmt(x2)} {_fmt(y2)}"


def _draw_nema_l5_30(
    parent: ET.Element, cx: float, cy: float, w: float, stroke: str, fill: str
) -> None:
    outer_r = w / 2.0
    arc_r = outer_r * 0.56
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(outer_r),
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1.1",
        },
    )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(outer_r - 3.0),
            "fill": "none",
            "stroke": stroke,
            "stroke-width": "0.75",
        },
    )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": "3",
            "fill": "none",
            "stroke": stroke,
            "stroke-width": "0.85",
        },
    )
    for start_deg, end_deg in ((-145.0, -75.0), (-25.0, 45.0), (95.0, 165.0)):
        _el(
            parent,
            "path",
            {
                "d": _arc_path(cx, cy, arc_r, start_deg, end_deg),
                "fill": "none",
                "stroke": stroke,
                "stroke-width": "1.1",
                "stroke-linecap": "round",
            },
        )


def _draw_usp_rps(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    hw, hh, bevel = w / 2.0, h / 2.0, 2.4
    points = " ".join(
        [
            f"{_fmt(cx - hw + bevel)},{_fmt(cy - hh)}",
            f"{_fmt(cx + hw - bevel)},{_fmt(cy - hh)}",
            f"{_fmt(cx + hw)},{_fmt(cy - hh + bevel)}",
            f"{_fmt(cx + hw)},{_fmt(cy + hh)}",
            f"{_fmt(cx - hw)},{_fmt(cy + hh)}",
            f"{_fmt(cx - hw)},{_fmt(cy - hh + bevel)}",
        ]
    )
    _el(
        parent,
        "polygon",
        {
            "points": points,
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
            "stroke-linejoin": "round",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx),
            "y1": _fmt(cy - hh + 1.4),
            "x2": _fmt(cx),
            "y2": _fmt(cy + hh - 1.4),
            "stroke": stroke,
            "stroke-width": "0.8",
        },
    )
    for dx, dy in ((-5.5, -1.8), (5.5, -1.8), (-5.5, 2.2), (5.5, 2.2)):
        _el(
            parent, "circle", {"cx": _fmt(cx + dx), "cy": _fmt(cy + dy), "r": "1.2", "fill": stroke}
        )


def _draw_dc_barrel(
    parent: ET.Element, cx: float, cy: float, w: float, stroke: str, fill: str
) -> None:
    r = w / 2.0
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(r),
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
        },
    )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(r * 0.6),
            "fill": "none",
            "stroke": stroke,
            "stroke-width": "0.85",
        },
    )
    _el(parent, "circle", {"cx": _fmt(cx), "cy": _fmt(cy), "r": "1.2", "fill": stroke})


def _draw_dc_terminal(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    dx = w * 0.25
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": "1",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx),
            "y1": _fmt(cy - h / 2.0),
            "x2": _fmt(cx),
            "y2": _fmt(cy + h / 2.0),
            "stroke": stroke,
            "stroke-width": "0.8",
        },
    )
    for sx in (cx - dx, cx + dx):
        _el(
            parent,
            "circle",
            {
                "cx": _fmt(sx),
                "cy": _fmt(cy),
                "r": "2.5",
                "fill": "none",
                "stroke": stroke,
                "stroke-width": "0.9",
            },
        )
        _el(
            parent,
            "line",
            {
                "x1": _fmt(sx - 1.4),
                "y1": _fmt(cy - 1.4),
                "x2": _fmt(sx + 1.4),
                "y2": _fmt(cy + 1.4),
                "stroke": stroke,
                "stroke-width": "0.85",
            },
        )


def _draw_sma(
    parent: ET.Element,
    cx: float,
    cy: float,
    w: float,
    stroke: str,
    fill: str,
    gender: PortGender = "female",
) -> None:
    r = w / 2.0
    hex_pts = " ".join(
        f"{_fmt(cx + r * math.cos(math.pi / 3.0 * i))},{_fmt(cy + r * math.sin(math.pi / 3.0 * i))}"
        for i in range(6)
    )
    _el(
        parent,
        "polygon",
        {
            "points": hex_pts,
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "0.95",
            "stroke-linejoin": "round",
        },
    )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(r * 0.56),
            "fill": "none",
            "stroke": stroke,
            "stroke-width": "0.8",
        },
    )
    if gender == "female":
        _el(
            parent,
            "circle",
            {
                "cx": _fmt(cx),
                "cy": _fmt(cy),
                "r": "1.15",
                "fill": fill,
                "stroke": stroke,
                "stroke-width": "0.8",
            },
        )
    else:
        _el(parent, "circle", {"cx": _fmt(cx), "cy": _fmt(cy), "r": "1.05", "fill": stroke})


def _draw_bnc(parent: ET.Element, cx: float, cy: float, w: float, stroke: str, fill: str) -> None:
    outer_half = w / 2.0
    body_r = outer_half - 1.1
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx - outer_half),
            "y1": _fmt(cy),
            "x2": _fmt(cx - body_r + 0.3),
            "y2": _fmt(cy),
            "stroke": stroke,
            "stroke-width": "1.1",
            "stroke-linecap": "round",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx + body_r - 0.3),
            "y1": _fmt(cy),
            "x2": _fmt(cx + outer_half),
            "y2": _fmt(cy),
            "stroke": stroke,
            "stroke-width": "1.1",
            "stroke-linecap": "round",
        },
    )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(body_r),
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
        },
    )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(body_r * 0.56),
            "fill": "none",
            "stroke": stroke,
            "stroke-width": "0.85",
        },
    )
    _el(parent, "circle", {"cx": _fmt(cx), "cy": _fmt(cy), "r": "1.15", "fill": stroke})


def _draw_micro_bnc(
    parent: ET.Element, cx: float, cy: float, w: float, stroke: str, fill: str
) -> None:
    outer_half = w / 2.0
    body_r = outer_half - 0.7
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx - outer_half),
            "y1": _fmt(cy),
            "x2": _fmt(cx - body_r + 0.2),
            "y2": _fmt(cy),
            "stroke": stroke,
            "stroke-width": "0.95",
            "stroke-linecap": "round",
        },
    )
    _el(
        parent,
        "line",
        {
            "x1": _fmt(cx + body_r - 0.2),
            "y1": _fmt(cy),
            "x2": _fmt(cx + outer_half),
            "y2": _fmt(cy),
            "stroke": stroke,
            "stroke-width": "0.95",
            "stroke-linecap": "round",
        },
    )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(body_r),
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "0.85",
        },
    )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(body_r * 0.54),
            "fill": "none",
            "stroke": stroke,
            "stroke-width": "0.7",
        },
    )
    _el(parent, "circle", {"cx": _fmt(cx), "cy": _fmt(cy), "r": "0.7", "fill": stroke})


def _draw_din_1023(
    parent: ET.Element, cx: float, cy: float, w: float, stroke: str, fill: str
) -> None:
    outer_half = w / 2.0
    body_r = outer_half - 0.65
    for sign in (-1.0, 1.0):
        _el(
            parent,
            "line",
            {
                "x1": _fmt(cx - 1.5),
                "y1": _fmt(cy + sign * outer_half),
                "x2": _fmt(cx + 1.5),
                "y2": _fmt(cy + sign * outer_half),
                "stroke": stroke,
                "stroke-width": "0.85",
                "stroke-linecap": "round",
            },
        )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(body_r),
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "0.85",
        },
    )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(body_r * 0.56),
            "fill": "none",
            "stroke": stroke,
            "stroke-width": "0.7",
        },
    )
    _el(parent, "circle", {"cx": _fmt(cx), "cy": _fmt(cy), "r": "0.75", "fill": stroke})


def _draw_smpte_311m(
    parent: ET.Element,
    cx: float,
    cy: float,
    w: float,
    h: float,
    cutout_diameter_mm: float,
    stroke: str,
    fill: str,
    gender: PortGender = "female",
) -> None:
    screw = w / 2.0 - 4.0
    barrel_r = cutout_diameter_mm / 2.0
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": "2.5",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "0.95",
        },
    )
    for sx in (-screw, screw):
        for sy in (-screw, screw):
            _el(
                parent,
                "circle",
                {
                    "cx": _fmt(cx + sx),
                    "cy": _fmt(cy + sy),
                    "r": "1.5",
                    "fill": "none",
                    "stroke": stroke,
                    "stroke-width": "0.75",
                },
            )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(barrel_r),
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1.05",
        },
    )
    if gender == "female":
        for dx in (-3.6, 3.6):
            _el(
                parent,
                "circle",
                {
                    "cx": _fmt(cx + dx),
                    "cy": _fmt(cy - 3.0),
                    "r": "1.8",
                    "fill": fill,
                    "stroke": stroke,
                    "stroke-width": "0.95",
                },
            )
        for dx in (-3.4, 3.4):
            _el(
                parent,
                "circle",
                {
                    "cx": _fmt(cx + dx),
                    "cy": _fmt(cy + 3.8),
                    "r": "1.5",
                    "fill": fill,
                    "stroke": stroke,
                    "stroke-width": "0.9",
                },
            )
    else:
        _el(
            parent,
            "circle",
            {
                "cx": _fmt(cx),
                "cy": _fmt(cy),
                "r": "8.6",
                "fill": "none",
                "stroke": stroke,
                "stroke-width": "0.75",
            },
        )
        for dx in (-3.6, 3.6):
            _el(
                parent,
                "circle",
                {"cx": _fmt(cx + dx), "cy": _fmt(cy - 3.0), "r": "1.7", "fill": stroke},
            )
        for dx in (-3.4, 3.4):
            _el(
                parent,
                "circle",
                {"cx": _fmt(cx + dx), "cy": _fmt(cy + 3.8), "r": "1.4", "fill": stroke},
            )


def _draw_opticalcon(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    _draw_d_series_flange(parent, cx, cy, w, h, stroke, fill)
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": "10.6",
            "fill": "none",
            "stroke": stroke,
            "stroke-width": "1",
        },
    )
    for dx in (-6.0, 1.0):
        _el(
            parent,
            "rect",
            {
                "x": _fmt(cx + dx),
                "y": _fmt(cy - 3.2),
                "width": "5",
                "height": "6.4",
                "rx": "0.6",
                "fill": "none",
                "stroke": stroke,
                "stroke-width": "0.9",
            },
        )


def _draw_xlr3(
    parent: ET.Element,
    cx: float,
    cy: float,
    w: float,
    h: float,
    stroke: str,
    fill: str,
    gender: PortGender = "female",
) -> None:
    is_female = gender == "female"
    _draw_d_series_flange(parent, cx, cy, w, h, stroke, fill)
    if is_female:
        _draw_d_series_release_latch(parent, cx, cy, stroke)
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": "10.6",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1.05",
        },
    )
    if not is_female:
        _el(
            parent,
            "circle",
            {
                "cx": _fmt(cx),
                "cy": _fmt(cy),
                "r": "8.4",
                "fill": "none",
                "stroke": stroke,
                "stroke-width": "0.7",
            },
        )
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - 1.8),
            "y": _fmt(cy - 10.8),
            "width": "3.6",
            "height": "2",
            "fill": stroke,
        },
    )
    for dx, dy in ((-4.2, -1.6), (4.2, -1.6), (0.0, 4.4)):
        if is_female:
            _el(
                parent,
                "circle",
                {
                    "cx": _fmt(cx + dx),
                    "cy": _fmt(cy + dy),
                    "r": "1.8",
                    "fill": fill,
                    "stroke": stroke,
                    "stroke-width": "1",
                },
            )
        else:
            _el(
                parent,
                "circle",
                {"cx": _fmt(cx + dx), "cy": _fmt(cy + dy), "r": "1.45", "fill": stroke},
            )


def _draw_xlr4(
    parent: ET.Element,
    cx: float,
    cy: float,
    w: float,
    h: float,
    stroke: str,
    fill: str,
    gender: PortGender = "male",
) -> None:
    is_female = gender == "female"
    _draw_d_series_flange(parent, cx, cy, w, h, stroke, fill)
    if is_female:
        _draw_d_series_release_latch(parent, cx, cy, stroke)
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": "10.6",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1.05",
        },
    )
    if not is_female:
        _el(
            parent,
            "circle",
            {
                "cx": _fmt(cx),
                "cy": _fmt(cy),
                "r": "8.4",
                "fill": "none",
                "stroke": stroke,
                "stroke-width": "0.7",
            },
        )
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - 1.8),
            "y": _fmt(cy - 10.8),
            "width": "3.6",
            "height": "2",
            "fill": stroke,
        },
    )
    for dx, dy in ((-4.4, -2.0), (4.4, -2.0), (-2.8, 4.0), (2.8, 4.0)):
        if is_female:
            _el(
                parent,
                "circle",
                {
                    "cx": _fmt(cx + dx),
                    "cy": _fmt(cy + dy),
                    "r": "1.55",
                    "fill": fill,
                    "stroke": stroke,
                    "stroke-width": "0.95",
                },
            )
        else:
            _el(
                parent,
                "circle",
                {"cx": _fmt(cx + dx), "cy": _fmt(cy + dy), "r": "1.3", "fill": stroke},
            )


def _draw_xlr5(
    parent: ET.Element,
    cx: float,
    cy: float,
    w: float,
    h: float,
    stroke: str,
    fill: str,
    gender: PortGender = "female",
) -> None:
    is_female = gender == "female"
    _draw_d_series_flange(parent, cx, cy, w, h, stroke, fill)
    if is_female:
        _draw_d_series_release_latch(parent, cx, cy, stroke)
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": "10.6",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1.05",
        },
    )
    if not is_female:
        _el(
            parent,
            "circle",
            {
                "cx": _fmt(cx),
                "cy": _fmt(cy),
                "r": "8.4",
                "fill": "none",
                "stroke": stroke,
                "stroke-width": "0.7",
            },
        )
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - 1.8),
            "y": _fmt(cy - 10.8),
            "width": "3.6",
            "height": "2",
            "fill": stroke,
        },
    )
    pin_r = 5.4
    for deg in (165.0, 130.0, 90.0, 50.0, 15.0):
        rad = math.radians(deg)
        px = _fmt(cx + pin_r * math.cos(rad))
        py = _fmt(cy + pin_r * math.sin(rad) - 0.4)
        if is_female:
            _el(
                parent,
                "circle",
                {
                    "cx": px,
                    "cy": py,
                    "r": "1.3",
                    "fill": fill,
                    "stroke": stroke,
                    "stroke-width": "0.85",
                },
            )
        else:
            _el(parent, "circle", {"cx": px, "cy": py, "r": "1.1", "fill": stroke})


def _draw_trs(parent: ET.Element, cx: float, cy: float, w: float, stroke: str, fill: str) -> None:
    r = w / 2.0
    hex_pts = " ".join(
        f"{_fmt(cx + r * math.cos(math.pi / 3.0 * i + math.pi / 6.0))},"
        f"{_fmt(cy + r * math.sin(math.pi / 3.0 * i + math.pi / 6.0))}"
        for i in range(6)
    )
    _el(
        parent,
        "polygon",
        {
            "points": hex_pts,
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
            "stroke-linejoin": "round",
        },
    )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(r * 0.6),
            "fill": "none",
            "stroke": stroke,
            "stroke-width": "0.9",
        },
    )
    _el(parent, "circle", {"cx": _fmt(cx), "cy": _fmt(cy), "r": _fmt(r * 0.3), "fill": stroke})


def _draw_trs35(parent: ET.Element, cx: float, cy: float, w: float, stroke: str, fill: str) -> None:
    r = w / 2.0
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(r),
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "0.9",
        },
    )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(r * 0.62),
            "fill": "none",
            "stroke": stroke,
            "stroke-width": "0.75",
            "stroke-dasharray": "1.6 0.9",
        },
    )
    _el(parent, "circle", {"cx": _fmt(cx), "cy": _fmt(cy), "r": _fmt(r * 0.32), "fill": stroke})


def _draw_ts(parent: ET.Element, cx: float, cy: float, w: float, stroke: str, fill: str) -> None:
    r = w / 2.0
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(r),
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
        },
    )
    _el(parent, "circle", {"cx": _fmt(cx), "cy": _fmt(cy), "r": _fmt(r * 0.42), "fill": stroke})


def _draw_rca(parent: ET.Element, cx: float, cy: float, w: float, stroke: str, fill: str) -> None:
    r = w / 2.0
    inner_tick = r * 0.58
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": _fmt(r),
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
        },
    )
    ticks = (
        (cx, cy - r, cx, cy - inner_tick),
        (cx, cy + inner_tick, cx, cy + r),
        (cx - r, cy, cx - inner_tick, cy),
        (cx + inner_tick, cy, cx + r, cy),
    )
    for x1, y1, x2, y2 in ticks:
        _el(
            parent,
            "line",
            {
                "x1": _fmt(x1),
                "y1": _fmt(y1),
                "x2": _fmt(x2),
                "y2": _fmt(y2),
                "stroke": stroke,
                "stroke-width": "0.9",
            },
        )
    _el(parent, "circle", {"cx": _fmt(cx), "cy": _fmt(cy), "r": "1.8", "fill": stroke})


def _draw_speakon(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    _draw_d_series_flange(parent, cx, cy, w, h, stroke, fill)
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": "10.6",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1.05",
        },
    )
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - 2.4),
            "y": _fmt(cy - 11.4),
            "width": "4.8",
            "height": "2.6",
            "rx": "0.5",
            "fill": stroke,
        },
    )
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": "3.4",
            "fill": "none",
            "stroke": stroke,
            "stroke-width": "0.9",
        },
    )
    for deg in (-45.0, 45.0, 135.0, 225.0):
        rad = math.radians(deg)
        _el(
            parent,
            "line",
            {
                "x1": _fmt(cx + 4.4 * math.cos(rad)),
                "y1": _fmt(cy + 4.4 * math.sin(rad)),
                "x2": _fmt(cx + 8.0 * math.cos(rad)),
                "y2": _fmt(cy + 8.0 * math.sin(rad)),
                "stroke": stroke,
                "stroke-width": "1.1",
                "stroke-linecap": "round",
            },
        )


def _draw_phoenix(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    cell_w = w / 3.0
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - w / 2.0),
            "y": _fmt(cy - h / 2.0),
            "width": _fmt(w),
            "height": _fmt(h),
            "rx": "1",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1",
        },
    )
    for div_x in (cx - cell_w / 2.0, cx + cell_w / 2.0):
        _el(
            parent,
            "line",
            {
                "x1": _fmt(div_x),
                "y1": _fmt(cy - h / 2.0),
                "x2": _fmt(div_x),
                "y2": _fmt(cy + h / 2.0),
                "stroke": stroke,
                "stroke-width": "0.75",
            },
        )
    for sx in (cx - cell_w, cx, cx + cell_w):
        _el(
            parent,
            "circle",
            {
                "cx": _fmt(sx),
                "cy": _fmt(cy),
                "r": "1.7",
                "fill": "none",
                "stroke": stroke,
                "stroke-width": "0.85",
            },
        )
        _el(
            parent,
            "line",
            {
                "x1": _fmt(sx - 1.0),
                "y1": _fmt(cy - 1.0),
                "x2": _fmt(sx + 1.0),
                "y2": _fmt(cy + 1.0),
                "stroke": stroke,
                "stroke-width": "0.8",
            },
        )


def _draw_ethercon(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    x_l, x_r = _fmt(cx - 5.6), _fmt(cx + 5.6)
    x_nl, x_nr = _fmt(cx - 2.6), _fmt(cx + 2.6)
    y_top, y_step, y_bot = _fmt(cy - 5.2), _fmt(cy - 2.6), _fmt(cy + 5.2)
    inner_d = (
        f"M {x_nl} {y_top} L {x_nr} {y_top} L {x_nr} {y_step} "
        f"L {x_r} {y_step} L {x_r} {y_bot} L {x_l} {y_bot} "
        f"L {x_l} {y_step} L {x_nl} {y_step} Z"
    )
    _draw_d_series_flange(parent, cx, cy, w, h, stroke, fill)
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": "10.6",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1.05",
        },
    )
    _el(
        parent,
        "path",
        {
            "d": inner_d,
            "fill": "none",
            "stroke": stroke,
            "stroke-width": "0.95",
            "stroke-linejoin": "round",
        },
    )


def _draw_powercon_20a(
    parent: ET.Element, cx: float, cy: float, w: float, h: float, stroke: str, fill: str
) -> None:
    _draw_d_series_flange(parent, cx, cy, w, h, stroke, fill)
    _el(
        parent,
        "circle",
        {
            "cx": _fmt(cx),
            "cy": _fmt(cy),
            "r": "10.6",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1.05",
        },
    )
    for start_deg, end_deg in ((-150.0, -85.0), (-30.0, 35.0), (90.0, 155.0)):
        _el(
            parent,
            "path",
            {
                "d": _arc_path(cx, cy, 6.2, start_deg, end_deg),
                "fill": "none",
                "stroke": stroke,
                "stroke-width": "1.1",
                "stroke-linecap": "round",
            },
        )
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - 2.0),
            "y": _fmt(cy - 2.0),
            "width": "4",
            "height": "4",
            "rx": "0.6",
            "fill": stroke,
        },
    )


def _draw_powercon_true1(
    parent: ET.Element,
    cx: float,
    cy: float,
    w: float,
    h: float,
    stroke: str,
    fill: str,
    gender: PortGender = "male",
) -> None:
    is_female = gender == "female"
    _draw_d_series_flange(parent, cx, cy, w, h, stroke, fill)
    if is_female:
        _draw_d_series_release_latch(parent, cx, cy, stroke)
    _el(
        parent,
        "rect",
        {
            "x": _fmt(cx - 9.5),
            "y": _fmt(cy - 8.5),
            "width": "19",
            "height": "17",
            "rx": "5",
            "fill": fill,
            "stroke": stroke,
            "stroke-width": "1.05",
        },
    )
    blades = (
        (-1.1, -5.6, 2.2, 4.4),
        (-6.0, 2.1, 4.4, 2.2),
        (1.6, 2.1, 4.4, 2.2),
    )
    for dx, dy, bw, bh in blades:
        if is_female:
            _el(
                parent,
                "rect",
                {
                    "x": _fmt(cx + dx),
                    "y": _fmt(cy + dy),
                    "width": _fmt(bw),
                    "height": _fmt(bh),
                    "rx": "0.4",
                    "fill": fill,
                    "stroke": stroke,
                    "stroke-width": "0.9",
                },
            )
        else:
            _el(
                parent,
                "rect",
                {
                    "x": _fmt(cx + dx),
                    "y": _fmt(cy + dy),
                    "width": _fmt(bw),
                    "height": _fmt(bh),
                    "rx": "0.4",
                    "fill": stroke,
                },
            )


def _draw_connector_geometry(
    parent: ET.Element,
    connector: str,
    cx: float,
    cy: float,
    stroke: str,
    fill: str,
    gender: PortGender | None = None,
) -> None:
    canonical = downcast_connector(connector)
    spec = get_port_standard(canonical)
    w, h = spec.width_mm, spec.height_mm
    eff_gender: PortGender | None = gender or spec.default_gender

    if canonical in ("rj45", "console"):
        _draw_rj45(parent, cx, cy, w, h, stroke, fill)
    elif canonical in ("sfp", "sfp+"):
        _draw_sfp(parent, cx, cy, w, h, stroke, fill, is_qsfp=False)
    elif canonical == "sfp28":
        _draw_sfp28(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "qsfp":
        _draw_sfp(parent, cx, cy, w, h, stroke, fill, is_qsfp=True)
    elif canonical == "qsfp+":
        _draw_qsfp_plus(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "qsfp28":
        _draw_qsfp28(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "qsfp-dd":
        _draw_qsfp_dd(parent, cx, cy, w, h, stroke, fill)
    elif canonical in ("lc", "sc"):
        _draw_duplex_fiber(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "hdmi":
        _draw_hdmi(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "displayport":
        _draw_displayport(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "smpte-311m":
        _draw_smpte_311m(
            parent,
            cx,
            cy,
            w,
            h,
            spec.cutout_diameter_mm or 22.2,
            stroke,
            fill,
            eff_gender or "female",
        )
    elif canonical == "opticalcon":
        _draw_opticalcon(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "vga":
        _draw_vga(
            parent,
            cx,
            cy,
            w,
            h,
            spec.cutout_width_mm or 20.5,
            stroke,
            fill,
            eff_gender or "female",
        )
    elif canonical == "db9":
        _draw_db9(
            parent,
            cx,
            cy,
            w,
            h,
            spec.cutout_width_mm or 20.5,
            stroke,
            fill,
            eff_gender or "male",
        )
    elif canonical == "db25":
        _draw_db25(
            parent,
            cx,
            cy,
            w,
            h,
            spec.cutout_width_mm or 41.3,
            stroke,
            fill,
            eff_gender or "female",
        )
    elif canonical == "usb-a":
        _draw_usb_a(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "usb-c":
        _draw_usb_c(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "sata":
        _draw_sata(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "mini-sas":
        _draw_mini_sas(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "xlr-3":
        _draw_xlr3(parent, cx, cy, w, h, stroke, fill, eff_gender or "female")
    elif canonical == "xlr-4":
        _draw_xlr4(parent, cx, cy, w, h, stroke, fill, eff_gender or "male")
    elif canonical == "xlr-5":
        _draw_xlr5(parent, cx, cy, w, h, stroke, fill, eff_gender or "female")
    elif canonical == "trs":
        _draw_trs(parent, cx, cy, w, stroke, fill)
    elif canonical == "trs-3-5":
        _draw_trs35(parent, cx, cy, w, stroke, fill)
    elif canonical == "ts":
        _draw_ts(parent, cx, cy, w, stroke, fill)
    elif canonical == "rca":
        _draw_rca(parent, cx, cy, w, stroke, fill)
    elif canonical == "speakon":
        _draw_speakon(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "phoenix":
        _draw_phoenix(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "ethercon":
        _draw_ethercon(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "powercon-20a":
        _draw_powercon_20a(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "powercon-true1":
        _draw_powercon_true1(parent, cx, cy, w, h, stroke, fill, eff_gender or "male")
    elif canonical == "c8":
        _draw_iec_c8(parent, cx, cy, w, h, stroke, fill)
    elif canonical in ("c13", "c14"):
        _draw_iec_c13(parent, cx, cy, w, h, stroke, fill)
    elif canonical in ("c19", "c20"):
        _draw_iec_c19(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "nema-5-15":
        _draw_nema_5_15(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "nema-5-20":
        _draw_nema_5_20(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "nema-l5-30":
        _draw_nema_l5_30(parent, cx, cy, w, stroke, fill)
    elif canonical == "usp-rps":
        _draw_usp_rps(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "dc-barrel":
        _draw_dc_barrel(parent, cx, cy, w, stroke, fill)
    elif canonical == "dc-terminal":
        _draw_dc_terminal(parent, cx, cy, w, h, stroke, fill)
    elif canonical == "sma":
        _draw_sma(parent, cx, cy, w, stroke, fill, eff_gender or "female")
    elif canonical == "bnc":
        _draw_bnc(parent, cx, cy, w, stroke, fill)
    elif canonical == "micro-bnc":
        _draw_micro_bnc(parent, cx, cy, w, stroke, fill)
    elif canonical == "din-1-0-2-3":
        _draw_din_1023(parent, cx, cy, w, stroke, fill)
    else:
        _el(
            parent,
            "rect",
            {
                "x": _fmt(cx - w / 2.0),
                "y": _fmt(cy - h / 2.0),
                "width": _fmt(w),
                "height": _fmt(h),
                "rx": "1.4",
                "fill": fill,
                "stroke": stroke,
                "stroke-width": "1",
            },
        )


def draw_standard_port(
    parent: ET.Element,
    connector: str,
    x: float,
    y: float,
    *,
    rotation_deg: PortRotationDeg | int | None = 0,
    port_id: str | None = None,
    stroke: str | None = None,
    fill: str | None = None,
    category: CableCategory | None = None,
    gender: PortGender | None = None,
    direction: PortDirection | None = None,
    signal_level: AudioSignalLevel | None = None,
    av_protocol: AvProtocol | None = None,
) -> ET.Element:
    """Draw a v2.2.0 mm-accurate standard port glyph into ``parent`` and return its ``<g>``."""
    canonical = downcast_connector(connector)
    rot = rotation_deg if rotation_deg in _VALID_ROTATIONS else 0
    resolved_stroke = stroke or _default_stroke_for_connector(canonical, category)
    resolved_fill = fill or _DEFAULT_FILL
    resolved_gender = resolve_port_gender(
        canonical,
        gender=gender,
        direction=direction,
        category=category,
        signal_level=signal_level,
        av_protocol=av_protocol,
    )

    group_attrib: dict[str, str] = {}
    if port_id is not None:
        group_attrib["id"] = port_id
    if resolved_gender is not None:
        group_attrib["data-gender"] = resolved_gender
    if rot != 0:
        group_attrib["transform"] = f"rotate({rot} {_fmt(x)} {_fmt(y)})"

    port_g = _el(parent, "g", group_attrib)
    _draw_connector_geometry(
        port_g, canonical, x, y, resolved_stroke, resolved_fill, resolved_gender
    )
    return port_g
