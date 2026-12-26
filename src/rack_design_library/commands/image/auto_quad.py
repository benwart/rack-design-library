"""Suggest clockwise 4-corner chassis quad from a reference photo."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import anyio
from cyclopts import Parameter

from rack_design_library.logic.imaging import Quad, render_quad_preview, suggest_auto_quad


async def default(
    input_image: Path,
    *,
    preview_output: Path | None = None,
    json_output: Annotated[bool, Parameter(name="--json")] = False,
) -> None:
    """Detect candidate chassis corners (TL, TR, BR, BL) and optionally render a preview."""

    def _run() -> Quad:
        quad = suggest_auto_quad(input_image)
        if preview_output is not None:
            render_quad_preview(input_image, quad, preview_output)
        return quad

    quad = await anyio.to_thread.run_sync(_run)
    flat = ",".join(f"{coord:.2f}" for pt in quad for coord in pt)
    if json_output:
        print(
            json.dumps(
                {
                    "quad": flat,
                    "corners": [list(pt) for pt in quad],
                    "preview": str(preview_output) if preview_output else None,
                },
                indent=2,
            )
        )
    else:
        print(flat)
