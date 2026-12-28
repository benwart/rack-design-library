"""Deterministic port grid stamping, drive-bay layout builder, and verification overlay."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Literal

from PIL import Image, ImageDraw

from rack_design_library.logic.imaging import open_image_safe
from rack_design_library.models import (
    CLEAR_OPENING_MM,
    EAR_WIDTH_MM,
    IMAGE_VERTICAL_INSET_MM,
    PANEL_WIDTH_MM,
    U_HEIGHT_MM,
    BoundingBoxMm,
    CableCategory,
    CropFrame,
    DeviceRevision,
    DriveBayArray,
    DriveBayFormFactor,
    DriveBayOrientation,
    DriveBaySlot,
    DriveMediaType,
    ExitDirection,
    PortRole,
    PortSpec,
    ViewFace,
    default_cable_category,
)

# Nominal physical bay dimensions (width_mm, height_mm) in horizontal orientation
_BAY_NOMINAL_MM: dict[DriveBayFormFactor, tuple[float, float]] = {
    "3.5": (101.6, 26.1),
    "2.5": (70.0, 15.0),
    "m.2": (80.0, 22.0),
}

_CATEGORY_COLORS: dict[CableCategory, tuple[int, int, int]] = {
    "data": (56, 189, 248),
    "power": (248, 113, 113),
    "av": (192, 132, 252),
    "video": (245, 158, 11),
    "audio": (168, 85, 247),
    "lighting": (236, 72, 153),
}


def stamp_port_grid(
    *,
    rows: int,
    cols: int,
    start_x_mm: float,
    start_y_mm: float,
    pitch_x_mm: float,
    pitch_y_mm: float,
    u_height: int,
    face: ViewFace,
    physical_connector: str,
    name_pattern: str = "port-{index}",
    start_index: int = 1,
    order: Literal["row-major", "col-major"] = "row-major",
    exit_dir: ExitDirection = "out",
    category: CableCategory | None = None,
    role: PortRole = "interface",
    label_pattern: str | None = None,
    count: int | None = None,
) -> list[PortSpec]:
    """Generate exact PortSpec entries in EIA-310 panel mm coordinates for a port grid."""
    if rows < 1 or cols < 1:
        msg = f"rows and cols must be >= 1, got rows={rows}, cols={cols}"
        raise ValueError(msg)
    if u_height < 1:
        msg = f"u_height must be >= 1, got {u_height}"
        raise ValueError(msg)
    if cols > 1 and pitch_x_mm <= 0.0:
        msg = f"pitch_x_mm must be > 0 when cols > 1, got {pitch_x_mm}"
        raise ValueError(msg)
    if rows > 1 and pitch_y_mm <= 0.0:
        msg = f"pitch_y_mm must be > 0 when rows > 1, got {pitch_y_mm}"
        raise ValueError(msg)

    total_cells = rows * cols
    limit = total_cells if count is None else count
    if not (1 <= limit <= total_cells):
        msg = f"count must be in 1..{total_cells}, got {limit}"
        raise ValueError(msg)

    panel_h_mm = u_height * U_HEIGHT_MM
    coords: list[tuple[int, int]] = (
        [(r, c) for r in range(rows) for c in range(cols)]
        if order == "row-major"
        else [(r, c) for c in range(cols) for r in range(rows)]
    )

    ports: list[PortSpec] = []
    for idx, (r, c) in enumerate(coords[:limit]):
        dx_mm = round(start_x_mm + c * pitch_x_mm, 3)
        dy_mm = round(start_y_mm + r * pitch_y_mm, 3)
        if not (0.0 <= dx_mm <= PANEL_WIDTH_MM):
            msg = f"Stamped port X={dx_mm} mm exceeds PANEL_WIDTH_MM ({PANEL_WIDTH_MM} mm)"
            raise ValueError(msg)
        if not (0.0 <= dy_mm <= panel_h_mm):
            msg = f"Stamped port Y={dy_mm} mm exceeds device height ({panel_h_mm:.2f} mm)"
            raise ValueError(msg)

        fmt_vars = {"index": start_index + idx, "row": r + 1, "col": c + 1}
        port_id = name_pattern.format(**fmt_vars)
        label = label_pattern.format(**fmt_vars) if label_pattern is not None else None

        ports.append(
            PortSpec(
                port_id=port_id,
                face=face,
                physical_connector=physical_connector,
                category=category,
                role=role,
                dx_mm=dx_mm,
                dy_mm=dy_mm,
                nx=round(dx_mm / PANEL_WIDTH_MM, 8),
                ny=round(dy_mm / panel_h_mm, 8),
                exit_dir=exit_dir,
                label=label,
            )
        )
    return ports


def build_drive_bay_array(
    *,
    array_id: str,
    form_factor: DriveBayFormFactor,
    rows: int,
    cols: int,
    u_height: int,
    face: ViewFace = "front",
    orientation: DriveBayOrientation = "horizontal",
    x_mm: float | None = None,
    y_mm: float | None = None,
    w_mm: float | None = None,
    h_mm: float | None = None,
    gap_mm: float = 2.0,
    count: int | None = None,
    media: DriveMediaType | None = None,
    populated: bool | None = None,
    label_prefix: str = "Bay",
    start_bay: int = 0,
) -> DriveBayArray:
    """Build a DriveBayArray with exact EIA-310 bounding box and slot metadata."""
    if rows < 1 or cols < 1:
        msg = f"rows and cols must be >= 1, got rows={rows}, cols={cols}"
        raise ValueError(msg)
    if u_height < 1:
        msg = f"u_height must be >= 1, got {u_height}"
        raise ValueError(msg)
    if gap_mm < 0.0:
        msg = f"gap_mm must be >= 0, got {gap_mm}"
        raise ValueError(msg)

    total_slots = rows * cols
    bay_count = total_slots if count is None else count
    if not (1 <= bay_count <= total_slots):
        msg = f"count must be in 1..{total_slots}, got {bay_count}"
        raise ValueError(msg)

    nom_w, nom_h = _BAY_NOMINAL_MM[form_factor]
    bay_w, bay_h = (nom_w, nom_h) if orientation == "horizontal" else (nom_h, nom_w)

    panel_h_mm = u_height * U_HEIGHT_MM
    max_clear_h = panel_h_mm - 2.0 * IMAGE_VERTICAL_INSET_MM

    calc_w = cols * bay_w + (cols - 1) * gap_mm if w_mm is None else w_mm
    calc_h = rows * bay_h + (rows - 1) * gap_mm if h_mm is None else h_mm

    # Fit within clear opening when dimensions were auto-computed
    if w_mm is None and calc_w > CLEAR_OPENING_MM - 8.0:
        calc_w = CLEAR_OPENING_MM - 8.0
    if h_mm is None and calc_h > max_clear_h - 4.0:
        calc_h = max_clear_h - 4.0

    origin_x = (PANEL_WIDTH_MM - calc_w) / 2.0 if x_mm is None else x_mm
    origin_y = (panel_h_mm - calc_h) / 2.0 if y_mm is None else y_mm

    if origin_x < 0.0 or origin_x + calc_w > PANEL_WIDTH_MM + 0.01:
        msg = f"Drive bay array {array_id!r} exceeds PANEL_WIDTH_MM"
        raise ValueError(msg)
    if origin_y < 0.0 or origin_y + calc_h > panel_h_mm + 0.01:
        msg = f"Drive bay array {array_id!r} exceeds device height ({panel_h_mm:.2f} mm)"
        raise ValueError(msg)

    bbox = BoundingBoxMm(
        x_mm=round(origin_x, 3),
        y_mm=round(origin_y, 3),
        w_mm=round(calc_w, 3),
        h_mm=round(calc_h, 3),
    )
    slots = [
        DriveBaySlot(
            bay=start_bay + idx,
            populated=populated,
            media=media,
            label=f"{label_prefix} {start_bay + idx}",
        )
        for idx in range(bay_count)
    ]

    return DriveBayArray(
        id=array_id,
        face=face,
        form_factor=form_factor,
        count=bay_count,
        rows=rows,
        cols=cols,
        orientation=orientation,
        media=media,
        bbox=bbox,
        slots=slots,
    )


def compute_bay_slot_boxes(
    array: DriveBayArray,
    gap_mm: float = 1.5,
) -> list[tuple[int, BoundingBoxMm]]:
    """Subdivide a DriveBayArray bounding box into per-slot bounding boxes."""
    if array.bbox is None:
        return []

    rows = array.rows or 1
    cols = array.cols or math.ceil(array.count / rows)
    bbox = array.bbox

    eff_gap_x = min(gap_mm, bbox.w_mm / (cols * 4.0)) if cols > 1 else 0.0
    eff_gap_y = min(gap_mm, bbox.h_mm / (rows * 4.0)) if rows > 1 else 0.0

    cell_w = (bbox.w_mm - (cols - 1) * eff_gap_x) / cols
    cell_h = (bbox.h_mm - (rows - 1) * eff_gap_y) / rows

    slot_numbers = [slot.bay for slot in array.slots]
    results: list[tuple[int, BoundingBoxMm]] = []
    for idx in range(array.count):
        r = idx // cols
        c = idx % cols
        if r >= rows:
            break
        bay_num = slot_numbers[idx] if idx < len(slot_numbers) else idx
        sx = bbox.x_mm + c * (cell_w + eff_gap_x)
        sy = bbox.y_mm + r * (cell_h + eff_gap_y)
        results.append(
            (
                bay_num,
                BoundingBoxMm(
                    x_mm=round(sx, 3),
                    y_mm=round(sy, 3),
                    w_mm=round(cell_w, 3),
                    h_mm=round(cell_h, 3),
                ),
            )
        )
    return results


def _panel_mm_to_px(
    x_mm: float,
    y_mm: float,
    *,
    u_height: int,
    crop_frame: CropFrame,
    img_width: int,
    img_height: int,
) -> tuple[float, float]:
    panel_h_mm = u_height * U_HEIGHT_MM
    if crop_frame == "panel":
        origin_x, origin_y = 0.0, 0.0
        frame_w_mm = PANEL_WIDTH_MM
        frame_h_mm = panel_h_mm
    else:
        origin_x, origin_y = EAR_WIDTH_MM, IMAGE_VERTICAL_INSET_MM
        frame_w_mm = CLEAR_OPENING_MM
        frame_h_mm = panel_h_mm - 2.0 * IMAGE_VERTICAL_INSET_MM

    px = (x_mm - origin_x) / frame_w_mm * img_width
    py = (y_mm - origin_y) / frame_h_mm * img_height
    return (px, py)


def _resolve_port_mm(port: PortSpec, u_height: int) -> tuple[float, float] | None:
    panel_h_mm = u_height * U_HEIGHT_MM
    x_mm = (
        port.dx_mm
        if port.dx_mm is not None
        else (port.nx * PANEL_WIDTH_MM if port.nx is not None else None)
    )
    y_mm = (
        port.dy_mm
        if port.dy_mm is not None
        else (port.ny * panel_h_mm if port.ny is not None else None)
    )
    if x_mm is None or y_mm is None:
        return None
    return (x_mm, y_mm)


def render_verification_overlay(
    rectified_image_path: Path,
    revision: DeviceRevision,
    face: ViewFace,
    output_path: Path,
    crop_frame: CropFrame | None = None,
) -> Path:
    """Draw translucent port markers, labels, and drive-bay outlines over a rectified photo."""
    effective_frame: CropFrame = crop_frame or revision.crop_frame
    base = open_image_safe(rectified_image_path).convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # 1. Drive-bay arrays on this face
    for array in revision.drive_bay_arrays:
        if array.face != face or array.bbox is None:
            continue
        x0, y0 = _panel_mm_to_px(
            array.bbox.x_mm,
            array.bbox.y_mm,
            u_height=revision.u_height,
            crop_frame=effective_frame,
            img_width=base.width,
            img_height=base.height,
        )
        x1, y1 = _panel_mm_to_px(
            array.bbox.x_mm + array.bbox.w_mm,
            array.bbox.y_mm + array.bbox.h_mm,
            u_height=revision.u_height,
            crop_frame=effective_frame,
            img_width=base.width,
            img_height=base.height,
        )
        draw.rectangle(
            [x0, y0, x1, y1], fill=(245, 158, 11, 45), outline=(245, 158, 11, 220), width=2
        )

        for bay_num, box in compute_bay_slot_boxes(array):
            sx0, sy0 = _panel_mm_to_px(
                box.x_mm,
                box.y_mm,
                u_height=revision.u_height,
                crop_frame=effective_frame,
                img_width=base.width,
                img_height=base.height,
            )
            sx1, sy1 = _panel_mm_to_px(
                box.x_mm + box.w_mm,
                box.y_mm + box.h_mm,
                u_height=revision.u_height,
                crop_frame=effective_frame,
                img_width=base.width,
                img_height=base.height,
            )
            draw.rectangle([sx0, sy0, sx1, sy1], outline=(251, 191, 36, 180), width=1)
            draw.text((sx0 + 3, sy0 + 2), str(bay_num), fill=(255, 255, 255, 220))

    # 2. Positioned ports on this face
    marker_r = max(4, min(base.width, base.height) // 90)
    for port in revision.ports:
        if port.face != face:
            continue
        resolved = _resolve_port_mm(port, revision.u_height)
        if resolved is None:
            continue
        px, py = _panel_mm_to_px(
            resolved[0],
            resolved[1],
            u_height=revision.u_height,
            crop_frame=effective_frame,
            img_width=base.width,
            img_height=base.height,
        )
        cat = port.category or default_cable_category(port.physical_connector)
        r, g, b = _CATEGORY_COLORS[cat]
        draw.ellipse(
            [px - marker_r, py - marker_r, px + marker_r, py + marker_r],
            fill=(r, g, b, 150),
            outline=(255, 255, 255, 240),
            width=2,
        )
        draw.line(
            [px - marker_r - 3, py, px + marker_r + 3, py], fill=(255, 255, 255, 220), width=1
        )
        draw.line(
            [px, py - marker_r - 3, px, py + marker_r + 3], fill=(255, 255, 255, 220), width=1
        )
        draw.text(
            (px + marker_r + 3, py - marker_r),
            port.label or port.port_id,
            fill=(255, 255, 255, 240),
        )

    composited = Image.alpha_composite(base, overlay)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    composited.save(output_path)
    return output_path
