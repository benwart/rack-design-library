"""Tests for deterministic Zensical docs generation, WAI-ARIA markup, and security hygiene."""

from __future__ import annotations

import json
import re
from pathlib import Path

from rack_design_library.logic.docs_gen import build_docs_pages

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_LIBRARY = REPO_ROOT / "library"
DOCS_JS = REPO_ROOT / "docs" / "javascripts" / "revision-picker.js"

_EVENT_HANDLER_RE = re.compile(r"\bon[a-z]+\s*=", re.IGNORECASE)
_UNSAFE_HTML_SINKS_RE = re.compile(r"\b(?:innerHTML|outerHTML|insertAdjacentHTML)\b")


def test_build_docs_pages_generates_searchable_aria_pages_and_svg_previews(
    tmp_path: Path,
) -> None:
    docs_dir = tmp_path / "docs"
    summary = build_docs_pages(library_dir=SAMPLE_LIBRARY, docs_dir=docs_dir)

    assert summary["devices"] == 3
    assert summary["revisions"] == 6

    index_meta = json.loads(
        (docs_dir / "devices" / "device-index.json").read_text(encoding="utf-8")
    )
    assert index_meta["deviceCount"] == 3
    assert index_meta["revisionCount"] == 6

    dell_md = (docs_dir / "devices" / "dell" / "dell-poweredge-r740xd.md").read_text(
        encoding="utf-8"
    )
    # WAI-ARIA combobox/listbox structure
    assert 'aria-haspopup="listbox"' in dell_md
    assert 'role="listbox"' in dell_md
    assert 'role="option"' in dell_md
    assert 'aria-selected="true"' in dell_md
    assert 'aria-selected="false"' in dell_md

    # Inline miniature visual SVG previews inside dropdown options
    assert '<span class="rdl-rev-thumb" aria-hidden="true"><svg' in dell_md

    # Both revision panels present in static Markdown for search + no-JS fallback
    assert 'data-revision-panel="rev-a-12lff"' in dell_md
    assert 'data-revision-panel="rev-b-24sff"' in dell_md
    assert "R740XD-12LFF" in dell_md
    assert "R740XD-24SFF" in dell_md

    # All cover variants & synthetic photo + overlay rendered for rev-a-12lff
    assert 'data-variant="with-cover"' in dell_md
    assert 'data-variant="without-cover"' in dell_md
    assert "front-photo.png" in dell_md
    assert "front-default-overlay.png" in dell_md
    assert (
        docs_dir
        / "assets"
        / "devices"
        / "dell"
        / "dell-poweredge-r740xd"
        / "rev-a-12lff"
        / "front-default-overlay.png"
    ).is_file()


def test_generated_docs_and_js_have_zero_script_or_innerhtml_hazards(
    tmp_path: Path,
) -> None:
    docs_dir = tmp_path / "docs"
    build_docs_pages(library_dir=SAMPLE_LIBRARY, docs_dir=docs_dir)

    for md_file in docs_dir.rglob("*.md"):
        content = md_file.read_text(encoding="utf-8")
        lower = content.lower()
        assert "<script" not in lower, f"<script found in {md_file}"
        assert "<foreignobject" not in lower, f"<foreignObject found in {md_file}"
        assert "javascript:" not in lower, f"javascript: found in {md_file}"
        assert not _EVENT_HANDLER_RE.search(content), f"on* handler found in {md_file}"

    js_source = DOCS_JS.read_text(encoding="utf-8")
    # Strip comments before checking for forbidden DOM sinks
    js_no_comments = re.sub(r"/\*.*?\*/", "", js_source, flags=re.DOTALL)
    js_no_comments = re.sub(r"//.*", "", js_no_comments)
    assert not _UNSAFE_HTML_SINKS_RE.search(js_no_comments)
    assert "window.document$" in js_no_comments
    assert "cloneNode(true)" in js_no_comments
    assert "ArrowDown" in js_no_comments
    assert "Escape" in js_no_comments
