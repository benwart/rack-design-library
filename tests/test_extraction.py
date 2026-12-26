"""Tests for deterministic port grid stamping, drive-bay builder, and verification overlay."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from rack_design_library.logic.extraction import (
    build_drive_bay_array,
    compute_bay_slot_boxes,
    render_verification_overlay,
    stamp_port_grid,
)
from rack_design_library.logic.imaging import target_dimensions_px
from rack_design_library.models import (
    CLEAR_OPENING_MM,
    EAR_WIDTH_MM,
    IMAGE_VERTICAL_INSET_MM,
    PANEL_WIDTH_MM,
    U_HEIGHT_MM,
    DeviceRevision,
    PortSpec,
)


def test_stamp_port_grid_row_major_and_normalized_coords() -> None:
    ports = stamp_port_grid(
        rows=2,
        cols=4,
        start_x_mm=40.0,
        start_y_mm=12.0,
        pitch_x_mm=15.0,
        pitch_y_mm=16.0,
        u_height=1,
        face="front",
        physical_connector="rj45",
        name_pattern="eth-{index}",
        exit_dir="out",
    )
    assert len(ports) == 8
    assert [p.port_id for p in ports] == [f"eth-{i}" for i in range(1, 9)]
    assert ports[0].dx_mm == pytest.approx(40.0)
    assert ports[0].dy_mm == pytest.approx(12.0)
    assert ports[0].nx == pytest.approx(40.0 / PANEL_WIDTH_MM)
    assert ports[0].ny == pytest.approx(12.0 / U_HEIGHT_MM)
    assert ports[3].dx_mm == pytest.approx(85.0)
    assert ports[3].dy_mm == pytest.approx(12.0)
    assert ports[4].dx_mm == pytest.approx(40.0)
    assert ports[4].dy_mm == pytest.approx(28.0)


def test_stamp_port_grid_col_major_and_count_cap() -> None:
    ports = stamp_port_grid(
        rows=2,
        cols=3,
        start_x_mm=50.0,
        start_y_mm=10.0,
        pitch_x_mm=20.0,
        pitch_y_mm=15.0,
        u_height=1,
        face="rear",
        physical_connector="sfp28",
        name_pattern="sfp-{row}-{col}",
        order="col-major",
        count=5,
    )
    assert len(ports) == 5
    assert [p.port_id for p in ports] == [
        "sfp-1-1",
        "sfp-2-1",
        "sfp-1-2",
        "sfp-2-2",
        "sfp-1-3",
    ]


def test_stamp_port_grid_rejects_out_of_bounds() -> None:
    with pytest.raises(ValueError, match="PANEL_WIDTH_MM"):
        stamp_port_grid(
            rows=1,
            cols=10,
            start_x_mm=400.0,
            start_y_mm=20.0,
            pitch_x_mm=20.0,
            pitch_y_mm=0.0,
            u_height=1,
            face="front",
            physical_connector="rj45",
        )


def test_build_drive_bay_array_horizontal_and_vertical() -> None:
    lff = build_drive_bay_array(
        array_id="front-lff",
        form_factor="3.5",
        rows=3,
        cols=4,
        u_height=2,
        face="front",
        orientation="horizontal",
        media="sas",
        populated=True,
    )
    assert lff.count == 12
    assert lff.bbox is not None
    assert lff.bbox.x_mm >= EAR_WIDTH_MM - 0.01
    assert lff.bbox.x_mm + lff.bbox.w_mm <= PANEL_WIDTH_MM + 0.01
    assert lff.bbox.y_mm + lff.bbox.h_mm <= 2 * U_HEIGHT_MM + 0.01
    assert len(lff.slots) == 12
    assert lff.slots[0].bay == 0
    assert lff.slots[-1].bay == 11

    slot_boxes = compute_bay_slot_boxes(lff)
    assert len(slot_boxes) == 12
    for _bay_idx, box in slot_boxes:
        assert box.x_mm >= lff.bbox.x_mm - 1e-6
        assert box.y_mm >= lff.bbox.y_mm - 1e-6
        assert box.x_mm + box.w_mm <= lff.bbox.x_mm + lff.bbox.w_mm + 1e-6
        assert box.y_mm + box.h_mm <= lff.bbox.y_mm + lff.bbox.h_mm + 1e-6

    sff = build_drive_bay_array(
        array_id="front-sff",
        form_factor="2.5",
        rows=1,
        cols=24,
        u_height=2,
        orientation="vertical",
        media="nvme",
    )
    assert sff.count == 24
    assert sff.bbox is not None
    assert sff.bbox.w_mm <= CLEAR_OPENING_MM + 0.01


def test_render_verification_overlay_panel_vs_clear_opening(tmp_path: Path) -> None:
    # Single port at exact panel center (241.3 mm, 22.225 mm)
    port = PortSpec(
        port_id="mgmt0",
        face="front",
        physical_connector="rj45-mgmt",
        dx_mm=PANEL_WIDTH_MM / 2.0,
        dy_mm=U_HEIGHT_MM / 2.0,
    )
    # Also an asymmetric port near left edge of clear opening (x = 30 mm, y = 10 mm)
    left_port = PortSpec(
        port_id="eth0",
        face="front",
        physical_connector="rj45",
        dx_mm=30.0,
        dy_mm=10.0,
    )
    bays = build_drive_bay_array(
        array_id="bays",
        form_factor="2.5",
        rows=1,
        cols=4,
        u_height=1,
        x_mm=100.0,
        y_mm=10.0,
        w_mm=200.0,
        h_mm=24.0,
    )
    rev = DeviceRevision(
        rev_id="rev-a",
        label="Rev A",
        u_height=1,
        crop_frame="panel",
        ports=[port, left_port],
        drive_bay_arrays=[bays],
    )

    # Panel-frame rectified image (solid black)
    panel_size = target_dimensions_px(1, "panel", 2.0)
    panel_img_path = tmp_path / "panel.png"
    Image.new("RGB", panel_size, (0, 0, 0)).save(panel_img_path)
    panel_out = tmp_path / "panel-overlay.png"
    render_verification_overlay(panel_img_path, rev, "front", panel_out, crop_frame="panel")

    with Image.open(panel_out) as img:
        arr = np.asarray(img.convert("RGB"))
        # Expect non-black marker at left_port panel position (30*2=60, 10*2=20)
        assert arr[20, 60].sum() > 0

    # Clear-opening rectified image (solid black)
    clear_size = target_dimensions_px(1, "clear-opening", 2.0)
    clear_img_path = tmp_path / "clear.png"
    Image.new("RGB", clear_size, (0, 0, 0)).save(clear_img_path)
    clear_out = tmp_path / "clear-overlay.png"
    render_verification_overlay(clear_img_path, rev, "front", clear_out, crop_frame="clear-opening")

    with Image.open(clear_out) as img:
        arr = np.asarray(img.convert("RGB"))
        # In clear-opening frame, (30, 10) shifts by (-15.875, -2.0) -> (14.125*2=28, 8.0*2=16)
        expected_x = round((30.0 - EAR_WIDTH_MM) / CLEAR_OPENING_MM * clear_size[0])
        expected_y = round(
            (10.0 - IMAGE_VERTICAL_INSET_MM)
            / (U_HEIGHT_MM - 2.0 * IMAGE_VERTICAL_INSET_MM)
            * clear_size[1]
        )
        assert arr[expected_y, expected_x].sum() > 0
        # And panel-frame unshifted x=60, y=20 should NOT have a marker center
        assert arr[20, 60].sum() == 0
