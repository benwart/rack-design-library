"""Sanitized EIA-310 SVG faceplate generator and resvg_py rasterizer."""

from __future__ import annotations

import math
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
    M2_2280_LENGTH_MM,
    M2_2280_WIDTH_MM,
    MOUNTING_PITCH_MM,
    PANEL_WIDTH_MM,
    U_HEIGHT_MM,
    AddInCardSpec,
    CropFrame,
    DeviceDefinition,
    DeviceRevision,
    DriveBayArray,
    DriveMediaType,
    EnclosureMaterial,
    ModuleSpec,
    PortSpec,
    RackModelSpec,
    ShelfItemCatalogSpec,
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
    if "\\" in attr_value:
        msg = f"Disallowed backslash escape in SVG attribute {attr_name!r}"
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

    # Left & right mounting ears (outer canvas stays transparent for light/dark stage backgrounds)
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


def _subwidth_chassis_x(revision: DeviceRevision, face: ViewFace) -> float | None:
    if revision.width_mm is None or revision.width_mm >= CLEAR_OPENING_MM:
        return None
    chassis_w = revision.width_mm
    kit = revision.mount_kit
    ear_side = kit.ear_side if kit is not None else None
    style = kit.style if kit is not None else "rack-ears"

    if style == "extended-ear":
        # For extended-ear kits, ear_side names the side occupied by the extended accessory ear
        # from the front, so the switch chassis sits flush against the opposite rail.
        if ear_side == "right":
            side = "left"
        elif ear_side == "left":
            side = "right"
        else:
            side = "center"
    else:
        side = ear_side if ear_side in ("left", "right") else "center"

    if face == "rear":
        if side == "left":
            side = "right"
        elif side == "right":
            side = "left"

    if style == "extended-ear":
        if side == "left":
            return EAR_WIDTH_MM
        if side == "right":
            return EAR_WIDTH_MM + CLEAR_OPENING_MM - chassis_w
        return (PANEL_WIDTH_MM - chassis_w) / 2.0

    if side == "left":
        return EAR_WIDTH_MM + 2.0
    if side == "right":
        return EAR_WIDTH_MM + CLEAR_OPENING_MM - chassis_w - 2.0
    return (PANEL_WIDTH_MM - chassis_w) / 2.0


def _draw_extended_ear_segment(
    parent: ET.Element,
    *,
    seg_x: float,
    seg_w: float,
    chassis_y: float,
    chassis_h: float,
    face: ViewFace,
    seg_id: str,
) -> None:
    if face == "front":
        # Flush flat solid faceplate spanning between the rack rail and switch chassis
        _el(
            parent,
            "rect",
            {
                "id": seg_id,
                "x": f"{seg_x:.2f}",
                "y": f"{chassis_y:.2f}",
                "width": f"{seg_w:.2f}",
                "height": f"{chassis_h:.2f}",
                "rx": "1.2",
                "fill": "#1e293b",
                "stroke": "#94a3b8",
                "stroke-width": "0.8",
            },
        )
        return

    # Rear view: hollow recessed cavity behind the flat front faceplate with power-adapter tray
    cavity_g = _el(parent, "g", {"id": seg_id})
    _el(
        cavity_g,
        "rect",
        {
            "x": f"{seg_x:.2f}",
            "y": f"{chassis_y:.2f}",
            "width": f"{seg_w:.2f}",
            "height": f"{chassis_h:.2f}",
            "rx": "1.2",
            "fill": "#090d16",
            "stroke": "#475569",
            "stroke-width": "0.7",
            "stroke-dasharray": "3 2",
        },
    )
    if seg_w >= 24.0:
        pad_x = min(8.0, seg_w * 0.12)
        pad_y = min(5.5, chassis_h * 0.18)
        tray_w = seg_w - 2.0 * pad_x
        tray_h = chassis_h - 2.0 * pad_y
        _el(
            cavity_g,
            "rect",
            {
                "x": f"{seg_x + pad_x:.2f}",
                "y": f"{chassis_y + pad_y:.2f}",
                "width": f"{tray_w:.2f}",
                "height": f"{tray_h:.2f}",
                "rx": "1.4",
                "fill": "#111827",
                "stroke": "#64748b",
                "stroke-width": "0.6",
            },
        )
        # Subtle inner retention ribs inside hollow adapter cavity
        for frac in (0.33, 0.67):
            rib_x = seg_x + pad_x + tray_w * frac
            _el(
                cavity_g,
                "line",
                {
                    "x1": f"{rib_x:.2f}",
                    "y1": f"{chassis_y + pad_y + 1.5:.2f}",
                    "x2": f"{rib_x:.2f}",
                    "y2": f"{chassis_y + pad_y + tray_h - 1.5:.2f}",
                    "stroke": "#334155",
                    "stroke-width": "0.5",
                },
            )


def _draw_subwidth_chassis(
    parent: ET.Element, revision: DeviceRevision, face: ViewFace = "front"
) -> float | None:
    chassis_x = _subwidth_chassis_x(revision, face)
    if chassis_x is None or revision.width_mm is None:
        return None
    panel_h = revision.u_height * U_HEIGHT_MM
    clear_h = panel_h - 2.0 * IMAGE_VERTICAL_INSET_MM
    chassis_w = revision.width_mm
    chassis_y = IMAGE_VERTICAL_INSET_MM + 1.0
    chassis_h = clear_h - 2.0
    kit = revision.mount_kit
    style = kit.style if kit is not None else "rack-ears"

    sub_g = _el(parent, "g", {"id": "subwidth-chassis"})

    # Darken unused clear-opening area behind mount kit
    _el(
        sub_g,
        "rect",
        {
            "x": f"{EAR_WIDTH_MM + 0.5:.2f}",
            "y": f"{IMAGE_VERTICAL_INSET_MM + 0.5:.2f}",
            "width": f"{CLEAR_OPENING_MM - 1.0:.2f}",
            "height": f"{clear_h - 1.0:.2f}",
            "rx": "1.2",
            "fill": "#090d16",
            "stroke": "#334155",
            "stroke-width": "0.5",
        },
    )

    # Mount kit bridge hardware
    left_gap = chassis_x - EAR_WIDTH_MM
    right_start = chassis_x + chassis_w
    right_gap = (EAR_WIDTH_MM + CLEAR_OPENING_MM) - right_start
    if style == "shelf":
        tray_h = 3.0
        _el(
            sub_g,
            "rect",
            {
                "x": f"{EAR_WIDTH_MM:.2f}",
                "y": f"{panel_h - IMAGE_VERTICAL_INSET_MM - tray_h:.2f}",
                "width": f"{CLEAR_OPENING_MM:.2f}",
                "height": f"{tray_h:.2f}",
                "fill": "#475569",
                "stroke": "#64748b",
                "stroke-width": "0.4",
            },
        )
    elif style == "extended-ear":
        has_both = left_gap > 1.0 and right_gap > 1.0
        base_id = "extended-ear-faceplate" if face == "front" else "extended-ear-cavity"
        if left_gap > 1.0:
            _draw_extended_ear_segment(
                sub_g,
                seg_x=EAR_WIDTH_MM,
                seg_w=left_gap,
                chassis_y=chassis_y,
                chassis_h=chassis_h,
                face=face,
                seg_id=f"{base_id}-left" if has_both else base_id,
            )
        if right_gap > 1.0:
            _draw_extended_ear_segment(
                sub_g,
                seg_x=right_start,
                seg_w=right_gap,
                chassis_y=chassis_y,
                chassis_h=chassis_h,
                face=face,
                seg_id=f"{base_id}-right" if has_both else base_id,
            )
    else:
        bar_y = panel_h / 2.0 - 4.0
        if left_gap > 1.0:
            _el(
                sub_g,
                "rect",
                {
                    "x": f"{EAR_WIDTH_MM:.2f}",
                    "y": f"{bar_y:.2f}",
                    "width": f"{left_gap:.2f}",
                    "height": "8.0",
                    "fill": "#334155",
                    "stroke": "#64748b",
                    "stroke-width": "0.5",
                },
            )
        if right_gap > 1.0:
            _el(
                sub_g,
                "rect",
                {
                    "x": f"{right_start:.2f}",
                    "y": f"{bar_y:.2f}",
                    "width": f"{right_gap:.2f}",
                    "height": "8.0",
                    "fill": "#334155",
                    "stroke": "#64748b",
                    "stroke-width": "0.5",
                },
            )

    # Sub-width chassis enclosure
    _el(
        sub_g,
        "rect",
        {
            "id": "subwidth-chassis-body",
            "x": f"{chassis_x:.2f}",
            "y": f"{chassis_y:.2f}",
            "width": f"{chassis_w:.2f}",
            "height": f"{chassis_h:.2f}",
            "rx": "1.5",
            "fill": "#1e293b",
            "stroke": "#94a3b8",
            "stroke-width": "0.8",
        },
    )
    return chassis_x


def _draw_pcie_slots(parent: ET.Element, revision: DeviceRevision, face: ViewFace) -> None:
    matching = [slot for slot in revision.pcie_slots if (slot.face or "rear") == face]
    if not matching:
        return

    panel_h = revision.u_height * U_HEIGHT_MM
    pcie_g = _el(parent, "g", {"id": f"{face}-pcie-slots"})

    for idx, slot in enumerate(matching):
        orient = slot.orientation or "horizontal"
        if slot.form_factor == "m.2":
            base_len = M2_2280_LENGTH_MM
            base_thick = M2_2280_WIDTH_MM
        else:
            base_len = 80.0 if slot.height == "low-profile" else 120.0
            base_thick = 18.0 * (slot.max_slot_width or 1)
        if orient == "vertical":
            w = min(base_thick, CLEAR_OPENING_MM - 4.0)
            h = min(base_len, panel_h - 2.0 * IMAGE_VERTICAL_INSET_MM - 2.0)
        else:
            w = min(base_len, CLEAR_OPENING_MM - 4.0)
            h = min(base_thick, panel_h - 2.0 * IMAGE_VERTICAL_INSET_MM - 2.0)

        if slot.dx_mm is not None and slot.dy_mm is not None:
            cx, cy = slot.dx_mm, slot.dy_mm
        elif slot.nx is not None and slot.ny is not None:
            cx, cy = slot.nx * PANEL_WIDTH_MM, slot.ny * panel_h
        else:
            cx = EAR_WIDTH_MM + CLEAR_OPENING_MM - w / 2.0 - 12.0
            cy = IMAGE_VERTICAL_INSET_MM + 12.0 + idx * (h + 3.0)

        x = max(EAR_WIDTH_MM + 1.0, min(cx - w / 2.0, EAR_WIDTH_MM + CLEAR_OPENING_MM - w - 1.0))
        y = max(
            IMAGE_VERTICAL_INSET_MM + 1.0,
            min(cy - h / 2.0, panel_h - IMAGE_VERTICAL_INSET_MM - h - 1.0),
        )

        slot_g = _el(pcie_g, "g", {"id": f"pcie-slot-{slot.id}"})
        _el(
            slot_g,
            "rect",
            {
                "x": f"{x:.2f}",
                "y": f"{y:.2f}",
                "width": f"{w:.2f}",
                "height": f"{h:.2f}",
                "rx": "1.0",
                "fill": "#0b1120",
                "stroke": "#64748b",
                "stroke-width": "0.6",
            },
        )
        # Ventilation cutouts along bracket
        if orient == "horizontal":
            vent_x = x + 6.0
            while vent_x + 5.0 < x + w - 18.0:
                _el(
                    slot_g,
                    "rect",
                    {
                        "x": f"{vent_x:.2f}",
                        "y": f"{y + h * 0.35:.2f}",
                        "width": "4.0",
                        "height": f"{max(1.5, h * 0.3):.2f}",
                        "rx": "0.5",
                        "fill": "#334155",
                    },
                )
                vent_x += 7.0
        _el(
            slot_g,
            "text",
            {
                "x": f"{x + w - 3.0:.2f}",
                "y": f"{y + h / 2.0 + 1.6:.2f}",
                "text-anchor": "end",
                "font-family": "sans-serif",
                "font-size": "4.2",
                "fill": "#94a3b8",
            },
            text=slot.id[:20],
        )


def _draw_module_bays(parent: ET.Element, revision: DeviceRevision, face: ViewFace) -> None:
    matching = [bay for bay in revision.module_bays if (bay.face or "front") in (face, "both")]
    if not matching:
        return

    panel_h = revision.u_height * U_HEIGHT_MM
    default_h = panel_h - 2.0 * IMAGE_VERTICAL_INSET_MM - 6.0
    bays_g = _el(parent, "g", {"id": f"{face}-module-bays"})

    total_auto_w = sum(bay.width_mm for bay in matching if bay.dx_mm is None)
    auto_count = sum(1 for bay in matching if bay.dx_mm is None)
    gap = max(2.0, (CLEAR_OPENING_MM - total_auto_w) / (auto_count + 1)) if auto_count > 0 else 2.0
    cursor_x = EAR_WIDTH_MM + gap

    bay_kind_strokes: dict[str, str] = {
        "psu": "#f59e0b",
        "fan": "#22c55e",
        "storage": "#a78bfa",
        "interface": "#38bdf8",
    }

    for bay in matching:
        w = min(bay.width_mm, CLEAR_OPENING_MM - 2.0)
        h = min(bay.height_mm or default_h, panel_h - 2.0 * IMAGE_VERTICAL_INSET_MM - 2.0)
        if bay.dx_mm is not None:
            x = EAR_WIDTH_MM + bay.dx_mm
        else:
            x = cursor_x
            cursor_x += w + gap
        y = IMAGE_VERTICAL_INSET_MM + bay.dy_mm if bay.dy_mm is not None else (panel_h - h) / 2.0

        stroke = bay_kind_strokes.get(bay.bay_kind or "interface", "#38bdf8")
        bay_g = _el(bays_g, "g", {"id": f"module-bay-{bay.id}"})
        _el(
            bay_g,
            "rect",
            {
                "x": f"{x:.2f}",
                "y": f"{y:.2f}",
                "width": f"{w:.2f}",
                "height": f"{h:.2f}",
                "rx": "1.2",
                "fill": "#0b1120",
                "stroke": stroke,
                "stroke-width": "0.6",
                "stroke-dasharray": "2.5 2.0",
            },
        )
        _el(
            bay_g,
            "text",
            {
                "x": f"{x + w / 2.0:.2f}",
                "y": f"{y + h / 2.0 + 1.8:.2f}",
                "text-anchor": "middle",
                "font-family": "sans-serif",
                "font-size": "5.0",
                "fill": "#94a3b8",
            },
            text=bay.id[:24],
        )


def _draw_rack_shelf(parent: ET.Element, revision: DeviceRevision) -> None:
    shelf = revision.shelf
    if shelf is None:
        return

    panel_h = revision.u_height * U_HEIGHT_MM
    deck_h = min(shelf.deck_thickness_mm or 3.0, panel_h - 4.0)
    usable_w = min(shelf.usable_width_mm or 440.0, CLEAR_OPENING_MM - 2.0)
    usable_x = (PANEL_WIDTH_MM - usable_w) / 2.0
    direction = shelf.support_direction or "below"

    if direction == "above":
        deck_y = IMAGE_VERTICAL_INSET_MM + 1.0
        clear_y = deck_y + deck_h + 1.0
        clear_h = max(4.0, panel_h - IMAGE_VERTICAL_INSET_MM - clear_y - 1.0)
    elif direction == "flush":
        deck_y = panel_h / 2.0 - deck_h / 2.0
        clear_y = IMAGE_VERTICAL_INSET_MM + 1.0
        clear_h = max(4.0, deck_y - clear_y - 1.0)
    else:
        deck_y = panel_h - IMAGE_VERTICAL_INSET_MM - deck_h - 1.0
        clear_y = IMAGE_VERTICAL_INSET_MM + 1.0
        clear_h = max(4.0, deck_y - clear_y - 1.0)

    shelf_g = _el(parent, "g", {"id": "rack-shelf"})

    # Open clearance frame above/below deck
    _el(
        shelf_g,
        "rect",
        {
            "x": f"{usable_x:.2f}",
            "y": f"{clear_y:.2f}",
            "width": f"{usable_w:.2f}",
            "height": f"{clear_h:.2f}",
            "rx": "1.2",
            "fill": "#090d16",
            "stroke": "#475569",
            "stroke-width": "0.6",
            "stroke-dasharray": "3.0 2.0",
        },
    )

    # Solid shelf deck lip
    _el(
        shelf_g,
        "rect",
        {
            "x": f"{EAR_WIDTH_MM:.2f}",
            "y": f"{deck_y:.2f}",
            "width": f"{CLEAR_OPENING_MM:.2f}",
            "height": f"{deck_h:.2f}",
            "rx": "0.6",
            "fill": "#475569",
            "stroke": "#94a3b8",
            "stroke-width": "0.6",
        },
    )

    # Load rating badge
    badge_parts: list[str] = [shelf.mount_style or "shelf"]
    if shelf.max_load_kg is not None:
        badge_parts.append(f"max {shelf.max_load_kg:.0f} kg")
    _el(
        shelf_g,
        "text",
        {
            "x": f"{PANEL_WIDTH_MM / 2.0:.2f}",
            "y": f"{clear_y + clear_h / 2.0 + 1.8:.2f}",
            "text-anchor": "middle",
            "font-family": "sans-serif",
            "font-size": "5.2",
            "fill": "#94a3b8",
        },
        text=" · ".join(badge_parts)[:48],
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


def _draw_ac_connector_icon(
    port_g: ET.Element,
    connector: str,
    x: float,
    y: float,
    *,
    compact: bool = False,
) -> bool:
    """Draw AC power connector icon (c8, c13/14/19/20, nema-5-15, nema-5-20, nema-l5-30)."""
    if connector == "c8":
        w, h = (14.0, 8.5) if compact else (16.0, 9.5)
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - w / 2:.2f}",
                "y": f"{y - h / 2:.2f}",
                "width": f"{w:.2f}",
                "height": f"{h:.2f}",
                "rx": f"{h / 2:.2f}",
                "fill": "#090d16",
                "stroke": "#ef4444",
                "stroke-width": "0.75",
            },
        )
        pin_dx = w * 0.22
        for px_off in (-pin_dx, pin_dx):
            _el(
                port_g,
                "circle",
                {
                    "cx": f"{x + px_off:.2f}",
                    "cy": f"{y:.2f}",
                    "r": "1.3",
                    "fill": "#cbd5e1",
                },
            )
        return True

    if connector == "nema-l5-30":
        r = 8.5 if compact else 10.5
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{r:.2f}",
                "fill": "#090d16",
                "stroke": "#ef4444",
                "stroke-width": "0.85",
            },
        )
        # 3 curved twist-lock slots arranged radially
        r_in = r * 0.56
        for dx_off, dy_off in ((0.0, -r_in), (-r_in * 0.86, r_in * 0.5), (r_in * 0.86, r_in * 0.5)):
            _el(
                port_g,
                "circle",
                {
                    "cx": f"{x + dx_off:.2f}",
                    "cy": f"{y + dy_off:.2f}",
                    "r": "1.4",
                    "fill": "#cbd5e1",
                },
            )
        return True

    if connector == "nema-5-20":
        w, h = (18.0, 13.0) if compact else (24.0, 16.0)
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
        # T-slot neutral (left), vertical hot (right), ground (bottom center)
        sx = w / 24.0
        sy = h / 16.0
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - 5.5 * sx:.2f}",
                "y": f"{y - 4.2 * sy:.2f}",
                "width": f"{1.8 * sx:.2f}",
                "height": f"{5.0 * sy:.2f}",
                "fill": "#cbd5e1",
            },
        )
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - 5.5 * sx:.2f}",
                "y": f"{y - 2.6 * sy:.2f}",
                "width": f"{4.0 * sx:.2f}",
                "height": f"{1.6 * sy:.2f}",
                "fill": "#cbd5e1",
            },
        )
        _el(
            port_g,
            "rect",
            {
                "x": f"{x + 3.8 * sx:.2f}",
                "y": f"{y - 4.2 * sy:.2f}",
                "width": f"{1.8 * sx:.2f}",
                "height": f"{5.0 * sy:.2f}",
                "fill": "#cbd5e1",
            },
        )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y + 3.5 * sy:.2f}",
                "r": f"{1.4 * sx:.2f}",
                "fill": "#cbd5e1",
            },
        )
        return True

    if connector in ("c13", "c14", "c19", "c20", "nema-5-15"):
        w, h = (18.0, 12.0) if compact else (24.0, 16.0)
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
                "stroke-width": "0.8" if not compact else "0.7",
            },
        )
        offsets = (
            ((-4.2, 1.8), (0.0, -2.4), (4.2, 1.8))
            if compact
            else ((-5.0, 2.0), (0.0, -3.0), (5.0, 2.0))
        )
        pw, ph = (1.6, 3.2) if compact else (2.0, 4.0)
        for px_off, py_off in offsets:
            _el(
                port_g,
                "rect",
                {
                    "x": f"{x + px_off - pw / 2:.2f}",
                    "y": f"{y + py_off - ph / 2:.2f}",
                    "width": f"{pw:.1f}",
                    "height": f"{ph:.1f}",
                    "fill": "#cbd5e1",
                },
            )
        return True

    if connector == "powercon-20a":
        r = 5.4 if compact else 6.4
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{r:.2f}",
                "fill": "#090d16",
                "stroke": "#38bdf8",
                "stroke-width": "0.85",
            },
        )
        r_in = r * 0.56
        for deg in (-120, 0, 120):
            rad = math.radians(deg)
            _el(
                port_g,
                "circle",
                {
                    "cx": f"{x + r_in * math.cos(rad):.2f}",
                    "cy": f"{y + r_in * math.sin(rad):.2f}",
                    "r": "1.0",
                    "fill": "#cbd5e1",
                },
            )
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - 1.1:.2f}",
                "y": f"{y - 1.1:.2f}",
                "width": "2.2",
                "height": "2.2",
                "rx": "0.4",
                "fill": "#38bdf8",
            },
        )
        return True

    if connector == "powercon-true1":
        w, h = (11.6, 10.0) if compact else (13.6, 11.4)
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - w / 2:.2f}",
                "y": f"{y - h / 2:.2f}",
                "width": f"{w:.2f}",
                "height": f"{h:.2f}",
                "rx": "3.0",
                "fill": "#090d16",
                "stroke": "#eab308",
                "stroke-width": "0.85",
            },
        )
        _el(
            port_g,
            "line",
            {
                "x1": f"{x:.2f}",
                "y1": f"{y - h * 0.30:.2f}",
                "x2": f"{x:.2f}",
                "y2": f"{y - h * 0.06:.2f}",
                "stroke": "#fde047",
                "stroke-width": "1.2",
                "stroke-linecap": "round",
            },
        )
        for dx_start, dx_end in ((-0.28, -0.08), (0.08, 0.28)):
            _el(
                port_g,
                "line",
                {
                    "x1": f"{x + w * dx_start:.2f}",
                    "y1": f"{y + h * 0.18:.2f}",
                    "x2": f"{x + w * dx_end:.2f}",
                    "y2": f"{y + h * 0.18:.2f}",
                    "stroke": "#fde047",
                    "stroke-width": "1.2",
                    "stroke-linecap": "round",
                },
            )
        return True

    return False


def _draw_pro_av_connector_icon(
    port_g: ET.Element,
    connector: str,
    x: float,
    y: float,
    *,
    compact: bool = False,
) -> bool:
    """Draw clean-room Pro-AV video, audio, lighting, and ruggedized connector icons."""
    scale = 0.85 if compact else 1.0

    if connector == "hdmi":
        w, h = 13.0 * scale, 5.2 * scale
        hw, hh = w / 2.0, h / 2.0
        pts = (
            f"{x - hw:.2f},{y - hh:.2f} "
            f"{x + hw:.2f},{y - hh:.2f} "
            f"{x + hw:.2f},{y + hh * 0.2:.2f} "
            f"{x + hw * 0.72:.2f},{y + hh:.2f} "
            f"{x - hw * 0.72:.2f},{y + hh:.2f} "
            f"{x - hw:.2f},{y + hh * 0.2:.2f}"
        )
        _el(
            port_g,
            "polygon",
            {
                "points": pts,
                "fill": "#020617",
                "stroke": "#f59e0b",
                "stroke-width": "0.7",
            },
        )
        _el(
            port_g,
            "line",
            {
                "x1": f"{x - hw * 0.65:.2f}",
                "y1": f"{y:.2f}",
                "x2": f"{x + hw * 0.65:.2f}",
                "y2": f"{y:.2f}",
                "stroke": "#fbbf24",
                "stroke-width": "0.7",
            },
        )
        return True

    if connector == "displayport":
        w, h = 13.0 * scale, 5.6 * scale
        hw, hh = w / 2.0, h / 2.0
        pts = (
            f"{x - hw:.2f},{y - hh:.2f} "
            f"{x + hw:.2f},{y - hh:.2f} "
            f"{x + hw:.2f},{y + hh * 0.18:.2f} "
            f"{x + hw * 0.62:.2f},{y + hh:.2f} "
            f"{x - hw:.2f},{y + hh:.2f}"
        )
        _el(
            port_g,
            "polygon",
            {
                "points": pts,
                "fill": "#020617",
                "stroke": "#f59e0b",
                "stroke-width": "0.7",
            },
        )
        _el(
            port_g,
            "line",
            {
                "x1": f"{x - hw * 0.70:.2f}",
                "y1": f"{y:.2f}",
                "x2": f"{x + hw * 0.60:.2f}",
                "y2": f"{y:.2f}",
                "stroke": "#fbbf24",
                "stroke-width": "0.7",
            },
        )
        return True

    if connector == "vga":
        hw, hh = 7.4 * scale, 3.8 * scale
        pts = (
            f"{x - hw:.2f},{y - hh:.2f} "
            f"{x + hw:.2f},{y - hh:.2f} "
            f"{x + hw * 0.82:.2f},{y + hh:.2f} "
            f"{x - hw * 0.82:.2f},{y + hh:.2f}"
        )
        for sx in (-hw - 2.0 * scale, hw + 2.0 * scale):
            _el(
                port_g,
                "circle",
                {
                    "cx": f"{x + sx:.2f}",
                    "cy": f"{y:.2f}",
                    "r": f"{1.1 * scale:.2f}",
                    "fill": "#475569",
                },
            )
        _el(
            port_g,
            "polygon",
            {
                "points": pts,
                "fill": "#020617",
                "stroke": "#f59e0b",
                "stroke-width": "0.7",
            },
        )
        return True

    if connector == "smpte-311m":
        s = 11.6 * scale
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - s / 2:.2f}",
                "y": f"{y - s / 2:.2f}",
                "width": f"{s:.2f}",
                "height": f"{s:.2f}",
                "rx": "2.0",
                "fill": "#090d16",
                "stroke": "#f59e0b",
                "stroke-width": "0.7",
            },
        )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{4.2 * scale:.2f}",
                "fill": "#020617",
                "stroke": "#fbbf24",
                "stroke-width": "0.75",
            },
        )
        for dx_off in (-1.6 * scale, 1.6 * scale):
            _el(
                port_g,
                "circle",
                {
                    "cx": f"{x + dx_off:.2f}",
                    "cy": f"{y - 1.2 * scale:.2f}",
                    "r": f"{0.9 * scale:.2f}",
                    "fill": "#fde68a",
                },
            )
            _el(
                port_g,
                "circle",
                {
                    "cx": f"{x + dx_off:.2f}",
                    "cy": f"{y + 1.6 * scale:.2f}",
                    "r": f"{0.7 * scale:.2f}",
                    "fill": "none",
                    "stroke": "#fbbf24",
                    "stroke-width": "0.65",
                },
            )
        return True

    if connector == "opticalcon":
        s = 11.2 * scale
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - s / 2:.2f}",
                "y": f"{y - s / 2:.2f}",
                "width": f"{s:.2f}",
                "height": f"{s:.2f}",
                "rx": "2.2",
                "fill": "#090d16",
                "stroke": "#f59e0b",
                "stroke-width": "0.7",
            },
        )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{4.1 * scale:.2f}",
                "fill": "none",
                "stroke": "#fbbf24",
                "stroke-width": "0.75",
            },
        )
        bw, bh = 2.4 * scale, 3.0 * scale
        for dx_off in (-2.9 * scale, 0.5 * scale):
            _el(
                port_g,
                "rect",
                {
                    "x": f"{x + dx_off:.2f}",
                    "y": f"{y - bh / 2:.2f}",
                    "width": f"{bw:.2f}",
                    "height": f"{bh:.2f}",
                    "rx": "0.3",
                    "fill": "none",
                    "stroke": "#fde68a",
                    "stroke-width": "0.65",
                },
            )
        return True

    if connector == "xlr-3":
        r = 5.4 * scale
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{r:.2f}",
                "fill": "#090d16",
                "stroke": "#a855f7",
                "stroke-width": "0.8",
            },
        )
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - 1.2 * scale:.2f}",
                "y": f"{y - r - 0.3:.2f}",
                "width": f"{2.4 * scale:.2f}",
                "height": f"{1.4 * scale:.2f}",
                "fill": "#c084fc",
            },
        )
        for px_off, py_off in (
            (-2.1 * scale, -0.8 * scale),
            (2.1 * scale, -0.8 * scale),
            (0.0, 2.2 * scale),
        ):
            _el(
                port_g,
                "circle",
                {
                    "cx": f"{x + px_off:.2f}",
                    "cy": f"{y + py_off:.2f}",
                    "r": f"{0.95 * scale:.2f}",
                    "fill": "#d8b4fe",
                },
            )
        return True

    if connector == "xlr-4":
        r = 5.4 * scale
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{r:.2f}",
                "fill": "#090d16",
                "stroke": "#ef4444",
                "stroke-width": "0.8",
            },
        )
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - 1.2 * scale:.2f}",
                "y": f"{y - r - 0.3:.2f}",
                "width": f"{2.4 * scale:.2f}",
                "height": f"{1.4 * scale:.2f}",
                "fill": "#f87171",
            },
        )
        for px_off, py_off in (
            (-2.2 * scale, -1.0 * scale),
            (2.2 * scale, -1.0 * scale),
            (-1.4 * scale, 2.0 * scale),
            (1.4 * scale, 2.0 * scale),
        ):
            _el(
                port_g,
                "circle",
                {
                    "cx": f"{x + px_off:.2f}",
                    "cy": f"{y + py_off:.2f}",
                    "r": f"{0.85 * scale:.2f}",
                    "fill": "#fca5a5",
                },
            )
        return True

    if connector == "xlr-5":
        r = 5.6 * scale
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{r:.2f}",
                "fill": "#090d16",
                "stroke": "#ec4899",
                "stroke-width": "0.8",
            },
        )
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - 1.2 * scale:.2f}",
                "y": f"{y - r - 0.3:.2f}",
                "width": f"{2.4 * scale:.2f}",
                "height": f"{1.4 * scale:.2f}",
                "fill": "#f472b6",
            },
        )
        pin_r = 2.8 * scale
        for deg in (165, 130, 90, 50, 15):
            rad = math.radians(deg)
            _el(
                port_g,
                "circle",
                {
                    "cx": f"{x + pin_r * math.cos(rad):.2f}",
                    "cy": f"{y + pin_r * math.sin(rad) - 0.2 * scale:.2f}",
                    "r": f"{0.72 * scale:.2f}",
                    "fill": "#f9a8d4",
                },
            )
        return True

    if connector == "trs":
        r = 4.6 * scale
        hex_pts = " ".join(
            f"{x + r * math.cos(math.pi / 3 * i + math.pi / 6):.2f},"
            f"{y + r * math.sin(math.pi / 3 * i + math.pi / 6):.2f}"
            for i in range(6)
        )
        _el(
            port_g,
            "polygon",
            {
                "points": hex_pts,
                "fill": "#090d16",
                "stroke": "#a855f7",
                "stroke-width": "0.75",
            },
        )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{2.7 * scale:.2f}",
                "fill": "none",
                "stroke": "#c084fc",
                "stroke-width": "0.7",
            },
        )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{1.3 * scale:.2f}",
                "fill": "#d8b4fe",
            },
        )
        return True

    if connector == "trs-3-5":
        r = 3.6 * scale
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{r:.2f}",
                "fill": "#090d16",
                "stroke": "#a855f7",
                "stroke-width": "0.75",
            },
        )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{2.2 * scale:.2f}",
                "fill": "none",
                "stroke": "#c084fc",
                "stroke-width": "0.65",
                "stroke-dasharray": "1.6 0.9",
            },
        )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{1.1 * scale:.2f}",
                "fill": "#d8b4fe",
            },
        )
        return True

    if connector == "ts":
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{4.4 * scale:.2f}",
                "fill": "#090d16",
                "stroke": "#a855f7",
                "stroke-width": "0.8",
            },
        )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{1.9 * scale:.2f}",
                "fill": "#d8b4fe",
            },
        )
        return True

    if connector == "rca":
        r = 4.3 * scale
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{r:.2f}",
                "fill": "#090d16",
                "stroke": "#a855f7",
                "stroke-width": "0.8",
            },
        )
        for dx1, dy1, dx2, dy2 in (
            (0.0, -r, 0.0, -r * 0.6),
            (0.0, r * 0.6, 0.0, r),
            (-r, 0.0, -r * 0.6, 0.0),
            (r * 0.6, 0.0, r, 0.0),
        ):
            _el(
                port_g,
                "line",
                {
                    "x1": f"{x + dx1:.2f}",
                    "y1": f"{y + dy1:.2f}",
                    "x2": f"{x + dx2:.2f}",
                    "y2": f"{y + dy2:.2f}",
                    "stroke": "#c084fc",
                    "stroke-width": "0.7",
                },
            )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{1.5 * scale:.2f}",
                "fill": "#d8b4fe",
            },
        )
        return True

    if connector == "speakon":
        r = 5.6 * scale
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{r:.2f}",
                "fill": "#090d16",
                "stroke": "#a855f7",
                "stroke-width": "0.8",
            },
        )
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - 1.4 * scale:.2f}",
                "y": f"{y - r - 0.5:.2f}",
                "width": f"{2.8 * scale:.2f}",
                "height": f"{1.6 * scale:.2f}",
                "rx": "0.4",
                "fill": "#c084fc",
            },
        )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{1.8 * scale:.2f}",
                "fill": "none",
                "stroke": "#c084fc",
                "stroke-width": "0.7",
            },
        )
        for deg in (-45, 45, 135, 225):
            rad = math.radians(deg)
            _el(
                port_g,
                "line",
                {
                    "x1": f"{x + 2.2 * scale * math.cos(rad):.2f}",
                    "y1": f"{y + 2.2 * scale * math.sin(rad):.2f}",
                    "x2": f"{x + 4.2 * scale * math.cos(rad):.2f}",
                    "y2": f"{y + 4.2 * scale * math.sin(rad):.2f}",
                    "stroke": "#d8b4fe",
                    "stroke-width": "0.95",
                    "stroke-linecap": "round",
                },
            )
        return True

    if connector == "db25":
        hw, hh = 9.0 * scale, 3.6 * scale
        pts = (
            f"{x - hw:.2f},{y - hh:.2f} "
            f"{x + hw:.2f},{y - hh:.2f} "
            f"{x + hw * 0.86:.2f},{y + hh:.2f} "
            f"{x - hw * 0.86:.2f},{y + hh:.2f}"
        )
        for sx in (-hw - 1.8 * scale, hw + 1.8 * scale):
            _el(
                port_g,
                "circle",
                {
                    "cx": f"{x + sx:.2f}",
                    "cy": f"{y:.2f}",
                    "r": f"{1.1 * scale:.2f}",
                    "fill": "#475569",
                },
            )
        _el(
            port_g,
            "polygon",
            {
                "points": pts,
                "fill": "#020617",
                "stroke": "#a855f7",
                "stroke-width": "0.7",
            },
        )
        for dy_off in (-1.1 * scale, 1.1 * scale):
            _el(
                port_g,
                "line",
                {
                    "x1": f"{x - hw * 0.72:.2f}",
                    "y1": f"{y + dy_off:.2f}",
                    "x2": f"{x + hw * 0.72:.2f}",
                    "y2": f"{y + dy_off:.2f}",
                    "stroke": "#d8b4fe",
                    "stroke-width": "0.75",
                    "stroke-dasharray": "0.8 0.9",
                },
            )
        return True

    if connector == "phoenix":
        w, h = 14.4 * scale, 8.0 * scale
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - w / 2:.2f}",
                "y": f"{y - h / 2:.2f}",
                "width": f"{w:.2f}",
                "height": f"{h:.2f}",
                "rx": "1.0",
                "fill": "#090d16",
                "stroke": "#10b981",
                "stroke-width": "0.8",
            },
        )
        for sx in (-4.4 * scale, 0.0, 4.4 * scale):
            _el(
                port_g,
                "circle",
                {
                    "cx": f"{x + sx:.2f}",
                    "cy": f"{y:.2f}",
                    "r": f"{1.5 * scale:.2f}",
                    "fill": "none",
                    "stroke": "#6ee7b7",
                    "stroke-width": "0.7",
                },
            )
        return True

    if connector == "ethercon":
        r = 5.6 * scale
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{r:.2f}",
                "fill": "#090d16",
                "stroke": "#60a5fa",
                "stroke-width": "0.8",
            },
        )
        iw, ih = 6.2 * scale, 5.4 * scale
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - iw / 2:.2f}",
                "y": f"{y - ih / 2:.2f}",
                "width": f"{iw:.2f}",
                "height": f"{ih:.2f}",
                "rx": "0.6",
                "fill": "#020617",
                "stroke": "#93c5fd",
                "stroke-width": "0.65",
            },
        )
        return True

    return False


def _draw_port(
    parent: ET.Element,
    port: PortSpec,
    u_height: int,
    *,
    canvas_w_mm: float = PANEL_WIDTH_MM,
    canvas_h_mm: float | None = None,
) -> None:
    panel_h = canvas_h_mm if canvas_h_mm is not None else u_height * U_HEIGHT_MM
    x = (
        port.dx_mm
        if port.dx_mm is not None
        else (port.nx * canvas_w_mm if port.nx is not None else None)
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

    if _draw_ac_connector_icon(port_g, connector, x, y, compact=canvas_w_mm < 100.0):
        return
    if _draw_pro_av_connector_icon(port_g, connector, x, y, compact=canvas_w_mm < 100.0):
        return
    if connector in ("usp-rps", "dc-terminal"):
        w = 24.0 if connector == "usp-rps" else 16.0
        h = 12.0 if connector == "usp-rps" else 11.0
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - w / 2:.2f}",
                "y": f"{y - h / 2:.2f}",
                "width": f"{w:.2f}",
                "height": f"{h:.2f}",
                "rx": "1.2",
                "fill": "#090d16",
                "stroke": "#f97316",
                "stroke-width": "0.8",
            },
        )
        pin_offsets = (-6.0, 0.0, 6.0) if connector == "usp-rps" else (-3.5, 3.5)
        for px_off in pin_offsets:
            _el(
                port_g,
                "circle",
                {
                    "cx": f"{x + px_off:.2f}",
                    "cy": f"{y:.2f}",
                    "r": "1.3",
                    "fill": "#fdba74",
                },
            )
    elif connector == "dc-barrel":
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": "4.2",
                "fill": "#090d16",
                "stroke": "#f97316",
                "stroke-width": "0.8",
            },
        )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": "1.4",
                "fill": "#fdba74",
            },
        )
    elif connector in ("sma", "bnc"):
        r_outer = 4.6 if connector == "bnc" else 3.8
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": f"{r_outer:.1f}",
                "fill": "#090d16",
                "stroke": "#eab308",
                "stroke-width": "0.8",
            },
        )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": "1.2",
                "fill": "#fde047",
            },
        )
    elif connector == "micro-bnc":
        # Compact HD-BNC / Micro-BNC coax with side bayonet lugs
        for lx in (-4.1, 4.1):
            _el(
                port_g,
                "line",
                {
                    "x1": f"{x + lx:.2f}",
                    "y1": f"{y - 0.8:.2f}",
                    "x2": f"{x + lx:.2f}",
                    "y2": f"{y + 0.8:.2f}",
                    "stroke": "#eab308",
                    "stroke-width": "0.9",
                },
            )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": "3.3",
                "fill": "#090d16",
                "stroke": "#eab308",
                "stroke-width": "0.75",
            },
        )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": "1.8",
                "fill": "none",
                "stroke": "#fde047",
                "stroke-width": "0.6",
            },
        )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": "0.75",
                "fill": "#fde047",
            },
        )
    elif connector == "din-1-0-2-3":
        # Miniature DIN 1.0/2.3 push-pull coax with top/bottom collar flats
        for ly in (-4.1, 4.1):
            _el(
                port_g,
                "line",
                {
                    "x1": f"{x - 1.6:.2f}",
                    "y1": f"{y + ly:.2f}",
                    "x2": f"{x + 1.6:.2f}",
                    "y2": f"{y + ly:.2f}",
                    "stroke": "#eab308",
                    "stroke-width": "0.9",
                },
            )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": "3.4",
                "fill": "#090d16",
                "stroke": "#eab308",
                "stroke-width": "0.75",
            },
        )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": "1.9",
                "fill": "none",
                "stroke": "#fde047",
                "stroke-width": "0.6",
            },
        )
        _el(
            port_g,
            "circle",
            {
                "cx": f"{x:.2f}",
                "cy": f"{y:.2f}",
                "r": "0.8",
                "fill": "#fde047",
            },
        )
    elif connector == "db9":
        # Trapezoidal DE-9 / DB9 serial connector with mounting holes
        pts = (
            f"{x - 7.5:.2f},{y - 3.6:.2f} "
            f"{x + 7.5:.2f},{y - 3.6:.2f} "
            f"{x + 6.0:.2f},{y + 3.6:.2f} "
            f"{x - 6.0:.2f},{y + 3.6:.2f}"
        )
        _el(
            port_g,
            "polygon",
            {
                "points": pts,
                "fill": "#020617",
                "stroke": "#22d3ee",
                "stroke-width": "0.7",
            },
        )
        for sx in (-9.6, 9.6):
            _el(
                port_g,
                "circle",
                {
                    "cx": f"{x + sx:.2f}",
                    "cy": f"{y:.2f}",
                    "r": "1.2",
                    "fill": "#475569",
                },
            )
    elif connector in ("sfp", "sfp+", "sfp28", "qsfp", "qsfp+", "qsfp28", "qsfp-dd"):
        is_qsfp = connector in ("qsfp", "qsfp+", "qsfp28", "qsfp-dd")
        w = 20.0 if connector == "qsfp-dd" else (18.0 if is_qsfp else 13.5)
        h = 9.0
        stroke = "#06b6d4" if connector in ("sfp28", "qsfp+", "qsfp28", "qsfp-dd") else "#38bdf8"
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
        if connector in ("sfp28", "qsfp+", "qsfp28", "qsfp-dd"):
            _el(
                port_g,
                "rect",
                {
                    "x": f"{x - w / 2 + 1.5:.2f}",
                    "y": f"{y - h / 2 + 1.0:.2f}",
                    "width": f"{w - 3.0:.2f}",
                    "height": "1.6",
                    "fill": stroke,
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


def _render_zero_u_pdu_svg(
    device: DeviceDefinition,
    revision: DeviceRevision,
    *,
    face: ViewFace,
    variant: VariantState,
) -> str:
    width_mm = revision.width_mm or 55.0
    height_mm = revision.height_mm or 1485.0
    root = ET.Element(
        f"{{{SVG_NS}}}svg",
        {
            "viewBox": f"0 0 {width_mm:.2f} {height_mm:.2f}",
            "width": f"{width_mm:.2f}mm",
            "height": f"{height_mm:.2f}mm",
        },
    )
    _el(
        root,
        "title",
        text=f"{device.manufacturer} {device.model} ({revision.rev_id}) - {face} ({variant})",
    )

    chassis_g = _el(root, "g", {"id": "zero-u-chassis"})
    # Top and bottom mounting brackets
    bracket_h = min(18.0, height_mm * 0.04)
    for by in (0.0, height_mm - bracket_h):
        _el(
            chassis_g,
            "rect",
            {
                "x": f"{width_mm * 0.12:.2f}",
                "y": f"{by:.2f}",
                "width": f"{width_mm * 0.76:.2f}",
                "height": f"{bracket_h:.2f}",
                "rx": "1.5",
                "fill": "#334155",
                "stroke": "#64748b",
                "stroke-width": "0.6",
            },
        )
        _el(
            chassis_g,
            "circle",
            {
                "cx": f"{width_mm / 2.0:.2f}",
                "cy": f"{by + bracket_h / 2.0:.2f}",
                "r": "2.4",
                "fill": "#020617",
                "stroke": "#94a3b8",
                "stroke-width": "0.5",
            },
        )

    # Vertical strip body
    _el(
        chassis_g,
        "rect",
        {
            "x": "1.0",
            "y": f"{bracket_h:.2f}",
            "width": f"{width_mm - 2.0:.2f}",
            "height": f"{height_mm - 2.0 * bracket_h:.2f}",
            "rx": "2.5",
            "fill": "#1e293b",
            "stroke": "#475569",
            "stroke-width": "0.8",
        },
    )

    ports_g = _el(root, "g", {"id": f"{face}-ports"})
    for port in revision.ports:
        if port.face == face:
            _draw_port(
                ports_g,
                port,
                0,
                canvas_w_mm=width_mm,
                canvas_h_mm=height_mm,
            )

    ET.register_namespace("", SVG_NS)
    return sanitize_svg(ET.tostring(root, encoding="unicode"))


def render_faceplate_svg(
    device: DeviceDefinition,
    revision: DeviceRevision,
    *,
    face: ViewFace = "front",
    variant: VariantState = "default",
) -> str:
    """Generate a sanitized EIA-310 SVG faceplate for the given face and cover state."""
    if revision.u_height == 0:
        return _render_zero_u_pdu_svg(device, revision, face=face, variant=variant)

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
        chassis_x = _draw_subwidth_chassis(details_g, revision, face)
        _draw_rack_shelf(details_g, revision)
        _draw_module_bays(details_g, revision, face)
        _draw_pcie_slots(details_g, revision, face)
        for array in revision.drive_bay_arrays:
            if array.face == face:
                _draw_drive_bay_array(details_g, array)

        ports_g = _el(root, "g", {"id": f"{face}-ports"})
        for port in revision.ports:
            if port.face == face:
                _draw_port(ports_g, port, revision.u_height)

        # Status LEDs & subtle device label in top-left of the active chassis opening
        label_origin_x = chassis_x if chassis_x is not None else EAR_WIDTH_MM
        _el(
            details_g,
            "circle",
            {
                "cx": f"{label_origin_x + 5.5:.2f}",
                "cy": f"{IMAGE_VERTICAL_INSET_MM + 5.5:.2f}",
                "r": "1.4",
                "fill": "#22c55e",
            },
        )
        _el(
            details_g,
            "text",
            {
                "x": f"{label_origin_x + 10.0:.2f}",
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


def _panel_material_class(material: EnclosureMaterial) -> str:
    if material == "open":
        return "rdl-side-panel-open"
    if material in ("glass", "acrylic"):
        return "rdl-side-panel-glass"
    if material in ("mesh", "perforated"):
        return "rdl-side-panel-mesh"
    return "rdl-side-panel-solid"


def render_device_depth_svg(
    device: DeviceDefinition,
    revision: DeviceRevision,
    *,
    reference_depth_mm: float = 1000.0,
) -> str:
    """Generate a theme-adaptive side-profile depth preview SVG for a device revision."""
    depth_mm = revision.depth_mm if revision.depth_mm is not None else 0.0
    scale_depth = max(reference_depth_mm, depth_mm + 100.0) if depth_mm > 0 else reference_depth_mm
    usable_ref_mm = max(100.0, scale_depth - 150.0)

    vb_w = 360.0
    vb_h = 116.0
    rail_x0 = 36.0
    rail_span_px = 296.0
    rail_y0 = 20.0
    rail_h = 62.0

    usable_x1 = rail_x0 + rail_span_px * (usable_ref_mm / scale_depth)
    outer_x1 = rail_x0 + rail_span_px

    root = ET.Element(
        f"{{{SVG_NS}}}svg",
        {
            "viewBox": f"0 0 {vb_w:.0f} {vb_h:.0f}",
            "class": "rdl-depth-svg",
            "role": "img",
            "aria-label": (
                f"{device.manufacturer} {device.model} ({revision.rev_id}) side depth profile"
            ),
        },
    )
    depth_in = depth_mm / 25.4
    _el(
        root,
        "title",
        text=(
            f"{device.manufacturer} {device.model} ({revision.rev_id}) side profile — "
            f"{depth_mm:g} mm ({depth_in:.1f} in)"
        ),
    )

    # Reference rack enclosure outline (outer depth)
    _el(
        root,
        "rect",
        {
            "x": f"{rail_x0:.1f}",
            "y": f"{rail_y0:.1f}",
            "width": f"{rail_span_px:.1f}",
            "height": f"{rail_h:.1f}",
            "rx": "3",
            "class": "rdl-side-rack-frame",
            "fill": "none",
            "stroke": "#64748b",
            "stroke-width": "1",
            "stroke-dasharray": "4 3",
        },
    )

    # Usable depth rear rail marker
    _el(
        root,
        "line",
        {
            "x1": f"{usable_x1:.1f}",
            "y1": f"{rail_y0:.1f}",
            "x2": f"{usable_x1:.1f}",
            "y2": f"{rail_y0 + rail_h:.1f}",
            "class": "rdl-side-usable-rail",
            "stroke": "#94a3b8",
            "stroke-width": "1",
            "stroke-dasharray": "2 2",
        },
    )

    # Front mounting rail bar
    _el(
        root,
        "rect",
        {
            "x": f"{rail_x0 - 4.0:.1f}",
            "y": f"{rail_y0:.1f}",
            "width": "4.0",
            "height": f"{rail_h:.1f}",
            "rx": "1",
            "class": "rdl-side-front-rail",
            "fill": "#475569",
        },
    )

    # Top labels
    _el(
        root,
        "text",
        {
            "x": f"{rail_x0:.1f}",
            "y": "13.0",
            "class": "rdl-side-muted",
            "font-family": "sans-serif",
            "font-size": "8.5",
            "fill": "#64748b",
        },
        text="Front rail",
    )
    _el(
        root,
        "text",
        {
            "x": f"{outer_x1:.1f}",
            "y": "13.0",
            "text-anchor": "end",
            "class": "rdl-side-muted",
            "font-family": "sans-serif",
            "font-size": "8.5",
            "fill": "#64748b",
        },
        text=f"Ref rack: {scale_depth:g} mm ({usable_ref_mm:g} mm usable)",
    )

    # Device side chassis body
    chassis_w = max(14.0, rail_span_px * (depth_mm / scale_depth)) if depth_mm > 0 else 40.0
    if revision.u_height == 0:
        chassis_h = rail_h - 6.0
    else:
        chassis_h = min(50.0, max(20.0, 14.0 + revision.u_height * 8.0))
    chassis_y = rail_y0 + (rail_h - chassis_h) / 2.0

    # Front ear flange
    _el(
        root,
        "rect",
        {
            "x": f"{rail_x0 - 2.0:.1f}",
            "y": f"{chassis_y - 2.0:.1f}",
            "width": "3.0",
            "height": f"{chassis_h + 4.0:.1f}",
            "rx": "0.8",
            "class": "rdl-side-ear",
            "fill": "#0f766e",
        },
    )

    _el(
        root,
        "rect",
        {
            "x": f"{rail_x0 + 1.0:.1f}",
            "y": f"{chassis_y:.1f}",
            "width": f"{chassis_w:.1f}",
            "height": f"{chassis_h:.1f}",
            "rx": "2.5",
            "class": "rdl-side-chassis",
            "fill": "#ccfbf1",
            "stroke": "#0f766e",
            "stroke-width": "1.4",
        },
    )

    # U-height label inside chassis
    _el(
        root,
        "text",
        {
            "x": f"{rail_x0 + 1.0 + chassis_w / 2.0:.1f}",
            "y": f"{chassis_y + chassis_h / 2.0 + 3.0:.1f}",
            "text-anchor": "middle",
            "class": "rdl-side-text",
            "font-family": "sans-serif",
            "font-size": "9.0",
            "font-weight": "600",
            "fill": "#0f172a",
        },
        text=f"{revision.u_height}U",
    )

    # Depth dimension line & callout below rack frame
    dim_y = rail_y0 + rail_h + 13.0
    dim_x1 = rail_x0 + 1.0 + chassis_w
    _el(
        root,
        "line",
        {
            "x1": f"{rail_x0 + 1.0:.1f}",
            "y1": f"{dim_y:.1f}",
            "x2": f"{dim_x1:.1f}",
            "y2": f"{dim_y:.1f}",
            "class": "rdl-side-dim-line",
            "stroke": "#0f766e",
            "stroke-width": "1.2",
        },
    )
    for tick_x in (rail_x0 + 1.0, dim_x1):
        _el(
            root,
            "line",
            {
                "x1": f"{tick_x:.1f}",
                "y1": f"{dim_y - 3.5:.1f}",
                "x2": f"{tick_x:.1f}",
                "y2": f"{dim_y + 3.5:.1f}",
                "class": "rdl-side-dim-line",
                "stroke": "#0f766e",
                "stroke-width": "1.2",
            },
        )

    depth_class = "Full depth" if revision.is_full_depth else "Short / half depth"
    dim_label = f"{depth_mm:g} mm ({depth_in:.1f} in) · {depth_class}"
    _el(
        root,
        "text",
        {
            "x": f"{rail_x0:.1f}",
            "y": f"{vb_h - 6.0:.1f}",
            "class": "rdl-side-text",
            "font-family": "sans-serif",
            "font-size": "9.0",
            "font-weight": "600",
            "fill": "#0f172a",
        },
        text=dim_label,
    )

    ET.register_namespace("", SVG_NS)
    return sanitize_svg(ET.tostring(root, encoding="unicode"))


def render_rack_profile_svg(rack: RackModelSpec) -> str:
    """Generate a theme-adaptive side-profile preview SVG for a rack/cabinet model."""
    vb_w = 220.0
    vb_h = 112.0

    # Scale box proportionally while keeping both compact 6U and 42U racks legible
    max_box_w = 132.0
    max_box_h = 68.0
    box_w = max(62.0, min(max_box_w, (rack.depth_mm / 1050.0) * max_box_w))
    box_h = max(30.0, min(max_box_h, 24.0 + (rack.u_height / 42.0) * (max_box_h - 24.0)))
    box_x = 42.0 + (max_box_w - box_w) / 2.0
    box_y = 18.0 + (max_box_h - box_h) / 2.0

    enc = rack.enclosure
    side_mat: EnclosureMaterial = (
        enc.left_panel.material
        if enc.left_panel is not None
        else (enc.right_panel.material if enc.right_panel is not None else "open")
    )
    front_mat: EnclosureMaterial = enc.front_door.material if enc.front_door is not None else "open"
    rear_mat: EnclosureMaterial = enc.rear_door.material if enc.rear_door is not None else "open"
    top_mat: EnclosureMaterial = enc.top_panel.material if enc.top_panel is not None else "open"

    root = ET.Element(
        f"{{{SVG_NS}}}svg",
        {
            "viewBox": f"0 0 {vb_w:.0f} {vb_h:.0f}",
            "class": "rdl-rack-profile-svg",
            "role": "img",
            "aria-label": f"{rack.name} side profile",
        },
    )
    _el(
        root,
        "title",
        text=(
            f"{rack.name} — {rack.u_height}U, {rack.width_mm}x{rack.depth_mm:g} mm "
            f"({rack.usable_depth_mm:g} mm usable)"
        ),
    )

    # Side panel body
    body_attrs: dict[str, str] = {
        "x": f"{box_x:.1f}",
        "y": f"{box_y:.1f}",
        "width": f"{box_w:.1f}",
        "height": f"{box_h:.1f}",
        "rx": "2",
        "class": f"rdl-side-cabinet {_panel_material_class(side_mat)}",
        "fill": "#f8fafc" if side_mat == "open" else "#e2e8f0",
        "stroke": "#475569",
        "stroke-width": "1.2",
    }
    if side_mat == "open":
        body_attrs["stroke-dasharray"] = "3 2"
    _el(root, "rect", body_attrs)

    # Usable depth internal mounting rails
    slack_ratio = max(0.0, (rack.depth_mm - rack.usable_depth_mm) / rack.depth_mm)
    front_setback_px = box_w * slack_ratio * 0.4
    usable_w_px = max(8.0, box_w * (rack.usable_depth_mm / rack.depth_mm))
    front_rail_x = box_x + front_setback_px
    rear_rail_x = min(box_x + box_w - 2.0, front_rail_x + usable_w_px)

    for rx in (front_rail_x, rear_rail_x):
        _el(
            root,
            "line",
            {
                "x1": f"{rx:.1f}",
                "y1": f"{box_y + 2.0:.1f}",
                "x2": f"{rx:.1f}",
                "y2": f"{box_y + box_h - 2.0:.1f}",
                "class": "rdl-side-dim-line",
                "stroke": "#0f766e",
                "stroke-width": "1.3",
            },
        )

    # Front door (left edge) & rear door (right edge) indicators
    for edge_x, mat, panel in (
        (box_x - 3.0, front_mat, enc.front_door),
        (box_x + box_w, rear_mat, enc.rear_door),
    ):
        if mat == "open":
            continue
        door_attrs: dict[str, str] = {
            "x": f"{edge_x:.1f}",
            "y": f"{box_y:.1f}",
            "width": "3.0",
            "height": f"{box_h:.1f}",
            "rx": "0.8",
            "class": f"rdl-side-door {_panel_material_class(mat)}",
            "fill": "#0f766e" if mat in ("glass", "acrylic") else "#475569",
        }
        if mat in ("mesh", "perforated"):
            door_attrs["stroke"] = "#94a3b8"
            door_attrs["stroke-width"] = "0.6"
            door_attrs["stroke-dasharray"] = "2 1.5"
        _el(root, "rect", door_attrs)
        if panel is not None and panel.lockable:
            _el(
                root,
                "circle",
                {
                    "cx": f"{edge_x + 1.5:.1f}",
                    "cy": f"{box_y + box_h / 2.0:.1f}",
                    "r": "1.3",
                    "class": "rdl-side-ear",
                    "fill": "#0f766e",
                },
            )

    # Top panel fan indicators
    if top_mat != "open":
        _el(
            root,
            "line",
            {
                "x1": f"{box_x:.1f}",
                "y1": f"{box_y:.1f}",
                "x2": f"{box_x + box_w:.1f}",
                "y2": f"{box_y:.1f}",
                "class": "rdl-side-top-cap",
                "stroke": "#334155",
                "stroke-width": "2.0",
            },
        )
    if enc.top_panel is not None and enc.top_panel.fans is not None:
        fan_count = min(enc.top_panel.fans.count, 4)
        span = box_w * 0.6
        start_x = box_x + (box_w - span) / 2.0
        step = span / max(1, fan_count)
        for idx in range(fan_count):
            fx = start_x + step * (idx + 0.5)
            _el(
                root,
                "circle",
                {
                    "cx": f"{fx:.1f}",
                    "cy": f"{box_y - 4.5:.1f}",
                    "r": "3.0",
                    "class": "rdl-side-fan",
                    "fill": "none",
                    "stroke": "#0f766e",
                    "stroke-width": "1.0",
                },
            )

    # U-height label on left
    _el(
        root,
        "text",
        {
            "x": f"{box_x - 8.0:.1f}",
            "y": f"{box_y + box_h / 2.0 + 3.0:.1f}",
            "text-anchor": "end",
            "class": "rdl-side-text",
            "font-family": "sans-serif",
            "font-size": "9.0",
            "font-weight": "600",
            "fill": "#0f172a",
        },
        text=f"{rack.u_height}U",
    )

    # Outer & usable depth labels below
    _el(
        root,
        "text",
        {
            "x": f"{box_x + box_w / 2.0:.1f}",
            "y": f"{vb_h - 14.0:.1f}",
            "text-anchor": "middle",
            "class": "rdl-side-text",
            "font-family": "sans-serif",
            "font-size": "8.5",
            "font-weight": "600",
            "fill": "#0f172a",
        },
        text=f"{rack.depth_mm:g} mm ({rack.depth_mm / 25.4:.1f} in)",
    )
    _el(
        root,
        "text",
        {
            "x": f"{box_x + box_w / 2.0:.1f}",
            "y": f"{vb_h - 3.0:.1f}",
            "text-anchor": "middle",
            "class": "rdl-side-muted",
            "font-family": "sans-serif",
            "font-size": "7.5",
            "fill": "#64748b",
        },
        text=f"{rack.usable_depth_mm:g} mm usable",
    )

    ET.register_namespace("", SVG_NS)
    return sanitize_svg(ET.tostring(root, encoding="unicode"))


def card_bracket_dimensions_mm(card: AddInCardSpec) -> tuple[float, float]:
    """Return standard PCIe bracket or M.2 2280 (width_mm, height_mm) matching rack-design."""
    if card.form_factor == "m.2":
        return (M2_2280_LENGTH_MM, M2_2280_WIDTH_MM)
    width_mm = 80.0 if card.height == "low-profile" else 120.0
    height_mm = 18.0 * (card.slot_width or 1)
    return (width_mm, height_mm)


def module_dimensions_mm(module: ModuleSpec) -> tuple[float, float]:
    """Return carrier module (width_mm, height_mm) with 38 mm default height."""
    return (module.width_mm, module.height_mm if module.height_mm is not None else 38.0)


def _resolve_component_port_xy(
    port: PortSpec,
    idx: int,
    total: int,
    width_mm: float,
    height_mm: float,
) -> tuple[float, float]:
    if port.dx_mm is not None and port.dy_mm is not None:
        return (port.dx_mm, port.dy_mm)
    if port.nx is not None and port.ny is not None:
        return (port.nx * width_mm, port.ny * height_mm)
    margin = min(14.0, width_mm / (total + 1))
    usable = max(0.0, width_mm - 2.0 * margin)
    x = width_mm / 2.0 if total <= 1 else margin + (usable * idx) / (total - 1)
    y = height_mm * 0.58
    return (x, y)


def _draw_component_port(
    parent: ET.Element,
    port: PortSpec,
    *,
    x: float,
    y: float,
    compact: bool = False,
) -> None:
    connector = downcast_connector(port.physical_connector)
    port_g = _el(parent, "g", {"id": f"port-{port.port_id}"})

    if _draw_ac_connector_icon(port_g, connector, x, y, compact=compact):
        return
    if _draw_pro_av_connector_icon(port_g, connector, x, y, compact=compact):
        return
    if connector == "usb-c":
        w, h = (7.4, 3.0) if compact else (9.0, 3.6)
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - w / 2:.2f}",
                "y": f"{y - h / 2:.2f}",
                "width": f"{w:.2f}",
                "height": f"{h:.2f}",
                "rx": f"{h / 2:.2f}",
                "fill": "#020617",
                "stroke": "#a78bfa",
                "stroke-width": "0.6",
            },
        )
        _el(
            port_g,
            "line",
            {
                "x1": f"{x - w / 2 + 1.4:.2f}",
                "y1": f"{y:.2f}",
                "x2": f"{x + w / 2 - 1.4:.2f}",
                "y2": f"{y:.2f}",
                "stroke": "#c4b5fd",
                "stroke-width": "0.5",
            },
        )
    elif connector in ("sfp", "sfp+", "sfp28", "qsfp", "qsfp+", "qsfp28", "qsfp-dd"):
        w, h = (13.0, 8.6) if compact else (14.0, 9.2)
        stroke = "#06b6d4" if connector in ("sfp28", "qsfp+", "qsfp28", "qsfp-dd") else "#38bdf8"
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
                "stroke-width": "0.65",
            },
        )
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - w / 2 + 1.5:.2f}",
                "y": f"{y - h / 2 + 1.0:.2f}",
                "width": f"{w - 3.0:.2f}",
                "height": "1.5",
                "fill": stroke,
            },
        )
    elif connector == "mini-sas":
        w, h = (13.0, 7.6) if compact else (14.5, 8.4)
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
                "stroke": "#22c55e",
                "stroke-width": "0.65",
            },
        )
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - w / 2 + 2.0:.2f}",
                "y": f"{y - 1.2:.2f}",
                "width": f"{w - 4.0:.2f}",
                "height": "2.4",
                "fill": "#334155",
            },
        )
    elif connector in ("rj45", "console"):
        w, h = (10.5, 8.6) if compact else (12.0, 10.0)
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
                "stroke-width": "0.65",
            },
        )
        _el(
            port_g,
            "rect",
            {
                "x": f"{x - 2.6:.2f}",
                "y": f"{y - h / 2:.2f}",
                "width": "5.2",
                "height": "2.0",
                "fill": "#475569",
            },
        )
        if port.poe_watts is not None:
            _el(
                port_g,
                "circle",
                {
                    "cx": f"{x + w / 2 - 1.4:.2f}",
                    "cy": f"{y - h / 2 + 1.4:.2f}",
                    "r": "0.8",
                    "fill": "#f59e0b",
                },
            )
    else:
        w, h = (9.0, 6.0) if compact else (11.0, 7.0)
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
                "stroke-width": "0.65",
            },
        )


def _draw_ur_touchscreen_front(parent: ET.Element, width_mm: float, height_mm: float) -> None:
    """Clean-room front faceplate for UniFi Remote KVM (UR) with 1.69-inch touchscreen."""
    bezel_x = 3.0
    bezel_y = 2.5
    bezel_w = width_mm - 6.0
    bezel_h = height_mm - 5.0
    _el(
        parent,
        "rect",
        {
            "x": f"{bezel_x:.2f}",
            "y": f"{bezel_y:.2f}",
            "width": f"{bezel_w:.2f}",
            "height": f"{bezel_h:.2f}",
            "rx": "2.2",
            "fill": "#090d16",
            "stroke": "#475569",
            "stroke-width": "0.6",
        },
    )
    # 1.69" IPS display active viewport
    scr_w = min(28.0, bezel_w - 6.0)
    scr_h = min(23.0, bezel_h - 6.0)
    scr_x = (width_mm - scr_w) / 2.0
    scr_y = (height_mm - scr_h) / 2.0
    _el(
        parent,
        "rect",
        {
            "id": "ur-touchscreen",
            "x": f"{scr_x:.2f}",
            "y": f"{scr_y:.2f}",
            "width": f"{scr_w:.2f}",
            "height": f"{scr_h:.2f}",
            "rx": "1.6",
            "fill": "#020617",
            "stroke": "#38bdf8",
            "stroke-width": "0.55",
        },
    )
    # Subtle status ring & telemetry bars on display
    _el(
        parent,
        "circle",
        {
            "cx": f"{scr_x + 6.5:.2f}",
            "cy": f"{scr_y + scr_h / 2.0:.2f}",
            "r": "3.2",
            "fill": "none",
            "stroke": "#14b8a6",
            "stroke-width": "0.8",
        },
    )
    for idx, bar_w in enumerate((11.0, 8.5, 6.0)):
        _el(
            parent,
            "rect",
            {
                "x": f"{scr_x + 12.2:.2f}",
                "y": f"{scr_y + 6.5 + idx * 3.8:.2f}",
                "width": f"{bar_w:.1f}",
                "height": "1.6",
                "rx": "0.6",
                "fill": "#38bdf8" if idx == 0 else "#475569",
            },
        )
    _el(
        parent,
        "text",
        {
            "x": f"{width_mm / 2.0:.2f}",
            "y": f"{scr_y + scr_h - 2.2:.2f}",
            "text-anchor": "middle",
            "font-family": "sans-serif",
            "font-size": "3.2",
            "font-weight": "600",
            "fill": "#94a3b8",
        },
        text="UniFi UR",
    )


def _draw_vent_slots(
    parent: ET.Element,
    *,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    slot_w: float = 5.0,
    slot_h: float = 2.0,
    step_x: float = 8.0,
    step_y: float = 5.0,
) -> None:
    y = y0
    while y + slot_h <= y1:
        x = x0
        while x + slot_w <= x1:
            _el(
                parent,
                "rect",
                {
                    "x": f"{x:.2f}",
                    "y": f"{y:.2f}",
                    "width": f"{slot_w:.2f}",
                    "height": f"{slot_h:.2f}",
                    "rx": "0.8",
                    "fill": "#090d16",
                },
            )
            x += step_x
        y += step_y


def render_module_svg(module: ModuleSpec, *, face: ViewFace = "front") -> str:
    """Generate a sanitized clean-room SVG faceplate for a catalog carrier module."""
    width_mm, height_mm = module_dimensions_mm(module)
    root = ET.Element(
        f"{{{SVG_NS}}}svg",
        {
            "viewBox": f"0 0 {width_mm:.2f} {height_mm:.2f}",
            "width": f"{width_mm:.2f}mm",
            "height": f"{height_mm:.2f}mm",
        },
    )
    _el(root, "title", text=f"{module.name} ({module.slug}) - {face}")

    body_g = _el(root, "g", {"id": f"module-{face}-body"})
    _el(
        body_g,
        "rect",
        {
            "x": "0.5",
            "y": "0.5",
            "width": f"{width_mm - 1.0:.2f}",
            "height": f"{height_mm - 1.0:.2f}",
            "rx": "1.6",
            "fill": "#1e293b",
            "stroke": "#64748b",
            "stroke-width": "0.7",
        },
    )

    matching_ports = [p for p in module.ports if p.face == face]
    compact = width_mm <= 60.0 or height_mm <= 38.0

    if module.slug == "ubiquiti-ur" and face == "front":
        _draw_ur_touchscreen_front(body_g, width_mm, height_mm)
    elif module.slug == "jetkvm-compact-module" and face == "front":
        # Compact OLED status screen on left side
        _el(
            body_g,
            "rect",
            {
                "id": "jetkvm-oled",
                "x": "6.0",
                "y": "8.0",
                "width": "24.0",
                "height": "16.0",
                "rx": "1.4",
                "fill": "#020617",
                "stroke": "#38bdf8",
                "stroke-width": "0.6",
            },
        )
        _el(
            body_g,
            "text",
            {
                "x": "18.0",
                "y": "17.5",
                "text-anchor": "middle",
                "font-family": "sans-serif",
                "font-size": "4.2",
                "font-weight": "600",
                "fill": "#38bdf8",
            },
            text="JetKVM",
        )
        _el(body_g, "circle", {"cx": "8.0", "cy": "29.5", "r": "1.3", "fill": "#22c55e"})
    elif module.slug == "rpi5-compute-module" and face == "front":
        _el(body_g, "circle", {"cx": "7.5", "cy": "8.0", "r": "1.3", "fill": "#22c55e"})
        _el(body_g, "circle", {"cx": "12.0", "cy": "8.0", "r": "1.3", "fill": "#f59e0b"})
        _draw_vent_slots(
            body_g,
            x0=6.0,
            y0=14.0,
            x1=36.0,
            y1=height_mm - 5.0,
            slot_w=5.0,
            slot_h=2.0,
            step_x=7.5,
            step_y=4.5,
        )
        _el(
            body_g,
            "text",
            {
                "x": "17.0",
                "y": "9.4",
                "font-family": "sans-serif",
                "font-size": "4.2",
                "fill": "#cbd5e1",
            },
            text="RPi 5 Sled",
        )
    elif not matching_ports:
        _draw_vent_slots(
            body_g,
            x0=6.0,
            y0=7.0,
            x1=width_mm - 6.0,
            y1=height_mm - 9.0,
            slot_w=6.0,
            slot_h=2.2,
            step_x=9.5,
            step_y=5.0,
        )
        _el(
            body_g,
            "text",
            {
                "x": f"{width_mm / 2.0:.2f}",
                "y": f"{height_mm - 3.5:.2f}",
                "text-anchor": "middle",
                "font-family": "sans-serif",
                "font-size": "3.6",
                "fill": "#94a3b8",
            },
            text=f"{module.name} ({face})"[:36],
        )

    if matching_ports:
        ports_g = _el(root, "g", {"id": f"module-{face}-ports"})
        for idx, port in enumerate(matching_ports):
            px, py = _resolve_component_port_xy(port, idx, len(matching_ports), width_mm, height_mm)
            _draw_component_port(ports_g, port, x=px, y=py, compact=compact)

    ET.register_namespace("", SVG_NS)
    return sanitize_svg(ET.tostring(root, encoding="unicode"))


def render_shelf_item_svg(item: ShelfItemCatalogSpec, *, face: ViewFace = "front") -> str:
    """Generate a sanitized clean-room SVG faceplate for a catalog desktop shelf item."""
    width_mm = item.width_mm
    height_mm = item.height_mm
    root = ET.Element(
        f"{{{SVG_NS}}}svg",
        {
            "viewBox": f"0 0 {width_mm:.2f} {height_mm:.2f}",
            "width": f"{width_mm:.2f}mm",
            "height": f"{height_mm:.2f}mm",
        },
    )
    _el(root, "title", text=f"{item.name} ({item.slug}) - {face}")

    is_light_chassis = item.slug in ("apple-mac-mini-m4", "ubiquiti-usw-lite-16-poe")
    body_fill = (
        "#cbd5e1"
        if item.slug == "apple-mac-mini-m4"
        else ("#e2e8f0" if item.slug == "ubiquiti-usw-lite-16-poe" else "#1e293b")
    )
    body_stroke = "#64748b" if is_light_chassis else "#64748b"
    body_rx = "4.5" if item.slug == "apple-mac-mini-m4" else "2.0"

    body_g = _el(root, "g", {"id": f"shelf-item-{face}-body"})
    _el(
        body_g,
        "rect",
        {
            "x": "0.6",
            "y": "0.6",
            "width": f"{width_mm - 1.2:.2f}",
            "height": f"{height_mm - 1.2:.2f}",
            "rx": body_rx,
            "fill": body_fill,
            "stroke": body_stroke,
            "stroke-width": "0.8",
        },
    )

    matching_ports = [p for p in item.ports if p.face == face]
    compact = width_mm <= 60.0 or len(matching_ports) >= 12

    if item.slug == "ubiquiti-ur" and face == "front":
        _draw_ur_touchscreen_front(body_g, width_mm, height_mm)
    elif item.slug == "apple-mac-mini-m4" and face == "front":
        # Two front USB-C silhouettes + 3.5mm audio + status LED
        for ux in (width_mm * 0.28, width_mm * 0.40):
            _el(
                body_g,
                "rect",
                {
                    "x": f"{ux - 4.0:.2f}",
                    "y": f"{height_mm * 0.64 - 1.5:.2f}",
                    "width": "8.0",
                    "height": "3.0",
                    "rx": "1.5",
                    "fill": "#0f172a",
                },
            )
        _el(
            body_g,
            "circle",
            {
                "cx": f"{width_mm * 0.52:.2f}",
                "cy": f"{height_mm * 0.64:.2f}",
                "r": "1.8",
                "fill": "#0f172a",
            },
        )
        _el(
            body_g,
            "circle",
            {
                "cx": f"{width_mm * 0.78:.2f}",
                "cy": f"{height_mm * 0.64:.2f}",
                "r": "1.2",
                "fill": "#f8fafc",
                "stroke": "#64748b",
                "stroke-width": "0.4",
            },
        )
        _el(
            body_g,
            "text",
            {
                "x": f"{width_mm / 2.0:.2f}",
                "y": f"{height_mm * 0.34:.2f}",
                "text-anchor": "middle",
                "font-family": "sans-serif",
                "font-size": "5.2",
                "font-weight": "600",
                "fill": "#334155",
            },
            text="Mac mini (M4)",
        )
    elif item.slug == "arris-s33-modem" and face == "front":
        _el(
            body_g,
            "rect",
            {
                "x": "10.0",
                "y": "10.0",
                "width": f"{width_mm - 20.0:.2f}",
                "height": f"{height_mm - 26.0:.2f}",
                "rx": "2.4",
                "fill": "#0f172a",
                "stroke": "#334155",
                "stroke-width": "0.7",
            },
        )
        _draw_vent_slots(
            body_g,
            x0=16.0,
            y0=18.0,
            x1=width_mm - 16.0,
            y1=height_mm - 24.0,
            slot_w=8.0,
            slot_h=2.5,
            step_x=13.0,
            step_y=8.0,
        )
        _el(
            body_g,
            "circle",
            {
                "cx": f"{width_mm / 2.0:.2f}",
                "cy": f"{height_mm - 9.0:.2f}",
                "r": "2.6",
                "fill": "#38bdf8",
            },
        )
    elif item.slug == "ubiquiti-usw-lite-16-poe" and face == "front":
        _el(
            body_g,
            "rect",
            {
                "x": "5.0",
                "y": "5.0",
                "width": "12.0",
                "height": "12.0",
                "rx": "2.0",
                "fill": "#0f172a",
                "stroke": "#38bdf8",
                "stroke-width": "0.6",
            },
        )
        _el(
            body_g,
            "text",
            {
                "x": "11.0",
                "y": "12.4",
                "text-anchor": "middle",
                "font-family": "sans-serif",
                "font-size": "3.6",
                "font-weight": "600",
                "fill": "#38bdf8",
            },
            text="U",
        )
        _el(
            body_g,
            "text",
            {
                "x": "11.0",
                "y": f"{height_mm - 5.0:.2f}",
                "text-anchor": "middle",
                "font-family": "sans-serif",
                "font-size": "3.2",
                "fill": "#334155",
            },
            text="16-PoE",
        )
    elif not matching_ports:
        _draw_vent_slots(
            body_g,
            x0=8.0,
            y0=8.0,
            x1=width_mm - 8.0,
            y1=height_mm - 10.0,
            slot_w=6.5,
            slot_h=2.2,
            step_x=10.5,
            step_y=5.5,
        )
        _el(
            body_g,
            "text",
            {
                "x": f"{width_mm / 2.0:.2f}",
                "y": f"{height_mm - 4.0:.2f}",
                "text-anchor": "middle",
                "font-family": "sans-serif",
                "font-size": "4.0",
                "fill": "#334155" if is_light_chassis else "#94a3b8",
            },
            text=f"{item.name} ({face})"[:40],
        )

    if matching_ports:
        ports_g = _el(root, "g", {"id": f"shelf-item-{face}-ports"})
        for idx, port in enumerate(matching_ports):
            px, py = _resolve_component_port_xy(port, idx, len(matching_ports), width_mm, height_mm)
            _draw_component_port(ports_g, port, x=px, y=py, compact=compact)

    ET.register_namespace("", SVG_NS)
    return sanitize_svg(ET.tostring(root, encoding="unicode"))


def render_add_in_card_svg(card: AddInCardSpec, *, face: ViewFace = "rear") -> str:
    """Generate a sanitized clean-room SVG for a PCIe add-in card (rear bracket or front PCB)."""
    width_mm, height_mm = card_bracket_dimensions_mm(card)
    root = ET.Element(
        f"{{{SVG_NS}}}svg",
        {
            "viewBox": f"0 0 {width_mm:.2f} {height_mm:.2f}",
            "width": f"{width_mm:.2f}mm",
            "height": f"{height_mm:.2f}mm",
        },
    )
    _el(root, "title", text=f"{card.name} ({card.slug}) - {face}")

    body_g = _el(root, "g", {"id": f"card-{face}-body"})
    if card.form_factor == "m.2":
        # M.2 2280 PCB with left M-key edge connector pads and right standoff cutout
        _el(
            body_g,
            "rect",
            {
                "x": "0.5",
                "y": "0.5",
                "width": f"{width_mm - 1.0:.2f}",
                "height": f"{height_mm - 1.0:.2f}",
                "rx": "1.2",
                "fill": "#0f2922",
                "stroke": "#14b8a6",
                "stroke-width": "0.7",
            },
        )
        # M-key gold edge pads on left edge (top segment + M-key notch + bottom segment)
        _el(
            body_g,
            "rect",
            {
                "x": "1.0",
                "y": "1.8",
                "width": "3.4",
                "height": "11.5",
                "rx": "0.4",
                "fill": "#eab308",
            },
        )
        _el(
            body_g,
            "rect",
            {
                "x": "1.0",
                "y": "16.0",
                "width": "3.4",
                "height": "4.2",
                "rx": "0.4",
                "fill": "#eab308",
            },
        )
        # Standoff mounting hole on right edge
        _el(
            body_g,
            "circle",
            {
                "cx": f"{width_mm - 4.0:.2f}",
                "cy": f"{height_mm / 2.0:.2f}",
                "r": "2.0",
                "fill": "#090d16",
                "stroke": "#94a3b8",
                "stroke-width": "0.6",
            },
        )
        matching_ports = [p for p in card.ports if p.face == face]
        if matching_ports:
            ports_g = _el(root, "g", {"id": f"card-{face}-ports"})
            for idx, port in enumerate(matching_ports):
                px, py = _resolve_component_port_xy(
                    port, idx, len(matching_ports), width_mm, height_mm
                )
                _draw_component_port(ports_g, port, x=px, y=py, compact=True)
        else:
            _el(
                body_g,
                "text",
                {
                    "x": f"{width_mm / 2.0:.2f}",
                    "y": f"{height_mm / 2.0 + 1.4:.2f}",
                    "text-anchor": "middle",
                    "font-family": "sans-serif",
                    "font-size": "3.8",
                    "fill": "#e2e8f0",
                },
                text=card.name[:32],
            )
    elif face == "rear":
        # Metallic PCIe I/O bracket with left mounting flange
        _el(
            body_g,
            "rect",
            {
                "x": "0.5",
                "y": "0.5",
                "width": f"{width_mm - 1.0:.2f}",
                "height": f"{height_mm - 1.0:.2f}",
                "rx": "1.2",
                "fill": "#334155",
                "stroke": "#94a3b8",
                "stroke-width": "0.7",
            },
        )
        # Mounting tab & screw hole on left flange
        _el(
            body_g,
            "rect",
            {
                "x": "0.5",
                "y": "0.5",
                "width": "6.5",
                "height": f"{height_mm - 1.0:.2f}",
                "rx": "1.0",
                "fill": "#475569",
                "stroke": "#94a3b8",
                "stroke-width": "0.5",
            },
        )
        _el(
            body_g,
            "circle",
            {
                "cx": "3.8",
                "cy": f"{height_mm / 2.0:.2f}",
                "r": "1.6",
                "fill": "#090d16",
                "stroke": "#cbd5e1",
                "stroke-width": "0.4",
            },
        )

        matching_ports = [p for p in card.ports if p.face == "rear"]
        if not matching_ports:
            # Passive/GPU vented bracket (e.g. NVIDIA L4)
            _draw_vent_slots(
                body_g,
                x0=10.5,
                y0=3.5,
                x1=width_mm - 6.0,
                y1=height_mm - 3.5,
                slot_w=5.0,
                slot_h=2.4,
                step_x=7.5,
                step_y=4.4,
            )
        else:
            # Ventilation cutouts in open right section if space remains
            ports_g = _el(root, "g", {"id": "card-rear-ports"})
            for idx, port in enumerate(matching_ports):
                px, py = _resolve_component_port_xy(
                    port, idx, len(matching_ports), width_mm, height_mm
                )
                _draw_component_port(ports_g, port, x=px, y=py, compact=True)
    else:
        # Front (internal PCB edge) view
        _el(
            body_g,
            "rect",
            {
                "x": "0.5",
                "y": "0.5",
                "width": f"{width_mm - 1.0:.2f}",
                "height": f"{height_mm - 1.0:.2f}",
                "rx": "1.2",
                "fill": "#0f2922" if card.lanes is not None else "#1e293b",
                "stroke": "#14b8a6" if card.lanes is not None else "#64748b",
                "stroke-width": "0.7",
            },
        )
        if card.lanes is not None:
            # Gold PCIe edge-connector strip along bottom
            edge_w = min(width_mm - 16.0, 18.0 + card.lanes * 2.5)
            _el(
                body_g,
                "rect",
                {
                    "x": f"{(width_mm - edge_w) / 2.0:.2f}",
                    "y": f"{height_mm - 3.6:.2f}",
                    "width": f"{edge_w:.2f}",
                    "height": "2.4",
                    "rx": "0.4",
                    "fill": "#eab308",
                },
            )
        else:
            # ATX 2x5-pin internal header block for bracket-only cards like UACC-UR-ATX
            for pin_idx in range(5):
                for row_idx in range(2):
                    _el(
                        body_g,
                        "circle",
                        {
                            "cx": f"{width_mm / 2.0 - 8.0 + pin_idx * 4.0:.2f}",
                            "cy": f"{height_mm - 6.0 + row_idx * 2.6:.2f}",
                            "r": "0.75",
                            "fill": "#eab308",
                        },
                    )
        _el(
            body_g,
            "text",
            {
                "x": f"{width_mm / 2.0:.2f}",
                "y": f"{height_mm * 0.48:.2f}",
                "text-anchor": "middle",
                "font-family": "sans-serif",
                "font-size": "4.0",
                "fill": "#e2e8f0",
            },
            text=card.name[:32],
        )

    ET.register_namespace("", SVG_NS)
    return sanitize_svg(ET.tostring(root, encoding="unicode"))


def rasterize_component_svg_to_png(
    svg_path: Path,
    png_path: Path,
    *,
    width_mm: float,
    height_mm: float,
    px_per_mm: float = 6.0,
) -> Path:
    """Sanitize and rasterize a component SVG faceplate to an aspect-accurate PNG via resvg_py."""
    if not svg_path.is_file():
        msg = f"SVG input file not found: {svg_path}"
        raise FileNotFoundError(msg)

    sanitized = sanitize_svg(svg_path.read_text(encoding="utf-8"))
    width_px = max(64, round(width_mm * px_per_mm))
    height_px = max(32, round(height_mm * px_per_mm))

    root = ET.fromstring(sanitized)
    root.set("width", str(width_px))
    root.set("height", str(height_px))

    ET.register_namespace("", SVG_NS)
    prepared_svg = ET.tostring(root, encoding="unicode")
    png_bytes = resvg_py.svg_to_bytes(svg_string=prepared_svg, width=width_px, height=height_px)

    png_path.parent.mkdir(parents=True, exist_ok=True)
    png_path.write_bytes(png_bytes)
    return png_path
