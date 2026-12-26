"""Deterministic Zensical documentation generator for rack-design-library."""

from __future__ import annotations

import html
import json
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from rack_design_library.logic.extraction import render_verification_overlay
from rack_design_library.logic.faceplate_svg import SVG_NS, sanitize_svg
from rack_design_library.logic.library import list_devices, resolve_contained_path
from rack_design_library.models import (
    AssetRef,
    DeviceRevision,
    FaceVariants,
    LoadedDevice,
    ViewFace,
    downcast_connector,
)

_VARIANT_ORDER: tuple[tuple[str, str], ...] = (
    ("default", "Default"),
    ("with-cover", "With Cover / Bezel"),
    ("without-cover", "Without Cover / Exposed"),
)


def _esc(text: str) -> str:
    return html.escape(text, quote=True)


def _esc_md(text: str) -> str:
    """HTML-escape text and neutralize Markdown table/link delimiters."""
    escaped = _esc(text)
    return escaped.replace("|", "&#124;").replace("[", "&#91;").replace("]", "&#93;")


def _prepare_inline_svg(
    svg_path: Path,
    *,
    class_name: str,
    aria_hidden: bool = False,
    strip_ids: bool = False,
) -> str:
    """Read, strictly sanitize, and prepare an inline SVG for safe HTML embedding."""
    sanitized = sanitize_svg(svg_path.read_text(encoding="utf-8"))
    root = ET.fromstring(sanitized)
    root.set("class", class_name)
    root.set("focusable", "false")
    if aria_hidden:
        root.set("aria-hidden", "true")
    else:
        root.set("role", "img")
    # Remove fixed mm width/height so CSS controls responsive scaling via viewBox
    root.attrib.pop("width", None)
    root.attrib.pop("height", None)

    if strip_ids:
        for elem in root.iter():
            elem.attrib.pop("id", None)

    ET.register_namespace("", SVG_NS)
    return ET.tostring(root, encoding="unicode")


def _revision_summary_text(rev: DeviceRevision) -> str:
    parts: list[str] = [f"{rev.u_height}U"]
    if rev.drive_bay_arrays:
        bay_desc = ", ".join(
            f'{arr.count}x{arr.form_factor}" {arr.face}' for arr in rev.drive_bay_arrays
        )
        parts.append(bay_desc)
    if rev.ports:
        parts.append(f"{len(rev.ports)} ports")
    return " · ".join(parts)


def _get_variant_ref(face_variants: FaceVariants, variant_key: str) -> AssetRef | None:
    if variant_key == "default":
        return face_variants.default
    if variant_key == "with-cover":
        return face_variants.with_cover
    if variant_key == "without-cover":
        return face_variants.without_cover
    return None


def _render_revision_picker(loaded: LoadedDevice) -> str:
    device = loaded.device
    rev_ids = sorted(loaded.revisions)
    default_id = device.default_revision
    default_rev = loaded.revisions[default_id]
    default_rev_dir = loaded.root_dir / "revisions" / default_id

    default_thumb = ""
    if default_rev.variants.front.default and default_rev.variants.front.default.svg:
        svg_path = resolve_contained_path(default_rev_dir, default_rev.variants.front.default.svg)
        if svg_path.is_file():
            default_thumb = _prepare_inline_svg(
                svg_path,
                class_name="rdl-thumb-svg",
                aria_hidden=True,
                strip_ids=True,
            )

    picker_id = f"rev-picker-{device.slug}"
    listbox_id = f"rev-listbox-{device.slug}"
    label_id = f"rev-label-{device.slug}"

    option_lines: list[str] = []
    for rev_id in rev_ids:
        rev = loaded.revisions[rev_id]
        rev_dir = loaded.root_dir / "revisions" / rev_id
        selected = "true" if rev_id == default_id else "false"
        opt_id = f"rev-opt-{device.slug}-{rev_id}"
        thumb_svg = ""
        if rev.variants.front.default and rev.variants.front.default.svg:
            svg_path = resolve_contained_path(rev_dir, rev.variants.front.default.svg)
            if svg_path.is_file():
                thumb_svg = _prepare_inline_svg(
                    svg_path,
                    class_name="rdl-thumb-svg",
                    aria_hidden=True,
                    strip_ids=True,
                )

        summary = _revision_summary_text(rev)
        default_badge = (
            '<span class="rdl-badge rdl-badge--default">Default</span>'
            if rev_id == default_id
            else ""
        )
        option_lines.append(
            f'<li id="{_esc(opt_id)}" role="option" class="rdl-rev-option" '
            f'aria-selected="{selected}" data-rev-id="{_esc(rev_id)}" '
            f'data-rev-label="{_esc(rev.label)}" data-rev-summary="{_esc(summary)}">'
            f'<span class="rdl-rev-thumb" aria-hidden="true">{thumb_svg}</span>'
            f'<span class="rdl-rev-option-meta">'
            f'<span class="rdl-rev-option-title">{_esc(rev.label)} {default_badge}</span>'
            f'<span class="rdl-rev-option-sub"><code>{_esc(rev_id)}</code> · '
            f"{_esc(summary)}</span>"
            f"</span>"
            f"</li>"
        )

    options_html = "\n".join(option_lines)
    default_summary = _revision_summary_text(default_rev)

    return (
        f'<div class="rdl-rev-picker" id="{_esc(picker_id)}" '
        f'data-default-rev="{_esc(default_id)}">\n'
        f'<label class="rdl-rev-label" id="{_esc(label_id)}">Hardware Revision</label>\n'
        f'<div class="rdl-rev-control">\n'
        f'<button type="button" class="rdl-rev-trigger" '
        f'aria-haspopup="listbox" aria-expanded="false" '
        f'aria-labelledby="{_esc(label_id)}" aria-controls="{_esc(listbox_id)}">\n'
        f'<span class="rdl-rev-trigger-thumb" aria-hidden="true">{default_thumb}</span>\n'
        f'<span class="rdl-rev-trigger-text">\n'
        f'<span class="rdl-rev-trigger-title">{_esc(default_rev.label)}</span>\n'
        f'<span class="rdl-rev-trigger-sub">{_esc(default_id)} · {_esc(default_summary)}</span>\n'
        f"</span>\n"
        f'<span class="rdl-rev-chevron" aria-hidden="true">&#9662;</span>\n'
        f"</button>\n"
        f'<ul id="{_esc(listbox_id)}" role="listbox" class="rdl-rev-listbox" '
        f'tabindex="-1" aria-labelledby="{_esc(label_id)}" hidden>\n'
        f"{options_html}\n"
        f"</ul>\n"
        f"</div>\n"
        f"</div>\n"
    )


def _render_variant_cards(
    loaded: LoadedDevice,
    rev: DeviceRevision,
    docs_dir: Path,
) -> str:
    device = loaded.device
    rev_dir = loaded.root_dir / "revisions" / rev.rev_id
    asset_out_dir = (
        docs_dir / "assets" / "devices" / device.manufacturer_slug / device.slug / rev.rev_id
    )
    # Page lives at docs/devices/<mfr>/<slug>.md -> relative path to docs/assets/
    rel_asset_prefix = f"../../assets/devices/{device.manufacturer_slug}/{device.slug}/{rev.rev_id}"

    cards: list[str] = []
    faces: tuple[tuple[ViewFace, str, FaceVariants], ...] = (
        ("front", "Front", rev.variants.front),
        ("rear", "Rear", rev.variants.rear),
    )

    for face_key, face_label, face_variants in faces:
        for variant_key, variant_label in _VARIANT_ORDER:
            asset_ref = _get_variant_ref(face_variants, variant_key)
            if asset_ref is None:
                continue

            card_title = f"{face_label} — {variant_label}"
            media_blocks: list[str] = []

            if asset_ref.svg is not None:
                svg_path = resolve_contained_path(rev_dir, asset_ref.svg)
                if svg_path.is_file():
                    inline_svg = _prepare_inline_svg(
                        svg_path,
                        class_name="rdl-faceplate-svg",
                        aria_hidden=False,
                        strip_ids=True,
                    )
                    media_blocks.append(
                        f'<figure class="rdl-figure">'
                        f'<div class="rdl-svg-frame">{inline_svg}</div>'
                        f"<figcaption>Clean-room SVG faceplate "
                        f"(<code>{_esc(asset_ref.svg)}</code>)</figcaption>"
                        f"</figure>"
                    )

            if asset_ref.raster is not None:
                raster_path = resolve_contained_path(rev_dir, asset_ref.raster)
                if raster_path.is_file():
                    asset_out_dir.mkdir(parents=True, exist_ok=True)
                    dst_raster = asset_out_dir / raster_path.name
                    shutil.copy2(raster_path, dst_raster)
                    photo_src = f"{rel_asset_prefix}/{raster_path.name}"
                    prov_bits = [b for b in (asset_ref.provenance, asset_ref.license) if b]
                    prov_note = f" ({', '.join(prov_bits)})" if prov_bits else ""
                    media_blocks.append(
                        f'<figure class="rdl-figure">'
                        f'<img class="rdl-raster-img" src="{_esc(photo_src)}" '
                        f'alt="{_esc(device.manufacturer)} {_esc(device.model)} '
                        f'{_esc(rev.rev_id)} {_esc(face_key)} rectified photo" loading="lazy" />'
                        f"<figcaption>Rectified photo{_esc(prov_note)}</figcaption>"
                        f"</figure>"
                    )

                    has_face_geometry = any(p.face == face_key for p in rev.ports) or any(
                        a.face == face_key for a in rev.drive_bay_arrays
                    )
                    if has_face_geometry:
                        overlay_name = f"{face_key}-{variant_key}-overlay.png"
                        overlay_dst = asset_out_dir / overlay_name
                        render_verification_overlay(
                            raster_path,
                            rev,
                            face_key,
                            overlay_dst,
                        )
                        overlay_src = f"{rel_asset_prefix}/{overlay_name}"
                        media_blocks.append(
                            f'<figure class="rdl-figure">'
                            f'<img class="rdl-raster-img" src="{_esc(overlay_src)}" '
                            f'alt="{_esc(device.manufacturer)} {_esc(device.model)} '
                            f'{_esc(rev.rev_id)} {_esc(face_key)} port and bay overlay" '
                            f'loading="lazy" />'
                            f"<figcaption>Port &amp; drive-bay alignment overlay</figcaption>"
                            f"</figure>"
                        )

            if media_blocks:
                cards.append(
                    f'<div class="rdl-variant-card" data-face="{_esc(face_key)}" '
                    f'data-variant="{_esc(variant_key)}">\n'
                    f'<div class="rdl-variant-header">'
                    f'<span class="rdl-variant-title">{_esc(card_title)}</span>'
                    f'<span class="rdl-badge">{_esc(face_key)}</span>'
                    f"</div>\n"
                    f'<div class="rdl-variant-body">\n'
                    + "\n".join(media_blocks)
                    + "\n</div>\n</div>"
                )

    return '<div class="rdl-variants-grid">\n' + "\n".join(cards) + "\n</div>"


def _render_drive_bays_table(rev: DeviceRevision) -> str:
    if not rev.drive_bay_arrays:
        return ""
    rows_html: list[str] = []
    for arr in rev.drive_bay_arrays:
        grid = f"{arr.rows}×{arr.cols}" if arr.rows and arr.cols else "—"
        bbox_str = (
            f"x={arr.bbox.x_mm:.1f}, y={arr.bbox.y_mm:.1f}, "
            f"{arr.bbox.w_mm:.1f}×{arr.bbox.h_mm:.1f} mm"
            if arr.bbox
            else "—"
        )
        rows_html.append(
            "<tr>"
            f"<td><code>{_esc(arr.id)}</code></td>"
            f"<td>{_esc(arr.face)}</td>"
            f'<td>{_esc(arr.form_factor)}"</td>'
            f"<td>{arr.count}</td>"
            f"<td>{_esc(grid)}</td>"
            f"<td>{_esc(arr.orientation)}</td>"
            f"<td>{_esc(arr.media or '—')}</td>"
            f"<td>{_esc(bbox_str)}</td>"
            "</tr>"
        )
    return (
        "<h3>Drive Bay Arrays</h3>\n"
        '<div class="rdl-table-wrap"><table>\n'
        "<thead><tr>"
        "<th>Array ID</th><th>Face</th><th>Form Factor</th><th>Count</th>"
        "<th>Grid</th><th>Orientation</th><th>Media</th><th>Bounding Box (mm)</th>"
        "</tr></thead>\n"
        "<tbody>\n" + "\n".join(rows_html) + "\n</tbody>\n</table></div>"
    )


def _render_ports_table(rev: DeviceRevision) -> str:
    if not rev.ports:
        return ""
    rows_html: list[str] = []
    for port in rev.ports:
        downcast = downcast_connector(port.physical_connector)
        dx = f"{port.dx_mm:.1f}" if port.dx_mm is not None else "—"
        dy = f"{port.dy_mm:.1f}" if port.dy_mm is not None else "—"
        rows_html.append(
            "<tr>"
            f"<td><code>{_esc(port.port_id)}</code></td>"
            f"<td>{_esc(port.face)}</td>"
            f"<td><code>{_esc(port.physical_connector)}</code></td>"
            f"<td><code>{_esc(downcast)}</code></td>"
            f"<td>{_esc(port.role)}</td>"
            f"<td>{dx}</td>"
            f"<td>{dy}</td>"
            f"<td>{_esc(port.exit_dir)}</td>"
            f"<td>{_esc(port.label or '')}</td>"
            "</tr>"
        )
    return (
        "<h3>Ports</h3>\n"
        '<div class="rdl-table-wrap"><table>\n'
        "<thead><tr>"
        "<th>Port ID</th><th>Face</th><th>Connector</th><th>rack-design</th>"
        "<th>Role</th><th>dx (mm)</th><th>dy (mm)</th><th>Exit</th><th>Label</th>"
        "</tr></thead>\n"
        "<tbody>\n" + "\n".join(rows_html) + "\n</tbody>\n</table></div>"
    )


def _render_revision_panel(loaded: LoadedDevice, rev: DeviceRevision, docs_dir: Path) -> str:
    device = loaded.device
    is_default = rev.rev_id == device.default_revision
    default_badge = (
        ' <span class="rdl-badge rdl-badge--default">Default Revision</span>' if is_default else ""
    )
    depth_val = (
        f"{rev.depth_mm:.1f} mm"
        if rev.depth_mm is not None
        else ("Full" if rev.is_full_depth else "Half")
    )
    part_nums_val = (
        ", ".join(f"<code>{_esc(pn)}</code>" for pn in rev.part_numbers)
        if rev.part_numbers
        else "—"
    )

    specs: list[tuple[str, str]] = [
        ("Revision ID", f"<code>{_esc(rev.rev_id)}</code>"),
        ("Height", f"{rev.u_height}U ({rev.u_height * 44.45:.2f} mm)"),
        ("Depth", depth_val),
        ("Weight", f"{rev.weight_kg:.1f} kg" if rev.weight_kg is not None else "—"),
        ("Airflow", _esc(rev.airflow) if rev.airflow else "—"),
        ("Release Year", str(rev.release_year) if rev.release_year else "—"),
        ("Part Numbers", part_nums_val),
        ("Export Slug", f"<code>{_esc(device.slug)}--{_esc(rev.rev_id)}</code>"),
    ]
    spec_items = "\n".join(
        f'<div class="rdl-spec-item"><dt>{label}</dt><dd>{val}</dd></div>' for label, val in specs
    )
    notes_html = f'<p class="rdl-rev-notes">{_esc(rev.notes)}</p>' if rev.notes else ""
    variants_html = _render_variant_cards(loaded, rev, docs_dir)
    bays_html = _render_drive_bays_table(rev)
    ports_html = _render_ports_table(rev)

    return (
        f'<section class="rdl-rev-panel" data-revision-panel="{_esc(rev.rev_id)}" '
        f'id="rev-panel-{_esc(rev.rev_id)}" aria-labelledby="rev-heading-{_esc(rev.rev_id)}">\n'
        f'<h2 id="rev-heading-{_esc(rev.rev_id)}">{_esc(rev.label)}{default_badge}</h2>\n'
        f"{notes_html}\n"
        f'<dl class="rdl-spec-grid">\n{spec_items}\n</dl>\n'
        f"<h3>Faceplates &amp; Variants</h3>\n"
        f"{variants_html}\n"
        f"{bays_html}\n"
        f"{ports_html}\n"
        f"</section>\n"
    )


def _render_device_markdown(loaded: LoadedDevice, docs_dir: Path) -> str:
    device = loaded.device
    lines: list[str] = [
        f"# {_esc(device.manufacturer)} {_esc(device.model)}",
        "",
    ]
    if device.summary:
        lines.extend([_esc(device.summary), ""])

    meta_bits: list[str] = [
        f"**Manufacturer:** {_esc(device.manufacturer)} (`{device.manufacturer_slug}`)",
        f"**Device Slug:** `{device.slug}`",
        f"**Default Revision:** `{device.default_revision}`",
    ]
    if device.tags:
        tags_str = ", ".join(f"`{t}`" for t in device.tags)
        meta_bits.append(f"**Tags:** {tags_str}")
    lines.append(" · ".join(meta_bits))
    lines.append("")

    if device.sources:
        lines.append(
            "**Reference Documentation:** "
            + " · ".join(
                f'<a href="{_esc(src.url)}" rel="noopener noreferrer">{_esc(src.label)}</a>'
                for src in device.sources
            )
        )
        lines.append("")

    # Interactive WAI-ARIA revision dropdown with inline miniature SVG previews
    lines.append(_render_revision_picker(loaded))
    lines.append("")

    # Pre-rendered panels for every revision (readable & searchable without JS)
    lines.append('<div class="rdl-rev-panels">')
    for rev_id in sorted(loaded.revisions):
        lines.append(_render_revision_panel(loaded, loaded.revisions[rev_id], docs_dir))
    lines.append("</div>")
    lines.append("")

    return "\n".join(lines)


def _render_devices_index_markdown(devices: list[LoadedDevice]) -> str:
    lines: list[str] = [
        "# Device Catalog",
        "",
        "Searchable catalog of EIA-310 19-inch rack hardware with multi-revision specs, "
        "port coordinates, drive-bay grids, and clean-room SVG faceplates.",
        "",
        "| Manufacturer | Model | Slug | Revisions | Height | Tags |",
        "|---|---|---|---|---|---|",
    ]
    for loaded in devices:
        dev = loaded.device
        rel_link = f"{dev.manufacturer_slug}/{dev.slug}.md"
        rev_list = ", ".join(f"`{r}`" for r in sorted(loaded.revisions))
        heights = sorted({f"{r.u_height}U" for r in loaded.revisions.values()})
        tags = ", ".join(f"`{t}`" for t in dev.tags) if dev.tags else "—"
        lines.append(
            f"| {_esc_md(dev.manufacturer)} | [{_esc_md(dev.model)}]({rel_link}) | `{dev.slug}` | "
            f"{rev_list} | {', '.join(heights)} | {tags} |"
        )
    lines.append("")
    return "\n".join(lines)


def _render_home_index_markdown(devices: list[LoadedDevice]) -> str:
    total_revisions = sum(len(d.revisions) for d in devices)
    lines: list[str] = [
        "# Rack Design Library",
        "",
        "EIA-310 19-inch rack hardware device library with multi-revision specifications, "
        "exact millimeter port coordinates, drive-bay arrays, sanitized clean-room SVG faceplates, "
        "and deterministic `rack-design` export bundles.",
        "",
        f"**Catalog Summary:** {len(devices)} devices across {total_revisions} hardware revisions.",
        "",
        "## Quick Links",
        "",
        "- [Device Catalog](devices/index.md) — Browse and compare multi-revision faceplates",
        (
            "- [Standards & Architecture](standards.md) — "
            "NetBox, Redfish, EIA-310-D, and copyright boundary"
        ),
        "- [CLI Reference](cli.md) — Recursive async `rack-lib` commands",
        (
            "- [AI Ingestion Skill](ingestion-skill.md) — "
            "eBay / QuickSpecs to deterministic SVG pipeline"
        ),
        "",
        "## Devices in Catalog",
        "",
        "| Manufacturer | Model | Revisions | Default Summary |",
        "|---|---|---|---|",
    ]
    for loaded in devices:
        dev = loaded.device
        rel_link = f"devices/{dev.manufacturer_slug}/{dev.slug}.md"
        default_rev = loaded.revisions[dev.default_revision]
        revs_str = ", ".join(f"`{r}`" for r in sorted(loaded.revisions))
        lines.append(
            f"| {_esc_md(dev.manufacturer)} | [{_esc_md(dev.model)}]({rel_link}) | {revs_str} | "
            f"{_esc_md(_revision_summary_text(default_rev))} |"
        )
    lines.append("")
    return "\n".join(lines)


def build_docs_pages(
    *,
    library_dir: Path,
    docs_dir: Path,
) -> dict[str, Any]:
    """Generate deterministic searchable Zensical Markdown pages and device-index.json."""
    devices = list_devices(library_dir)
    docs_dir.mkdir(parents=True, exist_ok=True)
    devices_docs_dir = docs_dir / "devices"
    devices_docs_dir.mkdir(parents=True, exist_ok=True)

    index_entries: list[dict[str, Any]] = []
    generated_files: list[str] = []

    for loaded in devices:
        dev = loaded.device
        page_path = devices_docs_dir / dev.manufacturer_slug / f"{dev.slug}.md"
        page_path.parent.mkdir(parents=True, exist_ok=True)
        page_path.write_text(_render_device_markdown(loaded, docs_dir), encoding="utf-8")
        generated_files.append(str(page_path))

        index_entries.append(
            {
                "manufacturer": dev.manufacturer,
                "manufacturer_slug": dev.manufacturer_slug,
                "model": dev.model,
                "slug": dev.slug,
                "default_revision": dev.default_revision,
                "tags": dev.tags,
                "page": f"devices/{dev.manufacturer_slug}/{dev.slug}.md",
                "revisions": [
                    {
                        "rev_id": rev_id,
                        "label": loaded.revisions[rev_id].label,
                        "u_height": loaded.revisions[rev_id].u_height,
                        "part_numbers": loaded.revisions[rev_id].part_numbers,
                        "port_count": len(loaded.revisions[rev_id].ports),
                        "drive_bay_arrays": len(loaded.revisions[rev_id].drive_bay_arrays),
                    }
                    for rev_id in sorted(loaded.revisions)
                ],
            }
        )

    catalog_path = devices_docs_dir / "index.md"
    catalog_path.write_text(_render_devices_index_markdown(devices), encoding="utf-8")
    generated_files.append(str(catalog_path))

    home_path = docs_dir / "index.md"
    home_path.write_text(_render_home_index_markdown(devices), encoding="utf-8")
    generated_files.append(str(home_path))

    metadata = {
        "schemaVersion": 1,
        "deviceCount": len(devices),
        "revisionCount": sum(len(d.revisions) for d in devices),
        "devices": index_entries,
    }
    meta_path = devices_docs_dir / "device-index.json"
    meta_path.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    generated_files.append(str(meta_path))

    return {
        "devices": len(devices),
        "revisions": metadata["revisionCount"],
        "files": generated_files,
    }
