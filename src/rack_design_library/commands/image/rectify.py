"""Rectify a 4-corner chassis photo to exact EIA-310 millimeter dimensions."""

from __future__ import annotations

from pathlib import Path

import anyio

from rack_design_library.logic.imaging import parse_quad, rectify_image
from rack_design_library.models import CropFrame


async def default(
    input_image: Path,
    *,
    output: Path,
    quad: str,
    u_height: int,
    crop_frame: CropFrame = "panel",
    px_per_mm: float = 4.0,
) -> None:
    """Rectify ``input_image`` using a clockwise 4-corner quad string."""
    parsed_quad = parse_quad(quad)
    written = await anyio.to_thread.run_sync(
        lambda: rectify_image(
            input_image,
            output,
            parsed_quad,
            u_height,
            crop_frame=crop_frame,
            px_per_mm=px_per_mm,
        )
    )
    print(f"Rectified image written to {written}")
