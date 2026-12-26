"""Offline EIA-310 image rectification, auto-quad suggestion, and cropping."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from rack_design_library.models import (
    CLEAR_OPENING_MM,
    EAR_WIDTH_MM,
    IMAGE_VERTICAL_INSET_MM,
    PANEL_WIDTH_MM,
    U_HEIGHT_MM,
    CropFrame,
)

MAX_IMAGE_PIXELS: int = 40_000_000
MAX_INPUT_BYTES: int = 50 * 1024 * 1024
_MIN_EDGE_LEN: float = 1e-3
_MIN_CROSS_MAG: float = 1e-3
_MAX_CONDITION_NUMBER: float = 1e10

Point2D = tuple[float, float]
Quad = tuple[Point2D, Point2D, Point2D, Point2D]
PerspectiveCoeffs = tuple[float, float, float, float, float, float, float, float]


def target_dimensions_px(
    u_height: int,
    crop_frame: CropFrame = "panel",
    px_per_mm: float = 4.0,
) -> tuple[int, int]:
    """Return exact target (width_px, height_px) for an EIA-310 device."""
    if u_height < 1:
        msg = f"u_height must be >= 1, got {u_height}"
        raise ValueError(msg)
    if not math.isfinite(px_per_mm) or px_per_mm <= 0.0:
        msg = f"px_per_mm must be finite and > 0, got {px_per_mm}"
        raise ValueError(msg)

    if crop_frame == "panel":
        width_mm = PANEL_WIDTH_MM
        height_mm = u_height * U_HEIGHT_MM
    elif crop_frame == "clear-opening":
        width_mm = CLEAR_OPENING_MM
        height_mm = u_height * U_HEIGHT_MM - 2.0 * IMAGE_VERTICAL_INSET_MM
    else:
        msg = f"Unsupported crop_frame: {crop_frame!r}"
        raise ValueError(msg)

    return (round(width_mm * px_per_mm), round(height_mm * px_per_mm))


def parse_quad(quad_text: str) -> Quad:
    """Parse clockwise 'x1,y1,x2,y2,x3,y3,x4,y4' string into a Quad."""
    raw_parts = [part.strip() for part in quad_text.split(",") if part.strip()]
    if len(raw_parts) != 8:
        msg = f"Quad must contain 8 comma-separated numbers, got {len(raw_parts)}"
        raise ValueError(msg)

    values: list[float] = []
    for part in raw_parts:
        try:
            val = float(part)
        except ValueError as exc:
            msg = f"Invalid float in quad: {part!r}"
            raise ValueError(msg) from exc
        if not math.isfinite(val):
            msg = f"Quad coordinates must be finite, got {part!r}"
            raise ValueError(msg)
        values.append(val)

    return (
        (values[0], values[1]),
        (values[2], values[3]),
        (values[4], values[5]),
        (values[6], values[7]),
    )


def open_image_safe(input_path: Path) -> Image.Image:
    """Open an image while enforcing byte-size and decompression-bomb pixel limits."""
    if not input_path.is_file():
        msg = f"Input image not found: {input_path}"
        raise FileNotFoundError(msg)

    size_bytes = input_path.stat().st_size
    if size_bytes > MAX_INPUT_BYTES:
        msg = f"Input image exceeds maximum allowed {MAX_INPUT_BYTES} bytes ({size_bytes} bytes)"
        raise ValueError(msg)

    prev_limit = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    try:
        with Image.open(input_path) as img:
            pixel_count = img.width * img.height
            if pixel_count > MAX_IMAGE_PIXELS:
                msg = (
                    f"Input image exceeds maximum allowed {MAX_IMAGE_PIXELS} pixels "
                    f"({pixel_count} pixels)"
                )
                raise ValueError(msg)
            img.load()
            return img.copy()
    except Image.DecompressionBombError as exc:
        msg = f"Input image exceeds maximum allowed {MAX_IMAGE_PIXELS} pixels"
        raise ValueError(msg) from exc
    finally:
        Image.MAX_IMAGE_PIXELS = prev_limit


def _validate_quad(quad: Quad) -> None:
    """Reject non-finite, duplicate, collinear, or non-convex/self-intersecting quads."""
    if len(quad) != 4:
        msg = f"Quad must have exactly 4 corners, got {len(quad)}"
        raise ValueError(msg)

    for x, y in quad:
        if not (math.isfinite(x) and math.isfinite(y)):
            msg = f"Quad corner ({x}, {y}) is not finite"
            raise ValueError(msg)

    cross_signs: list[int] = []
    for idx in range(4):
        x0, y0 = quad[idx]
        x1, y1 = quad[(idx + 1) % 4]
        x2, y2 = quad[(idx + 2) % 4]
        dx1, dy1 = x1 - x0, y1 - y0
        dx2, dy2 = x2 - x1, y2 - y1
        if math.hypot(dx1, dy1) < _MIN_EDGE_LEN:
            msg = "Degenerate quad: duplicate or zero-length edge detected"
            raise ValueError(msg)
        cross = dx1 * dy2 - dy1 * dx2
        if abs(cross) < _MIN_CROSS_MAG:
            msg = "Degenerate quad: collinear corners detected"
            raise ValueError(msg)
        cross_signs.append(1 if cross > 0 else -1)

    if len(set(cross_signs)) != 1:
        msg = "Degenerate quad: corners must form a strictly convex quadrilateral"
        raise ValueError(msg)


def solve_perspective_coeffs(src_quad: Quad, dst_quad: Quad) -> PerspectiveCoeffs:
    """Solve Pillow PERSPECTIVE coefficients mapping dst_quad -> src_quad via 8-point DLT."""
    _validate_quad(src_quad)
    _validate_quad(dst_quad)

    rows: list[list[float]] = []
    rhs: list[float] = []
    for (sx, sy), (dx, dy) in zip(src_quad, dst_quad, strict=True):
        rows.append([dx, dy, 1.0, 0.0, 0.0, 0.0, -dx * sx, -dy * sx])
        rhs.append(sx)
        rows.append([0.0, 0.0, 0.0, dx, dy, 1.0, -dx * sy, -dy * sy])
        rhs.append(sy)

    matrix = np.asarray(rows, dtype=np.float64)
    target = np.asarray(rhs, dtype=np.float64)

    _, singular_values, _ = np.linalg.svd(matrix)
    if (
        singular_values[-1] <= 0.0
        or (singular_values[0] / singular_values[-1]) > _MAX_CONDITION_NUMBER
    ):
        msg = "Degenerate quad: homography system is singular or ill-conditioned"
        raise ValueError(msg)

    coeffs, _, _, _ = np.linalg.lstsq(matrix, target, rcond=None)
    if not np.all(np.isfinite(coeffs)):
        msg = "Degenerate quad: non-finite homography solution"
        raise ValueError(msg)

    return (
        float(coeffs[0]),
        float(coeffs[1]),
        float(coeffs[2]),
        float(coeffs[3]),
        float(coeffs[4]),
        float(coeffs[5]),
        float(coeffs[6]),
        float(coeffs[7]),
    )


def rectify_image(
    input_path: Path,
    output_path: Path,
    quad: Quad,
    u_height: int,
    crop_frame: CropFrame = "panel",
    px_per_mm: float = 4.0,
) -> Path:
    """Rectify a 4-corner chassis quad to exact EIA-310 pixel dimensions."""
    width_px, height_px = target_dimensions_px(u_height, crop_frame, px_per_mm)
    dst_quad: Quad = (
        (0.0, 0.0),
        (float(width_px), 0.0),
        (float(width_px), float(height_px)),
        (0.0, float(height_px)),
    )
    coeffs = solve_perspective_coeffs(src_quad=quad, dst_quad=dst_quad)

    img = open_image_safe(input_path)
    rectified = img.convert("RGBA").transform(
        (width_px, height_px),
        Image.Transform.PERSPECTIVE,
        coeffs,
        resample=Image.Resampling.BICUBIC,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rectified.save(output_path)
    return output_path


def suggest_auto_quad(input_path: Path) -> Quad:
    """Suggest clockwise (TL, TR, BR, BL) chassis corners via gradient-edge extremes."""
    img = open_image_safe(input_path)
    width, height = img.size

    # Downsample large photos for fast gradient estimation, then scale back.
    max_dim = 1024
    scale = min(1.0, max_dim / max(width, height))
    if scale < 1.0:
        sample = img.convert("L").resize(
            (max(1, round(width * scale)), max(1, round(height * scale))),
            resample=Image.Resampling.BILINEAR,
        )
    else:
        sample = img.convert("L")

    gray = np.asarray(sample, dtype=np.float32)
    gx = np.abs(np.diff(gray, axis=1, prepend=gray[:, :1]))
    gy = np.abs(np.diff(gray, axis=0, prepend=gray[:1, :]))
    grad = np.hypot(gx, gy)

    threshold = max(float(np.percentile(grad, 90)), 12.0)
    ys, xs = np.nonzero(grad >= threshold)

    if len(xs) >= 16:
        sum_xy = xs + ys
        diff_xy = xs - ys
        tl_i = int(np.argmin(sum_xy))
        tr_i = int(np.argmax(diff_xy))
        br_i = int(np.argmax(sum_xy))
        bl_i = int(np.argmin(diff_xy))

        inv_scale = 1.0 / scale
        candidate: Quad = (
            (float(xs[tl_i]) * inv_scale, float(ys[tl_i]) * inv_scale),
            (float(xs[tr_i]) * inv_scale, float(ys[tr_i]) * inv_scale),
            (float(xs[br_i]) * inv_scale, float(ys[br_i]) * inv_scale),
            (float(xs[bl_i]) * inv_scale, float(ys[bl_i]) * inv_scale),
        )
        try:
            _validate_quad(candidate)
            return candidate
        except ValueError:
            pass

    margin_x = width * 0.05
    margin_y = height * 0.05
    return (
        (margin_x, margin_y),
        (width - margin_x, margin_y),
        (width - margin_x, height - margin_y),
        (margin_x, height - margin_y),
    )


def render_quad_preview(input_path: Path, quad: Quad, output_path: Path) -> Path:
    """Render a visual corner-verification preview with translucent polygon and corner labels."""
    _validate_quad(quad)
    base = open_image_safe(input_path).convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    draw.polygon(quad, fill=(56, 189, 248, 50), outline=(56, 189, 248, 230))
    line_width = max(2, min(base.width, base.height) // 250)
    draw.line([*quad, quad[0]], fill=(56, 189, 248, 255), width=line_width)

    corner_labels = ("TL", "TR", "BR", "BL")
    radius = max(6, line_width * 3)
    for label, (cx, cy) in zip(corner_labels, quad, strict=True):
        draw.ellipse(
            [cx - radius, cy - radius, cx + radius, cy + radius],
            fill=(239, 68, 68, 230),
            outline=(255, 255, 255, 255),
            width=max(1, line_width // 2),
        )
        draw.text((cx + radius + 4, cy - radius), label, fill=(255, 255, 255, 255))

    composited = Image.alpha_composite(base, overlay)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    composited.save(output_path)
    return output_path


def crop_panel_to_clear_opening(img: Image.Image, u_height: int) -> Image.Image:
    """Deterministically crop a panel-frame image to EIA-310 clear-opening dimensions."""
    if u_height < 1:
        msg = f"u_height must be >= 1, got {u_height}"
        raise ValueError(msg)

    panel_h_mm = u_height * U_HEIGHT_MM
    px_per_mm_x = img.width / PANEL_WIDTH_MM
    px_per_mm_y = img.height / panel_h_mm

    left = round(EAR_WIDTH_MM * px_per_mm_x)
    top = round(IMAGE_VERTICAL_INSET_MM * px_per_mm_y)
    target_w = round(CLEAR_OPENING_MM * px_per_mm_x)
    target_h = round((panel_h_mm - 2.0 * IMAGE_VERTICAL_INSET_MM) * px_per_mm_y)

    right = min(img.width, left + target_w)
    bottom = min(img.height, top + target_h)
    if right <= left or bottom <= top:
        msg = "Image is too small to crop to clear-opening bounds"
        raise ValueError(msg)

    return img.crop((left, top, right, bottom))
