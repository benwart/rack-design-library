"""Deterministic rack-design JSON and clear-opening raster bundle exporter."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from rack_design_library.logic.faceplate_svg import (
    card_bracket_dimensions_mm,
    module_dimensions_mm,
    rasterize_component_svg_to_png,
)
from rack_design_library.logic.imaging import open_image_safe
from rack_design_library.logic.library import (
    LibraryError,
    list_devices,
    load_catalog,
    resolve_contained_path,
)
from rack_design_library.models import (
    EAR_WIDTH_MM,
    IMAGE_VERTICAL_INSET_MM,
    PANEL_WIDTH_MM,
    RACK_DESIGN_SCHEMA_VERSION,
    U_HEIGHT_MM,
    AddInCardSpec,
    AssetRef,
    CableAdapterCatalogSpec,
    CableCatalogSpec,
    CropFrame,
    DeviceDefinition,
    DeviceMountKitSpec,
    DevicePowerSpec,
    DeviceRevision,
    DriveBayArray,
    EnclosureFanSpec,
    EnclosurePanelSpec,
    FaceVariants,
    InlineDriveSpec,
    LoadedDevice,
    ModuleBaySpec,
    ModuleSpec,
    PcieSlotSpec,
    PortSpec,
    RackEnclosureSpec,
    RackModelSpec,
    RackShelfSpec,
    ShelfItemCatalogSpec,
    StorageDriveSpec,
    catalog_asset_slug,
    default_cable_category,
    downcast_connector,
    make_export_slug,
    validate_relative_asset_path,
)

RasterizeSvgFn = Callable[[Path, Path, int, CropFrame], None]
RasterizeComponentSvgFn = Callable[[Path, Path, float, float], None]

_ROLE_TO_METADATA_KEY: dict[str, str] = {
    "interface": "interfaces",
    "power": "powerPorts",
    "console": "consolePorts",
    "front-port": "frontPorts",
    "rear-port": "rearPorts",
}


def _serialize_drive_bay_arrays(
    arrays: list[DriveBayArray],
) -> dict[str, Any] | list[dict[str, Any]] | None:
    if not arrays:
        return None
    if len(arrays) == 1:
        return _serialize_drive_bays(arrays[0])
    return [_serialize_drive_bays(array) for array in arrays]


def _serialize_inline_drive(drive: InlineDriveSpec) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if drive.slug is not None:
        out["slug"] = drive.slug
    if drive.name is not None:
        out["name"] = drive.name
    if drive.form_factor is not None:
        out["formFactor"] = drive.form_factor
    if drive.interface is not None:
        out["interface"] = drive.interface
    if drive.speed_gbps is not None:
        out["speedGbps"] = drive.speed_gbps
    if drive.pcie_gen is not None:
        out["pcieGen"] = drive.pcie_gen
    if drive.pcie_lanes is not None:
        out["pcieLanes"] = drive.pcie_lanes
    if drive.adapter is not None:
        out["adapter"] = drive.adapter
    return out


def _serialize_drive_bays(array: DriveBayArray) -> dict[str, Any]:
    result: dict[str, Any] = {
        "formFactor": array.form_factor,
        "count": array.count,
    }
    if array.accepted_form_factors:
        result["acceptedFormFactors"] = list(array.accepted_form_factors)
    if array.rows is not None:
        result["rows"] = array.rows
    if array.cols is not None:
        result["cols"] = array.cols
    result["orientation"] = array.orientation
    result["face"] = array.face
    if array.hot_swap is not None:
        result["hotSwap"] = array.hot_swap
    if array.bbox is not None:
        result["dxMm"] = array.bbox.x_mm
        result["dyMm"] = array.bbox.y_mm
        result["widthMm"] = array.bbox.w_mm
        result["heightMm"] = array.bbox.h_mm
    if array.media is not None:
        result["media"] = array.media
    if array.supported_interfaces:
        result["supportedInterfaces"] = list(array.supported_interfaces)
    if array.max_speed_gbps is not None:
        result["maxSpeedGbps"] = array.max_speed_gbps
    if array.pcie_gen is not None:
        result["pcieGen"] = array.pcie_gen
    if array.pcie_lanes is not None:
        result["pcieLanes"] = array.pcie_lanes
    if array.slots:
        bay_offset = 1 if any(slot.bay == 0 for slot in array.slots) else 0
        slots_out: list[dict[str, Any]] = []
        for slot in array.slots:
            entry: dict[str, Any] = {"bay": slot.bay + bay_offset}
            if slot.populated is not None:
                entry["populated"] = slot.populated
            if slot.media is not None:
                entry["media"] = slot.media
            if slot.label is not None:
                entry["label"] = slot.label
            if slot.capacity is not None:
                entry["capacity"] = slot.capacity
            if slot.drive is not None:
                entry["drive"] = (
                    slot.drive
                    if isinstance(slot.drive, str)
                    else _serialize_inline_drive(slot.drive)
                )
            if slot.adapter is not None:
                entry["adapter"] = slot.adapter
            slots_out.append(entry)
        result["slots"] = slots_out
    return result


def _attach_port_capabilities(entry: dict[str, Any], port: PortSpec) -> None:
    if port.rotation_deg is not None:
        entry["rotationDeg"] = port.rotation_deg
    if port.direction is not None:
        entry["direction"] = port.direction
    if port.gender is not None:
        entry["gender"] = port.gender
    if port.supported_cables:
        entry["supportedCables"] = list(port.supported_cables)
    if port.max_speed_gbps is not None:
        entry["maxSpeedGbps"] = port.max_speed_gbps
    if port.max_power_watts is not None:
        entry["maxPowerWatts"] = port.max_power_watts
    if port.poe_watts is not None:
        entry["poeWatts"] = port.poe_watts
    if port.max_bandwidth_gbps is not None:
        entry["maxBandwidthGbps"] = port.max_bandwidth_gbps
    if port.outlet_bank is not None:
        entry["outletBank"] = port.outlet_bank
    if port.switched is not None:
        entry["switched"] = port.switched
    if port.battery_backed is not None:
        entry["batteryBacked"] = port.battery_backed
    if port.surge_protected is not None:
        entry["surgeProtected"] = port.surge_protected
    if port.impedance_ohms is not None:
        entry["impedanceOhms"] = port.impedance_ohms
    if port.sdi_standard is not None:
        entry["sdiStandard"] = port.sdi_standard
    if port.signal_level is not None:
        entry["signalLevel"] = port.signal_level
    if port.balanced is not None:
        entry["balanced"] = port.balanced
    if port.phantom_power_48v is not None:
        entry["phantomPower48v"] = port.phantom_power_48v
    if port.av_protocol is not None:
        entry["avProtocol"] = port.av_protocol
    if port.dmx_universe is not None:
        entry["dmxUniverse"] = port.dmx_universe


def _serialize_port_spec(port: PortSpec) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "name": port.port_id,
        "connector": downcast_connector(port.physical_connector),
        "category": port.category or default_cable_category(port.physical_connector),
        "face": port.face,
    }
    _attach_port_capabilities(entry, port)
    return entry


def _serialize_port_coord(port: PortSpec) -> dict[str, Any]:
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
    _attach_port_capabilities(entry, port)
    return entry


def _serialize_mount_kit(kit: DeviceMountKitSpec) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if kit.slug is not None:
        out["slug"] = kit.slug
    if kit.name is not None:
        out["name"] = kit.name
    if kit.style is not None:
        out["style"] = kit.style
    if kit.spans_full_width is not None:
        out["spansFullWidth"] = kit.spans_full_width
    if kit.ear_side is not None:
        out["earSide"] = kit.ear_side
    return out


def _serialize_shelf(shelf: RackShelfSpec) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if shelf.mount_style is not None:
        out["mountStyle"] = shelf.mount_style
    if shelf.support_direction is not None:
        out["supportDirection"] = shelf.support_direction
    if shelf.support_u is not None:
        out["supportU"] = shelf.support_u
    if shelf.deck_thickness_mm is not None:
        out["deckThicknessMm"] = shelf.deck_thickness_mm
    if shelf.usable_width_mm is not None:
        out["usableWidthMm"] = shelf.usable_width_mm
    if shelf.clearance_u is not None:
        out["clearanceU"] = shelf.clearance_u
    if shelf.max_load_kg is not None:
        out["maxLoadKg"] = shelf.max_load_kg
    return out


def _serialize_pcie_slot(slot: PcieSlotSpec) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": slot.id,
    }
    if slot.form_factor != "pcie":
        out["formFactor"] = slot.form_factor
    if slot.height is not None:
        out["height"] = slot.height
    if slot.orientation is not None:
        out["orientation"] = slot.orientation
    if slot.max_slot_width is not None:
        out["maxSlotWidth"] = slot.max_slot_width
    if slot.lanes is not None:
        out["lanes"] = slot.lanes
    if slot.pcie_gen is not None:
        out["pcieGen"] = slot.pcie_gen
    if slot.max_power_watts is not None:
        out["maxPowerWatts"] = slot.max_power_watts
    if slot.face is not None:
        out["face"] = slot.face
    if slot.dx_mm is not None:
        out["dxMm"] = slot.dx_mm
    if slot.dy_mm is not None:
        out["dyMm"] = slot.dy_mm
    if slot.nx is not None:
        out["nx"] = slot.nx
    if slot.ny is not None:
        out["ny"] = slot.ny
    return out


def _serialize_module_bay(bay: ModuleBaySpec) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": bay.id,
        "widthMm": bay.width_mm,
    }
    if bay.height_mm is not None:
        out["heightMm"] = bay.height_mm
    if bay.max_bay_span is not None:
        out["maxBaySpan"] = bay.max_bay_span
    if bay.accepted_form_factors:
        out["acceptedFormFactors"] = list(bay.accepted_form_factors)
    if bay.face is not None:
        out["face"] = bay.face
    if bay.bay_kind is not None:
        out["bayKind"] = bay.bay_kind
    if bay.hot_swappable is not None:
        out["hotSwappable"] = bay.hot_swappable
    if bay.dx_mm is not None:
        out["dxMm"] = bay.dx_mm
    if bay.dy_mm is not None:
        out["dyMm"] = bay.dy_mm
    return out


def _serialize_device_power(power: DevicePowerSpec) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if power.max_power_watts is not None:
        out["maxPowerWatts"] = power.max_power_watts
    if power.poe_budget_watts is not None:
        out["poeBudgetWatts"] = power.poe_budget_watts
    if power.psu_count is not None:
        out["psuCount"] = power.psu_count
    if power.psu_redundant is not None:
        out["psuRedundant"] = power.psu_redundant
    if power.psu_hot_swap is not None:
        out["psuHotSwap"] = power.psu_hot_swap
    if power.heat_dissipation_btu_hr is not None:
        out["heatDissipationBtuHr"] = power.heat_dissipation_btu_hr
    if power.ups_battery_backup is not None:
        out["upsBatteryBackup"] = power.ups_battery_backup
    if power.ups_capacity_va is not None:
        out["upsCapacityVa"] = power.ups_capacity_va
    if power.ups_battery_wh is not None:
        out["upsBatteryWh"] = power.ups_battery_wh
    if power.ups_runtime_full_load_min is not None:
        out["upsRuntimeFullLoadMin"] = power.ups_runtime_full_load_min
    if power.ups_runtime_half_load_min is not None:
        out["upsRuntimeHalfLoadMin"] = power.ups_runtime_half_load_min
    if power.nominal_voltage_v is not None:
        out["nominalVoltageV"] = power.nominal_voltage_v
    if power.max_input_amps is not None:
        out["maxInputAmps"] = power.max_input_amps
    return out


def _serialize_storage_drive(drive: StorageDriveSpec) -> dict[str, Any]:
    out: dict[str, Any] = {
        "slug": drive.slug,
        "name": drive.name,
        "formFactor": drive.form_factor,
        "media": drive.media,
        "interface": drive.interface,
    }
    if drive.speed_gbps is not None:
        out["speedGbps"] = drive.speed_gbps
    if drive.pcie_gen is not None:
        out["pcieGen"] = drive.pcie_gen
    if drive.pcie_lanes is not None:
        out["pcieLanes"] = drive.pcie_lanes
    if drive.default_capacity is not None:
        out["defaultCapacity"] = drive.default_capacity
    return out


def _export_component_faceplate_hrefs(
    *,
    catalog_dir: Path,
    out_dir: Path,
    kind: str,
    slug: str,
    front_svg: str | None,
    rear_svg: str | None,
    width_mm: float,
    height_mm: float,
    rasterize_component_svg_fn: RasterizeComponentSvgFn | None,
) -> dict[str, str]:
    if rasterize_component_svg_fn is None:
        return {}
    hrefs: dict[str, str] = {}
    safe_slug = catalog_asset_slug(slug)
    for field_key, face_name, svg_rel in (
        ("imageHref", "front", front_svg),
        ("rearImageHref", "rear", rear_svg),
    ):
        if svg_rel is None:
            continue
        svg_src = resolve_contained_path(catalog_dir, svg_rel, reject_symlinks=True)
        if not svg_src.is_file():
            continue
        rel_href = f"assets/catalog/{kind}/{safe_slug}/{face_name}.png"
        validate_relative_asset_path(rel_href, allowed_exts=(".png",))
        dst_path = out_dir / rel_href
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        rasterize_component_svg_fn(svg_src, dst_path, width_mm, height_mm)
        hrefs[field_key] = rel_href
    return hrefs


def _serialize_add_in_card(
    card: AddInCardSpec,
    *,
    catalog_dir: Path | None = None,
    out_dir: Path | None = None,
    rasterize_component_svg_fn: RasterizeComponentSvgFn | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "slug": card.slug,
        "name": card.name,
    }
    if card.form_factor != "pcie":
        out["formFactor"] = card.form_factor
    if card.height is not None:
        out["height"] = card.height
    if card.slot_width is not None:
        out["slotWidth"] = card.slot_width
    if card.lanes is not None:
        out["lanes"] = card.lanes
    if card.pcie_gen is not None:
        out["pcieGen"] = card.pcie_gen
    if card.power_watts is not None:
        out["powerWatts"] = card.power_watts
    if catalog_dir is not None and out_dir is not None:
        w_mm, h_mm = card_bracket_dimensions_mm(card)
        out.update(
            _export_component_faceplate_hrefs(
                catalog_dir=catalog_dir,
                out_dir=out_dir,
                kind="cards",
                slug=card.slug,
                front_svg=card.front_svg,
                rear_svg=card.rear_svg,
                width_mm=w_mm,
                height_mm=h_mm,
                rasterize_component_svg_fn=rasterize_component_svg_fn,
            )
        )
    out["ports"] = [_serialize_port_coord(port) for port in card.ports]
    return out


def _serialize_module(
    module: ModuleSpec,
    *,
    catalog_dir: Path | None = None,
    out_dir: Path | None = None,
    rasterize_component_svg_fn: RasterizeComponentSvgFn | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "slug": module.slug,
        "name": module.name,
        "widthMm": module.width_mm,
    }
    if module.height_mm is not None:
        out["heightMm"] = module.height_mm
    if module.bay_span is not None:
        out["baySpan"] = module.bay_span
    if module.form_factor is not None:
        out["formFactor"] = module.form_factor
    if catalog_dir is not None and out_dir is not None:
        w_mm, h_mm = module_dimensions_mm(module)
        out.update(
            _export_component_faceplate_hrefs(
                catalog_dir=catalog_dir,
                out_dir=out_dir,
                kind="modules",
                slug=module.slug,
                front_svg=module.front_svg,
                rear_svg=module.rear_svg,
                width_mm=w_mm,
                height_mm=h_mm,
                rasterize_component_svg_fn=rasterize_component_svg_fn,
            )
        )
    out["ports"] = [_serialize_port_coord(port) for port in module.ports]
    return out


def _serialize_shelf_item(
    item: ShelfItemCatalogSpec,
    *,
    catalog_dir: Path | None = None,
    out_dir: Path | None = None,
    rasterize_component_svg_fn: RasterizeComponentSvgFn | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {"slug": item.slug}
    if item.manufacturer is not None:
        out["manufacturer"] = item.manufacturer
    out["name"] = item.name
    out["widthMm"] = item.width_mm
    out["heightMm"] = item.height_mm
    if item.depth_mm is not None:
        out["depthMm"] = item.depth_mm
    if item.weight_kg is not None:
        out["weightKg"] = item.weight_kg
    if catalog_dir is not None and out_dir is not None:
        out.update(
            _export_component_faceplate_hrefs(
                catalog_dir=catalog_dir,
                out_dir=out_dir,
                kind="shelf-items",
                slug=item.slug,
                front_svg=item.front_svg,
                rear_svg=item.rear_svg,
                width_mm=item.width_mm,
                height_mm=item.height_mm,
                rasterize_component_svg_fn=rasterize_component_svg_fn,
            )
        )
    serialized_bays = _serialize_drive_bay_arrays(item.drive_bays)
    if serialized_bays is not None:
        out["driveBays"] = serialized_bays
    if item.power is not None:
        power_out = _serialize_device_power(item.power)
        if power_out:
            out["power"] = power_out
    out["ports"] = [_serialize_port_coord(port) for port in item.ports]
    return out


def _serialize_cable_adapter(adapter: CableAdapterCatalogSpec) -> dict[str, Any]:
    out: dict[str, Any] = {
        "slug": adapter.slug,
        "name": adapter.name,
        "from": adapter.from_connector,
        "to": adapter.to_connector,
    }
    if adapter.label is not None:
        out["label"] = adapter.label
    if adapter.max_speed_gbps is not None:
        out["maxSpeedGbps"] = adapter.max_speed_gbps
    if adapter.max_bandwidth_gbps is not None:
        out["maxBandwidthGbps"] = adapter.max_bandwidth_gbps
    if adapter.max_power_watts is not None:
        out["maxPowerWatts"] = adapter.max_power_watts
    return out


def _serialize_cable_catalog(cable: CableCatalogSpec) -> dict[str, Any]:
    out: dict[str, Any] = {
        "slug": cable.slug,
        "name": cable.name,
        "manufacturer": cable.manufacturer,
        "type": cable.type,
        "lengthM": cable.length_m,
        "fromConnector": cable.from_connector,
        "toConnector": cable.to_connector,
    }
    if cable.od_mm is not None:
        out["odMm"] = cable.od_mm
    if cable.min_bend_radius_mm is not None:
        out["minBendRadiusMm"] = cable.min_bend_radius_mm
    if cable.unidirectional is not None:
        out["unidirectional"] = cable.unidirectional
    if cable.max_speed_gbps is not None:
        out["maxSpeedGbps"] = cable.max_speed_gbps
    if cable.max_bandwidth_gbps is not None:
        out["maxBandwidthGbps"] = cable.max_bandwidth_gbps
    if cable.impedance_ohms is not None:
        out["impedanceOhms"] = cable.impedance_ohms
    if cable.sdi_standard is not None:
        out["sdiStandard"] = cable.sdi_standard
    if cable.max_distance_m is not None:
        out["maxDistanceM"] = cable.max_distance_m
    return out


def _serialize_enclosure_fan(fan: EnclosureFanSpec) -> dict[str, Any]:
    out: dict[str, Any] = {"count": fan.count}
    if fan.diameter_mm is not None:
        out["diameterMm"] = fan.diameter_mm
    if fan.placement is not None:
        out["placement"] = fan.placement
    if fan.airflow is not None:
        out["airflow"] = fan.airflow
    return out


def _serialize_enclosure_panel(panel: EnclosurePanelSpec) -> dict[str, Any]:
    out: dict[str, Any] = {"material": panel.material}
    if panel.color is not None:
        out["color"] = panel.color
    if panel.opacity is not None:
        out["opacity"] = panel.opacity
    if panel.lockable is not None:
        out["lockable"] = panel.lockable
    if panel.hinge_side is not None:
        out["hingeSide"] = panel.hinge_side
    if panel.fans is not None:
        out["fans"] = _serialize_enclosure_fan(panel.fans)
    if panel.label is not None:
        out["label"] = panel.label
    return out


def _serialize_rack_enclosure(enclosure: RackEnclosureSpec) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if enclosure.front_door is not None:
        out["frontDoor"] = _serialize_enclosure_panel(enclosure.front_door)
    if enclosure.rear_door is not None:
        out["rearDoor"] = _serialize_enclosure_panel(enclosure.rear_door)
    if enclosure.left_panel is not None:
        out["leftPanel"] = _serialize_enclosure_panel(enclosure.left_panel)
    if enclosure.right_panel is not None:
        out["rightPanel"] = _serialize_enclosure_panel(enclosure.right_panel)
    if enclosure.top_panel is not None:
        out["topPanel"] = _serialize_enclosure_panel(enclosure.top_panel)
    return out


def _serialize_rack_model(rack: RackModelSpec) -> dict[str, Any]:
    out: dict[str, Any] = {"slug": rack.slug}
    if rack.manufacturer is not None:
        out["manufacturer"] = rack.manufacturer
    out["name"] = rack.name
    out["uHeight"] = rack.u_height
    out["widthMm"] = rack.width_mm
    out["depthMm"] = rack.depth_mm
    out["usableDepthMm"] = rack.usable_depth_mm
    if rack.side_cable_clearance_mm is not None:
        out["sideCableClearanceMm"] = rack.side_cable_clearance_mm
    if rack.left_cable_clearance_mm is not None:
        out["leftCableClearanceMm"] = rack.left_cable_clearance_mm
    if rack.right_cable_clearance_mm is not None:
        out["rightCableClearanceMm"] = rack.right_cable_clearance_mm
    if rack.color is not None:
        out["color"] = rack.color
    if rack.finish is not None:
        out["finish"] = rack.finish
    out["enclosure"] = _serialize_rack_enclosure(rack.enclosure)
    return out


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
    if revision.width_mm is not None:
        metadata["widthMm"] = revision.width_mm
    if revision.height_mm is not None:
        metadata["heightMm"] = revision.height_mm
    if revision.depth_mm is not None:
        metadata["depthMm"] = revision.depth_mm
    if revision.mount_kit is not None:
        kit_out = _serialize_mount_kit(revision.mount_kit)
        if kit_out:
            metadata["mountKit"] = kit_out
    if revision.shelf is not None:
        shelf_out = _serialize_shelf(revision.shelf)
        if shelf_out:
            metadata["shelf"] = shelf_out
    serialized_bays = _serialize_drive_bay_arrays(revision.drive_bay_arrays)
    if serialized_bays is not None:
        metadata["driveBays"] = serialized_bays
    if revision.pcie_slots:
        metadata["pcieSlots"] = [_serialize_pcie_slot(slot) for slot in revision.pcie_slots]
    if revision.module_bays:
        metadata["moduleBays"] = [_serialize_module_bay(bay) for bay in revision.module_bays]
    if revision.power is not None:
        power_out = _serialize_device_power(revision.power)
        if power_out:
            metadata["power"] = power_out
    return metadata


def build_zero_u_pdu_spec(
    device: DeviceDefinition,
    revision: DeviceRevision,
    *,
    export_slug: str | None = None,
    image_href: str | None = None,
) -> dict[str, Any]:
    """Project a 0U vertical PDU revision into rack-design ZeroUPduCatalogSpec."""
    slug = export_slug or make_export_slug(device.slug, revision.rev_id)
    out: dict[str, Any] = {
        "slug": slug,
        "manufacturer": device.manufacturer,
        "name": f"{device.manufacturer} {device.model}",
        "heightMm": revision.height_mm,
        "widthMm": revision.width_mm,
    }
    if revision.depth_mm is not None:
        out["depthMm"] = revision.depth_mm
    if revision.weight_kg is not None:
        out["weightKg"] = revision.weight_kg
    if image_href is not None:
        out["imageHref"] = image_href
    if revision.power is not None:
        power_out = _serialize_device_power(revision.power)
        if power_out:
            out["power"] = power_out
    out["ports"] = [
        _serialize_port_coord(port)
        for port in revision.ports
        if port.dx_mm is not None or port.nx is not None
    ]
    return out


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
        ports_out.append(_serialize_port_coord(port))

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
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    image = open_image_safe(src_path)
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
    rasterize_component_svg_fn: RasterizeComponentSvgFn | None = None,
) -> str | None:
    filename = f"{face}.png" if variant_name == "default" else f"{face}-{variant_name}.png"
    rel_href = f"assets/{export_slug}/{filename}"
    validate_relative_asset_path(rel_href, allowed_exts=(".png",))
    dst_path = out_dir / rel_href

    if asset_ref.svg is not None:
        svg_src = resolve_contained_path(rev_dir, asset_ref.svg)
        if svg_src.is_file():
            if (
                revision.u_height == 0
                and revision.width_mm is not None
                and revision.height_mm is not None
                and rasterize_component_svg_fn is not None
            ):
                dst_path.parent.mkdir(parents=True, exist_ok=True)
                rasterize_component_svg_fn(svg_src, dst_path, revision.width_mm, revision.height_mm)
                return rel_href
            if revision.u_height >= 1 and rasterize_svg_fn is not None:
                dst_path.parent.mkdir(parents=True, exist_ok=True)
                rasterize_svg_fn(svg_src, dst_path, revision.u_height, "clear-opening")
                return rel_href

    if asset_ref.raster is not None:
        raster_src = resolve_contained_path(rev_dir, asset_ref.raster)
        if raster_src.is_file():
            if revision.u_height == 0:
                dst_path.parent.mkdir(parents=True, exist_ok=True)
                open_image_safe(raster_src).save(dst_path, format="PNG")
            else:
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
    rasterize_component_svg_fn: RasterizeComponentSvgFn | None = None,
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
                rasterize_component_svg_fn=rasterize_component_svg_fn,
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
        "cropFrame": "vertical-0u" if revision.u_height == 0 else "clear-opening",
        "svgSources": svg_sources,
    }
    return placement, faceplates


def _write_json(path: Path, payload: dict[str, Any] | list[dict[str, Any]]) -> None:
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
    rasterize_component_svg_fn: RasterizeComponentSvgFn | None,
    index_devices: list[dict[str, Any]],
    default_aliases: dict[str, str],
    zero_u_pdus: list[dict[str, Any]],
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
            rasterize_component_svg_fn=rasterize_component_svg_fn,
        )

        payload: dict[str, Any] = {
            "schemaVersion": RACK_DESIGN_SCHEMA_VERSION,
            "sourceSchemaVersion": revision.schema_version,
            "deviceSlug": device.slug,
            "revId": rev_id,
            "label": revision.label,
            "metadata": build_device_metadata(device, revision, export_slug=export_slug),
            "overlay": build_port_overlay(device, revision, export_slug=export_slug),
            "placementDefaults": placement,
            "faceplates": faceplates,
        }
        if revision.u_height == 0:
            zero_u_spec = build_zero_u_pdu_spec(
                device,
                revision,
                export_slug=export_slug,
                image_href=placement.get("imageHref"),
            )
            payload["zeroUPdu"] = zero_u_spec
            zero_u_pdus.append(zero_u_spec)

        payload_rel = f"devices/{export_slug}.json"
        _write_json(out_dir / payload_rel, payload)

        is_default = rev_id == device.default_revision
        index_devices.append(
            {
                "slug": export_slug,
                "deviceSlug": device.slug,
                "revId": rev_id,
                "sourceSchemaVersion": revision.schema_version,
                "isDefaultRevision": is_default,
                "manufacturer": device.manufacturer,
                "model": device.model,
                "uHeight": revision.u_height,
                "payloadPath": payload_rel,
            }
        )

        if include_default_aliases and is_default:
            default_aliases[device.slug] = export_slug
            alias_payload: dict[str, Any] = {
                **payload,
                "aliasOf": export_slug,
                "metadata": build_device_metadata(device, revision, export_slug=device.slug),
                "overlay": build_port_overlay(device, revision, export_slug=device.slug),
            }
            if revision.u_height == 0:
                alias_zero_u = build_zero_u_pdu_spec(
                    device,
                    revision,
                    export_slug=device.slug,
                    image_href=placement.get("imageHref"),
                )
                alias_payload["zeroUPdu"] = alias_zero_u
                zero_u_pdus.append(alias_zero_u)
            _write_json(out_dir / f"devices/{device.slug}.json", alias_payload)


def export_rack_design(
    *,
    library_dir: Path,
    out_dir: Path,
    device_slug: str | None = None,
    include_default_aliases: bool = True,
    rasterize_svg_fn: RasterizeSvgFn | None = None,
    rasterize_component_svg_fn: RasterizeComponentSvgFn | None = None,
) -> dict[str, Any]:
    """Export library devices to a deterministic rack-design bundle under ``out_dir``."""
    devices = list_devices(library_dir)
    if device_slug is not None:
        devices = [d for d in devices if d.device.slug == device_slug]
        if not devices:
            msg = f"Device {device_slug!r} not found in {library_dir}"
            raise LibraryError(msg)

    effective_component_rasterizer: RasterizeComponentSvgFn | None = rasterize_component_svg_fn
    if effective_component_rasterizer is None and rasterize_svg_fn is not None:

        def _default_component_rasterizer(
            svg_p: Path, png_p: Path, w_mm: float, h_mm: float
        ) -> None:
            rasterize_component_svg_to_png(svg_p, png_p, width_mm=w_mm, height_mm=h_mm)

        effective_component_rasterizer = _default_component_rasterizer

    index_devices: list[dict[str, Any]] = []
    default_aliases: dict[str, str] = {}
    zero_u_pdus: list[dict[str, Any]] = []

    for loaded in devices:
        _export_loaded_device(
            loaded,
            out_dir=out_dir,
            include_default_aliases=include_default_aliases,
            rasterize_svg_fn=rasterize_svg_fn,
            rasterize_component_svg_fn=effective_component_rasterizer,
            index_devices=index_devices,
            default_aliases=default_aliases,
            zero_u_pdus=zero_u_pdus,
        )

    catalog = load_catalog(library_dir)
    catalog_dir = library_dir / "catalog"
    catalog_exports: tuple[tuple[str, str, list[dict[str, Any]]], ...] = (
        ("drives", "catalog/drives.json", [_serialize_storage_drive(d) for d in catalog.drives]),
        (
            "cards",
            "catalog/cards.json",
            [
                _serialize_add_in_card(
                    c,
                    catalog_dir=catalog_dir,
                    out_dir=out_dir,
                    rasterize_component_svg_fn=effective_component_rasterizer,
                )
                for c in catalog.cards
            ],
        ),
        (
            "modules",
            "catalog/modules.json",
            [
                _serialize_module(
                    m,
                    catalog_dir=catalog_dir,
                    out_dir=out_dir,
                    rasterize_component_svg_fn=effective_component_rasterizer,
                )
                for m in catalog.modules
            ],
        ),
        (
            "shelfItems",
            "catalog/shelf-items.json",
            [
                _serialize_shelf_item(
                    s,
                    catalog_dir=catalog_dir,
                    out_dir=out_dir,
                    rasterize_component_svg_fn=effective_component_rasterizer,
                )
                for s in catalog.shelf_items
            ],
        ),
        (
            "adapters",
            "catalog/adapters.json",
            [_serialize_cable_adapter(a) for a in catalog.adapters],
        ),
        (
            "racks",
            "catalog/racks.json",
            [_serialize_rack_model(r) for r in catalog.racks],
        ),
        (
            "cables",
            "catalog/cables.json",
            [_serialize_cable_catalog(c) for c in catalog.cables],
        ),
        (
            "zeroUPdus",
            "catalog/zero-u-pdus.json",
            zero_u_pdus,
        ),
    )
    catalog_index: dict[str, dict[str, Any]] = {}
    for key, rel_path, items in catalog_exports:
        _write_json(out_dir / rel_path, items)
        catalog_index[key] = {"count": len(items), "path": rel_path}

    index_payload: dict[str, Any] = {
        "schemaVersion": RACK_DESIGN_SCHEMA_VERSION,
        "generatedBy": "rack-design-library",
        "devices": index_devices,
        "defaultAliases": default_aliases,
        "catalog": catalog_index,
    }
    _write_json(out_dir / "index.json", index_payload)
    return index_payload
