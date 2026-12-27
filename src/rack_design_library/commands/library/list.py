"""List devices and revisions in the hardware library."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any

import anyio
from cyclopts import Parameter

from rack_design_library.logic.library import list_devices, load_catalog


async def default(
    *,
    library_dir: Path = Path("library"),
    manufacturer: str | None = None,
    tag: str | None = None,
    catalog: bool = False,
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
            "schema_version": loaded.device.schema_version,
            "default_revision": loaded.device.default_revision,
            "revisions": sorted(loaded.revisions),
            "revision_schema_versions": {
                rev_id: loaded.revisions[rev_id].schema_version
                for rev_id in sorted(loaded.revisions)
            },
            "tags": loaded.device.tags,
        }
        for loaded in devices
    ]
    if catalog:
        comp_catalog = await anyio.to_thread.run_sync(lambda: load_catalog(library_dir))
        catalog_counts = {
            "drives": len(comp_catalog.drives),
            "cards": len(comp_catalog.cards),
            "modules": len(comp_catalog.modules),
            "shelf_items": len(comp_catalog.shelf_items),
            "adapters": len(comp_catalog.adapters),
            "racks": len(comp_catalog.racks),
        }
        if json_output:
            print(json.dumps({"devices": rows, "catalog": catalog_counts}, indent=2))
            return
        for row in rows:
            rev_vers = row["revision_schema_versions"]
            revs = ", ".join(f"{r} (v{rev_vers[r]})" for r in row["revisions"])
            print(f"{row['manufacturer']} {row['model']} ({row['slug']}) [{revs}]")
        print("Catalog: " + ", ".join(f"{k}={v}" for k, v in catalog_counts.items()))
        return

    if json_output:
        print(json.dumps(rows, indent=2))
    else:
        for row in rows:
            rev_vers = row["revision_schema_versions"]
            revs = ", ".join(f"{r} (v{rev_vers[r]})" for r in row["revisions"])
            print(f"{row['manufacturer']} {row['model']} ({row['slug']}) [{revs}]")
