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


def test_docs_gen_escapes_xss_payloads_in_yaml_metadata(tmp_path: Path) -> None:
    import pytest
    import yaml

    from rack_design_library.models import SourceLink

    # SourceLink.url must reject HTML/Markdown breakout characters
    for bad_url in (
        'https://example.com/a"onload="alert(1)',
        "https://example.com/a)<script>alert(1)</script>",
        "https://example.com/a<img/src=x>",
        "https://example.com/a'test",
        "https://example.com/a`test",
    ):
        with pytest.raises(ValueError, match="unsafe"):
            SourceLink(label="Bad", url=bad_url)

    lib_dir = tmp_path / "library"
    dev_dir = lib_dir / "acme" / "acme-xss"
    rev_dir = dev_dir / "revisions" / "rev-a"
    assets_dir = rev_dir / "assets"
    assets_dir.mkdir(parents=True)

    (assets_dir / "front.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50">'
        '<rect x="0" y="0" width="100" height="50" fill="#0f172a"/></svg>\n',
        encoding="utf-8",
    )
    (dev_dir / "device.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "manufacturer": 'Acme <script>alert("mfr")</script> | [link]',
                "manufacturer_slug": "acme",
                "model": "Box <img src=x onerror=alert(1)> [v2]",
                "slug": "acme-xss",
                "default_revision": "rev-a",
                "summary": "Desc <script>alert(2)</script> <img src=x onerror=alert(3)>",
                "sources": [
                    {
                        "label": "Spec <img src=x onerror=alert(4)>",
                        "url": "https://example.com/spec",
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (rev_dir / "revision.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "rev_id": "rev-a",
                "label": "Rev A <script>alert(5)</script>",
                "u_height": 1,
                "variants": {"front": {"default": {"svg": "assets/front.svg"}}},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    docs_dir = tmp_path / "docs"
    build_docs_pages(library_dir=lib_dir, docs_dir=docs_dir)

    for md_path in (
        docs_dir / "index.md",
        docs_dir / "devices" / "index.md",
        docs_dir / "devices" / "acme" / "acme-xss.md",
    ):
        text = md_path.read_text(encoding="utf-8")
        assert "<script>" not in text.lower()
        assert "<img src=x" not in text.lower()
        assert "&lt;img src=x onerror=alert(1)&gt;" in text
        assert not re.search(r"<[^>]*\bon[a-z]+\s*=", text, re.IGNORECASE)

    dev_md = (docs_dir / "devices" / "acme" / "acme-xss.md").read_text(encoding="utf-8")
    assert "&lt;script&gt;" in dev_md
    assert 'rel="noopener noreferrer"' in dev_md
