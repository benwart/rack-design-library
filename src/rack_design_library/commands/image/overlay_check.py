"""Draw port crosshairs and drive-bay bounding boxes over a rectified photo."""

from __future__ import annotations

from pathlib import Path

import anyio

from rack_design_library.commands._helpers import load_revision_file
from rack_design_library.logic.extraction import render_verification_overlay
from rack_design_library.models import CropFrame, ViewFace


async def default(
    *,
    revision_yaml: Path,
    image: Path,
    face: ViewFace,
    output: Path,
    crop_frame: CropFrame | None = None,
) -> None:
    """Render an alignment verification overlay image."""

    def _run() -> Path:
        revision = load_revision_file(revision_yaml)
        return render_verification_overlay(
            image,
            revision,
            face,
            output,
            crop_frame=crop_frame,
        )

    written = await anyio.to_thread.run_sync(_run)
    print(f"Overlay verification image written to {written}")
