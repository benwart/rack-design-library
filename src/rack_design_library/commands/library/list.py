"""List devices and revisions in the hardware library."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any

import anyio
from cyclopts import Parameter

from rack_design_library.logic.library import list_devices


async def default(
    *,
    library_dir: Path = Path("library"),
    manufacturer: str | None = None,
    tag: str | None = None,
    json_output: Annotated[bool, Parameter(name="--json")] = False,
) -> None:
    """List library devices with optional manufacturer/tag filters."""
    devices = await anyio.to_thread.run_sync(
        lambda: list_devices(library_dir, manufacturer=manufacturer, tag=tag)
    )
    rows: list[dict[str, Any]] = [
        {
            "manufacturer": loaded.device.manufacturer,
            "manufacturer_slug": loaded.device.manufacturer_slug,
            "model": loaded.device.model,
            "slug": loaded.device.slug,
            "default_revision": loaded.device.default_revision,
            "revisions": sorted(loaded.revisions),
            "tags": loaded.device.tags,
        }
        for loaded in devices
    ]
    if json_output:
        print(json.dumps(rows, indent=2))
    else:
        for row in rows:
            revs = ", ".join(str(r) for r in row["revisions"])
            print(f"{row['manufacturer']} {row['model']} ({row['slug']}) [{revs}]")
