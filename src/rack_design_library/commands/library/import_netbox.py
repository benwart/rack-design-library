"""Import a NetBox devicetype-library YAML file into the hardware library."""

from __future__ import annotations

from pathlib import Path

import anyio

from rack_design_library.logic.library import init_revision
from rack_design_library.providers.netbox import import_netbox_file


async def default(
    source: Path,
    *,
    library_dir: Path = Path("library"),
    rev_id: str = "rev-a",
    overwrite: bool = False,
) -> None:
    """Import a NetBox YAML device-type file into ``library_dir``."""

    def _run() -> Path:
        device, revision = import_netbox_file(source, rev_id=rev_id)
        return init_revision(
            library_dir=library_dir,
            manufacturer=device.manufacturer,
            model=device.model,
            slug=device.slug,
            rev_id=revision.rev_id,
            label=revision.label,
            u_height=revision.u_height,
            manufacturer_slug=device.manufacturer_slug,
            overwrite=overwrite,
            device=device,
            revision=revision,
        )

    rev_yaml = await anyio.to_thread.run_sync(_run)
    print(f"Imported NetBox device to {rev_yaml}")
