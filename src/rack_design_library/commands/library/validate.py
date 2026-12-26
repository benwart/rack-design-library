"""Validate library schemas, asset containment, and strict completeness."""

from __future__ import annotations

from pathlib import Path

import anyio

from rack_design_library.logic.library import validate_library


async def default(
    *,
    library_dir: Path = Path("library"),
    device: str | None = None,
    strict: bool = False,
) -> None:
    """Validate all (or one named) library devices and revisions."""
    report = await anyio.to_thread.run_sync(
        lambda: validate_library(library_dir, device_slug=device, strict=strict)
    )
    for issue in report.issues:
        print(f"[{issue.severity.upper()}] {issue.code} ({issue.path}): {issue.message}")
    print(
        f"Checked {report.devices_checked} device(s), "
        f"{report.revisions_checked} revision(s), "
        f"{report.catalog_items_checked} catalog item(s), "
        f"{len(report.issues)} issue(s)."
    )
    if not report.ok:
        raise SystemExit(1)
