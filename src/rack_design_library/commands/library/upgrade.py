"""Explicitly upgrade library YAML files to a newer SemVer schema_version."""

from __future__ import annotations

from pathlib import Path

import anyio

from rack_design_library.logic.schema_versions import (
    SchemaVersionError,
    upgrade_library_files,
)
from rack_design_library.models import CURRENT_SCHEMA_VERSION


async def default(
    *,
    to: str = CURRENT_SCHEMA_VERSION,
    path: Path = Path("library"),
    dry_run: bool = False,
) -> None:
    """Upgrade library YAML files to ``to`` (e.g. ``1.1.0``) using registered migrations."""
    try:
        results = await anyio.to_thread.run_sync(
            lambda: upgrade_library_files(path, to_version=to, dry_run=dry_run)
        )
    except (FileNotFoundError, SchemaVersionError, ValueError) as exc:
        print(f"[ERROR] {exc}")
        raise SystemExit(1) from exc

    upgraded = [r for r in results if r.changed]
    unchanged = len(results) - len(upgraded)
    prefix = "[DRY-RUN] " if dry_run else ""
    for item in upgraded:
        print(f"{prefix}Upgraded {item.path}: {item.from_version} -> {item.to_version}")
    print(
        f"{prefix}Processed {len(results)} file(s): "
        f"{len(upgraded)} upgraded, {unchanged} already at {to}."
    )
