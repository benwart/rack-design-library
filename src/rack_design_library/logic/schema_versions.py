"""Multi-version SemVer schema registry, versioned parsers, upcasters, and YAML migrator."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError

from rack_design_library.models import (
    CURRENT_SCHEMA_VERSION,
    LEGACY_SCHEMA_VERSION,
    SUPPORTED_SCHEMA_VERSIONS,
    AddInCardSpec,
    CableAdapterCatalogSpec,
    CableCatalogSpec,
    DeviceDefinition,
    DeviceRevision,
    ModuleSpec,
    RackModelSpec,
    ShelfItemCatalogSpec,
    StorageDriveSpec,
    SupportedSchemaVersion,
    normalize_schema_version,
    parse_semver,
)

_CATALOG_FILE_MODELS: dict[str, type[BaseModel]] = {
    "drives.yaml": StorageDriveSpec,
    "cards.yaml": AddInCardSpec,
    "modules.yaml": ModuleSpec,
    "shelf-items.yaml": ShelfItemCatalogSpec,
    "adapters.yaml": CableAdapterCatalogSpec,
    "racks.yaml": RackModelSpec,
    "cables.yaml": CableCatalogSpec,
}


class SchemaVersionError(ValueError):
    """Raised when a YAML file declares an unsupported or invalid schema_version."""


@dataclass(frozen=True)
class SchemaVersionDescriptor:
    version: SupportedSchemaVersion
    label: str
    description: str


SCHEMA_REGISTRY: dict[SupportedSchemaVersion, SchemaVersionDescriptor] = {
    "1.0.0": SchemaVersionDescriptor(
        version="1.0.0",
        label="v1.0.0 (base)",
        description="Original EIA-310 device/revision schema (legacy integer 1 normalizes here).",
    ),
    "1.1.0": SchemaVersionDescriptor(
        version="1.1.0",
        label="v1.1.0 (Pro-AV & catalogs)",
        description=(
            "Adds port capabilities and outlet metadata, Pro-AV audio/video/lighting connectors "
            "(displayport, smpte-311m, opticalcon, xlr-3/5, trs/ts, rca, speakon, db25, phoenix, "
            "ethercon, powercon-20a/true1), Pro-AV cable types and signal metadata, 0U vertical "
            "port-bearing PDUs, AC connectors (c8, nema-5-20, nema-l5-30), UPS/PDU power metadata, "
            "cable adapters, M.2/combo/multi-array drive bays, PCIe slots/cards, sub-width mount "
            "kits, module bays/modules, rack shelves/items with drive bays and power, "
            "rack/cabinet enclosures, and component catalogs (synced with rack-design v1.16.0)."
        ),
    ),
    "2.0.0": SchemaVersionDescriptor(
        version="2.0.0",
        label="v2.0.0 (current)",
        description=(
            "Integrates rack-design v2.0.0 standardized physical port dimensions (PORT_STANDARDS), "
            "unified 50-connector mm-accurate SVG port vectors, per-port rotation_deg "
            "(0/90/180/270), and physical port overlap/bounds validation."
        ),
    ),
}

MigrationFn = Callable[[dict[str, Any]], dict[str, Any]]


def _migrate_1_0_0_to_1_1_0(raw: dict[str, Any]) -> dict[str, Any]:
    upgraded = deepcopy(raw)
    upgraded["schema_version"] = "1.1.0"
    return upgraded


def _migrate_1_1_0_to_2_0_0(raw: dict[str, Any]) -> dict[str, Any]:
    upgraded = deepcopy(raw)
    upgraded["schema_version"] = "2.0.0"
    return upgraded


# Ordered step-by-step migration registry
MIGRATIONS: dict[tuple[SupportedSchemaVersion, SupportedSchemaVersion], MigrationFn] = {
    ("1.0.0", "1.1.0"): _migrate_1_0_0_to_1_1_0,
    ("1.1.0", "2.0.0"): _migrate_1_1_0_to_2_0_0,
}


def resolve_declared_schema_version(raw: dict[str, Any]) -> SupportedSchemaVersion:
    """Resolve and validate ``schema_version`` from a parsed YAML mapping."""
    declared = raw.get("schema_version")
    if declared is None:
        return LEGACY_SCHEMA_VERSION
    try:
        return normalize_schema_version(declared)
    except ValueError as exc:
        raise SchemaVersionError(str(exc)) from exc


def parse_and_upcast_device(raw: dict[str, Any]) -> DeviceDefinition:
    """Validate a raw device.yaml mapping by its declared version and return DeviceDefinition."""
    declared = resolve_declared_schema_version(raw)
    normalized = {**raw, "schema_version": declared}
    return DeviceDefinition.model_validate(normalized)


def parse_and_upcast_revision(raw: dict[str, Any]) -> DeviceRevision:
    """Validate a raw revision.yaml mapping by its declared version and upcast in memory.

    Files declaring ``1.0.0`` (or legacy integer ``1``) are validated strictly against
    ``1.0.0`` rules before returning the canonical ``DeviceRevision`` model with
    ``schema_version == '1.0.0'`` preserved for reporting and export provenance.
    """
    declared = resolve_declared_schema_version(raw)
    normalized = {**raw, "schema_version": declared}
    return DeviceRevision.model_validate(normalized)


def parse_and_upcast_catalog_file(
    raw: dict[str, Any],
    model_cls: type[BaseModel],
) -> tuple[SupportedSchemaVersion, list[Any]]:
    """Validate a catalog YAML file header and items against its declared schema_version."""
    extra_keys = set(raw) - {"schema_version", "items"}
    if extra_keys:
        msg = f"Unexpected keys {sorted(extra_keys)} in catalog file"
        raise SchemaVersionError(msg)
    declared = resolve_declared_schema_version(raw)
    raw_items = raw.get("items", [])
    if not isinstance(raw_items, list):
        msg = "Catalog file 'items' must be a list"
        raise SchemaVersionError(msg)
    items = [model_cls.model_validate(entry) for entry in raw_items]
    return declared, items


def upgrade_mapping(
    raw: dict[str, Any],
    *,
    target_version: str = CURRENT_SCHEMA_VERSION,
) -> tuple[dict[str, Any], SupportedSchemaVersion, SupportedSchemaVersion, bool]:
    """Upgrade a YAML mapping to ``target_version`` via registered migration steps.

    Returns ``(new_mapping, from_version, to_version, changed)``.
    """
    clean_target = normalize_schema_version(target_version)
    from_version = resolve_declared_schema_version(raw)
    raw_version_value = raw.get("schema_version")

    if parse_semver(from_version) > parse_semver(clean_target):
        msg = f"Cannot downgrade schema_version from {from_version!r} to {clean_target!r}"
        raise SchemaVersionError(msg)

    current_data = deepcopy(raw)
    current_ver: SupportedSchemaVersion = from_version
    changed = False

    if current_ver == clean_target:
        # Normalize legacy integer `1` -> `"1.0.0"` if upgrading to 1.0.0
        if raw_version_value != clean_target:
            current_data["schema_version"] = clean_target
            changed = True
        return current_data, from_version, clean_target, changed

    versions_ordered = list(SUPPORTED_SCHEMA_VERSIONS)
    idx = versions_ordered.index(current_ver)
    target_idx = versions_ordered.index(clean_target)
    while idx < target_idx:
        next_ver = versions_ordered[idx + 1]
        step = MIGRATIONS.get((current_ver, next_ver))
        if step is None:
            msg = f"No migration registered from {current_ver!r} to {next_ver!r}"
            raise SchemaVersionError(msg)
        current_data = step(current_data)
        current_ver = next_ver
        changed = True
        idx += 1

    return current_data, from_version, current_ver, changed


@dataclass(frozen=True)
class UpgradeResult:
    path: Path
    from_version: SupportedSchemaVersion
    to_version: SupportedSchemaVersion
    changed: bool


def _assert_contained_non_symlink(
    root: Path,
    candidate: Path,
    resolved_root: Path,
) -> None:
    if candidate.is_symlink():
        msg = f"Refusing to upgrade symlinked file: {candidate}"
        raise SchemaVersionError(msg)
    current = candidate.parent
    while current != root and current != current.parent:
        if current.is_symlink():
            msg = f"Refusing to traverse symlinked directory {current} under {root}"
            raise SchemaVersionError(msg)
        current = current.parent
    resolved_candidate = candidate.resolve(strict=True)
    if not resolved_candidate.is_relative_to(resolved_root):
        msg = f"Refusing to upgrade path escaping root {resolved_root}: {candidate}"
        raise SchemaVersionError(msg)


def _discover_upgrade_targets(target: Path) -> list[Path]:
    if target.is_symlink():
        msg = f"Refusing to upgrade symlinked path: {target}"
        raise SchemaVersionError(msg)
    if target.is_file():
        return [target]
    if not target.is_dir():
        msg = f"Upgrade target path does not exist: {target}"
        raise FileNotFoundError(msg)

    catalog_dir = target / "catalog"
    if catalog_dir.is_symlink():
        msg = f"Refusing to traverse symlinked catalog directory: {catalog_dir}"
        raise SchemaVersionError(msg)

    resolved_root = target.resolve(strict=True)
    found: list[Path] = []
    for candidate in sorted(target.rglob("*.yaml")):
        if any(part.startswith(".") for part in candidate.relative_to(target).parts):
            continue
        is_known = candidate.name in ("device.yaml", "revision.yaml") or (
            candidate.parent.name == "catalog" and candidate.name in _CATALOG_FILE_MODELS
        )
        if not is_known:
            continue
        _assert_contained_non_symlink(target, candidate, resolved_root)
        found.append(candidate)
    return found


def upgrade_library_files(
    target: Path,
    *,
    to_version: str = CURRENT_SCHEMA_VERSION,
    dry_run: bool = False,
) -> list[UpgradeResult]:
    """Explicitly upgrade YAML files under ``target`` to ``to_version``."""
    clean_target = normalize_schema_version(to_version)
    results: list[UpgradeResult] = []
    for yaml_path in _discover_upgrade_targets(target):
        if yaml_path.is_symlink():
            msg = f"Refusing to upgrade symlinked file: {yaml_path}"
            raise SchemaVersionError(msg)
        raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            msg = f"YAML root must be a mapping in {yaml_path}"
            raise SchemaVersionError(msg)

        # Validate source file before upgrading so invalid files are never silently rewritten
        try:
            if yaml_path.name == "device.yaml":
                parse_and_upcast_device(raw)
            elif yaml_path.name == "revision.yaml":
                parse_and_upcast_revision(raw)
            elif yaml_path.name in _CATALOG_FILE_MODELS:
                parse_and_upcast_catalog_file(raw, _CATALOG_FILE_MODELS[yaml_path.name])
            else:
                msg = f"Unsupported YAML file for upgrade: {yaml_path}"
                raise SchemaVersionError(msg)
        except ValidationError as exc:
            msg = f"Source file {yaml_path} failed validation before upgrade: {exc}"
            raise SchemaVersionError(msg) from exc

        upgraded, from_ver, to_ver, changed = upgrade_mapping(raw, target_version=clean_target)
        if changed and not dry_run:
            if yaml_path.is_symlink():
                msg = f"Refusing to write through symlink: {yaml_path}"
                raise SchemaVersionError(msg)
            yaml_path.write_text(
                yaml.safe_dump(upgraded, sort_keys=False, allow_unicode=True),
                encoding="utf-8",
            )
        results.append(
            UpgradeResult(
                path=yaml_path,
                from_version=from_ver,
                to_version=to_ver,
                changed=changed,
            )
        )
    return results
