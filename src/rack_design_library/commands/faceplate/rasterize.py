"""Rasterize a sanitized SVG faceplate to an exact EIA-310 PNG."""

from __future__ import annotations

from pathlib import Path

import anyio

from rack_design_library.logic.faceplate_svg import rasterize_svg_to_png
from rack_design_library.models import CropFrame


async def default(
    input_svg: Path,
    *,
    output: Path,
    u_height: int,
    crop_frame: CropFrame = "clear-opening",
    px_per_mm: float = 4.0,
) -> None:
    """Sanitize and rasterize ``input_svg`` to PNG via resvg-py."""
    written = await anyio.to_thread.run_sync(
        lambda: rasterize_svg_to_png(
            input_svg,
            output,
            u_height,
            crop_frame=crop_frame,
            px_per_mm=px_per_mm,
        )
    )
    print(f"Rasterized PNG written to {written}")
