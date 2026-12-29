"""Tests for deterministic Zensical docs generation, WAI-ARIA markup, and security hygiene."""

from __future__ import annotations

import json
import re
import tomllib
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

    assert summary["devices"] == 121
    assert summary["revisions"] == 125
    assert summary["catalogItems"] == 115

    index_meta = json.loads(
        (docs_dir / "devices" / "device-index.json").read_text(encoding="utf-8")
    )
    assert index_meta["deviceCount"] == 121
    assert index_meta["revisionCount"] == 125
    assert index_meta["catalogItemCount"] == 115

    dell_md = (docs_dir / "devices" / "dell" / "dell-poweredge-r740xd.md").read_text(
        encoding="utf-8"
    )
    # Referrer-aware Back link with valid relative fallback to devices/index.md
    assert 'class="rdl-back-nav"' in dell_md
    assert "data-rdl-back-link" in dell_md
    assert 'href="../index.md"' in dell_md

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

    # All cover variants, side-profile depth preview, & synthetic photo + overlay rendered
    assert 'data-variant="with-cover"' in dell_md
    assert 'data-variant="without-cover"' in dell_md
    assert 'data-variant="depth-profile"' in dell_md
    assert 'class="rdl-depth-svg"' in dell_md
    assert "715.5 mm (28.2 in)" in dell_md

    # Manufacturer and type catalog pages include Depth column
    dell_mfr_md = (docs_dir / "devices" / "manufacturers" / "dell.md").read_text(encoding="utf-8")
    assert "| Depth |" in dell_mfr_md
    assert "715.5 mm (28.2 in)" in dell_mfr_md

    # Racks & Cabinets type page rendered with side-profile preview SVGs
    racks_md = (docs_dir / "devices" / "types" / "racks-cabinets.md").read_text(encoding="utf-8")
    assert "# Racks &amp; Cabinets" in racks_md
    assert 'class="rdl-rack-profile-svg"' in racks_md
    assert "ubiquiti-u-rack-6u-tl" in racks_md
    assert "startech-rk1236bkf" in racks_md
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
        assert not re.search(r"\bstyle\s*=", content, re.IGNORECASE), (
            f"inline style= found in {md_file}"
        )

    js_source = DOCS_JS.read_text(encoding="utf-8")
    # Strip comments before checking for forbidden DOM sinks
    js_no_comments = re.sub(r"/\*.*?\*/", "", js_source, flags=re.DOTALL)
    js_no_comments = re.sub(r"//.*", "", js_no_comments)
    assert not _UNSAFE_HTML_SINKS_RE.search(js_no_comments)
    assert "window.document$" in js_no_comments
    assert "cloneNode(true)" in js_no_comments
    assert "ArrowDown" in js_no_comments
    assert "Escape" in js_no_comments
    assert "data-rdl-back-link" in js_no_comments
    assert "sessionStorage" in js_no_comments
    assert "document.referrer" in js_no_comments
    assert "window.location.origin" in js_no_comments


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
                "schema_version": "1.1.0",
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
        docs_dir / "devices" / "manufacturers" / "index.md",
        docs_dir / "devices" / "manufacturers" / "acme.md",
        docs_dir / "devices" / "types" / "index.md",
        docs_dir / "devices" / "types" / "other.md",
    ):
        text = md_path.read_text(encoding="utf-8")
        assert "<script>" not in text.lower()
        assert "<img src=x" not in text.lower()
        assert not re.search(r"<[^>]*\bon[a-z]+\s*=", text, re.IGNORECASE)

    for md_path in (
        docs_dir / "devices" / "acme" / "acme-xss.md",
        docs_dir / "devices" / "manufacturers" / "acme.md",
        docs_dir / "devices" / "types" / "other.md",
    ):
        assert "&lt;img src=x onerror=alert(1)&gt;" in md_path.read_text(encoding="utf-8")

    # Manufacturer pill on devices/index.md still escapes manufacturer XSS payload
    assert "&lt;script&gt;" in (docs_dir / "devices" / "index.md").read_text(encoding="utf-8")

    dev_md = (docs_dir / "devices" / "acme" / "acme-xss.md").read_text(encoding="utf-8")
    assert "&lt;script&gt;" in dev_md
    assert 'rel="noopener noreferrer"' in dev_md


def test_docs_gen_renders_v1_4_device_sections_and_component_catalog(tmp_path: Path) -> None:
    import yaml

    lib_dir = tmp_path / "library"
    dev_dir = lib_dir / "acme" / "acme-combo"
    rev_dir = dev_dir / "revisions" / "rev-a"
    (rev_dir / "assets").mkdir(parents=True)
    (rev_dir / "assets" / "front.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50">'
        '<rect x="0" y="0" width="100" height="50" fill="#0f172a"/></svg>\n',
        encoding="utf-8",
    )
    (dev_dir / "device.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "manufacturer": "Acme",
                "manufacturer_slug": "acme",
                "model": "Combo Unit",
                "slug": "acme-combo",
                "default_revision": "rev-a",
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (rev_dir / "revision.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": "1.1.0",
                "rev_id": "rev-a",
                "label": "Rev A",
                "u_height": 1,
                "width_mm": 200.0,
                "mount_kit": {
                    "name": "Ear Kit | [bracket]",
                    "style": "extended-ear",
                    "ear_side": "both",
                },
                "shelf": {
                    "mount_style": "cantilever",
                    "support_direction": "below",
                    "deck_thickness_mm": 3.0,
                    "usable_width_mm": 440.0,
                    "max_load_kg": 20.0,
                },
                "pcie_slots": [
                    {
                        "id": "slot-1",
                        "height": "low-profile",
                        "lanes": 8,
                        "pcie_gen": 4,
                        "max_power_watts": 75.0,
                        "dx_mm": 120.0,
                        "dy_mm": 22.0,
                    }
                ],
                "module_bays": [
                    {
                        "id": "bay-1",
                        "width_mm": 108.0,
                        "accepted_form_factors": ["compact-kvm"],
                    }
                ],
                "ports": [
                    {
                        "port_id": "sfp1",
                        "face": "front",
                        "physical_connector": "sfp+",
                        "dx_mm": 50.0,
                        "dy_mm": 22.0,
                        "max_speed_gbps": 10.0,
                        "poe_watts": 30.0,
                        "supported_cables": ["dac-twinax"],
                    }
                ],
                "variants": {"front": {"default": {"svg": "assets/front.svg"}}},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    catalog_dir = lib_dir / "catalog"
    catalog_dir.mkdir(parents=True)
    (catalog_dir / "drives.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "items": [
                    {
                        "slug": "wd-red-pro-3.5-sata",
                        "name": 'WD Red Pro | [18TB] "SATA"',
                        "form_factor": "3.5",
                        "media": "hdd",
                        "interface": "sata",
                        "speed_gbps": 6.0,
                        "default_capacity": "18TB",
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (catalog_dir / "adapters.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "items": [
                    {
                        "slug": "sfp+-to-rj45",
                        "name": "SFP+ 10GBASE-T",
                        "from": "sfp+",
                        "to": "rj45",
                        "max_speed_gbps": 10.0,
                        "manufacturer": "FS | [Pro]",
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (catalog_dir / "racks.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": "1.1.0",
                "items": [
                    {
                        "slug": "acme-12u-cab",
                        "manufacturer": "Acme | [Racks]",
                        "name": 'Acme 12U | [Cab] "Pro"',
                        "u_height": 12,
                        "width_mm": 600,
                        "depth_mm": 900.0,
                        "usable_depth_mm": 780.0,
                        "finish": "matte-black",
                        "enclosure": {
                            "front_door": {"material": "glass", "opacity": 0.4, "lockable": True},
                            "top_panel": {
                                "material": "perforated",
                                "fans": {"count": 2, "diameter_mm": 120.0, "airflow": "exhaust"},
                            },
                        },
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    docs_dir = tmp_path / "docs"
    summary = build_docs_pages(library_dir=lib_dir, docs_dir=docs_dir)
    assert summary["catalogItems"] == 3

    dev_md = (docs_dir / "devices" / "acme" / "acme-combo.md").read_text(encoding="utf-8")
    assert "Chassis Width" in dev_md
    assert "200.0 mm (sub-width)" in dev_md
    assert "Mount Kit" in dev_md
    assert "Rack Shelf" in dev_md
    assert "PCIe Expansion Slots" in dev_md
    assert "Module Bays" in dev_md
    assert "10 Gbps · PoE 30W · dac-twinax" in dev_md

    racks_md = (docs_dir / "devices" / "types" / "racks-cabinets.md").read_text(encoding="utf-8")
    drives_md = (docs_dir / "devices" / "types" / "storage-drives.md").read_text(encoding="utf-8")
    adapters_md = (docs_dir / "devices" / "types" / "cable-adapters.md").read_text(encoding="utf-8")
    assert "# Racks &amp; Cabinets" in racks_md
    assert "# Storage Drives" in drives_md
    assert "# Cable Adapters" in adapters_md
    assert "wd-red-pro-3.5-sata" in drives_md
    assert "acme-12u-cab" in racks_md
    # Markdown pipe/bracket characters escaped
    assert "&#124;" in drives_md
    assert "&#91;18TB&#93;" in drives_md
    assert "&#91;Pro&#93;" in adapters_md
    assert "&#91;Cab&#93;" in racks_md
    assert not (docs_dir / "catalog").exists()

    cat_json = json.loads((docs_dir / "devices" / "catalog-index.json").read_text(encoding="utf-8"))
    assert cat_json["counts"]["drives"] == 1
    assert cat_json["counts"]["adapters"] == 1
    assert cat_json["counts"]["racks"] == 1
    assert cat_json["racks"] == ["acme-12u-cab"]


def test_build_docs_pages_generates_categorical_landing_manufacturer_and_type_pages(
    tmp_path: Path,
) -> None:
    docs_dir = tmp_path / "docs"
    build_docs_pages(library_dir=SAMPLE_LIBRARY, docs_dir=docs_dir)

    # 1. Categorical landing page (docs/devices/index.md) — unified 2-card browse layout
    landing_md = (docs_dir / "devices" / "index.md").read_text(encoding="utf-8")
    assert "Browse by Manufacturer" in landing_md
    assert "Browse by Device Type" in landing_md
    assert "Component Catalog" not in landing_md
    assert "Modular Components & Accessories" not in landing_md
    assert "(manufacturers/index.md)" in landing_md
    assert "(types/index.md)" in landing_md
    for mfr_slug in (
        "cable-matters",
        "dell",
        "fs",
        "generic",
        "navepoint",
        "startech-com",
        "supermicro",
        "tripp-lite",
        "ubiquiti",
    ):
        assert f"(manufacturers/{mfr_slug}.md)" in landing_md
    for type_slug in (
        "cable-adapters",
        "carrier-modules",
        "cloud-gateways",
        "module-trays",
        "network-storage",
        "nvrs",
        "pcie-add-in-cards",
        "pdus",
        "power-distribution",
        "rack-panels",
        "racks-cabinets",
        "servers",
        "shelf-items",
        "shelves",
        "specialty-cables",
        "storage-drives",
        "switches",
        "ups",
    ):
        assert f"(types/{type_slug}.md)" in landing_md
    assert "## All Devices" not in landing_md
    assert "All Devices" not in landing_md
    assert "(dell/dell-poweredge-r740xd.md)" not in landing_md
    assert "(ubiquiti/ubiquiti-usw-pro-max-16.md)" not in landing_md

    # 2. Manufacturers index and per-manufacturer pages (unified devices + components)
    mfr_index = (docs_dir / "devices" / "manufacturers" / "index.md").read_text(encoding="utf-8")
    for mfr_slug in (
        "cable-matters",
        "dell",
        "fs",
        "generic",
        "navepoint",
        "startech-com",
        "supermicro",
        "tripp-lite",
        "ubiquiti",
    ):
        assert f"({mfr_slug}.md)" in mfr_index

    ubiquiti_md = (docs_dir / "devices" / "manufacturers" / "ubiquiti.md").read_text(
        encoding="utf-8"
    )
    assert "(../ubiquiti/ubiquiti-usw-pro-24-poe.md)" in ubiquiti_md
    assert "(../ubiquiti/ubiquiti-usw-pro-max-16.md)" in ubiquiti_md
    assert "(../components/racks/ubiquiti-u-rack-6u-tl.md)" in ubiquiti_md
    assert "(../components/modules/ubiquiti-ur.md)" in ubiquiti_md
    assert "(../components/cables/ubiquiti-uacc-cable-uhs-5m.md)" in ubiquiti_md
    assert "(../components/shelf-items/ubiquiti-ucg-ultra.md)" in ubiquiti_md
    assert "dell-poweredge-r740xd" not in ubiquiti_md
    assert "<svg" in ubiquiti_md
    assert "Switches" in ubiquiti_md

    # Components without an explicit/known vendor fall back to Generic
    generic_md = (docs_dir / "devices" / "manufacturers" / "generic.md").read_text(encoding="utf-8")
    assert "(../components/drives/samsung-pm9a3-2.5-nvme.md)" in generic_md
    assert "(../components/cards/intel-x710-2x10g-sfp-plus.md)" in generic_md
    assert "(../components/shelf-items/apple-mac-mini-m4.md)" in generic_md

    # Component-only manufacturer page (StarTech.com)
    startech_md = (docs_dir / "devices" / "manufacturers" / "startech-com.md").read_text(
        encoding="utf-8"
    )
    assert "(../components/racks/startech-rk1236bkf.md)" in startech_md
    assert "(../types/racks-cabinets.md)" in startech_md

    # 3. Device types index and per-type pages (devices + component categories)
    types_index = (docs_dir / "devices" / "types" / "index.md").read_text(encoding="utf-8")
    for type_slug in (
        "cable-adapters",
        "carrier-modules",
        "cloud-gateways",
        "module-trays",
        "network-storage",
        "nvrs",
        "pcie-add-in-cards",
        "pdus",
        "power-distribution",
        "rack-panels",
        "racks-cabinets",
        "servers",
        "shelf-items",
        "shelves",
        "specialty-cables",
        "storage-drives",
        "switches",
        "ups",
    ):
        assert f"({type_slug}.md)" in types_index

    servers_md = (docs_dir / "devices" / "types" / "servers.md").read_text(encoding="utf-8")
    assert "(../dell/dell-poweredge-r640.md)" in servers_md
    assert "(../dell/dell-poweredge-r740xd.md)" in servers_md
    assert "(../supermicro/supermicro-ssg-6029p.md)" in servers_md
    assert "ubiquiti-usw-pro-24-poe" not in servers_md
    assert "<svg" in servers_md

    gateways_md = (docs_dir / "devices" / "types" / "cloud-gateways.md").read_text(encoding="utf-8")
    assert "(../ubiquiti/ubiquiti-ef-core.md)" in gateways_md
    assert "(../ubiquiti/ubiquiti-udm-pro.md)" in gateways_md

    nvrs_md = (docs_dir / "devices" / "types" / "nvrs.md").read_text(encoding="utf-8")
    assert "(../ubiquiti/ubiquiti-envr-core.md)" in nvrs_md
    assert "(../ubiquiti/ubiquiti-unvr.md)" in nvrs_md

    nas_md = (docs_dir / "devices" / "types" / "network-storage.md").read_text(encoding="utf-8")
    assert "(../ubiquiti/ubiquiti-enas.md)" in nas_md
    assert "(../ubiquiti/ubiquiti-unas-pro.md)" in nas_md

    panels_md = (docs_dir / "devices" / "types" / "rack-panels.md").read_text(encoding="utf-8")
    assert "(../ubiquiti/ubiquiti-uacc-rack-panel-blank-1u.md)" in panels_md

    trays_md = (docs_dir / "devices" / "types" / "module-trays.md").read_text(encoding="utf-8")
    assert "(../generic/generic-1u-module-tray-4bay.md)" in trays_md
    assert "dell-poweredge-r640" not in trays_md
    assert "ubiquiti-ef-core" not in trays_md

    shelves_md = (docs_dir / "devices" / "types" / "shelves.md").read_text(encoding="utf-8")
    assert "(../generic/generic-1u-cantilever-shelf.md)" in shelves_md

    # 4. Home page links remain consistent with unified catalog and omit separate Component Catalog
    home_md = (docs_dir / "index.md").read_text(encoding="utf-8")
    assert "(devices/index.md)" in home_md
    assert "(devices/manufacturers/index.md)" in home_md
    assert "(devices/types/index.md)" in home_md
    assert "Component Catalog" not in home_md
    assert "catalog/index.md" not in home_md
    assert "Devices in Catalog" not in home_md
    assert "(devices/dell/dell-poweredge-r740xd.md)" not in home_md


def test_extra_css_switches_svg_stage_background_for_light_and_dark_themes() -> None:
    css = (REPO_ROOT / "docs" / "stylesheets" / "extra.css").read_text(encoding="utf-8")
    default_block = re.search(
        r':root,\s*\[data-md-color-scheme="default"\]\s*\{([^}]*)\}', css, re.DOTALL
    )
    slate_block = re.search(r'\[data-md-color-scheme="slate"\]\s*\{([^}]*)\}', css, re.DOTALL)
    assert default_block is not None
    assert slate_block is not None
    assert "--rdl-svg-bg: #f1f5f9;" in default_block.group(1)
    assert "--rdl-svg-bg: #020617;" in slate_block.group(1)
    # Branding dark preview card remains intentionally dark
    assert ".rdl-brand-preview--dark" in css


def test_extra_css_aligns_catalog_card_headers_and_left_aligns_pill_lists() -> None:
    css = (REPO_ROOT / "docs" / "stylesheets" / "extra.css").read_text(encoding="utf-8")

    card_block = re.search(r"\.rdl-catalog-card\s*\{([^}]*)\}", css, re.DOTALL)
    assert card_block is not None
    assert "display: grid;" in card_block.group(1)
    assert "grid-row: span 3;" in card_block.group(1)
    assert "grid-template-rows: auto auto 1fr;" in card_block.group(1)
    assert "grid-template-rows: subgrid;" in card_block.group(1)

    header_block = re.search(r"\.rdl-catalog-card-header\s*\{([^}]*)\}", css, re.DOTALL)
    assert header_block is not None
    assert "align-self: stretch;" in header_block.group(1)

    # Higher-specificity selectors override Zensical's .md-typeset ul/li indentation and flow-root
    ul_block = re.search(
        r"\.md-typeset\s+\.rdl-catalog-card\s+\.rdl-pill-list\s*>\s*ul:not\(\[hidden\]\)[^{]*\{([^}]*)\}",
        css,
        re.DOTALL,
    )
    assert ul_block is not None
    assert "display: flex;" in ul_block.group(1)
    assert "margin: 0;" in ul_block.group(1)
    assert "margin-inline: 0;" in ul_block.group(1)
    assert "padding: 0;" in ul_block.group(1)

    li_block = re.search(
        r"\.md-typeset\s+\.rdl-catalog-card\s+\.rdl-pill-list\s*>\s*ul\s*>\s*li[^{]*\{([^}]*)\}",
        css,
        re.DOTALL,
    )
    assert li_block is not None
    assert "margin: 0;" in li_block.group(1)
    assert "margin-inline: 0;" in li_block.group(1)
    assert "padding: 0;" in li_block.group(1)


def test_extra_css_resets_md_typeset_list_indent_on_revision_dropdown() -> None:
    css = (REPO_ROOT / "docs" / "stylesheets" / "extra.css").read_text(encoding="utf-8")

    listbox_block = re.search(
        r"\.md-typeset\s+\.rdl-rev-picker\s+ul\.rdl-rev-listbox:not\(\[hidden\]\)[^{]*\{([^}]*)\}",
        css,
        re.DOTALL,
    )
    assert listbox_block is not None
    assert "width: 100%;" in listbox_block.group(1)
    assert "box-sizing: border-box;" in listbox_block.group(1)
    assert "margin: 0;" in listbox_block.group(1)
    assert "margin-inline: 0;" in listbox_block.group(1)
    assert "list-style: none;" in listbox_block.group(1)
    assert "direction: ltr;" in listbox_block.group(1)
    assert "overflow-y: auto;" in listbox_block.group(1)

    hidden_block = re.search(
        r"\.md-typeset\s+\.rdl-rev-picker\s+ul\.rdl-rev-listbox\[hidden\][^{]*\{([^}]*)\}",
        css,
        re.DOTALL,
    )
    assert hidden_block is not None
    assert "display: none;" in hidden_block.group(1)

    option_block = re.search(
        r"\.md-typeset\s+\.rdl-rev-picker\s+\.rdl-rev-listbox\s*>\s*li\.rdl-rev-option[^{]*\{([^}]*)\}",
        css,
        re.DOTALL,
    )
    assert option_block is not None
    assert "width: 100%;" in option_block.group(1)
    assert "box-sizing: border-box;" in option_block.group(1)
    assert "margin: 0;" in option_block.group(1)
    assert "margin-inline: 0;" in option_block.group(1)
    assert "list-style: none;" in option_block.group(1)


def test_docs_gen_renders_specialty_cables_and_power_specs(tmp_path: Path) -> None:
    docs_dir = tmp_path / "docs"
    build_docs_pages(library_dir=SAMPLE_LIBRARY, docs_dir=docs_dir)

    cables_md = (docs_dir / "devices" / "types" / "specialty-cables.md").read_text(encoding="utf-8")
    assert "# Specialty Cables" in cables_md
    assert "5 item(s) in catalog." in cables_md
    assert "`ubiquiti-uacc-ur-cable-rs232-db9-1-8m`" in cables_md
    assert "`ubiquiti-uacc-cable-uhs-5m`" in cables_md
    assert "Unidirectional" in cables_md

    catalog_json = json.loads(
        (docs_dir / "devices" / "catalog-index.json").read_text(encoding="utf-8")
    )
    assert catalog_json["counts"]["cables"] == 5
    assert "ubiquiti-uacc-cable-uhs-5m" in catalog_json["cables"]

    eav_md = (docs_dir / "devices" / "ubiquiti" / "ubiquiti-eav-fiber.md").read_text(
        encoding="utf-8"
    )
    assert "<dt>Power</dt>" in eav_md
    assert "hot-swap" in eav_md
    assert "<th>Kind</th><th>Hot-Swap</th>" in eav_md


def test_docs_gen_builds_component_detail_pages_thumbnails_and_cross_links(
    tmp_path: Path,
) -> None:
    docs_dir = tmp_path / "docs"
    build_docs_pages(library_dir=SAMPLE_LIBRARY, docs_dir=docs_dir)

    # No separate docs/catalog dir; all 115 component pages live under docs/devices/components/
    assert not (docs_dir / "catalog").exists()
    detail_files = list((docs_dir / "devices" / "components").rglob("*.md"))
    assert len(detail_files) == 115

    # Unified device type pages link to component detail pages and render inline thumbnails
    assert "(../components/modules/ubiquiti-ur.md)" in (
        docs_dir / "devices" / "types" / "carrier-modules.md"
    ).read_text(encoding="utf-8")
    assert "(../components/shelf-items/apple-mac-mini-m4.md)" in (
        docs_dir / "devices" / "types" / "shelf-items.md"
    ).read_text(encoding="utf-8")
    cards_md = (docs_dir / "devices" / "types" / "pcie-add-in-cards.md").read_text(encoding="utf-8")
    assert "(../components/cards/intel-x710-2x10g-sfp-plus.md)" in cards_md
    assert "(../components/cards/ubiquiti-uacc-ur-atx.md)" in cards_md
    assert 'class="rdl-component-thumb"' in cards_md
    assert "(../components/racks/ubiquiti-u-rack-6u-tl.md)" in (
        docs_dir / "devices" / "types" / "racks-cabinets.md"
    ).read_text(encoding="utf-8")
    assert "(../components/drives/samsung-pm9a3-2.5-nvme.md)" in (
        docs_dir / "devices" / "types" / "storage-drives.md"
    ).read_text(encoding="utf-8")
    assert "(../components/adapters/sfp-plus-to-rj45.md)" in (
        docs_dir / "devices" / "types" / "cable-adapters.md"
    ).read_text(encoding="utf-8")
    assert "(../components/cables/ubiquiti-uacc-cable-uhs-5m.md)" in (
        docs_dir / "devices" / "types" / "specialty-cables.md"
    ).read_text(encoding="utf-8")

    # Bidirectional cross-links: ubiquiti-ur <-> ubiquiti-uacc-ur-rm
    ur_mod_md = (docs_dir / "devices" / "components" / "modules" / "ubiquiti-ur.md").read_text(
        encoding="utf-8"
    )
    assert "data-rdl-back-link" in ur_mod_md
    assert 'href="../../index.md"' in ur_mod_md
    assert 'class="rdl-component-svg"' in ur_mod_md
    assert "../../ubiquiti/ubiquiti-uacc-ur-rm.md" in ur_mod_md
    assert "<code>eth0</code>" in ur_mod_md
    assert "<code>pwr-usb-c</code>" in ur_mod_md

    ur_rm_md = (docs_dir / "devices" / "ubiquiti" / "ubiquiti-uacc-ur-rm.md").read_text(
        encoding="utf-8"
    )
    assert "Compatible Catalog Modules" in ur_rm_md
    assert "../components/modules/ubiquiti-ur.md" in ur_rm_md

    # Shelf item detail page links to compatible rack shelves
    mac_mini_md = (
        docs_dir / "devices" / "components" / "shelf-items" / "apple-mac-mini-m4.md"
    ).read_text(encoding="utf-8")
    assert "../../generic/generic-1u-cantilever-shelf.md" in mac_mini_md

    # Add-in card detail page links to compatible host devices
    atx_card_md = (
        docs_dir / "devices" / "components" / "cards" / "ubiquiti-uacc-ur-atx.md"
    ).read_text(encoding="utf-8")
    assert "../../dell/dell-poweredge-r740xd.md" in atx_card_md


def test_docs_gen_v1_12_zero_u_pdu_multi_array_and_shelf_item_metadata(
    tmp_path: Path,
) -> None:
    docs_dir = tmp_path / "docs"
    build_docs_pages(library_dir=SAMPLE_LIBRARY, docs_dir=docs_dir)

    pdu_hd_md = (docs_dir / "devices" / "ubiquiti" / "ubiquiti-usp-pdu-hd.md").read_text(
        encoding="utf-8"
    )
    assert "0U vertical (1485 mm × 55 mm)" in pdu_hd_md
    assert "<code>nema-l5-30</code>" in pdu_hd_md
    assert "bank: bank-1" in pdu_hd_md
    assert "125V / 30A" in pdu_hd_md

    ups_pro_md = (docs_dir / "devices" / "ubiquiti" / "ubiquiti-ups-2u-pro-us.md").read_text(
        encoding="utf-8"
    )
    assert "1920 VA" in ups_pro_md
    assert "720 Wh battery" in ups_pro_md
    assert "<code>nema-5-20</code>" in ups_pro_md
    assert "battery-backed" in ups_pro_md

    enas_md = (docs_dir / "devices" / "ubiquiti" / "ubiquiti-enas.md").read_text(encoding="utf-8")
    assert "3.5&quot; / 2.5&quot;" in enas_md
    assert "<td>M.2</td>" in enas_md
    assert "<th>Hot-Swap</th>" in enas_md

    unas_4_md = (
        docs_dir / "devices" / "components" / "shelf-items" / "ubiquiti-unas-4.md"
    ).read_text(encoding="utf-8")
    assert "<h3>Drive Bay Arrays</h3>" in unas_4_md
    assert "<td>M.2</td>" in unas_4_md
    assert "<dt>Power</dt>" in unas_4_md
    assert "90W max" in unas_4_md

    micro_rec_md = (
        docs_dir / "devices" / "components" / "cards" / "blackmagic-decklink-micro-recorder.md"
    ).read_text(encoding="utf-8")
    assert "Mini PCIe Add-In Card" in micro_rec_md
    assert "Mini PCIe (50.8 × 30 mm)" in micro_rec_md

    sdi_micro_md = (
        docs_dir / "devices" / "components" / "cards" / "blackmagic-decklink-sdi-micro.md"
    ).read_text(encoding="utf-8")
    assert "M.2 Add-In Card" in sdi_micro_md
    assert "M.2 2280" in sdi_micro_md


def test_docs_gen_pro_av_device_types_ports_and_cables(tmp_path: Path) -> None:
    import yaml

    from rack_design_library.logic.library import init_revision

    library_dir = tmp_path / "library"
    rev_yaml = init_revision(
        library_dir=library_dir,
        manufacturer="Blackmagic",
        model="ATEM 12G Matrix",
        slug="blackmagic-atem-12g-matrix",
        rev_id="rev-a",
        label="Rev A",
        u_height=1,
        tags=["video"],
    )
    rev_data = yaml.safe_load(rev_yaml.read_text(encoding="utf-8"))
    rev_data["ports"] = [
        {
            "port_id": "sdi-1",
            "face": "rear",
            "physical_connector": "bnc",
            "category": "video",
            "sdi_standard": "12g-sdi",
            "impedance_ohms": 75.0,
            "dx_mm": 40.0,
            "dy_mm": 22.0,
        },
        {
            "port_id": "mic-1",
            "face": "rear",
            "physical_connector": "xlr-3",
            "signal_level": "mic",
            "balanced": True,
            "phantom_power_48v": True,
            "dx_mm": 80.0,
            "dy_mm": 22.0,
        },
        {
            "port_id": "dmx-1",
            "face": "rear",
            "physical_connector": "xlr-5",
            "av_protocol": "dmx",
            "dmx_universe": 1,
            "dx_mm": 120.0,
            "dy_mm": 22.0,
        },
    ]
    rev_yaml.write_text(yaml.safe_dump(rev_data, sort_keys=False), encoding="utf-8")

    catalog_dir = library_dir / "catalog"
    catalog_dir.mkdir(parents=True, exist_ok=True)
    (catalog_dir / "cables.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": "1.1.0",
                "items": [
                    {
                        "slug": "belden-4794r-12g-sdi-10m",
                        "name": "Belden 4794R 12G-SDI 10m",
                        "manufacturer": "Belden",
                        "type": "sdi-12g",
                        "length_m": 10.0,
                        "from_connector": "bnc",
                        "to_connector": "bnc",
                        "impedance_ohms": 75.0,
                        "sdi_standard": "12g-sdi",
                        "max_distance_m": 70.0,
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    docs_dir = tmp_path / "docs"
    build_docs_pages(library_dir=library_dir, docs_dir=docs_dir)

    video_type_md = (docs_dir / "devices" / "types" / "video.md").read_text(encoding="utf-8")
    assert "ATEM 12G Matrix" in video_type_md

    dev_md = (docs_dir / "devices" / "blackmagic" / "blackmagic-atem-12g-matrix.md").read_text(
        encoding="utf-8"
    )
    assert "12G-SDI" in dev_md
    assert "75Ω" in dev_md
    assert "balanced" in dev_md
    assert "+48V" in dev_md
    assert "DMX U1" in dev_md

    cable_md = (
        docs_dir / "devices" / "components" / "cables" / "belden-4794r-12g-sdi-10m.md"
    ).read_text(encoding="utf-8")
    assert "12G-SDI" in cable_md
    assert "75Ω" in cable_md
    assert "max 70 m" in cable_md


def _extract_catalog_nav_pairs(config: dict[str, object], section: str) -> list[tuple[str, str]]:
    project = config["project"]
    assert isinstance(project, dict)
    nav = project["nav"]
    assert isinstance(nav, list)
    for item in nav:
        if isinstance(item, dict) and "Device Catalog" in item:
            catalog_nav = item["Device Catalog"]
            assert isinstance(catalog_nav, list)
            for sub in catalog_nav:
                if isinstance(sub, dict) and section in sub:
                    entries = sub[section]
                    assert isinstance(entries, list)
                    return [next(iter(entry.items())) for entry in entries]
    raise AssertionError(f"Nav section {section!r} not found under Device Catalog")


def test_zensical_toml_nav_matches_generated_manufacturer_and_type_pages() -> None:
    config = tomllib.loads((REPO_ROOT / "zensical.toml").read_text(encoding="utf-8"))

    mfr_entries = _extract_catalog_nav_pairs(config, "By Manufacturer")
    assert mfr_entries[0] == ("All Manufacturers", "devices/manufacturers/index.md")
    mfr_rest = mfr_entries[1:]
    expected_mfr_paths = {
        f"devices/manufacturers/{p.name}"
        for p in (REPO_ROOT / "docs" / "devices" / "manufacturers").glob("*.md")
        if p.name != "index.md"
    }
    assert {path for _, path in mfr_rest} == expected_mfr_paths
    assert [label for label, _ in mfr_rest] == sorted(
        (label for label, _ in mfr_rest), key=str.casefold
    )
    assert ("Blackmagic Design", "devices/manufacturers/blackmagic.md") in mfr_rest

    type_entries = _extract_catalog_nav_pairs(config, "By Device Type")
    assert type_entries[0] == ("All Device Types", "devices/types/index.md")
    type_rest = type_entries[1:]
    expected_type_paths = {
        f"devices/types/{p.name}"
        for p in (REPO_ROOT / "docs" / "devices" / "types").glob("*.md")
        if p.name != "index.md"
    }
    assert {path for _, path in type_rest} == expected_type_paths
    assert [label for label, _ in type_rest] == sorted(
        (label for label, _ in type_rest), key=str.casefold
    )
    for label, slug in (
        ("Audio", "audio"),
        ("Other", "other"),
        ("Routers", "routers"),
        ("Storage", "storage"),
        ("Video", "video"),
    ):
        assert (label, f"devices/types/{slug}.md") in type_rest


def test_build_docs_pages_syncs_zensical_toml_nav_deterministically(tmp_path: Path) -> None:
    original_toml = (REPO_ROOT / "zensical.toml").read_text(encoding="utf-8")
    # Simulate drifted zensical.toml missing entries
    drifted_toml = re.sub(
        r'      \{ "Dell" = "devices/manufacturers/dell\.md" \},\n',
        "",
        original_toml,
    )
    drifted_toml = re.sub(
        r'      \{ "Switches" = "devices/types/switches\.md" \},\n',
        "",
        drifted_toml,
    )
    zensical_path = tmp_path / "zensical.toml"
    zensical_path.write_text(drifted_toml, encoding="utf-8")

    docs_dir = tmp_path / "docs"
    build_docs_pages(library_dir=SAMPLE_LIBRARY, docs_dir=docs_dir)
    first_pass = zensical_path.read_text(encoding="utf-8")

    parsed = tomllib.loads(first_pass)
    mfr_entries = _extract_catalog_nav_pairs(parsed, "By Manufacturer")
    type_entries = _extract_catalog_nav_pairs(parsed, "By Device Type")

    assert mfr_entries[0] == ("All Manufacturers", "devices/manufacturers/index.md")
    assert ("Blackmagic Design", "devices/manufacturers/blackmagic.md") in mfr_entries
    assert ("Dell", "devices/manufacturers/dell.md") in mfr_entries
    assert {path for _, path in mfr_entries[1:]} == {
        f"devices/manufacturers/{p.name}"
        for p in (docs_dir / "devices" / "manufacturers").glob("*.md")
        if p.name != "index.md"
    }

    assert type_entries[0] == ("All Device Types", "devices/types/index.md")
    for label, slug in (
        ("Audio", "audio"),
        ("Other", "other"),
        ("Routers", "routers"),
        ("Storage", "storage"),
        ("Switches", "switches"),
        ("Video", "video"),
    ):
        assert (label, f"devices/types/{slug}.md") in type_entries
    assert {path for _, path in type_entries[1:]} == {
        f"devices/types/{p.name}"
        for p in (docs_dir / "devices" / "types").glob("*.md")
        if p.name != "index.md"
    }

    # Unrelated sections remain intact
    assert "[project.theme]" in first_pass
    assert '{ "Branding" = "branding.md" },' in first_pass
    assert "anchor_linenums = true" in first_pass

    # Second run is byte-for-byte deterministic
    build_docs_pages(library_dir=SAMPLE_LIBRARY, docs_dir=docs_dir)
    assert zensical_path.read_text(encoding="utf-8") == first_pass
