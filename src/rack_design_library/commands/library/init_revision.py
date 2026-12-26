"""Scaffold a new device or hardware revision in the library."""

from __future__ import annotations

from pathlib import Path

import anyio

from rack_design_library.logic.library import init_revision


async def default(
    *,
    manufacturer: str,
    model: str,
    slug: str,
    rev_id: str,
    label: str,
    u_height: int,
    library_dir: Path = Path("library"),
    overwrite: bool = False,
) -> None:
    """Scaffold device.yaml (if missing) and revisions/<rev_id>/revision.yaml."""
    rev_yaml = await anyio.to_thread.run_sync(
        lambda: init_revision(
            library_dir=library_dir,
            manufacturer=manufacturer,
            model=model,
            slug=slug,
            rev_id=rev_id,
            label=label,
            u_height=u_height,
            overwrite=overwrite,
        )
    )
    print(f"Initialized revision at {rev_yaml}")
