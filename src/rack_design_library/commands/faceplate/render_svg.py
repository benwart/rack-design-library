"""Render a sanitized clean-room EIA-310 SVG faceplate from revision metadata."""

from __future__ import annotations

from pathlib import Path

import anyio

from rack_design_library.commands._helpers import load_device_and_revision
from rack_design_library.logic.faceplate_svg import render_faceplate_svg
from rack_design_library.models import VariantState, ViewFace


async def default(
    *,
    revision_yaml: Path,
    face: ViewFace,
    output: Path,
    variant: VariantState = "default",
) -> None:
    """Generate and write a sanitized SVG faceplate for ``face`` and ``variant``."""

    def _run() -> Path:
        device, revision = load_device_and_revision(revision_yaml)
        svg_text = render_faceplate_svg(device, revision, face=face, variant=variant)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(svg_text + "\n", encoding="utf-8")
        return output

    written = await anyio.to_thread.run_sync(_run)
    print(f"Rendered SVG faceplate to {written}")
