"""Deterministic rack-design JSON and clear-opening raster bundle exporter."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PIL import Image

from rack_design_library.logic.library import (
    LibraryError,
    list_devices,
    resolve_contained_path,
)
from rack_design_library.models import (
    EAR_WIDTH_MM,
    IMAGE_VERTICAL_INSET_MM,
    PANEL_WIDTH_MM,
    U_HEIGHT_MM,
    AssetRef,
    CropFrame,
    DeviceDefinition,
    DeviceRevision,
    DriveBayArray,
    FaceVariants,
    LoadedDevice,
    PortSpec,
    default_cable_category,
    downcast_connector,
    make_export_slug,
    validate_relative_asset_path,
)

RasterizeSvgFn = Callable[[Path, Path, int, CropFrame], None]

_MAX_RASTER_PIXELS = 40_000_000
_ROLE_TO_METADATA_KEY: dict[str, str] = {
    "interface": "interfaces",
    "power": "powerPorts",
    "console": "consolePorts",
    "front-port": "frontPorts",
    "rear-port": "rearPorts",
}


def _select_primary_drive_bays(arrays: list[DriveBayArray]) -> DriveBayArray | None:
    if not arrays:
        return None
    for array in arrays:
        if array.face == "front":
            return array
    return arrays[0]


def _serialize_drive_bays(array: DriveBayArray) -> dict[str, Any]:
    result: dict[str, Any] = {
        "formFactor": array.form_factor,
        "count": array.count,
    }
    if array.rows is not None:
        result["rows"] = array.rows
    if array.cols is not None:
        result["cols"] = array.cols
    result["orientation"] = array.orientation
    result["face"] = array.face
    if array.media is not None:
        result["media"] = array.media
    if array.slots:
        slots_out: list[dict[str, Any]] = []
        for slot in array.slots:
            entry: dict[str, Any] = {"bay": slot.bay}
            if slot.populated is not None:
                entry["populated"] = slot.populated
            if slot.media is not None:
                entry["media"] = slot.media
            if slot.label is not None:
                entry["label"] = slot.label
            if slot.capacity is not None:
                entry["capacity"] = slot.capacity
            slots_out.append(entry)
        result["slots"] = slots_out
    return result


def _serialize_port_spec(port: PortSpec) -> dict[str, Any]:
    return {
        "name": port.port_id,
        "connector": downcast_connector(port.physical_connector),
        "category": port.category or default_cable_category(port.physical_connector),
        "face": port.face,
    }


def build_device_metadata(
    device: DeviceDefinition,
    revision: DeviceRevision,
    *,
    export_slug: str | None = None,
) -> dict[str, Any]:
    """Project a library device revision into rack-design DeviceMetadata."""
    slug = export_slug or make_export_slug(device.slug, revision.rev_id)
    grouped: dict[str, list[dict[str, Any]]] = {
        "interfaces": [],
        "powerPorts": [],
        "consolePorts": [],
        "frontPorts": [],
        "rearPorts": [],
    }
    for port in revision.ports:
        bucket = _ROLE_TO_METADATA_KEY[port.role]
        grouped[bucket].append(_serialize_port_spec(port))

    metadata: dict[str, Any] = {
        "slug": slug,
        "manufacturer": device.manufacturer,
        "model": device.model,
        "uHeight": revision.u_height,
        "isFullDepth": revision.is_full_depth,
        "interfaces": grouped["interfaces"],
        "powerPorts": grouped["powerPorts"],
        "consolePorts": grouped["consolePorts"],
        "frontPorts": grouped["frontPorts"],
        "rearPorts": grouped["rearPorts"],
    }
    primary_bays = _select_primary_drive_bays(revision.drive_bay_arrays)
    if primary_bays is not None:
        metadata["driveBays"] = _serialize_drive_bays(primary_bays)
    return metadata


def build_port_overlay(
    device: DeviceDefinition,
    revision: DeviceRevision,
    *,
    export_slug: str | None = None,
) -> dict[str, Any]:
    """Project positioned ports into rack-design PortOverlay."""
    slug = export_slug or make_export_slug(device.slug, revision.rev_id)
    ports_out: list[dict[str, Any]] = []
    for port in revision.ports:
        if port.dx_mm is None and port.nx is None:
            continue
        entry: dict[str, Any] = {
            "portId": port.port_id,
            "face": port.face,
            "connector": downcast_connector(port.physical_connector),
            "category": port.category or default_cable_category(port.physical_connector),
        }
        if port.dx_mm is not None:
            entry["dxMm"] = port.dx_mm
        if port.dy_mm is not None:
            entry["dyMm"] = port.dy_mm
        if port.nx is not None:
            entry["nx"] = port.nx
        if port.ny is not None:
            entry["ny"] = port.ny
        entry["exitDir"] = port.exit_dir
        ports_out.append(entry)

    return {
        "slug": slug,
        "uHeight": revision.u_height,
        "ports": ports_out,
    }


def _export_raster_as_clear_opening_png(
    src_path: Path,
    dst_path: Path,
    *,
    u_height: int,
    crop_frame: CropFrame,
) -> None:
    Image.MAX_IMAGE_PIXELS = _MAX_RASTER_PIXELS
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src_path) as image:
        width, height = image.size
        if crop_frame == "panel":
            left = round(width * (EAR_WIDTH_MM / PANEL_WIDTH_MM))
            right = max(left + 1, width - left)
            total_height_mm = u_height * U_HEIGHT_MM
            top = round(height * (IMAGE_VERTICAL_INSET_MM / total_height_mm))
            bottom = max(top + 1, height - top)
            cropped = image.crop((left, top, right, bottom))
        else:
            cropped = image
        cropped.save(dst_path, format="PNG")


def _export_variant_asset(
    *,
    rev_dir: Path,
    out_dir: Path,
    export_slug: str,
    face: str,
    variant_name: str,
    asset_ref: AssetRef,
    revision: DeviceRevision,
    rasterize_svg_fn: RasterizeSvgFn | None,
) -> str | None:
    filename = f"{face}.png" if variant_name == "default" else f"{face}-{variant_name}.png"
    rel_href = f"assets/{export_slug}/{filename}"
    validate_relative_asset_path(rel_href, allowed_exts=(".png",))
    dst_path = out_dir / rel_href

    if asset_ref.svg is not None and rasterize_svg_fn is not None:
        svg_src = resolve_contained_path(rev_dir, asset_ref.svg)
        if svg_src.is_file():
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            rasterize_svg_fn(svg_src, dst_path, revision.u_height, "clear-opening")
            return rel_href

    if asset_ref.raster is not None:
        raster_src = resolve_contained_path(rev_dir, asset_ref.raster)
        if raster_src.is_file():
            _export_raster_as_clear_opening_png(
                raster_src,
                dst_path,
                u_height=revision.u_height,
                crop_frame=revision.crop_frame,
            )
            return rel_href

    return None


def _build_placement_and_faceplates(
    *,
    rev_dir: Path,
    out_dir: Path,
    export_slug: str,
    revision: DeviceRevision,
    rasterize_svg_fn: RasterizeSvgFn | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    variant_hrefs: dict[str, dict[str, str]] = {"front": {}, "rear": {}}
    svg_sources: dict[str, dict[str, str]] = {"front": {}, "rear": {}}

    faces: tuple[tuple[str, FaceVariants], ...] = (
        ("front", revision.variants.front),
        ("rear", revision.variants.rear),
    )
    for face_name, face_variants in faces:
        entries: tuple[tuple[str, AssetRef | None], ...] = (
            ("default", face_variants.default),
            ("with-cover", face_variants.with_cover),
            ("without-cover", face_variants.without_cover),
        )
        for variant_name, asset_ref in entries:
            if asset_ref is None:
                continue
            if asset_ref.svg is not None:
                svg_sources[face_name][variant_name] = (
                    f"revisions/{revision.rev_id}/{asset_ref.svg}"
                )
            exported_href = _export_variant_asset(
                rev_dir=rev_dir,
                out_dir=out_dir,
                export_slug=export_slug,
                face=face_name,
                variant_name=variant_name,
                asset_ref=asset_ref,
                revision=revision,
                rasterize_svg_fn=rasterize_svg_fn,
            )
            if exported_href is not None:
                variant_hrefs[face_name][variant_name] = exported_href

    placement: dict[str, Any] = {}
    if "default" in variant_hrefs["front"]:
        placement["imageHref"] = variant_hrefs["front"]["default"]
    if "default" in variant_hrefs["rear"]:
        placement["rearImageHref"] = variant_hrefs["rear"]["default"]
    placement["variants"] = variant_hrefs

    faceplates: dict[str, Any] = {
        "cropFrame": "clear-opening",
        "svgSources": svg_sources,
    }
    return placement, faceplates


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _export_loaded_device(
    loaded: LoadedDevice,
    *,
    out_dir: Path,
    include_default_aliases: bool,
    rasterize_svg_fn: RasterizeSvgFn | None,
    index_devices: list[dict[str, Any]],
    default_aliases: dict[str, str],
) -> None:
    device = loaded.device
    for rev_id in sorted(loaded.revisions):
        revision = loaded.revisions[rev_id]
        export_slug = make_export_slug(device.slug, rev_id)
        rev_dir = loaded.root_dir / "revisions" / rev_id
        placement, faceplates = _build_placement_and_faceplates(
            rev_dir=rev_dir,
            out_dir=out_dir,
            export_slug=export_slug,
            revision=revision,
            rasterize_svg_fn=rasterize_svg_fn,
        )

        payload: dict[str, Any] = {
            "schemaVersion": 1,
            "deviceSlug": device.slug,
            "revId": rev_id,
            "label": revision.label,
            "metadata": build_device_metadata(device, revision, export_slug=export_slug),
            "overlay": build_port_overlay(device, revision, export_slug=export_slug),
            "placementDefaults": placement,
            "faceplates": faceplates,
        }
        payload_rel = f"devices/{export_slug}.json"
        _write_json(out_dir / payload_rel, payload)

        is_default = rev_id == device.default_revision
        index_devices.append(
            {
                "slug": export_slug,
                "deviceSlug": device.slug,
                "revId": rev_id,
                "isDefaultRevision": is_default,
                "manufacturer": device.manufacturer,
                "model": device.model,
                "uHeight": revision.u_height,
                "payloadPath": payload_rel,
            }
        )

        if include_default_aliases and is_default:
            default_aliases[device.slug] = export_slug
            alias_payload = {
                **payload,
                "aliasOf": export_slug,
                "metadata": build_device_metadata(device, revision, export_slug=device.slug),
                "overlay": build_port_overlay(device, revision, export_slug=device.slug),
            }
            _write_json(out_dir / f"devices/{device.slug}.json", alias_payload)


def export_rack_design(
    *,
    library_dir: Path,
    out_dir: Path,
    device_slug: str | None = None,
    include_default_aliases: bool = True,
    rasterize_svg_fn: RasterizeSvgFn | None = None,
) -> dict[str, Any]:
    """Export library devices to a deterministic rack-design bundle under ``out_dir``."""
    devices = list_devices(library_dir)
    if device_slug is not None:
        devices = [d for d in devices if d.device.slug == device_slug]
        if not devices:
            msg = f"Device {device_slug!r} not found in {library_dir}"
            raise LibraryError(msg)

    index_devices: list[dict[str, Any]] = []
    default_aliases: dict[str, str] = {}

    for loaded in devices:
        _export_loaded_device(
            loaded,
            out_dir=out_dir,
            include_default_aliases=include_default_aliases,
            rasterize_svg_fn=rasterize_svg_fn,
            index_devices=index_devices,
            default_aliases=default_aliases,
        )

    index_payload: dict[str, Any] = {
        "schemaVersion": 1,
        "generatedBy": "rack-design-library",
        "devices": index_devices,
        "defaultAliases": default_aliases,
    }
    _write_json(out_dir / "index.json", index_payload)
    return index_payload
