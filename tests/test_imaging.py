"""Tests for offline EIA-310 image rectification and cropping."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from rack_design_library.logic.imaging import (
    MAX_IMAGE_PIXELS,
    MAX_INPUT_BYTES,
    crop_panel_to_clear_opening,
    parse_quad,
    rectify_image,
    render_quad_preview,
    solve_perspective_coeffs,
    suggest_auto_quad,
    target_dimensions_px,
)
from rack_design_library.models import CLEAR_OPENING_MM, PANEL_WIDTH_MM, U_HEIGHT_MM


def _create_synthetic_skewed_panel(
    path: Path,
    quad: tuple[
        tuple[float, float],
        tuple[float, float],
        tuple[float, float],
        tuple[float, float],
    ],
    canvas_size: tuple[int, int] = (900, 500),
) -> None:
    """Render a synthetic image containing a bright skewed quadrilateral with colored corners."""
    # Draw a canonical source rectangle with distinct colored corner squares,
    # then warp it forward into the canvas at `quad`.
    src_w, src_h = 400, 100
    canonical = Image.new("RGB", (src_w, src_h), (40, 45, 55))
    draw = ImageDraw.Draw(canonical)
    # Four distinct corner markers (16x16)
    draw.rectangle([0, 0, 15, 15], fill=(255, 0, 0))  # TL = red
    draw.rectangle([src_w - 16, 0, src_w - 1, 15], fill=(0, 255, 0))  # TR = green
    draw.rectangle([src_w - 16, src_h - 16, src_w - 1, src_h - 1], fill=(0, 0, 255))  # BR = blue
    draw.rectangle([0, src_h - 16, 15, src_h - 1], fill=(255, 255, 0))  # BL = yellow

    # Inverse map: canvas_dst -> canonical_src
    canonical_quad = (
        (0.0, 0.0),
        (float(src_w), 0.0),
        (float(src_w), float(src_h)),
        (0.0, float(src_h)),
    )
    coeffs = solve_perspective_coeffs(src_quad=canonical_quad, dst_quad=quad)
    warped = canonical.transform(
        canvas_size,
        Image.Transform.PERSPECTIVE,
        coeffs,
        resample=Image.Resampling.NEAREST,
    )
    warped.save(path)


def test_target_dimensions_panel_and_clear_opening() -> None:
    assert target_dimensions_px(1, "panel", 4.0) == (
        round(PANEL_WIDTH_MM * 4.0),
        round(U_HEIGHT_MM * 4.0),
    )
    assert target_dimensions_px(2, "clear-opening", 4.0) == (
        round(CLEAR_OPENING_MM * 4.0),
        round((2 * U_HEIGHT_MM - 4.0) * 4.0),
    )


def test_target_dimensions_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="u_height"):
        target_dimensions_px(0, "panel", 4.0)
    with pytest.raises(ValueError, match="px_per_mm"):
        target_dimensions_px(1, "panel", 0.0)


def test_parse_quad_valid_and_invalid() -> None:
    q = parse_quad("10,20, 300,25, 295,120, 15,115")
    assert q == ((10.0, 20.0), (300.0, 25.0), (295.0, 120.0), (15.0, 115.0))
    with pytest.raises(ValueError, match="8"):
        parse_quad("1,2,3,4")
    with pytest.raises(ValueError, match="finite"):
        parse_quad("nan,0,10,0,10,10,0,10")


def test_rectify_image_recovers_skewed_corners_within_tolerance(tmp_path: Path) -> None:
    quad = ((120.0, 90.0), (760.0, 65.0), (810.0, 310.0), (85.0, 285.0))
    src_path = tmp_path / "skewed.png"
    out_path = tmp_path / "rectified.png"
    _create_synthetic_skewed_panel(src_path, quad)

    result = rectify_image(
        src_path,
        out_path,
        quad=quad,
        u_height=1,
        crop_frame="panel",
        px_per_mm=1.0,
    )
    assert result == out_path
    with Image.open(out_path) as img:
        assert img.size == target_dimensions_px(1, "panel", 1.0)
        arr = np.asarray(img.convert("RGB"))
        # Sample 3px inside each corner to verify recovery within 1-2 px
        tl = arr[3, 3]
        tr = arr[3, -4]
        br = arr[-4, -4]
        bl = arr[-4, 3]
        assert tl[0] > 200 and tl[1] < 60 and tl[2] < 60  # Red
        assert tr[1] > 200 and tr[0] < 60 and tr[2] < 60  # Green
        assert br[2] > 200 and br[0] < 60 and br[1] < 60  # Blue
        assert bl[0] > 200 and bl[1] > 200 and bl[2] < 60  # Yellow


def test_rectify_image_clear_opening_exact_dimensions(tmp_path: Path) -> None:
    src_path = tmp_path / "input.png"
    out_path = tmp_path / "clear.png"
    Image.new("RGB", (600, 200), (80, 80, 80)).save(src_path)
    quad = ((20.0, 20.0), (580.0, 20.0), (580.0, 180.0), (20.0, 180.0))

    rectify_image(
        src_path,
        out_path,
        quad=quad,
        u_height=2,
        crop_frame="clear-opening",
        px_per_mm=2.0,
    )
    with Image.open(out_path) as img:
        assert img.size == (round(CLEAR_OPENING_MM * 2.0), round((2 * U_HEIGHT_MM - 4.0) * 2.0))


@pytest.mark.parametrize(
    "bad_quad",
    [
        # Collinear points
        ((0.0, 0.0), (100.0, 0.0), (200.0, 0.0), (300.0, 0.0)),
        # Three collinear points
        ((0.0, 0.0), (50.0, 0.0), (100.0, 0.0), (0.0, 100.0)),
        # Duplicate vertex
        ((10.0, 10.0), (10.0, 10.0), (100.0, 100.0), (10.0, 100.0)),
        # Self-intersecting bowtie quad
        ((0.0, 0.0), (100.0, 100.0), (100.0, 0.0), (0.0, 100.0)),
    ],
)
def test_degenerate_quad_raises_value_error(
    tmp_path: Path,
    bad_quad: tuple[
        tuple[float, float],
        tuple[float, float],
        tuple[float, float],
        tuple[float, float],
    ],
) -> None:
    src_path = tmp_path / "input.png"
    out_path = tmp_path / "out.png"
    Image.new("RGB", (320, 200), (100, 100, 100)).save(src_path)

    with pytest.raises(ValueError, match="(?i)degenerate|collinear|convex|quad"):
        rectify_image(src_path, out_path, quad=bad_quad, u_height=1)


def test_oversized_byte_guard_rejects_large_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src_path = tmp_path / "big.png"
    Image.new("RGB", (50, 50), (0, 0, 0)).save(src_path)
    monkeypatch.setattr("rack_design_library.logic.imaging.MAX_INPUT_BYTES", 10)
    assert MAX_INPUT_BYTES == 50 * 1024 * 1024  # module constant sanity

    with pytest.raises(ValueError, match="bytes"):
        rectify_image(
            src_path,
            tmp_path / "out.png",
            quad=((0.0, 0.0), (50.0, 0.0), (50.0, 50.0), (0.0, 50.0)),
            u_height=1,
        )


def test_oversized_pixel_guard_rejects_decompression_bomb(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src_path = tmp_path / "wide.png"
    Image.new("RGB", (200, 200), (0, 0, 0)).save(src_path)
    monkeypatch.setattr("rack_design_library.logic.imaging.MAX_IMAGE_PIXELS", 10_000)
    assert MAX_IMAGE_PIXELS == 40_000_000

    with pytest.raises(ValueError, match="pixels"):
        rectify_image(
            src_path,
            tmp_path / "out.png",
            quad=((0.0, 0.0), (200.0, 0.0), (200.0, 200.0), (0.0, 200.0)),
            u_height=1,
        )


def test_suggest_auto_quad_and_preview(tmp_path: Path) -> None:
    src_path = tmp_path / "box.png"
    img = Image.new("RGB", (400, 200), (10, 10, 10))
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 30, 360, 170], fill=(200, 200, 200))
    img.save(src_path)

    quad = suggest_auto_quad(src_path)
    assert len(quad) == 4
    tl, tr, br, bl = quad
    assert abs(tl[0] - 40) <= 10 and abs(tl[1] - 30) <= 10
    assert abs(tr[0] - 360) <= 10 and abs(tr[1] - 30) <= 10
    assert abs(br[0] - 360) <= 10 and abs(br[1] - 170) <= 10
    assert abs(bl[0] - 40) <= 10 and abs(bl[1] - 170) <= 10

    preview_path = tmp_path / "preview.png"
    assert render_quad_preview(src_path, quad, preview_path) == preview_path
    assert preview_path.exists() and preview_path.stat().st_size > 0


def test_crop_panel_to_clear_opening() -> None:
    panel_size = target_dimensions_px(2, "panel", 4.0)
    panel_img = Image.new("RGBA", panel_size, (30, 40, 50, 255))
    cropped = crop_panel_to_clear_opening(panel_img, u_height=2)
    assert cropped.size == target_dimensions_px(2, "clear-opening", 4.0)
