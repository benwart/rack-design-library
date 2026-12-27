"""Export library devices to a rack-design JSON + clear-opening PNG bundle."""

from __future__ import annotations

from pathlib import Path

import anyio

from rack_design_library.logic.export import export_rack_design
from rack_design_library.logic.faceplate_svg import (
    rasterize_component_svg_to_png,
    rasterize_svg_to_png,
)
from rack_design_library.models import CropFrame


async def default(
    *,
    out_dir: Path,
    library_dir: Path = Path("library"),
    device: str | None = None,
    px_per_mm: float = 4.0,
) -> None:
    """Export library devices with auto-rasterized clear-opening PNG assets."""

    def _rasterize(svg_path: Path, png_path: Path, u_height: int, crop_frame: CropFrame) -> None:
        rasterize_svg_to_png(
            svg_path,
            png_path,
            u_height,
            crop_frame=crop_frame,
            px_per_mm=px_per_mm,
        )

    def _rasterize_component(
        svg_path: Path, png_path: Path, width_mm: float, height_mm: float
    ) -> None:
        rasterize_component_svg_to_png(
            svg_path,
            png_path,
            width_mm=width_mm,
            height_mm=height_mm,
            px_per_mm=max(6.0, px_per_mm),
        )

    index_payload = await anyio.to_thread.run_sync(
        lambda: export_rack_design(
            library_dir=library_dir,
            out_dir=out_dir,
            device_slug=device,
            rasterize_svg_fn=_rasterize,
            rasterize_component_svg_fn=_rasterize_component,
        )
    )
    count = len(index_payload["devices"])
    catalog_summary = index_payload.get("catalog", {})
    catalog_total = sum(entry.get("count", 0) for entry in catalog_summary.values())
    print(f"Exported {count} revision(s) and {catalog_total} catalog item(s) to {out_dir}")
