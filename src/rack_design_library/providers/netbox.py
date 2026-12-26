"""NetBox devicetype-library YAML importer into rack-design-library models."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Any, cast, get_args

import yaml

from rack_design_library.logic.library import slugify
from rack_design_library.models import (
    AirflowDirection,
    DeviceDefinition,
    DeviceRevision,
    ModuleBaySpec,
    NetBoxProvenance,
    PortRole,
    PortSpec,
    ViewFace,
    make_export_slug,
    validate_slug,
)

_WEIGHT_FACTORS_TO_KG: dict[str, float] = {
    "kg": 1.0,
    "g": 0.001,
    "lb": 0.45359237,
    "oz": 0.028349523125,
}
_VALID_AIRFLOWS: frozenset[str] = frozenset(get_args(AirflowDirection))
_PORT_ID_DISALLOWED = re.compile(r"[^a-zA-Z0-9_.:/-]+")
_BAY_ID_DISALLOWED = re.compile(r"[^a-zA-Z0-9_-]+")
_MULTI_DASH = re.compile(r"-{2,}")
_DEFAULT_MODULE_BAY_WIDTH_MM: float = 108.0

_NETBOX_SPEED_GBPS_MAP: dict[str, float] = {
    "100base-tx": 0.1,
    "1000base-t": 1.0,
    "1000base-x-sfp": 1.0,
    "2.5gbase-t": 2.5,
    "5gbase-t": 5.0,
    "10gbase-t": 10.0,
    "10gbase-x-sfpp": 10.0,
    "25gbase-x-sfp28": 25.0,
    "40gbase-x-qsfpp": 40.0,
    "50gbase-x-sfp56": 50.0,
    "50gbase-x-qsfp28": 50.0,
    "100gbase-x-qsfp28": 100.0,
    "200gbase-x-qsfp56": 200.0,
    "400gbase-x-qsfpdd": 400.0,
    "400gbase-x-osfp": 400.0,
}

# Maps NetBox component `type` values to valid library `physical_connector` strings
# matching ^[a-z0-9+_-]{1,32}$ that downcast cleanly via models.downcast_connector.
_NETBOX_TYPE_MAP: dict[str, str] = {
    # Copper ethernet
    "100base-tx": "rj45",
    "1000base-t": "1000base-t",
    "2.5gbase-t": "rj45",
    "5gbase-t": "rj45",
    "10gbase-t": "10gbase-t",
    "8p8c": "rj45",
    "rj-45": "rj45",
    "rj45": "rj45",
    # SFP / SFP+ / SFP28 / SFP56
    "1000base-x-sfp": "1000base-x-sfp",
    "10gbase-x-sfpp": "10gbase-x-sfpp",
    "25gbase-x-sfp28": "25gbase-x-sfp28",
    "50gbase-x-sfp56": "sfp56",
    # QSFP / QSFP+ / QSFP28 / QSFP-DD / OSFP
    "40gbase-x-qsfpp": "40gbase-x-qsfpp",
    "50gbase-x-qsfp28": "qsfp28",
    "100gbase-x-qsfp28": "100gbase-x-qsfp28",
    "200gbase-x-qsfp56": "qsfp56",
    "400gbase-x-qsfpdd": "qsfp-dd",
    "400gbase-x-osfp": "osfp",
    # Fiber patch
    "lc": "lc",
    "lc-pc": "lc",
    "lc-upc": "lc-upc",
    "lc-apc": "lc-apc",
    "sc": "sc",
    "sc-pc": "sc",
    "sc-upc": "sc-upc",
    "sc-apc": "sc-apc",
    # Power
    "iec-60320-c13": "iec-60320-c13",
    "iec-60320-c14": "iec-60320-c14",
    "iec-60320-c15": "c15",
    "iec-60320-c16": "c16",
    "iec-60320-c19": "iec-60320-c19",
    "iec-60320-c20": "iec-60320-c20",
    "nema-5-15p": "nema-5-15p",
    "nema-5-15r": "nema-5-15r",
    "nema-5-20p": "nema-5-20",
    "nema-5-20r": "nema-5-20",
    # Console / USB / AV
    "de-9": "de-9",
    "db-25": "console",
    "usb-a": "usb-a",
    "usb-c": "usb-c",
    "usb-mini-b": "usb-mini-b",
    "usb-micro-b": "console",
    "bnc": "bnc",
}

_SECTION_SPECS: tuple[tuple[str, PortRole, ViewFace], ...] = (
    ("interfaces", "interface", "front"),
    ("power-ports", "power", "rear"),
    ("console-ports", "console", "rear"),
    ("front-ports", "front-port", "front"),
    ("rear-ports", "rear-port", "rear"),
)


class NetBoxImportError(Exception):
    """Raised when a NetBox devicetype-library YAML cannot be imported."""


def convert_weight_to_kg(weight: float | int, weight_unit: str | None) -> float:
    """Convert a NetBox weight + unit (kg, g, lb, oz) to kilograms."""
    numeric = float(weight)
    if numeric <= 0:
        msg = f"NetBox weight must be positive, got {weight!r}"
        raise NetBoxImportError(msg)
    unit = (weight_unit or "kg").strip().lower()
    factor = _WEIGHT_FACTORS_TO_KG.get(unit)
    if factor is None:
        msg = f"Unsupported NetBox weight_unit {weight_unit!r}; expected kg, g, lb, or oz"
        raise NetBoxImportError(msg)
    return round(numeric * factor, 4)


def _parse_u_height(raw_u_height: Any) -> int:
    if isinstance(raw_u_height, bool) or not isinstance(raw_u_height, (int, float)):
        msg = f"Invalid NetBox u_height {raw_u_height!r}: expected integer rack units"
        raise NetBoxImportError(msg)
    as_float = float(raw_u_height)
    if not as_float.is_integer() or as_float < 1 or as_float > 60:
        msg = (
            f"Unsupported NetBox u_height {raw_u_height!r}: "
            "rack-design-library requires whole rack units between 1 and 60"
        )
        raise NetBoxImportError(msg)
    return int(as_float)


def _parse_airflow(raw_airflow: Any) -> AirflowDirection | None:
    if raw_airflow is None:
        return None
    normalized = str(raw_airflow).strip().lower()
    if normalized in _VALID_AIRFLOWS:
        return cast(AirflowDirection, normalized)
    return None


def _map_connector(raw_type: Any, *, role: PortRole, mgmt_only: bool = False) -> str:
    if raw_type is None:
        return "rj45-mgmt" if mgmt_only else "other"
    normalized = str(raw_type).strip().lower()
    mapped = _NETBOX_TYPE_MAP.get(normalized, "other")
    if mgmt_only and mapped in ("rj45", "1000base-t", "10gbase-t"):
        return "rj45-mgmt"
    if role == "console" and mapped == "rj45":
        return "rj45-console"
    return mapped


def _sanitize_port_id(raw_name: str, seen: set[str], role: PortRole) -> tuple[str, str | None]:
    cleaned = _PORT_ID_DISALLOWED.sub("-", raw_name.strip())
    cleaned = _MULTI_DASH.sub("-", cleaned).strip("-")
    if not cleaned:
        cleaned = role
    base = cleaned[:60]
    candidate = base
    suffix = 2
    while candidate in seen:
        tag = f"-{suffix}"
        candidate = f"{base[: 64 - len(tag)]}{tag}"
        suffix += 1
    seen.add(candidate)
    label = raw_name.strip() if candidate != raw_name.strip() else None
    return candidate, label


def _infer_max_speed_gbps(raw_type: Any) -> float | None:
    if raw_type is None:
        return None
    return _NETBOX_SPEED_GBPS_MAP.get(str(raw_type).strip().lower())


def _sanitize_bay_id(raw_name: str, seen: set[str]) -> str:
    cleaned = _BAY_ID_DISALLOWED.sub("-", raw_name.strip())
    cleaned = _MULTI_DASH.sub("-", cleaned).strip("-")
    if not cleaned:
        cleaned = "bay"
    base = cleaned[:60]
    candidate = base
    suffix = 2
    while candidate in seen:
        tag = f"-{suffix}"
        candidate = f"{base[: 64 - len(tag)]}{tag}"
        suffix += 1
    seen.add(candidate)
    return candidate


def _extract_module_bays(data: dict[str, Any]) -> list[ModuleBaySpec]:
    entries = data.get("module-bays")
    if not isinstance(entries, list):
        return []
    bays: list[ModuleBaySpec] = []
    seen_ids: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        raw_name = str(entry.get("name", "")).strip()
        if not raw_name:
            continue
        bay_id = _sanitize_bay_id(raw_name, seen_ids)
        raw_width = entry.get("width_mm")
        width_mm = (
            float(raw_width)
            if isinstance(raw_width, (int, float))
            and not isinstance(raw_width, bool)
            and raw_width > 0
            else _DEFAULT_MODULE_BAY_WIDTH_MM
        )
        bays.append(ModuleBaySpec(id=bay_id, width_mm=width_mm, face="front"))
    return bays


def _extract_ports(data: dict[str, Any]) -> list[PortSpec]:
    ports: list[PortSpec] = []
    seen_ids: set[str] = set()

    for section_key, role, default_face in _SECTION_SPECS:
        entries = data.get(section_key)
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            raw_name = str(entry.get("name", "")).strip()
            if not raw_name:
                continue
            mgmt_only = bool(entry.get("mgmt_only", False))
            face: ViewFace = "rear" if (role == "interface" and mgmt_only) else default_face
            port_id, label = _sanitize_port_id(raw_name, seen_ids, role)
            raw_type = entry.get("type")
            connector = _map_connector(raw_type, role=role, mgmt_only=mgmt_only)
            max_speed_gbps = _infer_max_speed_gbps(raw_type) if role == "interface" else None
            ports.append(
                PortSpec(
                    port_id=port_id,
                    face=face,
                    physical_connector=connector,
                    role=role,
                    label=label,
                    max_speed_gbps=max_speed_gbps,
                )
            )
    return ports


def parse_netbox_yaml(
    data: dict[str, Any],
    *,
    rev_id: str = "rev-a",
    source_url: str | None = None,
    imported_at: str | None = None,
) -> tuple[DeviceDefinition, DeviceRevision]:
    """Convert a parsed NetBox devicetype-library mapping into DeviceDefinition + DeviceRevision."""
    manufacturer = str(data.get("manufacturer", "")).strip()
    model = str(data.get("model", "")).strip()
    if not manufacturer or not model:
        msg = "NetBox YAML must define non-empty 'manufacturer' and 'model'"
        raise NetBoxImportError(msg)

    clean_rev_id = validate_slug(rev_id)
    max_dev_slug_len = 64 - len(clean_rev_id) - 2
    raw_slug = str(data.get("slug") or f"{manufacturer}-{model}")
    device_slug = slugify(raw_slug, max_length=max_dev_slug_len)
    make_export_slug(device_slug, clean_rev_id)

    mfr_slug = slugify(manufacturer)
    u_height = _parse_u_height(data.get("u_height"))
    is_full_depth = bool(data.get("is_full_depth", True))
    airflow = _parse_airflow(data.get("airflow"))

    weight_kg: float | None = None
    if data.get("weight") is not None:
        weight_kg = convert_weight_to_kg(data["weight"], data.get("weight_unit"))

    part_number_raw = data.get("part_number")
    part_number = str(part_number_raw).strip() if part_number_raw else None
    part_numbers = [part_number] if part_number else []

    comments_raw = data.get("comments")
    notes = str(comments_raw).strip() if comments_raw else None

    device = DeviceDefinition(
        manufacturer=manufacturer,
        manufacturer_slug=mfr_slug,
        model=model,
        slug=device_slug,
        default_revision=clean_rev_id,
        summary=notes or "",
    )
    revision = DeviceRevision(
        rev_id=clean_rev_id,
        label=f"{model} ({clean_rev_id})",
        part_numbers=part_numbers,
        notes=notes,
        u_height=u_height,
        is_full_depth=is_full_depth,
        weight_kg=weight_kg,
        airflow=airflow,
        ports=_extract_ports(data),
        module_bays=_extract_module_bays(data),
        netbox=NetBoxProvenance(
            source_slug=str(data.get("slug") or device_slug),
            source_url=source_url,
            imported_at=imported_at or date.today().isoformat(),
            part_number=part_number,
        ),
    )
    return device, revision


def import_netbox_file(
    source: Path,
    *,
    rev_id: str = "rev-a",
    source_url: str | None = None,
    imported_at: str | None = None,
) -> tuple[DeviceDefinition, DeviceRevision]:
    """Read a NetBox YAML file with ``yaml.safe_load`` and convert it to library models."""
    if not source.is_file():
        msg = f"NetBox source file not found: {source}"
        raise NetBoxImportError(msg)
    try:
        raw = yaml.safe_load(source.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        msg = f"Failed to parse NetBox YAML {source}: {exc}"
        raise NetBoxImportError(msg) from exc
    if not isinstance(raw, dict):
        msg = f"NetBox YAML root must be a mapping in {source}"
        raise NetBoxImportError(msg)
    return parse_netbox_yaml(
        raw,
        rev_id=rev_id,
        source_url=source_url,
        imported_at=imported_at,
    )
