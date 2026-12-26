"""Generate searchable Zensical Markdown pages and device-index metadata."""

from __future__ import annotations

from pathlib import Path

import anyio

from rack_design_library.logic.docs_gen import build_docs_pages


async def default(
    *,
    library_dir: Path = Path("library"),
    docs_dir: Path = Path("docs"),
) -> None:
    """Build deterministic Zensical documentation pages from ``library_dir``."""
    summary = await anyio.to_thread.run_sync(
        lambda: build_docs_pages(library_dir=library_dir, docs_dir=docs_dir)
    )
    print(
        f"Built docs for {summary['devices']} device(s) across "
        f"{summary['revisions']} revision(s) in {docs_dir}"
    )
