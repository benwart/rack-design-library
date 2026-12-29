"""Deterministic Zensical documentation generator for rack-design-library."""

from __future__ import annotations

import html
import json
import re
import shutil
import tomllib
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rack_design_library.logic.extraction import render_verification_overlay
from rack_design_library.logic.faceplate_svg import (
    SVG_NS,
    render_device_depth_svg,
    render_rack_profile_svg,
    sanitize_svg,
)
from rack_design_library.logic.library import list_devices, load_catalog, resolve_contained_path
from rack_design_library.logic.port_standards import resolve_port_gender
from rack_design_library.models import (
    AddInCardSpec,
    AssetRef,
    CableAdapterCatalogSpec,
    CableCatalogSpec,
    ComponentCatalog,
    DevicePowerSpec,
    DeviceRevision,
    DriveBayArray,
    EnclosurePanelSpec,
    FaceVariants,
    LoadedDevice,
    ModuleSpec,
    PortSpec,
    RackModelSpec,
    ShelfItemCatalogSpec,
    StorageDriveSpec,
    ViewFace,
    catalog_asset_slug,
    downcast_connector,
)

_VARIANT_ORDER: tuple[tuple[str, str], ...] = (
    ("default", "Default"),
    ("with-cover", "With Cover / Bezel"),
    ("without-cover", "Without Cover / Exposed"),
)

_DEVICE_TYPE_TAGS: tuple[tuple[str, str, str], ...] = (
    ("server", "servers", "Servers"),
    ("switch", "switches", "Switches"),
    ("cloud-gateway", "cloud-gateways", "Cloud Gateways"),
    ("gateway", "gateways", "Gateways"),
    ("router", "routers", "Routers"),
    ("firewall", "firewalls", "Firewalls"),
    ("nvr", "nvrs", "NVRs"),
    ("nas", "network-storage", "Network Storage"),
    ("storage", "storage", "Storage"),
    ("pdu", "pdus", "PDUs"),
    ("ups", "ups", "UPS"),
    ("power-distribution", "power-distribution", "Power Distribution"),
    ("rps", "power-distribution", "Power Distribution"),
    ("rack-panel", "rack-panels", "Rack Panels"),
    ("ocd-panel", "rack-panels", "Rack Panels"),
    ("patch-panel", "patch-panels", "Patch Panels"),
    ("kvm", "kvms", "KVMs"),
    ("video", "video", "Video"),
    ("audio", "audio", "Audio"),
    ("lighting", "lighting", "Lighting"),
    ("pro-av", "pro-av", "Pro-AV"),
    ("av", "pro-av", "Pro-AV"),
)


def _classify_device_type(loaded: LoadedDevice) -> tuple[str, str]:
    """Deterministically classify a device into a (type_slug, display_title) pair."""
    default_rev = loaded.revisions[loaded.device.default_revision]
    tags = set(loaded.device.tags)
    if default_rev.shelf is not None or "shelf" in tags:
        return ("shelves", "Shelves")
    if "carrier-tray" in tags or "module-tray" in tags:
        return ("module-trays", "Module Trays")
    for tag, type_slug, type_title in _DEVICE_TYPE_TAGS:
        if tag in tags:
            return (type_slug, type_title)
    if default_rev.module_bays:
        return ("module-trays", "Module Trays")
    return ("other", "Other")


def _default_front_thumb_svg(loaded: LoadedDevice, *, single_line: bool = False) -> str:
    """Return a sanitized inline front-faceplate SVG thumbnail for the default revision."""
    default_rev = loaded.revisions[loaded.device.default_revision]
    default_rev_dir = loaded.root_dir / "revisions" / loaded.device.default_revision
    front_default = default_rev.variants.front.default
    if front_default is None or front_default.svg is None:
        return ""
    svg_path = resolve_contained_path(default_rev_dir, front_default.svg)
    if not svg_path.is_file():
        return ""
    svg = _prepare_inline_svg(
        svg_path,
        class_name="rdl-thumb-svg",
        aria_hidden=True,
        strip_ids=True,
    )
    if single_line:
        return svg.replace("\r", " ").replace("\n", " ")
    return svg


_SLUG_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True)
class _CatalogEntry:
    kind: str
    type_slug: str
    type_title: str
    slug: str
    asset_slug: str
    name: str
    manufacturer_slug: str
    manufacturer_name: str
    summary: str
    thumb_html: str
    item: Any


def _slugify_manufacturer(name: str) -> str:
    slug = _SLUG_NON_ALNUM_RE.sub("-", name.lower()).strip("-")
    return slug or "generic"


def _resolve_component_manufacturer(
    item: Any,
    known_mfrs: dict[str, str],
) -> tuple[str, str]:
    raw_mfr = getattr(item, "manufacturer", None)
    if isinstance(raw_mfr, str) and raw_mfr.strip():
        cleaned = raw_mfr.strip()
        for mfr_slug, mfr_name in sorted(known_mfrs.items()):
            if mfr_name.lower() == cleaned.lower():
                return (mfr_slug, mfr_name)
        slug = _slugify_manufacturer(cleaned)
        return (slug, known_mfrs.get(slug, cleaned))

    slug_val = str(getattr(item, "slug", "")).lower()
    for mfr_slug, mfr_name in sorted(known_mfrs.items()):
        if mfr_slug != "generic" and slug_val.startswith(f"{mfr_slug}-"):
            return (mfr_slug, mfr_name)

    return ("generic", known_mfrs.get("generic", "Generic"))


def _build_catalog_entries(
    catalog: ComponentCatalog | None,
    devices: list[LoadedDevice],
    catalog_dir: Path | None,
) -> list[_CatalogEntry]:
    if catalog is None or catalog.total_items == 0:
        return []

    known_mfrs: dict[str, str] = {}
    for loaded in devices:
        known_mfrs.setdefault(loaded.device.manufacturer_slug, loaded.device.manufacturer)
    known_mfrs.setdefault("generic", "Generic")

    entries: list[_CatalogEntry] = []

    for rack in catalog.racks:
        mfr_slug, mfr_name = _resolve_component_manufacturer(rack, known_mfrs)
        profile_svg = render_rack_profile_svg(rack).replace("\r", " ").replace("\n", " ")
        thumb = f'<span class="rdl-rack-thumb" aria-hidden="true">{profile_svg}</span>'
        summary = (
            f"{rack.u_height}U · {rack.width_mm} × {_format_depth_mm(rack.depth_mm)} · "
            f"{_format_rack_enclosure(rack)}"
        )
        entries.append(
            _CatalogEntry(
                kind="racks",
                type_slug="racks-cabinets",
                type_title="Racks & Cabinets",
                slug=rack.slug,
                asset_slug=catalog_asset_slug(rack.slug),
                name=rack.name,
                manufacturer_slug=mfr_slug,
                manufacturer_name=mfr_name,
                summary=summary,
                thumb_html=thumb,
                item=rack,
            )
        )

    for drive in catalog.drives:
        mfr_slug, mfr_name = _resolve_component_manufacturer(drive, known_mfrs)
        cap = f" · {drive.default_capacity}" if drive.default_capacity else ""
        summary = f'{drive.form_factor}" {drive.media} ({drive.interface}){cap}'
        entries.append(
            _CatalogEntry(
                kind="drives",
                type_slug="storage-drives",
                type_title="Storage Drives",
                slug=drive.slug,
                asset_slug=catalog_asset_slug(drive.slug),
                name=drive.name,
                manufacturer_slug=mfr_slug,
                manufacturer_name=mfr_name,
                summary=summary,
                thumb_html="—",
                item=drive,
            )
        )

    for card in catalog.cards:
        mfr_slug, mfr_name = _resolve_component_manufacturer(card, known_mfrs)
        if card.form_factor == "m.2":
            bits = ["M.2 2280"]
        elif card.form_factor == "mini-pcie":
            bits = ["Mini PCIe"]
        else:
            bits = [card.height or "pcie", f"{card.slot_width}-slot"]
        if card.pcie_gen is not None:
            lane_txt = f" x{card.lanes}" if card.lanes is not None else ""
            bits.append(f"PCIe Gen{card.pcie_gen}{lane_txt}")
        if card.power_watts is not None:
            bits.append(f"{card.power_watts:g}W")
        entries.append(
            _CatalogEntry(
                kind="cards",
                type_slug="pcie-add-in-cards",
                type_title="PCIe Add-In Cards",
                slug=card.slug,
                asset_slug=catalog_asset_slug(card.slug),
                name=card.name,
                manufacturer_slug=mfr_slug,
                manufacturer_name=mfr_name,
                summary=" · ".join(bits),
                thumb_html=_component_thumb_cell(catalog_dir, card.rear_svg or card.front_svg),
                item=card,
            )
        )

    for mod in catalog.modules:
        mfr_slug, mfr_name = _resolve_component_manufacturer(mod, known_mfrs)
        dims = (
            f"{mod.width_mm:g} × {mod.height_mm:g} mm"
            if mod.height_mm is not None
            else f"{mod.width_mm:g} mm wide"
        )
        bits = [dims, f"span {mod.bay_span or 1}"]
        if mod.form_factor:
            bits.append(mod.form_factor)
        entries.append(
            _CatalogEntry(
                kind="modules",
                type_slug="carrier-modules",
                type_title="Carrier Modules",
                slug=mod.slug,
                asset_slug=catalog_asset_slug(mod.slug),
                name=mod.name,
                manufacturer_slug=mfr_slug,
                manufacturer_name=mfr_name,
                summary=" · ".join(bits),
                thumb_html=_component_thumb_cell(catalog_dir, mod.front_svg or mod.rear_svg),
                item=mod,
            )
        )

    for shelf_item in catalog.shelf_items:
        mfr_slug, mfr_name = _resolve_component_manufacturer(shelf_item, known_mfrs)
        depth = f"×{shelf_item.depth_mm:g}" if shelf_item.depth_mm is not None else ""
        bits = [f"{shelf_item.width_mm:g}×{shelf_item.height_mm:g}{depth} mm"]
        if shelf_item.weight_kg is not None:
            bits.append(f"{shelf_item.weight_kg:g} kg")
        entries.append(
            _CatalogEntry(
                kind="shelf-items",
                type_slug="shelf-items",
                type_title="Shelf Items",
                slug=shelf_item.slug,
                asset_slug=catalog_asset_slug(shelf_item.slug),
                name=shelf_item.name,
                manufacturer_slug=mfr_slug,
                manufacturer_name=mfr_name,
                summary=" · ".join(bits),
                thumb_html=_component_thumb_cell(
                    catalog_dir, shelf_item.front_svg or shelf_item.rear_svg
                ),
                item=shelf_item,
            )
        )

    for adapter in catalog.adapters:
        mfr_slug, mfr_name = _resolve_component_manufacturer(adapter, known_mfrs)
        summary = f"{adapter.from_connector} → {adapter.to_connector}"
        entries.append(
            _CatalogEntry(
                kind="adapters",
                type_slug="cable-adapters",
                type_title="Cable Adapters",
                slug=adapter.slug,
                asset_slug=catalog_asset_slug(adapter.slug),
                name=adapter.name,
                manufacturer_slug=mfr_slug,
                manufacturer_name=mfr_name,
                summary=summary,
                thumb_html="—",
                item=adapter,
            )
        )

    for cable in catalog.cables:
        mfr_slug, mfr_name = _resolve_component_manufacturer(cable, known_mfrs)
        summary = (
            f"{cable.type} · {cable.length_m:g} m · {cable.from_connector} ↔ {cable.to_connector}"
        )
        entries.append(
            _CatalogEntry(
                kind="cables",
                type_slug="specialty-cables",
                type_title="Specialty Cables",
                slug=cable.slug,
                asset_slug=catalog_asset_slug(cable.slug),
                name=cable.name,
                manufacturer_slug=mfr_slug,
                manufacturer_name=mfr_name,
                summary=summary,
                thumb_html="—",
                item=cable,
            )
        )

    return entries


def _group_all_by_manufacturer(
    devices: list[LoadedDevice],
    entries: list[_CatalogEntry],
) -> list[tuple[str, str, list[LoadedDevice], list[_CatalogEntry]]]:
    dev_grouped: dict[str, list[LoadedDevice]] = {}
    comp_grouped: dict[str, list[_CatalogEntry]] = {}
    names: dict[str, str] = {}

    for loaded in devices:
        slug = loaded.device.manufacturer_slug
        dev_grouped.setdefault(slug, []).append(loaded)
        names.setdefault(slug, loaded.device.manufacturer)

    for entry in entries:
        slug = entry.manufacturer_slug
        comp_grouped.setdefault(slug, []).append(entry)
        names.setdefault(slug, entry.manufacturer_name)

    return [
        (slug, names[slug], dev_grouped.get(slug, []), comp_grouped.get(slug, []))
        for slug in sorted(names)
    ]


def _group_all_by_type(
    devices: list[LoadedDevice],
    entries: list[_CatalogEntry],
) -> list[tuple[str, str, list[LoadedDevice], list[_CatalogEntry]]]:
    dev_grouped: dict[str, list[LoadedDevice]] = {}
    comp_grouped: dict[str, list[_CatalogEntry]] = {}
    titles: dict[str, str] = {}

    for loaded in devices:
        type_slug, type_title = _classify_device_type(loaded)
        dev_grouped.setdefault(type_slug, []).append(loaded)
        titles.setdefault(type_slug, type_title)

    for entry in entries:
        comp_grouped.setdefault(entry.type_slug, []).append(entry)
        titles.setdefault(entry.type_slug, entry.type_title)

    return [
        (slug, titles[slug], dev_grouped.get(slug, []), comp_grouped.get(slug, []))
        for slug in sorted(titles)
    ]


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


def _format_depth_mm(depth_mm: float | None, *, include_inches: bool = True) -> str:
    if depth_mm is None:
        return "—"
    if include_inches:
        return f"{depth_mm:g} mm ({depth_mm / 25.4:.1f} in)"
    return f"{depth_mm:g} mm"


def _format_device_depths(loaded: LoadedDevice) -> str:
    depths = sorted({r.depth_mm for r in loaded.revisions.values() if r.depth_mm is not None})
    if not depths:
        return "—"
    return ", ".join(_format_depth_mm(d) for d in depths)


def _format_form_factor_label(form_factor: str) -> str:
    if form_factor == "m.2":
        return "M.2"
    return f'{form_factor}"'


def _format_drive_bay_form_factor(arr: DriveBayArray) -> str:
    if arr.accepted_form_factors:
        return " / ".join(_format_form_factor_label(ff) for ff in arr.accepted_form_factors)
    return _format_form_factor_label(arr.form_factor)


def _format_power_summary(pwr: DevicePowerSpec | None) -> str:
    if pwr is None:
        return ""
    pwr_bits: list[str] = []
    if pwr.ups_capacity_va is not None:
        pwr_bits.append(f"{pwr.ups_capacity_va:g} VA")
    if pwr.max_power_watts is not None:
        pwr_bits.append(f"{pwr.max_power_watts:g}W max")
    if pwr.poe_budget_watts is not None:
        pwr_bits.append(f"{pwr.poe_budget_watts:g}W PoE")
    if pwr.nominal_voltage_v is not None and pwr.max_input_amps is not None:
        pwr_bits.append(f"{pwr.nominal_voltage_v:g}V / {pwr.max_input_amps:g}A")
    elif pwr.nominal_voltage_v is not None:
        pwr_bits.append(f"{pwr.nominal_voltage_v:g}V")
    elif pwr.max_input_amps is not None:
        pwr_bits.append(f"{pwr.max_input_amps:g}A max")
    if pwr.ups_battery_wh is not None:
        pwr_bits.append(f"{pwr.ups_battery_wh:g} Wh battery")
    if pwr.ups_runtime_full_load_min is not None or pwr.ups_runtime_half_load_min is not None:
        rt_parts: list[str] = []
        if pwr.ups_runtime_full_load_min is not None:
            rt_parts.append(f"{pwr.ups_runtime_full_load_min:g}m full")
        if pwr.ups_runtime_half_load_min is not None:
            rt_parts.append(f"{pwr.ups_runtime_half_load_min:g}m half")
        pwr_bits.append(f"runtime {' / '.join(rt_parts)}")
    if pwr.psu_count is not None:
        psu_desc = f"{pwr.psu_count}x PSU"
        flags = [
            f
            for f, enabled in (
                ("redundant", pwr.psu_redundant),
                ("hot-swap", pwr.psu_hot_swap),
            )
            if enabled
        ]
        if flags:
            psu_desc += f" ({', '.join(flags)})"
        pwr_bits.append(psu_desc)
    if pwr.ups_battery_backup:
        pwr_bits.append("UPS battery backup")
    if pwr.heat_dissipation_btu_hr is not None:
        pwr_bits.append(f"{pwr.heat_dissipation_btu_hr:g} BTU/hr")
    return " · ".join(pwr_bits)


def _revision_summary_text(rev: DeviceRevision) -> str:
    if rev.u_height == 0 and rev.width_mm is not None and rev.height_mm is not None:
        parts: list[str] = [f"0U vertical ({rev.width_mm:g}×{rev.height_mm:g} mm)"]
    else:
        parts = [f"{rev.u_height}U"]
    if rev.depth_mm is not None:
        parts.append(_format_depth_mm(rev.depth_mm))
    if rev.u_height > 0 and rev.width_mm is not None:
        parts.append(f"{rev.width_mm:.1f} mm wide")
    if rev.shelf is not None:
        parts.append(f"{rev.shelf.mount_style or 'rack'} shelf")
    if rev.drive_bay_arrays:
        bay_desc = ", ".join(
            f"{arr.count}x{_format_drive_bay_form_factor(arr)} {arr.face}"
            for arr in rev.drive_bay_arrays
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
    default_thumb = _default_front_thumb_svg(loaded)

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

    if rev.depth_mm is not None:
        depth_svg = render_device_depth_svg(device, rev)
        depth_badge = "full-depth" if rev.is_full_depth else "half-depth"
        cards.append(
            '<div class="rdl-variant-card" data-face="side" data-variant="depth-profile">\n'
            '<div class="rdl-variant-header">'
            '<span class="rdl-variant-title">Side Profile — Depth</span>'
            f'<span class="rdl-badge">{_esc(depth_badge)}</span>'
            "</div>\n"
            '<div class="rdl-variant-body">\n'
            f'<figure class="rdl-figure">'
            f'<div class="rdl-svg-frame">{depth_svg}</div>'
            f"<figcaption>Side-profile depth preview: "
            f"{_esc(_format_depth_mm(rev.depth_mm))}</figcaption>"
            f"</figure>\n"
            "</div>\n</div>"
        )

    return '<div class="rdl-variants-grid">\n' + "\n".join(cards) + "\n</div>"


def _format_port_capabilities(port: PortSpec) -> str:
    bits: list[str] = []
    resolved_gender = resolve_port_gender(
        port.physical_connector,
        gender=port.gender,
        direction=port.direction,
        category=port.category,
        signal_level=port.signal_level,
        av_protocol=port.av_protocol,
    )
    if resolved_gender is not None:
        bits.append(resolved_gender)
    if port.direction is not None:
        bits.append(port.direction)
    if port.max_speed_gbps is not None:
        bits.append(f"{port.max_speed_gbps:g} Gbps")
    if port.max_bandwidth_gbps is not None:
        bits.append(f"{port.max_bandwidth_gbps:g} Gbps BW")
    if port.poe_watts is not None:
        bits.append(f"PoE {port.poe_watts:g}W")
    if port.max_power_watts is not None:
        bits.append(f"{port.max_power_watts:g}W")
    if port.outlet_bank is not None:
        bits.append(f"bank: {port.outlet_bank}")
    if port.switched:
        bits.append("switched")
    if port.battery_backed:
        bits.append("battery-backed")
    if port.surge_protected:
        bits.append("surge-protected")
    if port.sdi_standard is not None:
        bits.append(port.sdi_standard.upper())
    if port.impedance_ohms is not None:
        bits.append(f"{port.impedance_ohms:g}Ω")
    if port.signal_level is not None:
        bits.append(port.signal_level)
    if port.balanced is True:
        bits.append("balanced")
    elif port.balanced is False:
        bits.append("unbalanced")
    if port.phantom_power_48v:
        bits.append("+48V")
    if port.av_protocol is not None:
        bits.append(port.av_protocol)
    if port.dmx_universe is not None:
        bits.append(f"DMX U{port.dmx_universe}")
    if port.supported_cables:
        bits.append(", ".join(port.supported_cables))
    return " · ".join(bits) if bits else "—"


def _compatible_drives_for_arrays(
    arrays: list[DriveBayArray], catalog: ComponentCatalog | None
) -> list[StorageDriveSpec]:
    if catalog is None or not arrays:
        return []
    matched: list[StorageDriveSpec] = []
    for drive in catalog.drives:
        for arr in arrays:
            accepted = set(arr.accepted_form_factors or (arr.form_factor,))
            if drive.form_factor not in accepted:
                continue
            if arr.supported_interfaces and drive.interface not in arr.supported_interfaces:
                continue
            matched.append(drive)
            break
    return matched


def _compatible_drives_for_revision(
    rev: DeviceRevision, catalog: ComponentCatalog | None
) -> list[StorageDriveSpec]:
    return _compatible_drives_for_arrays(rev.drive_bay_arrays, catalog)


def _compatible_cards_for_revision(
    rev: DeviceRevision, catalog: ComponentCatalog | None
) -> list[AddInCardSpec]:
    if catalog is None or not rev.pcie_slots:
        return []
    matched: list[AddInCardSpec] = []
    for card in catalog.cards:
        for slot in rev.pcie_slots:
            if slot.form_factor != card.form_factor:
                continue
            if card.form_factor in ("m.2", "mini-pcie"):
                matched.append(card)
                break
            height_ok = slot.height == card.height or (
                slot.height == "full-height" and card.height == "low-profile"
            )
            width_ok = (slot.max_slot_width or 1) >= (card.slot_width or 1)
            if height_ok and width_ok:
                matched.append(card)
                break
    return matched


def _compatible_modules_for_revision(
    rev: DeviceRevision, catalog: ComponentCatalog | None
) -> list[ModuleSpec]:
    if catalog is None or not rev.module_bays:
        return []
    matched: list[ModuleSpec] = []
    for mod in catalog.modules:
        for bay in rev.module_bays:
            if bay.accepted_form_factors:
                if mod.form_factor and mod.form_factor in bay.accepted_form_factors:
                    matched.append(mod)
                    break
            elif bay.width_mm >= mod.width_mm:
                matched.append(mod)
                break
    return matched


def _render_compat_links_html(
    heading: str,
    links: list[tuple[str, str]],
) -> str:
    if not links:
        return ""
    items = "".join(f'<li><a href="{_esc(href)}">{_esc(label)}</a></li>' for label, href in links)
    return (
        f'<div class="rdl-compat-block">'
        f"<p><strong>{_esc(heading)}:</strong></p>"
        f'<ul class="rdl-compat-list">{items}</ul>'
        f"</div>"
    )


def _render_drive_bays_arrays_table(
    arrays: list[DriveBayArray],
    catalog: ComponentCatalog | None = None,
    *,
    drive_link_prefix: str = "../components/drives",
) -> str:
    if not arrays:
        return ""
    rows_html: list[str] = []
    for arr in arrays:
        grid = f"{arr.rows}×{arr.cols}" if arr.rows and arr.cols else "—"
        ifaces = ", ".join(arr.supported_interfaces) if arr.supported_interfaces else "—"
        hot_swap_str = "Yes" if arr.hot_swap is True else ("No" if arr.hot_swap is False else "—")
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
            f"<td>{_esc(_format_drive_bay_form_factor(arr))}</td>"
            f"<td>{arr.count}</td>"
            f"<td>{_esc(grid)}</td>"
            f"<td>{_esc(arr.orientation)}</td>"
            f"<td>{_esc(hot_swap_str)}</td>"
            f"<td>{_esc(arr.media or '—')}</td>"
            f"<td>{_esc(ifaces)}</td>"
            f"<td>{_esc(speed_str)}</td>"
            f"<td>{_esc(bbox_str)}</td>"
            "</tr>"
        )
    compat = _render_compat_links_html(
        "Compatible Catalog Drives",
        [
            (d.name, f"{drive_link_prefix}/{catalog_asset_slug(d.slug)}.md")
            for d in _compatible_drives_for_arrays(arrays, catalog)
        ],
    )
    return (
        "<h3>Drive Bay Arrays</h3>\n"
        '<div class="rdl-table-wrap"><table>\n'
        "<thead><tr>"
        "<th>Array ID</th><th>Face</th><th>Form Factor</th><th>Count</th>"
        "<th>Grid</th><th>Orientation</th><th>Hot-Swap</th><th>Media</th>"
        "<th>Interfaces</th><th>Speed / PCIe</th><th>Bounding Box (mm)</th>"
        "</tr></thead>\n"
        "<tbody>\n"
        + "\n".join(rows_html)
        + "\n</tbody>\n</table></div>"
        + (f"\n{compat}" if compat else "")
    )


def _render_drive_bays_table(rev: DeviceRevision, catalog: ComponentCatalog | None = None) -> str:
    return _render_drive_bays_arrays_table(rev.drive_bay_arrays, catalog)


def _render_pcie_slots_table(rev: DeviceRevision, catalog: ComponentCatalog | None = None) -> str:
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
        if slot.form_factor == "m.2":
            slot_height_label = "M.2 2280"
        elif slot.form_factor == "mini-pcie":
            slot_height_label = "Mini PCIe"
        else:
            slot_height_label = slot.height or "—"
        rows_html.append(
            "<tr>"
            f"<td><code>{_esc(slot.id)}</code></td>"
            f"<td>{_esc(slot_height_label)}</td>"
            f"<td>{_esc(orient)}</td>"
            f"<td>{_esc(width)}</td>"
            f"<td>{_esc(lanes)}</td>"
            f"<td>{_esc(gen)}</td>"
            f"<td>{_esc(power)}</td>"
            f"<td>{_esc(face)}</td>"
            f"<td>{_esc(pos)}</td>"
            "</tr>"
        )
    compat = _render_compat_links_html(
        "Compatible Catalog Add-In Cards",
        [
            (c.name, f"../components/cards/{catalog_asset_slug(c.slug)}.md")
            for c in _compatible_cards_for_revision(rev, catalog)
        ],
    )
    return (
        "<h3>PCIe Expansion Slots</h3>\n"
        '<div class="rdl-table-wrap"><table>\n'
        "<thead><tr>"
        "<th>Slot ID</th><th>Height</th><th>Orientation</th><th>Max Width</th>"
        "<th>Lanes</th><th>Gen</th><th>Max Power</th><th>Face</th><th>dx, dy (mm)</th>"
        "</tr></thead>\n"
        "<tbody>\n"
        + "\n".join(rows_html)
        + "\n</tbody>\n</table></div>"
        + (f"\n{compat}" if compat else "")
    )


def _render_module_bays_table(rev: DeviceRevision, catalog: ComponentCatalog | None = None) -> str:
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
        kind_str = bay.bay_kind or "—"
        hot_swap_str = (
            "Yes" if bay.hot_swappable is True else ("No" if bay.hot_swappable is False else "—")
        )
        rows_html.append(
            "<tr>"
            f"<td><code>{_esc(bay.id)}</code></td>"
            f"<td>{bay.width_mm:.1f} mm</td>"
            f"<td>{_esc(height_str)}</td>"
            f"<td>{_esc(span_str)}</td>"
            f"<td>{ffs}</td>"
            f"<td>{_esc(bay.face or 'front')}</td>"
            f"<td>{_esc(kind_str)}</td>"
            f"<td>{_esc(hot_swap_str)}</td>"
            "</tr>"
        )
    compat = _render_compat_links_html(
        "Compatible Catalog Modules",
        [
            (m.name, f"../components/modules/{catalog_asset_slug(m.slug)}.md")
            for m in _compatible_modules_for_revision(rev, catalog)
        ],
    )
    return (
        "<h3>Module Bays</h3>\n"
        '<div class="rdl-table-wrap"><table>\n'
        "<thead><tr>"
        "<th>Bay ID</th><th>Width</th><th>Height</th><th>Max Span</th>"
        "<th>Accepted Form Factors</th><th>Face</th><th>Kind</th><th>Hot-Swap</th>"
        "</tr></thead>\n"
        "<tbody>\n"
        + "\n".join(rows_html)
        + "\n</tbody>\n</table></div>"
        + (f"\n{compat}" if compat else "")
    )


def _render_ports_list_table(ports: list[PortSpec], *, heading: str = "Ports") -> str:
    if not ports:
        return ""
    rows_html: list[str] = []
    for port in ports:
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
        f"<h3>{_esc(heading)}</h3>\n"
        '<div class="rdl-table-wrap"><table>\n'
        "<thead><tr>"
        "<th>Port ID</th><th>Face</th><th>Connector</th><th>rack-design</th>"
        "<th>Role</th><th>Capabilities</th><th>dx (mm)</th><th>dy (mm)</th>"
        "<th>Exit</th><th>Label</th>"
        "</tr></thead>\n"
        "<tbody>\n" + "\n".join(rows_html) + "\n</tbody>\n</table></div>"
    )


def _render_ports_table(rev: DeviceRevision) -> str:
    return _render_ports_list_table(rev.ports)


def _render_revision_panel(
    loaded: LoadedDevice,
    rev: DeviceRevision,
    docs_dir: Path,
    *,
    catalog: ComponentCatalog | None = None,
) -> str:
    device = loaded.device
    is_default = rev.rev_id == device.default_revision
    default_badge = (
        ' <span class="rdl-badge rdl-badge--default">Default Revision</span>' if is_default else ""
    )
    depth_val = (
        f"{_format_depth_mm(rev.depth_mm)} · {'Full depth' if rev.is_full_depth else 'Half depth'}"
        if rev.depth_mm is not None
        else ("Full depth" if rev.is_full_depth else "Half depth")
    )
    part_nums_val = (
        ", ".join(f"<code>{_esc(pn)}</code>" for pn in rev.part_numbers)
        if rev.part_numbers
        else "—"
    )

    height_val = (
        f"0U vertical ({rev.height_mm:g} mm × {rev.width_mm:g} mm)"
        if rev.u_height == 0 and rev.height_mm is not None and rev.width_mm is not None
        else f"{rev.u_height}U ({rev.u_height * 44.45:.2f} mm)"
    )

    specs: list[tuple[str, str]] = [
        ("Revision ID", f"<code>{_esc(rev.rev_id)}</code>"),
        ("Schema Version", f"<code>{_esc(rev.schema_version)}</code>"),
        ("Height", _esc(height_val)),
        ("Depth", depth_val),
        ("Weight", f"{rev.weight_kg:.1f} kg" if rev.weight_kg is not None else "—"),
        ("Airflow", _esc(rev.airflow) if rev.airflow else "—"),
        ("Release Year", str(rev.release_year) if rev.release_year else "—"),
        ("Part Numbers", part_nums_val),
        ("Export Slug", f"<code>{_esc(device.slug)}--{_esc(rev.rev_id)}</code>"),
    ]
    if rev.u_height > 0 and rev.width_mm is not None:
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
    if rev.power is not None:
        pwr_summary = _format_power_summary(rev.power)
        if pwr_summary:
            specs.append(("Power", _esc(pwr_summary)))

    spec_items = "\n".join(
        f'<div class="rdl-spec-item"><dt>{label}</dt><dd>{val}</dd></div>' for label, val in specs
    )
    notes_html = f'<p class="rdl-rev-notes">{_esc(rev.notes)}</p>' if rev.notes else ""
    variants_html = _render_variant_cards(loaded, rev, docs_dir)
    bays_html = _render_drive_bays_table(rev, catalog)
    pcie_html = _render_pcie_slots_table(rev, catalog)
    module_bays_html = _render_module_bays_table(rev, catalog)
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


def _render_device_markdown(
    loaded: LoadedDevice,
    docs_dir: Path,
    *,
    catalog: ComponentCatalog | None = None,
) -> str:
    device = loaded.device
    lines: list[str] = [
        f"# {_esc(device.manufacturer)} {_esc(device.model)}",
        "",
        '<p class="rdl-back-nav">'
        '<a class="rdl-back-link" href="../index.md" data-rdl-back-link>'
        "← Back to Device Catalog</a></p>",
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
        lines.append(
            _render_revision_panel(
                loaded,
                loaded.revisions[rev_id],
                docs_dir,
                catalog=catalog,
            )
        )
    lines.append("</div>")
    lines.append("")

    return "\n".join(lines)


def _render_devices_index_markdown(
    devices: list[LoadedDevice],
    entries: list[_CatalogEntry] | None = None,
) -> str:
    comp_entries = entries or []
    mfr_groups = _group_all_by_manufacturer(devices, comp_entries)
    type_groups = _group_all_by_type(devices, comp_entries)

    mfr_pills = "\n".join(
        f"- [{_esc_md(mfr_name)} ({len(devs) + len(comps)})](manufacturers/{mfr_slug}.md)"
        for mfr_slug, mfr_name, devs, comps in mfr_groups
    )
    type_pills = "\n".join(
        f"- [{_esc_md(type_title)} ({len(devs) + len(comps)})](types/{type_slug}.md)"
        for type_slug, type_title, devs, comps in type_groups
    )

    lines: list[str] = [
        "# Device Catalog",
        "",
        "Searchable catalog of EIA-310 19-inch rack hardware, enclosures, modules, "
        "shelf items, add-in cards, drives, adapters, and cables with multi-revision specs, "
        "port coordinates, drive-bay grids, and clean-room SVG faceplates.",
        "",
        '<div class="rdl-catalog-grid" markdown="1">',
        '<div class="rdl-catalog-card" markdown="1">',
        '<div class="rdl-catalog-card-header" markdown="1">',
        f"**Browse by Manufacturer** ({len(mfr_groups)})",
        "",
        "[All Manufacturers](manufacturers/index.md)",
        "</div>",
        "",
        "Jump straight to rack devices and components grouped by vendor.",
        "",
        '<div class="rdl-pill-list" markdown="1">',
        "",
        mfr_pills,
        "",
        "</div>",
        "</div>",
        '<div class="rdl-catalog-card" markdown="1">',
        '<div class="rdl-catalog-card-header" markdown="1">',
        f"**Browse by Device Type** ({len(type_groups)})",
        "",
        "[All Device Types](types/index.md)",
        "</div>",
        "",
        "Filter rack hardware, enclosures, modules, and accessories by role and form factor.",
        "",
        '<div class="rdl-pill-list" markdown="1">',
        "",
        type_pills,
        "",
        "</div>",
        "</div>",
        "</div>",
        "",
    ]
    return "\n".join(lines)


def _render_manufacturers_index_markdown(
    devices: list[LoadedDevice],
    entries: list[_CatalogEntry] | None = None,
) -> str:
    mfr_groups = _group_all_by_manufacturer(devices, entries or [])
    lines: list[str] = [
        "# Manufacturers",
        "",
        "[← Device Catalog](../index.md) · [Browse by Device Type](../types/index.md)",
        "",
        "Browse rack hardware and components organized by manufacturer.",
        "",
        "| Manufacturer | Devices | Components | Revisions | Device Types |",
        "|---|---|---|---|---|",
    ]
    for mfr_slug, mfr_name, devs, comps in mfr_groups:
        rev_count = sum(len(d.revisions) for d in devs)
        type_pairs: set[tuple[str, str]] = {_classify_device_type(d) for d in devs}
        for comp in comps:
            type_pairs.add((comp.type_slug, comp.type_title))
        type_links = ", ".join(
            f"[{_esc_md(title)}](../types/{slug}.md)" for slug, title in sorted(type_pairs)
        )
        lines.append(
            f"| [{_esc_md(mfr_name)}]({mfr_slug}.md) | {len(devs)} | {len(comps)} | "
            f"{rev_count if devs else '—'} | {type_links} |"
        )
    lines.append("")
    return "\n".join(lines)


def _render_thumb_cell(loaded: LoadedDevice) -> str:
    thumb_svg = _default_front_thumb_svg(loaded, single_line=True)
    if not thumb_svg:
        return "—"
    return f'<span class="rdl-catalog-thumb" aria-hidden="true">{thumb_svg}</span>'


def _render_manufacturer_page_markdown(
    mfr_name: str,
    devices: list[LoadedDevice],
    entries: list[_CatalogEntry] | None = None,
) -> str:
    comp_entries = entries or []
    rev_total = sum(len(d.revisions) for d in devices)
    summary_parts: list[str] = []
    if devices:
        summary_parts.append(f"{len(devices)} device(s) across {rev_total} hardware revision(s)")
    if comp_entries:
        summary_parts.append(f"{len(comp_entries)} component(s)")
    summary_line = (" and ".join(summary_parts) + ".") if summary_parts else "0 items."

    lines: list[str] = [
        f"# {_esc(mfr_name)}",
        "",
        "[← All Manufacturers](index.md) · [Device Catalog](../index.md)",
        "",
        summary_line,
        "",
    ]

    if devices:
        if comp_entries:
            lines.extend(["## Rack Devices", ""])
        lines.extend(
            [
                "| Preview | Model | Type | Height | Depth | Revisions | Summary |",
                "|---|---|---|---|---|---|---|",
            ]
        )
        for loaded in devices:
            dev = loaded.device
            type_slug, type_title = _classify_device_type(loaded)
            rel_link = f"../{dev.manufacturer_slug}/{dev.slug}.md"
            heights = ", ".join(sorted({f"{r.u_height}U" for r in loaded.revisions.values()}))
            depths = _format_device_depths(loaded)
            rev_count = len(loaded.revisions)
            rev_label = "revision" if rev_count == 1 else "revisions"
            thumb_cell = _render_thumb_cell(loaded)
            summary_txt = _esc_md(dev.summary) if dev.summary else "—"
            lines.append(
                f"| {thumb_cell} | [{_esc_md(dev.model)}]({rel_link}) | "
                f"[{_esc_md(type_title)}](../types/{type_slug}.md) | "
                f"{heights} | {_esc_md(depths)} | {rev_count} {rev_label} | {summary_txt} |"
            )
        lines.append("")

    if comp_entries:
        if devices:
            lines.extend(["## Components & Accessories", ""])
        lines.extend(
            [
                "| Preview | Name | Type | Slug | Summary |",
                "|---|---|---|---|---|",
            ]
        )
        for entry in comp_entries:
            rel_link = f"../components/{entry.kind}/{entry.asset_slug}.md"
            lines.append(
                f"| {entry.thumb_html} | [{_esc_md(entry.name)}]({rel_link}) | "
                f"[{_esc_md(entry.type_title)}](../types/{entry.type_slug}.md) | "
                f"[`{_esc_md(entry.slug)}`]({rel_link}) | {_esc_md(entry.summary)} |"
            )
        lines.append("")

    return "\n".join(lines)


def _render_types_index_markdown(
    devices: list[LoadedDevice],
    entries: list[_CatalogEntry] | None = None,
) -> str:
    type_groups = _group_all_by_type(devices, entries or [])
    lines: list[str] = [
        "# Device Types",
        "",
        "[← Device Catalog](../index.md) · [Browse by Manufacturer](../manufacturers/index.md)",
        "",
        "Browse rack hardware, enclosures, modules, and accessories organized by device type.",
        "",
        "| Device Type | Items | Revisions | Manufacturers |",
        "|---|---|---|---|",
    ]
    for type_slug, type_title, devs, comps in type_groups:
        rev_count = sum(len(d.revisions) for d in devs)
        mfr_pairs: set[tuple[str, str]] = {
            (d.device.manufacturer_slug, d.device.manufacturer) for d in devs
        }
        for comp in comps:
            mfr_pairs.add((comp.manufacturer_slug, comp.manufacturer_name))
        mfr_links = ", ".join(
            f"[{_esc_md(name)}](../manufacturers/{slug}.md)" for slug, name in sorted(mfr_pairs)
        )
        lines.append(
            f"| [{_esc_md(type_title)}]({type_slug}.md) | {len(devs) + len(comps)} | "
            f"{rev_count if devs else '—'} | {mfr_links} |"
        )
    lines.append("")
    return "\n".join(lines)


def _render_type_page_markdown(
    type_title: str,
    devices: list[LoadedDevice],
) -> str:
    rev_total = sum(len(d.revisions) for d in devices)
    lines: list[str] = [
        f"# {_esc(type_title)}",
        "",
        "[← All Device Types](index.md) · [Device Catalog](../index.md)",
        "",
        f"{len(devices)} device(s) across {rev_total} hardware revision(s).",
        "",
        "| Preview | Manufacturer | Model | Height | Depth | Revisions | Summary |",
        "|---|---|---|---|---|---|---|",
    ]
    for loaded in devices:
        dev = loaded.device
        rel_link = f"../{dev.manufacturer_slug}/{dev.slug}.md"
        heights = ", ".join(sorted({f"{r.u_height}U" for r in loaded.revisions.values()}))
        depths = _format_device_depths(loaded)
        rev_count = len(loaded.revisions)
        rev_label = "revision" if rev_count == 1 else "revisions"
        thumb_cell = _render_thumb_cell(loaded)
        summary_txt = _esc_md(dev.summary) if dev.summary else "—"
        lines.append(
            f"| {thumb_cell} | "
            f"[{_esc_md(dev.manufacturer)}](../manufacturers/{dev.manufacturer_slug}.md) | "
            f"[{_esc_md(dev.model)}]({rel_link}) | "
            f"{heights} | {_esc_md(depths)} | {rev_count} {rev_label} | {summary_txt} |"
        )
    lines.append("")
    return "\n".join(lines)


def _format_panel_summary(label: str, panel: EnclosurePanelSpec | None) -> str | None:
    if panel is None:
        return None
    bits = [f"{label}: {panel.material}"]
    if panel.lockable:
        bits.append("lockable")
    if panel.hinge_side:
        bits.append(f"{panel.hinge_side} hinge")
    if panel.fans is not None:
        dia = f"{panel.fans.diameter_mm:g}mm" if panel.fans.diameter_mm else ""
        airflow = f" {panel.fans.airflow}" if panel.fans.airflow else ""
        bits.append(f"{panel.fans.count}x{dia}{airflow} fans".strip())
    return " (".join([bits[0], ", ".join(bits[1:])]) + ")" if len(bits) > 1 else bits[0]


def _format_rack_enclosure(rack: RackModelSpec) -> str:
    enc = rack.enclosure
    parts = [
        _format_panel_summary("Front", enc.front_door),
        _format_panel_summary("Rear", enc.rear_door),
        _format_panel_summary("Left", enc.left_panel),
        _format_panel_summary("Right", enc.right_panel),
        _format_panel_summary("Top", enc.top_panel),
    ]
    active = [p for p in parts if p is not None]
    return "; ".join(active) if active else "Open frame"


def _component_thumb_cell(
    catalog_dir: Path | None,
    svg_rel: str | None,
) -> str:
    if catalog_dir is None or svg_rel is None:
        return "—"
    svg_path = resolve_contained_path(catalog_dir, svg_rel, reject_symlinks=True)
    if not svg_path.is_file():
        return "—"
    svg = (
        _prepare_inline_svg(
            svg_path,
            class_name="rdl-thumb-svg",
            aria_hidden=True,
            strip_ids=True,
        )
        .replace("\r", " ")
        .replace("\n", " ")
    )
    return f'<span class="rdl-component-thumb" aria-hidden="true">{svg}</span>'


def _render_component_faceplate_cards(
    *,
    catalog_dir: Path,
    front_svg: str | None,
    rear_svg: str | None,
    front_label: str = "Front",
    rear_label: str = "Rear",
) -> str:
    cards: list[str] = []
    for face_key, face_label, svg_rel in (
        ("front", front_label, front_svg),
        ("rear", rear_label, rear_svg),
    ):
        if svg_rel is None:
            continue
        svg_path = resolve_contained_path(catalog_dir, svg_rel, reject_symlinks=True)
        if not svg_path.is_file():
            continue
        inline_svg = _prepare_inline_svg(
            svg_path,
            class_name="rdl-component-svg",
            aria_hidden=False,
            strip_ids=True,
        )
        cards.append(
            f'<div class="rdl-variant-card" data-face="{_esc(face_key)}" data-variant="default">\n'
            f'<div class="rdl-variant-header">'
            f'<span class="rdl-variant-title">{_esc(face_label)}</span>'
            f'<span class="rdl-badge">{_esc(face_key)}</span>'
            f"</div>\n"
            f'<div class="rdl-variant-body">\n'
            f'<figure class="rdl-figure">'
            f'<div class="rdl-svg-frame">{inline_svg}</div>'
            f"<figcaption>Clean-room SVG faceplate (<code>{_esc(svg_rel)}</code>)</figcaption>"
            f"</figure>\n"
            f"</div>\n</div>"
        )
    if not cards:
        return ""
    return '<h2>Faceplates</h2>\n<div class="rdl-variants-grid">\n' + "\n".join(cards) + "\n</div>"


def _render_spec_grid(specs: list[tuple[str, str]]) -> str:
    items = "\n".join(
        f'<div class="rdl-spec-item"><dt>{_esc(label)}</dt><dd>{val}</dd></div>'
        for label, val in specs
    )
    return f'<dl class="rdl-spec-grid">\n{items}\n</dl>'


def _render_compat_devices_section(
    heading: str,
    devices: list[LoadedDevice],
) -> str:
    if not devices:
        return ""
    links = [
        (
            f"{d.device.manufacturer} {d.device.model}",
            f"../../{d.device.manufacturer_slug}/{d.device.slug}.md",
        )
        for d in devices
    ]
    return f"<h2>{_esc(heading)}</h2>\n" + _render_compat_links_html(
        f"{len(links)} compatible device(s)", links
    )


def _render_module_detail_markdown(
    mod: ModuleSpec,
    *,
    catalog_dir: Path,
    devices: list[LoadedDevice],
) -> str:
    compat_devices: list[LoadedDevice] = []
    for loaded in devices:
        for rev in loaded.revisions.values():
            if any(
                (
                    bay.accepted_form_factors
                    and mod.form_factor
                    and mod.form_factor in bay.accepted_form_factors
                )
                or (not bay.accepted_form_factors and bay.width_mm >= mod.width_mm)
                for bay in rev.module_bays
            ):
                compat_devices.append(loaded)
                break

    dims = (
        f"{mod.width_mm:g} × {mod.height_mm:g} mm"
        if mod.height_mm is not None
        else f"{mod.width_mm:g} mm wide"
    )
    specs: list[tuple[str, str]] = [
        ("Catalog Kind", "Carrier Module"),
        ("Slug", f"<code>{_esc(mod.slug)}</code>"),
        ("Dimensions", _esc(dims)),
        ("Bay Span", str(mod.bay_span or 1)),
        ("Form Factor", f"<code>{_esc(mod.form_factor)}</code>" if mod.form_factor else "—"),
        ("Ports", str(len(mod.ports))),
    ]
    lines: list[str] = [
        f"# {_esc(mod.name)}",
        "",
        '<p class="rdl-back-nav">'
        '<a class="rdl-back-link" href="../../index.md" data-rdl-back-link>'
        "← Back to Device Catalog</a></p>",
        "",
        _render_spec_grid(specs),
        "",
    ]
    faceplates = _render_component_faceplate_cards(
        catalog_dir=catalog_dir,
        front_svg=mod.front_svg,
        rear_svg=mod.rear_svg,
        front_label="Front Faceplate",
        rear_label="Rear Faceplate",
    )
    if faceplates:
        lines.extend([faceplates, ""])
    ports_html = _render_ports_list_table(mod.ports)
    if ports_html:
        lines.extend([ports_html, ""])
    compat_html = _render_compat_devices_section("Compatible Carrier Devices", compat_devices)
    if compat_html:
        lines.extend([compat_html, ""])
    return "\n".join(lines)


def _render_shelf_item_detail_markdown(
    item: ShelfItemCatalogSpec,
    *,
    catalog_dir: Path,
    devices: list[LoadedDevice],
) -> str:
    compat_devices: list[LoadedDevice] = []
    for loaded in devices:
        for rev in loaded.revisions.values():
            if rev.shelf is not None and (rev.shelf.usable_width_mm or 440.0) >= item.width_mm:
                compat_devices.append(loaded)
                break

    specs: list[tuple[str, str]] = [
        ("Catalog Kind", "Shelf Item"),
        ("Slug", f"<code>{_esc(item.slug)}</code>"),
        ("Width", f"{item.width_mm:g} mm"),
        ("Height", f"{item.height_mm:g} mm"),
        ("Depth", _esc(_format_depth_mm(item.depth_mm))),
        ("Weight", f"{item.weight_kg:g} kg" if item.weight_kg is not None else "—"),
        ("Ports", str(len(item.ports))),
    ]
    pwr_summary = _format_power_summary(item.power)
    if pwr_summary:
        specs.append(("Power", _esc(pwr_summary)))
    lines: list[str] = [
        f"# {_esc(item.name)}",
        "",
        '<p class="rdl-back-nav">'
        '<a class="rdl-back-link" href="../../index.md" data-rdl-back-link>'
        "← Back to Device Catalog</a></p>",
        "",
        _render_spec_grid(specs),
        "",
    ]
    faceplates = _render_component_faceplate_cards(
        catalog_dir=catalog_dir,
        front_svg=item.front_svg,
        rear_svg=item.rear_svg,
        front_label="Front Faceplate",
        rear_label="Rear Faceplate",
    )
    if faceplates:
        lines.extend([faceplates, ""])
    bays_html = _render_drive_bays_arrays_table(
        item.drive_bays,
        drive_link_prefix="../drives",
    )
    if bays_html:
        lines.extend([bays_html, ""])
    ports_html = _render_ports_list_table(item.ports)
    if ports_html:
        lines.extend([ports_html, ""])
    compat_html = _render_compat_devices_section("Compatible Rack Shelves", compat_devices)
    if compat_html:
        lines.extend([compat_html, ""])
    return "\n".join(lines)


def _render_card_detail_markdown(
    card: AddInCardSpec,
    *,
    catalog_dir: Path,
    devices: list[LoadedDevice],
) -> str:
    compat_devices: list[LoadedDevice] = []
    for loaded in devices:
        for rev in loaded.revisions.values():
            if any(
                slot.form_factor == card.form_factor
                and (
                    card.form_factor in ("m.2", "mini-pcie")
                    or (
                        (
                            slot.height == card.height
                            or (slot.height == "full-height" and card.height == "low-profile")
                        )
                        and (slot.max_slot_width or 1) >= (card.slot_width or 1)
                    )
                )
                for slot in rev.pcie_slots
            ):
                compat_devices.append(loaded)
                break

    pcie_bits: list[str] = []
    if card.pcie_gen is not None:
        pcie_bits.append(f"Gen{card.pcie_gen}")
    if card.lanes is not None:
        pcie_bits.append(f"x{card.lanes}")
    if card.form_factor == "m.2":
        kind_label = "M.2 Add-In Card"
        height_key, height_val = "Form Factor", "M.2 2280"
        slot_width_val = "M.2"
    elif card.form_factor == "mini-pcie":
        kind_label = "Mini PCIe Add-In Card"
        height_key, height_val = "Form Factor", "Mini PCIe (50.8 × 30 mm)"
        slot_width_val = "Mini PCIe"
    else:
        kind_label = "PCIe Add-In Card"
        height_key, height_val = "Bracket Height", _esc(card.height or "—")
        slot_width_val = f"{card.slot_width}-slot"
    specs: list[tuple[str, str]] = [
        ("Catalog Kind", kind_label),
        ("Slug", f"<code>{_esc(card.slug)}</code>"),
        (height_key, height_val),
        ("Slot Width", slot_width_val),
        ("PCIe Interface", _esc(" ".join(pcie_bits)) if pcie_bits else "—"),
        ("Power", f"{card.power_watts:g}W" if card.power_watts is not None else "—"),
        ("Ports", str(len(card.ports))),
    ]
    lines: list[str] = [
        f"# {_esc(card.name)}",
        "",
        '<p class="rdl-back-nav">'
        '<a class="rdl-back-link" href="../../index.md" data-rdl-back-link>'
        "← Back to Device Catalog</a></p>",
        "",
        _render_spec_grid(specs),
        "",
    ]
    faceplates = _render_component_faceplate_cards(
        catalog_dir=catalog_dir,
        front_svg=card.front_svg,
        rear_svg=card.rear_svg,
        front_label="Internal PCB Edge (Front)",
        rear_label="External Bracket (Rear)",
    )
    if faceplates:
        lines.extend([faceplates, ""])
    ports_html = _render_ports_list_table(card.ports)
    if ports_html:
        lines.extend([ports_html, ""])
    compat_html = _render_compat_devices_section("Compatible Host Devices", compat_devices)
    if compat_html:
        lines.extend([compat_html, ""])
    return "\n".join(lines)


def _render_rack_detail_markdown(rack: RackModelSpec) -> str:
    profile_svg = render_rack_profile_svg(rack)
    specs: list[tuple[str, str]] = [
        ("Catalog Kind", "Rack / Cabinet"),
        ("Slug", f"<code>{_esc(rack.slug)}</code>"),
        ("Manufacturer", _esc(rack.manufacturer) if rack.manufacturer else "—"),
        ("Height", f"{rack.u_height}U"),
        ("Outer Width", f"{rack.width_mm} mm"),
        ("Outer Depth", _esc(_format_depth_mm(rack.depth_mm))),
        ("Usable Depth", _esc(_format_depth_mm(rack.usable_depth_mm))),
        ("Finish", _esc(rack.finish) if rack.finish else "—"),
        ("Enclosure", _esc(_format_rack_enclosure(rack))),
    ]
    lines: list[str] = [
        f"# {_esc(rack.name)}",
        "",
        '<p class="rdl-back-nav">'
        '<a class="rdl-back-link" href="../../index.md" data-rdl-back-link>'
        "← Back to Device Catalog</a></p>",
        "",
        _render_spec_grid(specs),
        "",
        "<h2>Side Profile</h2>",
        "",
        '<div class="rdl-variants-grid">',
        '<div class="rdl-variant-card" data-face="side" data-variant="rack-profile">',
        '<div class="rdl-variant-header">'
        '<span class="rdl-variant-title">Cabinet Side Profile</span>'
        f'<span class="rdl-badge">{rack.u_height}U</span>'
        "</div>",
        '<div class="rdl-variant-body">',
        '<figure class="rdl-figure">'
        f'<div class="rdl-svg-frame">{profile_svg}</div>'
        f"<figcaption>{rack.u_height}U · {rack.width_mm} mm wide · "
        f"{_esc(_format_depth_mm(rack.depth_mm))} outer / "
        f"{_esc(_format_depth_mm(rack.usable_depth_mm))} usable</figcaption>"
        "</figure>",
        "</div>",
        "</div>",
        "</div>",
        "",
    ]
    if rack.notes:
        lines.extend([f'<p class="rdl-rev-notes">{_esc(rack.notes)}</p>', ""])
    return "\n".join(lines)


def _render_drive_detail_markdown(
    drive: StorageDriveSpec,
    *,
    devices: list[LoadedDevice],
) -> str:
    compat_devices: list[LoadedDevice] = []
    for loaded in devices:
        for rev in loaded.revisions.values():
            if any(
                arr.form_factor == drive.form_factor
                and (not arr.supported_interfaces or drive.interface in arr.supported_interfaces)
                for arr in rev.drive_bay_arrays
            ):
                compat_devices.append(loaded)
                break

    speed_bits: list[str] = []
    if drive.speed_gbps is not None:
        speed_bits.append(f"{drive.speed_gbps:g} Gbps")
    if drive.pcie_gen is not None:
        lane_txt = f" x{drive.pcie_lanes}" if drive.pcie_lanes is not None else ""
        speed_bits.append(f"Gen{drive.pcie_gen}{lane_txt}")
    specs: list[tuple[str, str]] = [
        ("Catalog Kind", "Storage Drive"),
        ("Slug", f"<code>{_esc(drive.slug)}</code>"),
        ("Form Factor", f'{_esc(drive.form_factor)}"'),
        ("Media", _esc(drive.media)),
        ("Interface", _esc(drive.interface)),
        ("Speed / PCIe", _esc(" · ".join(speed_bits)) if speed_bits else "—"),
        ("Default Capacity", _esc(drive.default_capacity or "—")),
    ]
    lines: list[str] = [
        f"# {_esc(drive.name)}",
        "",
        '<p class="rdl-back-nav">'
        '<a class="rdl-back-link" href="../../index.md" data-rdl-back-link>'
        "← Back to Device Catalog</a></p>",
        "",
        _render_spec_grid(specs),
        "",
    ]
    compat_html = _render_compat_devices_section("Compatible Host Devices", compat_devices)
    if compat_html:
        lines.extend([compat_html, ""])
    return "\n".join(lines)


def _render_adapter_detail_markdown(adapter: CableAdapterCatalogSpec) -> str:
    cap_bits: list[str] = []
    if adapter.max_speed_gbps is not None:
        cap_bits.append(f"{adapter.max_speed_gbps:g} Gbps")
    if adapter.max_bandwidth_gbps is not None:
        cap_bits.append(f"{adapter.max_bandwidth_gbps:g} Gbps BW")
    if adapter.max_power_watts is not None:
        cap_bits.append(f"{adapter.max_power_watts:g}W")
    specs: list[tuple[str, str]] = [
        ("Catalog Kind", "Cable Adapter"),
        ("Slug", f"<code>{_esc(adapter.slug)}</code>"),
        (
            "Conversion",
            f"<code>{_esc(adapter.from_connector)}</code> → "
            f"<code>{_esc(adapter.to_connector)}</code>",
        ),
        ("Capabilities", _esc(" · ".join(cap_bits)) if cap_bits else "—"),
        ("Manufacturer", _esc(adapter.manufacturer or "—")),
    ]
    lines: list[str] = [
        f"# {_esc(adapter.name)}",
        "",
        '<p class="rdl-back-nav">'
        '<a class="rdl-back-link" href="../../index.md" data-rdl-back-link>'
        "← Back to Device Catalog</a></p>",
        "",
        _render_spec_grid(specs),
        "",
    ]
    if adapter.notes:
        lines.extend([f'<p class="rdl-rev-notes">{_esc(adapter.notes)}</p>', ""])
    return "\n".join(lines)


def _render_cable_detail_markdown(cable: CableCatalogSpec) -> str:
    dir_str = (
        "Unidirectional"
        if cable.unidirectional is True
        else ("Bidirectional" if cable.unidirectional is False else "—")
    )
    cap_bits: list[str] = []
    if cable.max_speed_gbps is not None:
        cap_bits.append(f"{cable.max_speed_gbps:g} Gbps")
    if cable.max_bandwidth_gbps is not None:
        cap_bits.append(f"{cable.max_bandwidth_gbps:g} Gbps BW")
    if cable.sdi_standard is not None:
        cap_bits.append(cable.sdi_standard.upper())
    if cable.impedance_ohms is not None:
        cap_bits.append(f"{cable.impedance_ohms:g}Ω")
    if cable.max_distance_m is not None:
        cap_bits.append(f"max {cable.max_distance_m:g} m")
    specs: list[tuple[str, str]] = [
        ("Catalog Kind", "Specialty Cable"),
        ("Slug", f"<code>{_esc(cable.slug)}</code>"),
        ("Manufacturer", _esc(cable.manufacturer)),
        ("Cable Type", f"<code>{_esc(cable.type)}</code>"),
        ("Length", f"{cable.length_m:g} m"),
        (
            "Connectors",
            f"<code>{_esc(cable.from_connector)}</code> ↔ <code>{_esc(cable.to_connector)}</code>",
        ),
        ("Outer Diameter", f"{cable.od_mm:g} mm" if cable.od_mm is not None else "—"),
        (
            "Min Bend Radius",
            f"{cable.min_bend_radius_mm:g} mm" if cable.min_bend_radius_mm is not None else "—",
        ),
        ("Direction", _esc(dir_str)),
        ("Capabilities", _esc(" · ".join(cap_bits)) if cap_bits else "—"),
    ]
    lines: list[str] = [
        f"# {_esc(cable.name)}",
        "",
        '<p class="rdl-back-nav">'
        '<a class="rdl-back-link" href="../../index.md" data-rdl-back-link>'
        "← Back to Device Catalog</a></p>",
        "",
        _render_spec_grid(specs),
        "",
    ]
    if cable.notes:
        lines.extend([f'<p class="rdl-rev-notes">{_esc(cable.notes)}</p>', ""])
    return "\n".join(lines)


def _render_component_type_page_markdown(
    type_title: str,
    entries: list[_CatalogEntry],
) -> str:
    kind = entries[0].kind if entries else ""
    lines: list[str] = [
        f"# {_esc(type_title)}",
        "",
        "[← All Device Types](index.md) · [Device Catalog](../index.md)",
        "",
        f"{len(entries)} item(s) in catalog.",
        "",
    ]

    if kind == "racks":
        lines.extend(
            [
                "| Preview | Manufacturer | Model | Size (U · W × D) | Usable Depth "
                "| Enclosure | Finish |",
                "|---|---|---|---|---|---|---|",
            ]
        )
        for entry in entries:
            rack: RackModelSpec = entry.item
            size_str = f"{rack.u_height}U · {rack.width_mm} × {_format_depth_mm(rack.depth_mm)}"
            usable_str = _format_depth_mm(rack.usable_depth_mm)
            enc_str = _format_rack_enclosure(rack)
            finish_str = rack.finish or "—"
            rel = f"../components/racks/{entry.asset_slug}.md"
            mfr_rel = f"../manufacturers/{entry.manufacturer_slug}.md"
            lines.append(
                f"| {entry.thumb_html} | "
                f"[{_esc_md(entry.manufacturer_name)}]({mfr_rel}) | "
                f"[{_esc_md(rack.name)}]({rel}) | "
                f"{_esc_md(size_str)} | {_esc_md(usable_str)} | "
                f"{_esc_md(enc_str)} | {_esc_md(finish_str)} |"
            )
    elif kind == "drives":
        lines.extend(
            [
                "| Manufacturer | Name | Slug | Form Factor | Media | Interface "
                "| Speed / PCIe | Default Capacity |",
                "|---|---|---|---|---|---|---|---|",
            ]
        )
        for entry in entries:
            drive: StorageDriveSpec = entry.item
            speed_bits: list[str] = []
            if drive.speed_gbps is not None:
                speed_bits.append(f"{drive.speed_gbps:g} Gbps")
            if drive.pcie_gen is not None:
                lane_txt = f" x{drive.pcie_lanes}" if drive.pcie_lanes is not None else ""
                speed_bits.append(f"Gen{drive.pcie_gen}{lane_txt}")
            speed_str = " · ".join(speed_bits) if speed_bits else "—"
            rel = f"../components/drives/{entry.asset_slug}.md"
            mfr_rel = f"../manufacturers/{entry.manufacturer_slug}.md"
            lines.append(
                f"| [{_esc_md(entry.manufacturer_name)}]({mfr_rel}) | "
                f"[{_esc_md(drive.name)}]({rel}) | [`{_esc_md(drive.slug)}`]({rel}) | "
                f'{_esc_md(drive.form_factor)}" | {_esc_md(drive.media)} | '
                f"{_esc_md(drive.interface)} | {_esc_md(speed_str)} | "
                f"{_esc_md(drive.default_capacity or '—')} |"
            )
    elif kind == "cards":
        lines.extend(
            [
                "| Preview | Manufacturer | Name | Height | Width | PCIe | Power | Ports |",
                "|---|---|---|---|---|---|---|---|",
            ]
        )
        for entry in entries:
            card: AddInCardSpec = entry.item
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
            rel = f"../components/cards/{entry.asset_slug}.md"
            mfr_rel = f"../manufacturers/{entry.manufacturer_slug}.md"
            if card.form_factor == "m.2":
                height_label, width_label = "M.2 2280", "M.2"
            elif card.form_factor == "mini-pcie":
                height_label, width_label = "Mini PCIe", "Mini PCIe"
            else:
                height_label = card.height or "—"
                width_label = f"{card.slot_width}-slot"
            lines.append(
                f"| {entry.thumb_html} | "
                f"[{_esc_md(entry.manufacturer_name)}]({mfr_rel}) | "
                f"[{_esc_md(card.name)}]({rel}) | "
                f"{_esc_md(height_label)} | {width_label} | {_esc_md(pcie_str)} | "
                f"{_esc_md(power_str)} | {ports_str} |"
            )
    elif kind == "modules":
        lines.extend(
            [
                "| Preview | Manufacturer | Name | Dimensions (mm) | Bay Span "
                "| Form Factor | Ports |",
                "|---|---|---|---|---|---|---|",
            ]
        )
        for entry in entries:
            mod: ModuleSpec = entry.item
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
            rel = f"../components/modules/{entry.asset_slug}.md"
            mfr_rel = f"../manufacturers/{entry.manufacturer_slug}.md"
            lines.append(
                f"| {entry.thumb_html} | "
                f"[{_esc_md(entry.manufacturer_name)}]({mfr_rel}) | "
                f"[{_esc_md(mod.name)}]({rel}) | "
                f"{_esc_md(dims)} | {mod.bay_span or 1} | "
                f"{_esc_md(mod.form_factor or '—')} | {ports_str} |"
            )
    elif kind == "shelf-items":
        lines.extend(
            [
                "| Preview | Manufacturer | Name | Dimensions (W×H×D mm) | Weight | Ports |",
                "|---|---|---|---|---|---|",
            ]
        )
        for entry in entries:
            item: ShelfItemCatalogSpec = entry.item
            depth = (
                f"×{item.depth_mm:g} ({item.depth_mm / 25.4:.1f} in)"
                if item.depth_mm is not None
                else ""
            )
            dims = f"{item.width_mm:g}×{item.height_mm:g}{depth}"
            weight = f"{item.weight_kg:g} kg" if item.weight_kg is not None else "—"
            ports_str = (
                ", ".join(
                    f"`{_esc_md(p.port_id)}` ({_esc_md(p.physical_connector)})" for p in item.ports
                )
                if item.ports
                else "—"
            )
            rel = f"../components/shelf-items/{entry.asset_slug}.md"
            mfr_rel = f"../manufacturers/{entry.manufacturer_slug}.md"
            lines.append(
                f"| {entry.thumb_html} | "
                f"[{_esc_md(entry.manufacturer_name)}]({mfr_rel}) | "
                f"[{_esc_md(item.name)}]({rel}) | "
                f"{_esc_md(dims)} | {_esc_md(weight)} | {ports_str} |"
            )
    elif kind == "adapters":
        lines.extend(
            [
                "| Manufacturer | Name | Slug | Conversion | Capabilities |",
                "|---|---|---|---|---|",
            ]
        )
        for entry in entries:
            adapter: CableAdapterCatalogSpec = entry.item
            cap_bits: list[str] = []
            if adapter.max_speed_gbps is not None:
                cap_bits.append(f"{adapter.max_speed_gbps:g} Gbps")
            if adapter.max_bandwidth_gbps is not None:
                cap_bits.append(f"{adapter.max_bandwidth_gbps:g} Gbps BW")
            if adapter.max_power_watts is not None:
                cap_bits.append(f"{adapter.max_power_watts:g}W")
            caps = " · ".join(cap_bits) if cap_bits else "—"
            rel = f"../components/adapters/{entry.asset_slug}.md"
            mfr_rel = f"../manufacturers/{entry.manufacturer_slug}.md"
            lines.append(
                f"| [{_esc_md(entry.manufacturer_name)}]({mfr_rel}) | "
                f"[{_esc_md(adapter.name)}]({rel}) | [`{_esc_md(adapter.slug)}`]({rel}) | "
                f"`{_esc_md(adapter.from_connector)}` → `{_esc_md(adapter.to_connector)}` | "
                f"{_esc_md(caps)} |"
            )
    elif kind == "cables":
        lines.extend(
            [
                "| Manufacturer | Name | Slug | Type | Length | Connectors | OD / Min Bend "
                "| Direction | Capabilities |",
                "|---|---|---|---|---|---|---|---|---|",
            ]
        )
        for entry in entries:
            cable: CableCatalogSpec = entry.item
            geom_bits: list[str] = []
            if cable.od_mm is not None:
                geom_bits.append(f"{cable.od_mm:g} mm OD")
            if cable.min_bend_radius_mm is not None:
                geom_bits.append(f"{cable.min_bend_radius_mm:g} mm bend")
            geom_str = " · ".join(geom_bits) if geom_bits else "—"
            dir_str = (
                "Unidirectional"
                if cable.unidirectional is True
                else ("Bidirectional" if cable.unidirectional is False else "—")
            )
            cap_bits = []
            if cable.max_speed_gbps is not None:
                cap_bits.append(f"{cable.max_speed_gbps:g} Gbps")
            if cable.max_bandwidth_gbps is not None:
                cap_bits.append(f"{cable.max_bandwidth_gbps:g} Gbps BW")
            caps_str = " · ".join(cap_bits) if cap_bits else "—"
            rel = f"../components/cables/{entry.asset_slug}.md"
            mfr_rel = f"../manufacturers/{entry.manufacturer_slug}.md"
            lines.append(
                f"| [{_esc_md(entry.manufacturer_name)}]({mfr_rel}) | "
                f"[{_esc_md(cable.name)}]({rel}) | [`{_esc_md(cable.slug)}`]({rel}) | "
                f"`{_esc_md(cable.type)}` | {cable.length_m:g} m | "
                f"`{_esc_md(cable.from_connector)}` ↔ `{_esc_md(cable.to_connector)}` | "
                f"{_esc_md(geom_str)} | {_esc_md(dir_str)} | {_esc_md(caps_str)} |"
            )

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
        "- [Device Catalog](devices/index.md) — Browse all rack hardware, enclosures, drives, "
        "PCIe cards, modules, shelf items, adapters, and cables by "
        "[Manufacturer](devices/manufacturers/index.md) or "
        "[Device Type](devices/types/index.md)",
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
    ]
    return "\n".join(lines)


def _replace_zensical_nav_section(
    toml_text: str,
    *,
    section_title: str,
    entries: Sequence[tuple[str, str]],
) -> str:
    pattern = re.compile(
        rf'^(?P<indent>[ \t]*)\{{\s*"{re.escape(section_title)}"\s*=\s*\[\r?\n'
        rf"(?P<body>.*?)"
        rf"^(?P=indent)\]\s*\}},?",
        re.MULTILINE | re.DOTALL,
    )
    match = pattern.search(toml_text)
    if match is None:
        raise ValueError(f"Could not find {section_title!r} nav section in zensical.toml")

    indent = match.group("indent")
    body = match.group("body")
    item_indent_match = re.search(r"^([ \t]+)\S", body, re.MULTILINE)
    item_indent = item_indent_match.group(1) if item_indent_match else f"{indent}  "

    formatted_lines = [
        f"{item_indent}{{ {json.dumps(label, ensure_ascii=False)} = "
        f"{json.dumps(rel_path, ensure_ascii=False)} }},\n"
        for label, rel_path in entries
    ]
    open_line = match.group(0).splitlines(keepends=True)[0]
    close_line = match.group(0).splitlines()[-1]
    replacement = f"{open_line}{''.join(formatted_lines)}{close_line}"
    return f"{toml_text[: match.start()]}{replacement}{toml_text[match.end() :]}"


def render_synced_zensical_nav(
    toml_text: str,
    *,
    manufacturers: Sequence[tuple[str, str]],
    device_types: Sequence[tuple[str, str]],
) -> str:
    """Return ``zensical.toml`` content with synced Manufacturer and Device Type nav lists."""
    mfr_entries = [
        ("All Manufacturers", "devices/manufacturers/index.md"),
        *(
            (name, f"devices/manufacturers/{slug}.md")
            for slug, name in sorted(
                manufacturers,
                key=lambda item: (item[1].casefold(), item[1], item[0]),
            )
        ),
    ]
    type_entries = [
        ("All Device Types", "devices/types/index.md"),
        *(
            (title, f"devices/types/{slug}.md")
            for slug, title in sorted(
                device_types,
                key=lambda item: (item[1].casefold(), item[1], item[0]),
            )
        ),
    ]
    updated = _replace_zensical_nav_section(
        toml_text,
        section_title="By Manufacturer",
        entries=mfr_entries,
    )
    updated = _replace_zensical_nav_section(
        updated,
        section_title="By Device Type",
        entries=type_entries,
    )
    tomllib.loads(updated)
    return updated


def sync_zensical_nav(
    zensical_config_path: Path,
    *,
    manufacturers: Sequence[tuple[str, str]],
    device_types: Sequence[tuple[str, str]],
) -> bool:
    """Sync By Manufacturer and By Device Type nav sections in ``zensical_config_path``."""
    original = zensical_config_path.read_text(encoding="utf-8")
    updated = render_synced_zensical_nav(
        original,
        manufacturers=manufacturers,
        device_types=device_types,
    )
    if updated != original:
        zensical_config_path.write_text(updated, encoding="utf-8")
        return True
    return False


def build_docs_pages(
    *,
    library_dir: Path,
    docs_dir: Path,
    zensical_config_path: Path | None = None,
) -> dict[str, Any]:
    """Generate deterministic searchable Zensical Markdown pages and device-index.json."""
    devices = list_devices(library_dir)
    catalog = load_catalog(library_dir)
    docs_dir.mkdir(parents=True, exist_ok=True)
    devices_docs_dir = docs_dir / "devices"
    devices_docs_dir.mkdir(parents=True, exist_ok=True)
    components_docs_dir = devices_docs_dir / "components"
    library_catalog_dir = library_dir / "catalog"
    catalog_entries = _build_catalog_entries(
        catalog,
        devices,
        library_catalog_dir if library_catalog_dir.is_dir() else None,
    )

    index_entries: list[dict[str, Any]] = []
    generated_files: list[str] = []

    for loaded in devices:
        dev = loaded.device
        page_path = devices_docs_dir / dev.manufacturer_slug / f"{dev.slug}.md"
        page_path.parent.mkdir(parents=True, exist_ok=True)
        page_path.write_text(
            _render_device_markdown(loaded, docs_dir, catalog=catalog),
            encoding="utf-8",
        )
        generated_files.append(str(page_path))

        type_slug, type_title = _classify_device_type(loaded)
        index_entries.append(
            {
                "manufacturer": dev.manufacturer,
                "manufacturer_slug": dev.manufacturer_slug,
                "model": dev.model,
                "slug": dev.slug,
                "device_type": type_slug,
                "device_type_title": type_title,
                "default_revision": dev.default_revision,
                "tags": dev.tags,
                "page": f"devices/{dev.manufacturer_slug}/{dev.slug}.md",
                "revisions": [
                    {
                        "rev_id": rev_id,
                        "schema_version": loaded.revisions[rev_id].schema_version,
                        "label": loaded.revisions[rev_id].label,
                        "u_height": loaded.revisions[rev_id].u_height,
                        "depth_mm": loaded.revisions[rev_id].depth_mm,
                        "is_full_depth": loaded.revisions[rev_id].is_full_depth,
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
    catalog_path.write_text(
        _render_devices_index_markdown(devices, catalog_entries),
        encoding="utf-8",
    )
    generated_files.append(str(catalog_path))

    manufacturers_dir = devices_docs_dir / "manufacturers"
    manufacturers_dir.mkdir(parents=True, exist_ok=True)
    mfr_index_path = manufacturers_dir / "index.md"
    mfr_index_path.write_text(
        _render_manufacturers_index_markdown(devices, catalog_entries),
        encoding="utf-8",
    )
    generated_files.append(str(mfr_index_path))
    grouped_manufacturers = _group_all_by_manufacturer(devices, catalog_entries)
    for mfr_slug, mfr_name, mfr_devices, mfr_components in grouped_manufacturers:
        mfr_page = manufacturers_dir / f"{mfr_slug}.md"
        mfr_page.write_text(
            _render_manufacturer_page_markdown(mfr_name, mfr_devices, mfr_components),
            encoding="utf-8",
        )
        generated_files.append(str(mfr_page))

    types_dir = devices_docs_dir / "types"
    types_dir.mkdir(parents=True, exist_ok=True)
    types_index_path = types_dir / "index.md"
    types_index_path.write_text(
        _render_types_index_markdown(devices, catalog_entries),
        encoding="utf-8",
    )
    generated_files.append(str(types_index_path))
    grouped_types = _group_all_by_type(devices, catalog_entries)
    for type_slug, type_title, type_devices, type_components in grouped_types:
        type_page = types_dir / f"{type_slug}.md"
        if type_devices:
            type_page.write_text(
                _render_type_page_markdown(type_title, type_devices),
                encoding="utf-8",
            )
        else:
            type_page.write_text(
                _render_component_type_page_markdown(type_title, type_components),
                encoding="utf-8",
            )
        generated_files.append(str(type_page))

    # Dedicated component detail pages under docs/devices/components/<kind>/<slug>.md
    detail_pages: list[tuple[str, str, str]] = []
    for rack in catalog.racks:
        detail_pages.append(
            ("racks", catalog_asset_slug(rack.slug), _render_rack_detail_markdown(rack))
        )
    for drive in catalog.drives:
        detail_pages.append(
            (
                "drives",
                catalog_asset_slug(drive.slug),
                _render_drive_detail_markdown(drive, devices=devices),
            )
        )
    for card in catalog.cards:
        detail_pages.append(
            (
                "cards",
                catalog_asset_slug(card.slug),
                _render_card_detail_markdown(
                    card, catalog_dir=library_catalog_dir, devices=devices
                ),
            )
        )
    for mod in catalog.modules:
        detail_pages.append(
            (
                "modules",
                catalog_asset_slug(mod.slug),
                _render_module_detail_markdown(
                    mod, catalog_dir=library_catalog_dir, devices=devices
                ),
            )
        )
    for item in catalog.shelf_items:
        detail_pages.append(
            (
                "shelf-items",
                catalog_asset_slug(item.slug),
                _render_shelf_item_detail_markdown(
                    item, catalog_dir=library_catalog_dir, devices=devices
                ),
            )
        )
    for adapter in catalog.adapters:
        detail_pages.append(
            (
                "adapters",
                catalog_asset_slug(adapter.slug),
                _render_adapter_detail_markdown(adapter),
            )
        )
    for cable in catalog.cables:
        detail_pages.append(
            ("cables", catalog_asset_slug(cable.slug), _render_cable_detail_markdown(cable))
        )

    for kind_dir, page_slug, content in detail_pages:
        detail_path = components_docs_dir / kind_dir / f"{page_slug}.md"
        detail_path.parent.mkdir(parents=True, exist_ok=True)
        detail_path.write_text(content, encoding="utf-8")
        generated_files.append(str(detail_path))

    comp_catalog_meta = {
        "schemaVersion": 1,
        "counts": {
            "drives": len(catalog.drives),
            "cards": len(catalog.cards),
            "modules": len(catalog.modules),
            "shelf_items": len(catalog.shelf_items),
            "adapters": len(catalog.adapters),
            "racks": len(catalog.racks),
            "cables": len(catalog.cables),
        },
        "drives": [d.slug for d in catalog.drives],
        "cards": [c.slug for c in catalog.cards],
        "modules": [m.slug for m in catalog.modules],
        "shelf_items": [s.slug for s in catalog.shelf_items],
        "adapters": [a.slug for a in catalog.adapters],
        "racks": [r.slug for r in catalog.racks],
        "cables": [c.slug for c in catalog.cables],
    }
    comp_catalog_json = devices_docs_dir / "catalog-index.json"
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

    resolved_zensical_path = (
        zensical_config_path
        if zensical_config_path is not None
        else docs_dir.resolve().parent / "zensical.toml"
    )
    if zensical_config_path is not None or resolved_zensical_path.is_file():
        sync_zensical_nav(
            resolved_zensical_path,
            manufacturers=[(slug, name) for slug, name, _, _ in grouped_manufacturers],
            device_types=[(slug, title) for slug, title, _, _ in grouped_types],
        )
        generated_files.append(str(resolved_zensical_path))

    return {
        "devices": len(devices),
        "revisions": metadata["revisionCount"],
        "catalogItems": catalog.total_items,
        "files": generated_files,
    }
