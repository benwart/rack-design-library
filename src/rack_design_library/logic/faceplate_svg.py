"""Sanitized EIA-310 SVG faceplate generator and resvg_py rasterizer."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import resvg_py

from rack_design_library.logic.extraction import compute_bay_slot_boxes
from rack_design_library.logic.imaging import target_dimensions_px
from rack_design_library.models import (
    CLEAR_OPENING_MM,
    EAR_WIDTH_MM,
    IMAGE_VERTICAL_INSET_MM,
    MOUNTING_PITCH_MM,
    PANEL_WIDTH_MM,
    U_HEIGHT_MM,
    CropFrame,
    DeviceDefinition,
    DeviceRevision,
    DriveBayArray,
    DriveMediaType,
    PortSpec,
    VariantState,
    ViewFace,
    downcast_connector,
)

SVG_NS = "http://www.w3.org/2000/svg"

ALLOWED_SVG_TAGS: frozenset[str] = frozenset(
    {
        "svg",
        "g",
        "rect",
        "circle",
        "ellipse",
        "line",
        "polyline",
        "polygon",
        "path",
        "text",
        "title",
        "defs",
        "clipPath",
    }
)

ALLOWED_SVG_ATTRIBUTES: frozenset[str] = frozenset(
    {
        "aria-hidden",
        "aria-label",
        "class",
        "clip-path",
        "cx",
        "cy",
        "d",
        "dominant-baseline",
        "dx",
        "dy",
        "fill",
        "fill-opacity",
        "fill-rule",
        "focusable",
        "font-family",
        "font-size",
        "font-weight",
        "height",
        "id",
        "opacity",
        "points",
        "preserveAspectRatio",
        "r",
        "role",
        "rx",
        "ry",
        "stroke",
        "stroke-dasharray",
        "stroke-linecap",
        "stroke-linejoin",
        "stroke-opacity",
        "stroke-width",
        "text-anchor",
        "transform",
        "viewBox",
        "width",
        "x",
        "x1",
        "x2",
        "y",
        "y1",
        "y2",
    }
)

_UNSAFE_XML_DECL_RE = re.compile(r"<!(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
_UNSAFE_URI_RE = re.compile(r"(?:javascript|vbscript|data)\s*:|https?://|//", re.IGNORECASE)
_LOCAL_URL_RE = re.compile(r"\Aurl\(#[-A-Za-z0-9_:.]+\)\Z")
_URL_FUNC_RE = re.compile(r"url\s*\(", re.IGNORECASE)

_MEDIA_ACCENT_COLORS: dict[DriveMediaType, str] = {
    "nvme": "#38bdf8",
    "sas": "#f59e0b",
    "sata": "#22c55e",
    "ssd": "#60a5fa",
    "hdd": "#94a3b8",
    "empty": "#475569",
}


def _local_name(tag_or_attr: str) -> str:
    if "}" in tag_or_attr:
        return tag_or_attr.rsplit("}", 1)[1]
    return tag_or_attr


def _validate_attribute(attr_name: str, attr_value: str) -> None:
    local = _local_name(attr_name)
    local_lower = local.lower()
    if local_lower.startswith("on"):
        msg = f"Disallowed event handler attribute in SVG: {attr_name!r}"
        raise ValueError(msg)
    if local_lower == "href":
        msg = f"Disallowed href attribute in SVG: {attr_name!r}"
        raise ValueError(msg)
    if local not in ALLOWED_SVG_ATTRIBUTES:
        msg = f"Disallowed attribute in SVG: {attr_name!r}"
        raise ValueError(msg)

    compact = re.sub(r"[\x00-\x20]+", "", attr_value)
    if _UNSAFE_URI_RE.search(compact):
        msg = f"Disallowed URI scheme or external reference in attribute {attr_name!r}"
        raise ValueError(msg)

    if _URL_FUNC_RE.search(attr_value) and not _LOCAL_URL_RE.match(attr_value.strip()):
        msg = f"Disallowed url() reference in attribute {attr_name!r}: {attr_value!r}"
        raise ValueError(msg)


def sanitize_svg(svg_text: str) -> str:
    """Validate and re-serialize an SVG document against the strict safe-tag allowlist."""
    if _UNSAFE_XML_DECL_RE.search(svg_text):
        msg = "SVG must not contain DOCTYPE or ENTITY declarations"
        raise ValueError(msg)

    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError as exc:
        msg = f"Invalid SVG XML: {exc}"
        raise ValueError(msg) from exc

    if _local_name(root.tag) != "svg":
        msg = f"SVG root element must be <svg>, got <{_local_name(root.tag)}>"
        raise ValueError(msg)

    for elem in root.iter():
        local_tag = _local_name(elem.tag)
        if local_tag not in ALLOWED_SVG_TAGS:
            msg = f"Disallowed SVG element: <{local_tag}>"
            raise ValueError(msg)
        for attr_name, attr_val in elem.attrib.items():
            _validate_attribute(attr_name, attr_val)
        # Normalize element tag to standard SVG namespace
        elem.tag = f"{{{SVG_NS}}}{local_tag}"

    ET.register_namespace("", SVG_NS)
    return ET.tostring(root, encoding="unicode")


def _el(
    parent: ET.Element,
    tag: str,
    attrib: dict[str, str] | None = None,
    text: str | None = None,
) -> ET.Element:
    child = ET.SubElement(parent, f"{{{SVG_NS}}}{tag}", attrib or {})
    if text is not None:
        child.text = text
    return child


def _draw_chassis_and_ears(root: ET.Element, u_height: int) -> None:
    panel_h = u_height * U_HEIGHT_MM
    chassis_g = _el(root, "g", {"id": "chassis-frame"})

    # Full panel background
    _el(
        chassis_g,
        "rect",
        {
            "x": "0",
            "y": "0",
            "width": f"{PANEL_WIDTH_MM:.2f}",
            "height": f"{panel_h:.2f}",
            "fill": "#0f172a",
        },
    )

    # Left & right mounting ears
    right_ear_x = PANEL_WIDTH_MM - EAR_WIDTH_MM
    for ear_x in (0.0, right_ear_x):
        _el(
            chassis_g,
            "rect",
            {
                "x": f"{ear_x:.3f}",
                "y": "0",
                "width": f"{EAR_WIDTH_MM:.3f}",
                "height": f"{panel_h:.2f}",
                "fill": "#334155",
                "stroke": "#475569",
                "stroke-width": "0.6",
            },
        )

    # EIA-310 mounting slots (3 holes per U at MOUNTING_PITCH_MM centers)
    hole_x_left = (PANEL_WIDTH_MM - MOUNTING_PITCH_MM) / 2.0
    hole_x_right = PANEL_WIDTH_MM - hole_x_left
    u_hole_offsets = (6.35, 22.225, 38.1)
    for u_idx in range(u_height):
        u_top = u_idx * U_HEIGHT_MM
        for offset_y in u_hole_offsets:
            cy = u_top + offset_y
            for cx in (hole_x_left, hole_x_right):
                _el(
                    chassis_g,
                    "rect",
                    {
                        "x": f"{cx - 3.2:.3f}",
                        "y": f"{cy - 2.0:.3f}",
                        "width": "6.4",
                        "height": "4.0",
                        "rx": "1.6",
                        "fill": "#020617",
                        "stroke": "#64748b",
                        "stroke-width": "0.4",
                    },
                )

    # Clear-opening faceplate recess
    _el(
        chassis_g,
        "rect",
        {
            "x": f"{EAR_WIDTH_MM:.3f}",
            "y": f"{IMAGE_VERTICAL_INSET_MM:.2f}",
            "width": f"{CLEAR_OPENING_MM:.2f}",
            "height": f"{panel_h - 2.0 * IMAGE_VERTICAL_INSET_MM:.2f}",
            "rx": "1.5",
            "fill": "#1e293b",
            "stroke": "#475569",
            "stroke-width": "0.7",
        },
    )


def _draw_drive_bay_array(parent: ET.Element, array: DriveBayArray) -> None:
    if array.bbox is None:
        return
    arr_g = _el(parent, "g", {"id": f"drive-bay-array-{array.id}"})
    _el(
        arr_g,
        "rect",
        {
            "x": f"{array.bbox.x_mm:.2f}",
            "y": f"{array.bbox.y_mm:.2f}",
            "width": f"{array.bbox.w_mm:.2f}",
            "height": f"{array.bbox.h_mm:.2f}",
            "rx": "1.2",
            "fill": "#0b1120",
            "stroke": "#334155",
            "stroke-width": "0.6",
        },
    )

    slot_map = {slot.bay: slot for slot in array.slots}
    for bay_num, box in compute_bay_slot_boxes(array):
        slot = slot_map.get(bay_num)
        media = (slot.media if slot and slot.media else array.media) or "hdd"
        populated = True if slot is None or slot.populated is None else slot.populated
        accent = _MEDIA_ACCENT_COLORS.get(media, "#94a3b8") if populated else "#334155"

        _el(
            arr_g,
            "rect",
            {
                "x": f"{box.x_mm:.2f}",
                "y": f"{box.y_mm:.2f}",
                "width": f"{box.w_mm:.2f}",
                "height": f"{box.h_mm:.2f}",
                "rx": "0.8",
                "fill": "#1e293b" if populated else "#0f172a",
                "stroke": "#475569",
                "stroke-width": "0.5",
            },
        )
        # Release latch handle strip
        latch_w = min(4.5, box.w_mm * 0.12)
        _el(
            arr_g,
            "rect",
            {
                "x": f"{box.x_mm + 1.0:.2f}",
                "y": f"{box.y_mm + 1.0:.2f}",
                "width": f"{latch_w:.2f}",
                "height": f"{max(1.0, box.h_mm - 2.0):.2f}",
                "rx": "0.5",
                "fill": accent,
            },
        )
        # Activity LED dot
        _el(
            arr_g,
            "circle",
            {
                "cx": f"{box.x_mm + box.w_mm - 2.4:.2f}",
                "cy": f"{box.y_mm + 2.4:.2f}",
                "r": "0.9",
                "fill": "#22c55e" if populated else "#334155",
            },
        )


def _draw_port(parent: ET.Element, port: PortSpec, u_height: int) -> None:
    panel_h = u_height * U_HEIGHT_MM
    x = (
        port.dx_mm
        if port.dx_mm is not None
        else (port.nx * PANEL_WIDTH_MM if port.nx is not None else None)
    )
    y = (
        port.dy_mm
        if port.dy_mm is not None
        else (port.ny * panel_h if port.ny is not None else None)
    )
    if x is None or y is None:
        return

    connector = downcast_connector(port.physical_connector)
    port_g = _el(parent, "g", {"id": f"port-{port.port_id}"})

    if connector in ("c13", "c14", "c19", "c20", "nema-5-15"):
        w, h = 24.0, 16.0
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - w / 2:.2f}",
                "y": f"{y - h / 2:.2f}",
                "width": f"{w:.2f}",
                "height": f"{h:.2f}",
                "rx": "1.5",
                "fill": "#090d16",
                "stroke": "#ef4444",
                "stroke-width": "0.8",
            },
        )
        # Three IEC prongs
        for px_off, py_off in ((-5.0, 2.0), (0.0, -3.0), (5.0, 2.0)):
            _el(
                port_g,
                "rect",
                {
                    "x": f"{x + px_off - 1.0:.2f}",
                    "y": f"{y + py_off - 2.0:.2f}",
                    "width": "2.0",
                    "height": "4.0",
                    "fill": "#cbd5e1",
                },
            )
    elif connector in ("sfp", "sfp+", "qsfp"):
        w = 18.0 if connector == "qsfp" else 13.5
        h = 9.0
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - w / 2:.2f}",
                "y": f"{y - h / 2:.2f}",
                "width": f"{w:.2f}",
                "height": f"{h:.2f}",
                "rx": "0.8",
                "fill": "#020617",
                "stroke": "#38bdf8",
                "stroke-width": "0.7",
            },
        )
    elif connector in ("rj45", "console"):
        w, h = 12.0, 10.0
        stroke = "#22d3ee" if connector == "console" else "#60a5fa"
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - w / 2:.2f}",
                "y": f"{y - h / 2:.2f}",
                "width": f"{w:.2f}",
                "height": f"{h:.2f}",
                "rx": "0.8",
                "fill": "#020617",
                "stroke": stroke,
                "stroke-width": "0.7",
            },
        )
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - 3.0:.2f}",
                "y": f"{y - h / 2:.2f}",
                "width": "6.0",
                "height": "2.2",
                "fill": "#475569",
            },
        )
    else:
        w, h = 11.0, 7.0
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - w / 2:.2f}",
                "y": f"{y - h / 2:.2f}",
                "width": f"{w:.2f}",
                "height": f"{h:.2f}",
                "rx": "1.0",
                "fill": "#020617",
                "stroke": "#a78bfa",
                "stroke-width": "0.7",
            },
        )


def _draw_bezel_cover(
    root: ET.Element, device: DeviceDefinition, u_height: int, face: ViewFace
) -> None:
    panel_h = u_height * U_HEIGHT_MM
    bezel_x = EAR_WIDTH_MM + 2.0
    bezel_y = IMAGE_VERTICAL_INSET_MM + 1.5
    bezel_w = CLEAR_OPENING_MM - 4.0
    bezel_h = panel_h - 2.0 * bezel_y

    cover_g = _el(root, "g", {"id": "bezel-cover"})
    _el(
        cover_g,
        "rect",
        {
            "x": f"{bezel_x:.2f}",
            "y": f"{bezel_y:.2f}",
            "width": f"{bezel_w:.2f}",
            "height": f"{bezel_h:.2f}",
            "rx": "2.5",
            "fill": "#111827",
            "stroke": "#64748b",
            "stroke-width": "0.9",
        },
    )

    # Perforated ventilation slots
    vent_left = bezel_x + 16.0
    vent_right = bezel_x + bezel_w - 16.0
    vent_top = bezel_y + 5.0
    vent_bottom = bezel_y + bezel_h - 5.0
    step_x = 12.0
    step_y = 6.5
    y = vent_top
    while y + 3.0 <= vent_bottom:
        x = vent_left
        while x + 8.0 <= vent_right:
            _el(
                cover_g,
                "rect",
                {
                    "x": f"{x:.2f}",
                    "y": f"{y:.2f}",
                    "width": "8.0",
                    "height": "2.8",
                    "rx": "1.2",
                    "fill": "#020617",
                },
            )
            x += step_x
        y += step_y

    # Center nameplate badge
    badge_w = min(140.0, bezel_w * 0.4)
    badge_h = min(16.0, bezel_h * 0.45)
    badge_x = PANEL_WIDTH_MM / 2.0 - badge_w / 2.0
    badge_y = panel_h / 2.0 - badge_h / 2.0
    _el(
        cover_g,
        "rect",
        {
            "x": f"{badge_x:.2f}",
            "y": f"{badge_y:.2f}",
            "width": f"{badge_w:.2f}",
            "height": f"{badge_h:.2f}",
            "rx": "2.0",
            "fill": "#1e293b",
            "stroke": "#94a3b8",
            "stroke-width": "0.6",
        },
    )
    label_text = (
        f"{device.manufacturer} {device.model}" if face == "front" else f"{device.model} Rear Cover"
    )
    _el(
        cover_g,
        "text",
        {
            "x": f"{PANEL_WIDTH_MM / 2.0:.2f}",
            "y": f"{panel_h / 2.0 + 2.2:.2f}",
            "text-anchor": "middle",
            "font-family": "sans-serif",
            "font-size": "6.5",
            "fill": "#e2e8f0",
        },
        text=label_text[:48],
    )

    # Security lock keyhole + power LED on left bezel edge
    _el(
        cover_g,
        "circle",
        {
            "cx": f"{bezel_x + 8.0:.2f}",
            "cy": f"{panel_h / 2.0:.2f}",
            "r": "2.4",
            "fill": "#334155",
            "stroke": "#94a3b8",
            "stroke-width": "0.5",
        },
    )
    _el(
        cover_g,
        "circle",
        {
            "cx": f"{bezel_x + bezel_w - 8.0:.2f}",
            "cy": f"{panel_h / 2.0:.2f}",
            "r": "1.6",
            "fill": "#38bdf8",
        },
    )


def render_faceplate_svg(
    device: DeviceDefinition,
    revision: DeviceRevision,
    *,
    face: ViewFace = "front",
    variant: VariantState = "default",
) -> str:
    """Generate a sanitized EIA-310 SVG faceplate for the given face and cover state."""
    panel_h = revision.u_height * U_HEIGHT_MM
    root = ET.Element(
        f"{{{SVG_NS}}}svg",
        {
            "viewBox": f"0 0 {PANEL_WIDTH_MM} {panel_h:.2f}",
            "width": f"{PANEL_WIDTH_MM}mm",
            "height": f"{panel_h:.2f}mm",
        },
    )
    _el(
        root,
        "title",
        text=f"{device.manufacturer} {device.model} ({revision.rev_id}) - {face} ({variant})",
    )

    _draw_chassis_and_ears(root, revision.u_height)

    if variant == "with-cover":
        _draw_bezel_cover(root, device, revision.u_height, face)
    else:
        details_g = _el(root, "g", {"id": f"{face}-details"})
        for array in revision.drive_bay_arrays:
            if array.face == face:
                _draw_drive_bay_array(details_g, array)

        ports_g = _el(root, "g", {"id": f"{face}-ports"})
        for port in revision.ports:
            if port.face == face:
                _draw_port(ports_g, port, revision.u_height)

        # Status LEDs & subtle device label in top-left clear opening
        _el(
            details_g,
            "circle",
            {
                "cx": f"{EAR_WIDTH_MM + 5.5:.2f}",
                "cy": f"{IMAGE_VERTICAL_INSET_MM + 5.5:.2f}",
                "r": "1.4",
                "fill": "#22c55e",
            },
        )
        _el(
            details_g,
            "text",
            {
                "x": f"{EAR_WIDTH_MM + 10.0:.2f}",
                "y": f"{IMAGE_VERTICAL_INSET_MM + 7.2:.2f}",
                "font-family": "sans-serif",
                "font-size": "5.0",
                "fill": "#cbd5e1",
            },
            text=f"{device.manufacturer} {device.model} [{revision.rev_id}]"[:60],
        )

    ET.register_namespace("", SVG_NS)
    raw_svg = ET.tostring(root, encoding="unicode")
    return sanitize_svg(raw_svg)


def rasterize_svg_to_png(
    svg_path: Path,
    png_path: Path,
    u_height: int,
    *,
    crop_frame: CropFrame = "clear-opening",
    px_per_mm: float = 4.0,
) -> Path:
    """Sanitize and rasterize an SVG faceplate to an exact-dimension PNG via resvg_py."""
    if not svg_path.is_file():
        msg = f"SVG input file not found: {svg_path}"
        raise FileNotFoundError(msg)

    width_px, height_px = target_dimensions_px(u_height, crop_frame, px_per_mm)
    sanitized = sanitize_svg(svg_path.read_text(encoding="utf-8"))

    root = ET.fromstring(sanitized)
    panel_h = u_height * U_HEIGHT_MM
    if crop_frame == "clear-opening":
        clear_h = panel_h - 2.0 * IMAGE_VERTICAL_INSET_MM
        root.set(
            "viewBox", f"{EAR_WIDTH_MM} {IMAGE_VERTICAL_INSET_MM} {CLEAR_OPENING_MM} {clear_h:.4f}"
        )
    else:
        root.set("viewBox", f"0 0 {PANEL_WIDTH_MM} {panel_h:.4f}")

    root.set("width", str(width_px))
    root.set("height", str(height_px))

    ET.register_namespace("", SVG_NS)
    cropped_svg = ET.tostring(root, encoding="unicode")
    png_bytes = resvg_py.svg_to_bytes(svg_string=cropped_svg, width=width_px, height=height_px)

    png_path.parent.mkdir(parents=True, exist_ok=True)
    png_path.write_bytes(png_bytes)
    return png_path
