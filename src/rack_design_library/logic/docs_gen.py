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
from rack_design_library.logic.library import list_devices, load_catalog, resolve_contained_path
from rack_design_library.models import (
    AssetRef,
    ComponentCatalog,
    DeviceRevision,
    FaceVariants,
    LoadedDevice,
    PortSpec,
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
    if rev.width_mm is not None:
        parts.append(f"{rev.width_mm:.1f} mm")
    if rev.shelf is not None:
        parts.append(f"{rev.shelf.mount_style or 'rack'} shelf")
    if rev.drive_bay_arrays:
        bay_desc = ", ".join(
            f'{arr.count}x{arr.form_factor}" {arr.face}' for arr in rev.drive_bay_arrays
        )
        parts.append(bay_desc)
    if rev.module_bays:
        parts.append(f"{len(rev.module_bays)} module bays")
    if rev.pcie_slots:
        parts.append(f"{len(rev.pcie_slots)} PCIe slots")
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


def _format_port_capabilities(port: PortSpec) -> str:
    bits: list[str] = []
    if port.max_speed_gbps is not None:
        bits.append(f"{port.max_speed_gbps:g} Gbps")
    if port.max_bandwidth_gbps is not None:
        bits.append(f"{port.max_bandwidth_gbps:g} Gbps BW")
    if port.poe_watts is not None:
        bits.append(f"PoE {port.poe_watts:g}W")
    if port.max_power_watts is not None:
        bits.append(f"{port.max_power_watts:g}W")
    if port.supported_cables:
        bits.append(", ".join(port.supported_cables))
    return " · ".join(bits) if bits else "—"


def _render_drive_bays_table(rev: DeviceRevision) -> str:
    if not rev.drive_bay_arrays:
        return ""
    rows_html: list[str] = []
    for arr in rev.drive_bay_arrays:
        grid = f"{arr.rows}×{arr.cols}" if arr.rows and arr.cols else "—"
        ifaces = ", ".join(arr.supported_interfaces) if arr.supported_interfaces else "—"
        speed_bits: list[str] = []
        if arr.max_speed_gbps is not None:
            speed_bits.append(f"{arr.max_speed_gbps:g} Gbps")
        if arr.pcie_gen is not None:
            lane_txt = f" x{arr.pcie_lanes}" if arr.pcie_lanes is not None else ""
            speed_bits.append(f"Gen{arr.pcie_gen}{lane_txt}")
        speed_str = " · ".join(speed_bits) if speed_bits else "—"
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
            f"<td>{_esc(ifaces)}</td>"
            f"<td>{_esc(speed_str)}</td>"
            f"<td>{_esc(bbox_str)}</td>"
            "</tr>"
        )
    return (
        "<h3>Drive Bay Arrays</h3>\n"
        '<div class="rdl-table-wrap"><table>\n'
        "<thead><tr>"
        "<th>Array ID</th><th>Face</th><th>Form Factor</th><th>Count</th>"
        "<th>Grid</th><th>Orientation</th><th>Media</th>"
        "<th>Interfaces</th><th>Speed / PCIe</th><th>Bounding Box (mm)</th>"
        "</tr></thead>\n"
        "<tbody>\n" + "\n".join(rows_html) + "\n</tbody>\n</table></div>"
    )


def _render_pcie_slots_table(rev: DeviceRevision) -> str:
    if not rev.pcie_slots:
        return ""
    rows_html: list[str] = []
    for slot in rev.pcie_slots:
        face = slot.face or "rear"
        orient = slot.orientation or "horizontal"
        width = f"{slot.max_slot_width}-slot" if slot.max_slot_width is not None else "—"
        lanes = f"x{slot.lanes}" if slot.lanes is not None else "—"
        gen = f"Gen{slot.pcie_gen}" if slot.pcie_gen is not None else "—"
        power = f"{slot.max_power_watts:g}W" if slot.max_power_watts is not None else "—"
        pos = (
            f"{slot.dx_mm:.1f}, {slot.dy_mm:.1f}"
            if slot.dx_mm is not None and slot.dy_mm is not None
            else "—"
        )
        rows_html.append(
            "<tr>"
            f"<td><code>{_esc(slot.id)}</code></td>"
            f"<td>{_esc(slot.height)}</td>"
            f"<td>{_esc(orient)}</td>"
            f"<td>{_esc(width)}</td>"
            f"<td>{_esc(lanes)}</td>"
            f"<td>{_esc(gen)}</td>"
            f"<td>{_esc(power)}</td>"
            f"<td>{_esc(face)}</td>"
            f"<td>{_esc(pos)}</td>"
            "</tr>"
        )
    return (
        "<h3>PCIe Expansion Slots</h3>\n"
        '<div class="rdl-table-wrap"><table>\n'
        "<thead><tr>"
        "<th>Slot ID</th><th>Height</th><th>Orientation</th><th>Max Width</th>"
        "<th>Lanes</th><th>Gen</th><th>Max Power</th><th>Face</th><th>dx, dy (mm)</th>"
        "</tr></thead>\n"
        "<tbody>\n" + "\n".join(rows_html) + "\n</tbody>\n</table></div>"
    )


def _render_module_bays_table(rev: DeviceRevision) -> str:
    if not rev.module_bays:
        return ""
    rows_html: list[str] = []
    for bay in rev.module_bays:
        height_str = f"{bay.height_mm:.1f} mm" if bay.height_mm is not None else "—"
        span_str = str(bay.max_bay_span) if bay.max_bay_span is not None else "—"
        ffs = (
            ", ".join(f"<code>{_esc(ff)}</code>" for ff in bay.accepted_form_factors)
            if bay.accepted_form_factors
            else "—"
        )
        rows_html.append(
            "<tr>"
            f"<td><code>{_esc(bay.id)}</code></td>"
            f"<td>{bay.width_mm:.1f} mm</td>"
            f"<td>{_esc(height_str)}</td>"
            f"<td>{_esc(span_str)}</td>"
            f"<td>{ffs}</td>"
            f"<td>{_esc(bay.face or 'front')}</td>"
            "</tr>"
        )
    return (
        "<h3>Module Bays</h3>\n"
        '<div class="rdl-table-wrap"><table>\n'
        "<thead><tr>"
        "<th>Bay ID</th><th>Width</th><th>Height</th><th>Max Span</th>"
        "<th>Accepted Form Factors</th><th>Face</th>"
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
        caps = _format_port_capabilities(port)
        rows_html.append(
            "<tr>"
            f"<td><code>{_esc(port.port_id)}</code></td>"
            f"<td>{_esc(port.face)}</td>"
            f"<td><code>{_esc(port.physical_connector)}</code></td>"
            f"<td><code>{_esc(downcast)}</code></td>"
            f"<td>{_esc(port.role)}</td>"
            f"<td>{_esc(caps)}</td>"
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
        "<th>Role</th><th>Capabilities</th><th>dx (mm)</th><th>dy (mm)</th>"
        "<th>Exit</th><th>Label</th>"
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
        ("Schema Version", f"<code>{_esc(rev.schema_version)}</code>"),
        ("Height", f"{rev.u_height}U ({rev.u_height * 44.45:.2f} mm)"),
        ("Depth", depth_val),
        ("Weight", f"{rev.weight_kg:.1f} kg" if rev.weight_kg is not None else "—"),
        ("Airflow", _esc(rev.airflow) if rev.airflow else "—"),
        ("Release Year", str(rev.release_year) if rev.release_year else "—"),
        ("Part Numbers", part_nums_val),
        ("Export Slug", f"<code>{_esc(device.slug)}--{_esc(rev.rev_id)}</code>"),
    ]
    if rev.width_mm is not None:
        specs.append(("Chassis Width", f"{rev.width_mm:.1f} mm (sub-width)"))
    if rev.mount_kit is not None:
        kit_bits = [
            b
            for b in (
                rev.mount_kit.name,
                rev.mount_kit.style,
                f"ear: {rev.mount_kit.ear_side}" if rev.mount_kit.ear_side else None,
            )
            if b
        ]
        specs.append(("Mount Kit", _esc(" · ".join(kit_bits)) if kit_bits else "—"))
    if rev.shelf is not None:
        shelf_bits = [
            b
            for b in (
                rev.shelf.mount_style,
                f"support: {rev.shelf.support_direction}" if rev.shelf.support_direction else None,
                f"deck: {rev.shelf.deck_thickness_mm:g} mm"
                if rev.shelf.deck_thickness_mm is not None
                else None,
                f"usable: {rev.shelf.usable_width_mm:g} mm"
                if rev.shelf.usable_width_mm is not None
                else None,
                f"max {rev.shelf.max_load_kg:g} kg" if rev.shelf.max_load_kg is not None else None,
            )
            if b
        ]
        specs.append(("Rack Shelf", _esc(" · ".join(shelf_bits)) if shelf_bits else "—"))

    spec_items = "\n".join(
        f'<div class="rdl-spec-item"><dt>{label}</dt><dd>{val}</dd></div>' for label, val in specs
    )
    notes_html = f'<p class="rdl-rev-notes">{_esc(rev.notes)}</p>' if rev.notes else ""
    variants_html = _render_variant_cards(loaded, rev, docs_dir)
    bays_html = _render_drive_bays_table(rev)
    pcie_html = _render_pcie_slots_table(rev)
    module_bays_html = _render_module_bays_table(rev)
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
        f"{pcie_html}\n"
        f"{module_bays_html}\n"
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


def _render_component_catalog_markdown(catalog: ComponentCatalog) -> str:
    lines: list[str] = [
        "# Component Catalog",
        "",
        "Searchable reusable hardware component catalogs exported to `rack-design` "
        "(`catalog/*.json`) for storage drives, PCIe add-in cards, carrier modules, "
        "shelf items, and cable adapters.",
        "",
        f"**Catalog Totals:** {len(catalog.drives)} drives · {len(catalog.cards)} add-in cards · "
        f"{len(catalog.modules)} modules · {len(catalog.shelf_items)} shelf items · "
        f"{len(catalog.adapters)} cable adapters.",
        "",
        "## Storage Drives",
        "",
    ]
    if catalog.drives:
        lines.extend(
            [
                "| Slug | Name | Form Factor | Media | Interface "
                "| Speed / PCIe | Default Capacity |",
                "|---|---|---|---|---|---|---|",
            ]
        )
        for drive in catalog.drives:
            speed_bits: list[str] = []
            if drive.speed_gbps is not None:
                speed_bits.append(f"{drive.speed_gbps:g} Gbps")
            if drive.pcie_gen is not None:
                lane_txt = f" x{drive.pcie_lanes}" if drive.pcie_lanes is not None else ""
                speed_bits.append(f"Gen{drive.pcie_gen}{lane_txt}")
            speed_str = " · ".join(speed_bits) if speed_bits else "—"
            lines.append(
                f"| `{_esc_md(drive.slug)}` | {_esc_md(drive.name)} | "
                f'{_esc_md(drive.form_factor)}" | {_esc_md(drive.media)} | '
                f"{_esc_md(drive.interface)} | {_esc_md(speed_str)} | "
                f"{_esc_md(drive.default_capacity or '—')} |"
            )
    else:
        lines.append("_No storage drives registered._")

    lines.extend(["", "## PCIe Add-In Cards", ""])
    if catalog.cards:
        lines.extend(
            [
                "| Slug | Name | Height | Width | PCIe | Power | Ports |",
                "|---|---|---|---|---|---|---|",
            ]
        )
        for card in catalog.cards:
            pcie_bits: list[str] = []
            if card.pcie_gen is not None:
                pcie_bits.append(f"Gen{card.pcie_gen}")
            if card.lanes is not None:
                pcie_bits.append(f"x{card.lanes}")
            pcie_str = " ".join(pcie_bits) if pcie_bits else "—"
            power_str = f"{card.power_watts:g}W" if card.power_watts is not None else "—"
            ports_str = (
                ", ".join(
                    f"`{_esc_md(p.port_id)}` ({_esc_md(p.physical_connector)})" for p in card.ports
                )
                if card.ports
                else "—"
            )
            lines.append(
                f"| `{_esc_md(card.slug)}` | {_esc_md(card.name)} | {_esc_md(card.height)} | "
                f"{card.slot_width}-slot | {_esc_md(pcie_str)} | {_esc_md(power_str)} | "
                f"{ports_str} |"
            )
    else:
        lines.append("_No PCIe add-in cards registered._")

    lines.extend(["", "## Carrier Modules", ""])
    if catalog.modules:
        lines.extend(
            [
                "| Slug | Name | Dimensions (mm) | Bay Span | Form Factor | Ports |",
                "|---|---|---|---|---|---|",
            ]
        )
        for mod in catalog.modules:
            dims = (
                f"{mod.width_mm:g} × {mod.height_mm:g}"
                if mod.height_mm is not None
                else f"{mod.width_mm:g} wide"
            )
            ports_str = (
                ", ".join(
                    f"`{_esc_md(p.port_id)}` ({_esc_md(p.physical_connector)})" for p in mod.ports
                )
                if mod.ports
                else "—"
            )
            lines.append(
                f"| `{_esc_md(mod.slug)}` | {_esc_md(mod.name)} | {_esc_md(dims)} | "
                f"{mod.bay_span or 1} | {_esc_md(mod.form_factor or '—')} | {ports_str} |"
            )
    else:
        lines.append("_No carrier modules registered._")

    lines.extend(["", "## Shelf Items", ""])
    if catalog.shelf_items:
        lines.extend(
            [
                "| Slug | Name | Dimensions (W×H×D mm) | Weight | Ports |",
                "|---|---|---|---|---|",
            ]
        )
        for item in catalog.shelf_items:
            depth = f"×{item.depth_mm:g}" if item.depth_mm is not None else ""
            dims = f"{item.width_mm:g}×{item.height_mm:g}{depth}"
            weight = f"{item.weight_kg:g} kg" if item.weight_kg is not None else "—"
            ports_str = (
                ", ".join(
                    f"`{_esc_md(p.port_id)}` ({_esc_md(p.physical_connector)})" for p in item.ports
                )
                if item.ports
                else "—"
            )
            lines.append(
                f"| `{_esc_md(item.slug)}` | {_esc_md(item.name)} | {_esc_md(dims)} | "
                f"{_esc_md(weight)} | {ports_str} |"
            )
    else:
        lines.append("_No shelf items registered._")

    lines.extend(["", "## Cable Adapters", ""])
    if catalog.adapters:
        lines.extend(
            [
                "| Slug | Name | Conversion | Capabilities | Manufacturer |",
                "|---|---|---|---|---|",
            ]
        )
        for adapter in catalog.adapters:
            cap_bits: list[str] = []
            if adapter.max_speed_gbps is not None:
                cap_bits.append(f"{adapter.max_speed_gbps:g} Gbps")
            if adapter.max_bandwidth_gbps is not None:
                cap_bits.append(f"{adapter.max_bandwidth_gbps:g} Gbps BW")
            if adapter.max_power_watts is not None:
                cap_bits.append(f"{adapter.max_power_watts:g}W")
            caps = " · ".join(cap_bits) if cap_bits else "—"
            lines.append(
                f"| `{_esc_md(adapter.slug)}` | {_esc_md(adapter.name)} | "
                f"`{_esc_md(adapter.from_connector)}` → `{_esc_md(adapter.to_connector)}` | "
                f"{_esc_md(caps)} | {_esc_md(adapter.manufacturer or '—')} |"
            )
    else:
        lines.append("_No cable adapters registered._")

    lines.append("")
    return "\n".join(lines)


def _render_home_index_markdown(
    devices: list[LoadedDevice],
    catalog: ComponentCatalog | None = None,
) -> str:
    total_revisions = sum(len(d.revisions) for d in devices)
    catalog_total = catalog.total_items if catalog is not None else 0
    lines: list[str] = [
        "# Rack Design Library",
        "",
        "EIA-310 19-inch rack hardware device library with multi-revision specifications, "
        "exact millimeter port coordinates, drive-bay arrays, sanitized clean-room SVG faceplates, "
        "and deterministic `rack-design` export bundles.",
        "",
        f"**Catalog Summary:** {len(devices)} devices across {total_revisions} hardware revisions"
        + (f" and {catalog_total} reusable catalog components." if catalog_total else "."),
        "",
        "## Quick Links",
        "",
        "- [Device Catalog](devices/index.md) — Browse and compare multi-revision faceplates",
        "- [Component Catalog](catalog/index.md) — "
        "Reusable storage drives, PCIe cards, modules, shelf items, and cable adapters",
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
    catalog = load_catalog(library_dir)
    docs_dir.mkdir(parents=True, exist_ok=True)
    devices_docs_dir = docs_dir / "devices"
    devices_docs_dir.mkdir(parents=True, exist_ok=True)
    catalog_docs_dir = docs_dir / "catalog"
    catalog_docs_dir.mkdir(parents=True, exist_ok=True)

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
                        "schema_version": loaded.revisions[rev_id].schema_version,
                        "label": loaded.revisions[rev_id].label,
                        "u_height": loaded.revisions[rev_id].u_height,
                        "part_numbers": loaded.revisions[rev_id].part_numbers,
                        "port_count": len(loaded.revisions[rev_id].ports),
                        "drive_bay_arrays": len(loaded.revisions[rev_id].drive_bay_arrays),
                        "pcie_slots": len(loaded.revisions[rev_id].pcie_slots),
                        "module_bays": len(loaded.revisions[rev_id].module_bays),
                    }
                    for rev_id in sorted(loaded.revisions)
                ],
            }
        )

    catalog_path = devices_docs_dir / "index.md"
    catalog_path.write_text(_render_devices_index_markdown(devices), encoding="utf-8")
    generated_files.append(str(catalog_path))

    comp_catalog_page = catalog_docs_dir / "index.md"
    comp_catalog_page.write_text(_render_component_catalog_markdown(catalog), encoding="utf-8")
    generated_files.append(str(comp_catalog_page))

    comp_catalog_meta = {
        "schemaVersion": 1,
        "counts": {
            "drives": len(catalog.drives),
            "cards": len(catalog.cards),
            "modules": len(catalog.modules),
            "shelf_items": len(catalog.shelf_items),
            "adapters": len(catalog.adapters),
        },
        "drives": [d.slug for d in catalog.drives],
        "cards": [c.slug for c in catalog.cards],
        "modules": [m.slug for m in catalog.modules],
        "shelf_items": [s.slug for s in catalog.shelf_items],
        "adapters": [a.slug for a in catalog.adapters],
    }
    comp_catalog_json = catalog_docs_dir / "catalog-index.json"
    comp_catalog_json.write_text(
        json.dumps(comp_catalog_meta, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    generated_files.append(str(comp_catalog_json))

    home_path = docs_dir / "index.md"
    home_path.write_text(_render_home_index_markdown(devices, catalog), encoding="utf-8")
    generated_files.append(str(home_path))

    metadata = {
        "schemaVersion": 1,
        "deviceCount": len(devices),
        "revisionCount": sum(len(d.revisions) for d in devices),
        "catalogItemCount": catalog.total_items,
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
        "catalogItems": catalog.total_items,
        "files": generated_files,
    }
