"""Multi-revision hardware library storage, loading, validation, and scaffolding."""

from __future__ import annotations

import math
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit, urlunsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from rack_design_library.logic.faceplate_svg import (
    card_bracket_dimensions_mm,
    module_dimensions_mm,
)
from rack_design_library.logic.port_standards import get_port_effective_dimensions
from rack_design_library.logic.schema_versions import (
    SchemaVersionError,
    parse_and_upcast_catalog_file,
    parse_and_upcast_device,
    parse_and_upcast_revision,
    resolve_declared_schema_version,
)
from rack_design_library.models import (
    EAR_WIDTH_MM,
    PANEL_WIDTH_MM,
    RACK_DESIGN_MAX_DEVICE_PORTS,
    U_HEIGHT_MM,
    AddInCardSpec,
    AssetRef,
    CableAdapterCatalogSpec,
    CableCatalogSpec,
    ComponentCatalog,
    DeviceDefinition,
    DeviceRevision,
    FaceVariants,
    LoadedDevice,
    ModuleSpec,
    PortSpec,
    RackModelSpec,
    ShelfItemCatalogSpec,
    StorageDriveSpec,
    make_export_slug,
    validate_slug,
)

RESERVED_LIBRARY_DIRS: frozenset[str] = frozenset({"catalog"})

_CATALOG_SPECS: tuple[tuple[str, str, type[BaseModel]], ...] = (
    ("drives", "drives.yaml", StorageDriveSpec),
    ("cards", "cards.yaml", AddInCardSpec),
    ("modules", "modules.yaml", ModuleSpec),
    ("shelf_items", "shelf-items.yaml", ShelfItemCatalogSpec),
    ("adapters", "adapters.yaml", CableAdapterCatalogSpec),
    ("racks", "racks.yaml", RackModelSpec),
    ("cables", "cables.yaml", CableCatalogSpec),
)

_NON_SLUG_CHARS = re.compile(r"[^a-z0-9_-]+")
_MULTI_DASH = re.compile(r"-{2,}")

_COINCIDENT_CENTER_MM: float = 1.0
_OVERLAP_EPSILON_MM: float = 0.05
_BOUNDS_TOLERANCE_MM: float = 0.5
_MAX_PORT_OVERLAP_DIAGNOSTICS: int = 64


def _validate_port_geometry(
    ports: list[PortSpec],
    *,
    path: str,
    owner_label: str,
    canvas_w_mm: float,
    canvas_h_mm: float,
    bound_min_x: float,
    bound_max_x: float,
    bound_min_y: float,
    bound_max_y: float,
    issues: list[ValidationIssue],
) -> None:
    """Validate pairwise PORT_STANDARDS port overlaps and container bounds."""
    by_face: dict[str, list[tuple[PortSpec, float, float, float, float]]] = {}
    for port in ports:
        x = (
            port.dx_mm
            if port.dx_mm is not None
            else (port.nx * canvas_w_mm if port.nx is not None else None)
        )
        y = (
            port.dy_mm
            if port.dy_mm is not None
            else (port.ny * canvas_h_mm if port.ny is not None else None)
        )
        if x is None or y is None:
            continue
        dims = get_port_effective_dimensions(port.physical_connector, port.rotation_deg)
        by_face.setdefault(port.face, []).append((port, x, y, dims.width_mm, dims.height_mm))

        half_w = dims.width_mm / 2.0
        half_h = dims.height_mm / 2.0
        max_overhang = max(
            bound_min_x - (x - half_w),
            (x + half_w) - bound_max_x,
            bound_min_y - (y - half_h),
            (y + half_h) - bound_max_y,
        )
        if max_overhang > _BOUNDS_TOLERANCE_MM:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    path=path,
                    code="port_out_of_bounds",
                    message=(
                        f"Port {port.port_id!r} ({dims.width_mm:g}x{dims.height_mm:g} mm) "
                        f"extends {max_overhang:.2f} mm outside {owner_label} ({port.face})"
                    ),
                )
            )

    overlap_diag_count = 0
    for face, entries in by_face.items():
        entries.sort(key=lambda item: item[1] - item[3] / 2.0)
        for i, (port_a, ax, ay, aw, ah) in enumerate(entries):
            max_xa = ax + aw / 2.0
            x_break = max(max_xa - _OVERLAP_EPSILON_MM, ax + _COINCIDENT_CENTER_MM)
            for j in range(i + 1, len(entries)):
                if overlap_diag_count >= _MAX_PORT_OVERLAP_DIAGNOSTICS:
                    return
                port_b, bx, by, bw, bh = entries[j]
                if bx - bw / 2.0 >= x_break:
                    break
                dx = abs(ax - bx)
                dy = abs(ay - by)
                dist = math.hypot(dx, dy)
                if dist < _COINCIDENT_CENTER_MM:
                    issues.append(
                        ValidationIssue(
                            severity="error",
                            path=path,
                            code="port_overlap",
                            message=(
                                f"Ports {port_a.port_id!r} and {port_b.port_id!r} on "
                                f"{owner_label} ({face}) have coincident centers "
                                f"({dist:.2f} mm apart)"
                            ),
                        )
                    )
                    overlap_diag_count += 1
                    continue

                overlap_x = (aw + bw) / 2.0 - dx
                overlap_y = (ah + bh) / 2.0 - dy
                if overlap_x > _OVERLAP_EPSILON_MM and overlap_y > _OVERLAP_EPSILON_MM:
                    issues.append(
                        ValidationIssue(
                            severity="warning",
                            path=path,
                            code="port_overlap",
                            message=(
                                f"Ports {port_a.port_id!r} ({aw:g}x{ah:g} mm) and "
                                f"{port_b.port_id!r} ({bw:g}x{bh:g} mm) on {owner_label} "
                                f"({face}) overlap by {overlap_x:.2f}x{overlap_y:.2f} mm"
                            ),
                        )
                    )
                    overlap_diag_count += 1


def _normalize_source_url(url: str) -> str:
    """Normalize a source URL for cross-device duplicate detection."""
    parts = urlsplit(url)
    return urlunsplit(
        (
            parts.scheme.lower(),
            parts.netloc.lower(),
            parts.path.rstrip("/"),
            parts.query,
            parts.fragment,
        )
    )


class LibraryError(Exception):
    """Raised when loading or initializing a library device fails."""


class ValidationIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    severity: Literal["error", "warning"]
    path: str
    code: str
    message: str


class ValidationReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    devices_checked: int = 0
    revisions_checked: int = 0
    catalog_items_checked: int = 0
    issues: list[ValidationIssue] = Field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(issue.severity == "error" for issue in self.issues)


def slugify(text: str, *, max_length: int = 64) -> str:
    """Convert arbitrary text to a valid lowercase slug matching SLUG_REGEX."""
    normalized = _NON_SLUG_CHARS.sub("-", text.strip().lower())
    normalized = _MULTI_DASH.sub("-", normalized).strip("-_")
    if len(normalized) > max_length:
        normalized = normalized[:max_length].rstrip("-_")
    return validate_slug(normalized)


def _safe_load_yaml_mapping(path: Path) -> dict[str, Any]:
    if not path.is_file():
        msg = f"Expected YAML file not found: {path}"
        raise LibraryError(msg)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        msg = f"Failed to parse YAML in {path}: {exc}"
        raise LibraryError(msg) from exc
    if not isinstance(raw, dict):
        msg = f"YAML root must be a mapping in {path}"
        raise LibraryError(msg)
    return raw


def resolve_contained_path(
    root: Path,
    rel_path: str,
    *,
    reject_symlinks: bool = False,
) -> Path:
    """Resolve ``rel_path`` inside ``root``, blocking traversal, absolutes, and escaping links."""
    if not rel_path or rel_path.startswith("/") or "\\" in rel_path:
        msg = f"Invalid relative asset path {rel_path!r}"
        raise LibraryError(msg)

    rel_parts = Path(rel_path).parts
    if any(part in ("", ".", "..") for part in rel_parts):
        msg = f"Asset path {rel_path!r} contains disallowed traversal segment"
        raise LibraryError(msg)

    resolved_root = root.resolve(strict=True)
    if reject_symlinks:
        cursor = root
        for part in rel_parts:
            cursor = cursor / part
            if cursor.is_symlink():
                msg = f"Asset path {rel_path!r} must not traverse or reference a symlink"
                raise LibraryError(msg)

    candidate = root / rel_path
    resolved_target = candidate.resolve(strict=False)
    if not resolved_target.is_relative_to(resolved_root):
        msg = f"Asset path {rel_path!r} escapes revision root {resolved_root}"
        raise LibraryError(msg)
    return resolved_target


def iter_component_asset_paths(item: Any) -> Iterator[tuple[str, str]]:
    """Yield ``(face, rel_path)`` for optional ``front_svg`` / ``rear_svg`` on a catalog item."""
    front_svg = getattr(item, "front_svg", None)
    if isinstance(front_svg, str):
        yield ("front", front_svg)
    rear_svg = getattr(item, "rear_svg", None)
    if isinstance(rear_svg, str):
        yield ("rear", rear_svg)


def iter_revision_asset_paths(revision: DeviceRevision) -> Iterator[tuple[str, str, str]]:
    """Yield ``(face, variant_name, rel_path)`` for every SVG and raster path in a revision."""
    faces: tuple[tuple[str, FaceVariants], ...] = (
        ("front", revision.variants.front),
        ("rear", revision.variants.rear),
    )
    for face_name, face_variants in faces:
        variant_entries: tuple[tuple[str, AssetRef | None], ...] = (
            ("default", face_variants.default),
            ("with-cover", face_variants.with_cover),
            ("without-cover", face_variants.without_cover),
        )
        for variant_name, asset_ref in variant_entries:
            if asset_ref is None:
                continue
            if asset_ref.svg is not None:
                yield (face_name, variant_name, asset_ref.svg)
            if asset_ref.raster is not None:
                yield (face_name, variant_name, asset_ref.raster)


def _load_revision(device_slug: str, rev_dir: Path) -> DeviceRevision:
    rev_yaml = rev_dir / "revision.yaml"
    raw = _safe_load_yaml_mapping(rev_yaml)
    try:
        revision = parse_and_upcast_revision(raw)
    except (ValidationError, SchemaVersionError) as exc:
        msg = f"Invalid revision.yaml in {rev_yaml}: {exc}"
        raise LibraryError(msg) from exc

    if rev_dir.name != revision.rev_id:
        msg = f"Revision directory {rev_dir.name!r} does not match rev_id {revision.rev_id!r}"
        raise LibraryError(msg)

    try:
        make_export_slug(device_slug, revision.rev_id)
    except ValueError as exc:
        raise LibraryError(str(exc)) from exc

    for _, _, rel_path in iter_revision_asset_paths(revision):
        resolve_contained_path(rev_dir, rel_path)

    return revision


def load_device(device_dir: Path) -> LoadedDevice:
    """Load and validate a single multi-revision device directory."""
    device_yaml = device_dir / "device.yaml"
    raw = _safe_load_yaml_mapping(device_yaml)
    try:
        device = parse_and_upcast_device(raw)
    except (ValidationError, SchemaVersionError) as exc:
        msg = f"Invalid device.yaml in {device_yaml}: {exc}"
        raise LibraryError(msg) from exc

    if device_dir.name != device.slug:
        msg = f"Device directory {device_dir.name!r} does not match slug {device.slug!r}"
        raise LibraryError(msg)
    if device_dir.parent.name != device.manufacturer_slug:
        msg = (
            f"Manufacturer directory {device_dir.parent.name!r} does not match "
            f"manufacturer_slug {device.manufacturer_slug!r}"
        )
        raise LibraryError(msg)

    revisions_root = device_dir / "revisions"
    if not revisions_root.is_dir():
        msg = f"Missing revisions directory: {revisions_root}"
        raise LibraryError(msg)

    revisions: dict[str, DeviceRevision] = {}
    for rev_dir in sorted(revisions_root.iterdir(), key=lambda p: p.name):
        if rev_dir.name.startswith(".") or not rev_dir.is_dir():
            continue
        revision = _load_revision(device.slug, rev_dir)
        revisions[revision.rev_id] = revision

    try:
        return LoadedDevice(device=device, revisions=revisions, root_dir=device_dir)
    except ValidationError as exc:
        msg = f"Invalid device aggregate in {device_dir}: {exc}"
        raise LibraryError(msg) from exc


def _iter_device_dirs(library_dir: Path) -> list[Path]:
    if not library_dir.is_dir():
        return []
    device_dirs: list[Path] = []
    for mfr_dir in sorted(library_dir.iterdir(), key=lambda p: p.name):
        if (
            mfr_dir.name.startswith(".")
            or mfr_dir.name in RESERVED_LIBRARY_DIRS
            or not mfr_dir.is_dir()
        ):
            continue
        for dev_dir in sorted(mfr_dir.iterdir(), key=lambda p: p.name):
            if dev_dir.name.startswith(".") or not dev_dir.is_dir():
                continue
            device_dirs.append(dev_dir)
    return device_dirs


def _load_catalog_file(
    catalog_path: Path,
    model_cls: type[BaseModel],
) -> list[Any]:
    if not catalog_path.is_file():
        return []
    raw = _safe_load_yaml_mapping(catalog_path)
    try:
        _, parsed = parse_and_upcast_catalog_file(raw, model_cls)
    except (ValidationError, SchemaVersionError) as exc:
        msg = f"Invalid catalog file {catalog_path}: {exc}"
        raise LibraryError(msg) from exc
    catalog_dir = catalog_path.parent
    for item in parsed:
        for _, rel_path in iter_component_asset_paths(item):
            resolve_contained_path(catalog_dir, rel_path, reject_symlinks=True)
    return parsed


def load_catalog(library_dir: Path) -> ComponentCatalog:
    """Load and validate standalone component catalogs from ``library_dir/catalog/*.yaml``."""
    catalog_dir = library_dir / "catalog"
    if not catalog_dir.is_dir():
        return ComponentCatalog()

    data: dict[str, list[Any]] = {}
    for field_name, filename, model_cls in _CATALOG_SPECS:
        data[field_name] = _load_catalog_file(catalog_dir / filename, model_cls)

    try:
        return ComponentCatalog.model_validate(data)
    except ValidationError as exc:
        msg = f"Invalid component catalog in {catalog_dir}: {exc}"
        raise LibraryError(msg) from exc


def _validate_catalog_dir(library_dir: Path, report: ValidationReport) -> None:
    catalog_dir = library_dir / "catalog"
    if not catalog_dir.is_dir():
        return

    for field_name, filename, model_cls in _CATALOG_SPECS:
        catalog_path = catalog_dir / filename
        if not catalog_path.is_file():
            continue
        try:
            raw = _safe_load_yaml_mapping(catalog_path)
        except LibraryError as exc:
            report.issues.append(
                ValidationIssue(
                    severity="error",
                    path=str(catalog_path),
                    code="invalid_yaml",
                    message=str(exc),
                )
            )
            continue

        extra_keys = set(raw) - {"schema_version", "items"}
        if extra_keys:
            report.issues.append(
                ValidationIssue(
                    severity="error",
                    path=str(catalog_path),
                    code="schema_error",
                    message=f"Unexpected keys {sorted(extra_keys)} in catalog file",
                )
            )
            continue
        try:
            resolve_declared_schema_version(raw)
        except SchemaVersionError as exc:
            report.issues.append(
                ValidationIssue(
                    severity="error",
                    path=str(catalog_path),
                    code="unsupported_schema_version",
                    message=str(exc),
                )
            )
            continue
        raw_items = raw.get("items", [])
        if not isinstance(raw_items, list):
            report.issues.append(
                ValidationIssue(
                    severity="error",
                    path=str(catalog_path),
                    code="schema_error",
                    message="Catalog 'items' must be a list",
                )
            )
            continue

        seen_slugs: set[str] = set()
        for idx, entry in enumerate(raw_items):
            report.catalog_items_checked += 1
            try:
                item: Any = model_cls.model_validate(entry)
            except ValidationError as exc:
                report.issues.append(
                    ValidationIssue(
                        severity="error",
                        path=f"{catalog_path}[{idx}]",
                        code="catalog_schema_error",
                        message=str(exc),
                    )
                )
                continue
            if item.slug in seen_slugs:
                report.issues.append(
                    ValidationIssue(
                        severity="error",
                        path=f"{catalog_path}[{idx}]",
                        code="duplicate_catalog_slug",
                        message=f"Duplicate slug {item.slug!r} in catalog {field_name}",
                    )
                )
            seen_slugs.add(item.slug)

            for _, rel_path in iter_component_asset_paths(item):
                try:
                    resolved = resolve_contained_path(catalog_dir, rel_path, reject_symlinks=True)
                except LibraryError as exc:
                    report.issues.append(
                        ValidationIssue(
                            severity="error",
                            path=str(catalog_dir / rel_path),
                            code="asset_path_escape",
                            message=str(exc),
                        )
                    )
                    continue
                if not resolved.is_file():
                    report.issues.append(
                        ValidationIssue(
                            severity="error",
                            path=str(catalog_dir / rel_path),
                            code="missing_asset_file",
                            message=f"Referenced catalog asset file does not exist: {rel_path}",
                        )
                    )

            item_ports = getattr(item, "ports", None)
            if isinstance(item_ports, list) and item_ports:
                if isinstance(item, AddInCardSpec):
                    cw, ch = card_bracket_dimensions_mm(item)
                elif isinstance(item, ModuleSpec):
                    cw, ch = module_dimensions_mm(item)
                elif isinstance(item, ShelfItemCatalogSpec):
                    cw, ch = item.width_mm, item.height_mm
                else:
                    cw, ch = 0.0, 0.0
                if cw > 0.0 and ch > 0.0:
                    _validate_port_geometry(
                        item_ports,
                        path=f"{catalog_path}[{idx}]",
                        owner_label=f"catalog {field_name} {item.slug!r}",
                        canvas_w_mm=cw,
                        canvas_h_mm=ch,
                        bound_min_x=0.0,
                        bound_max_x=cw,
                        bound_min_y=0.0,
                        bound_max_y=ch,
                        issues=report.issues,
                    )


def list_devices(
    library_dir: Path,
    *,
    manufacturer: str | None = None,
    tag: str | None = None,
) -> list[LoadedDevice]:
    """Return a deterministically sorted list of loaded devices from ``library_dir``."""
    devices: list[LoadedDevice] = []
    mfr_filter = manufacturer.strip().lower() if manufacturer else None
    tag_filter = tag.strip().lower() if tag else None

    for dev_dir in _iter_device_dirs(library_dir):
        loaded = load_device(dev_dir)
        if mfr_filter is not None and mfr_filter not in {
            loaded.device.manufacturer_slug.lower(),
            loaded.device.manufacturer.lower(),
        }:
            continue
        if tag_filter is not None and tag_filter not in loaded.device.tags:
            continue
        devices.append(loaded)

    devices.sort(key=lambda item: (item.device.manufacturer_slug, item.device.slug))
    return devices


def _validate_revision_dir(
    device_slug: str,
    rev_dir: Path,
    *,
    strict: bool,
    issues: list[ValidationIssue],
) -> DeviceRevision | None:
    rev_yaml = rev_dir / "revision.yaml"
    try:
        raw = _safe_load_yaml_mapping(rev_yaml)
    except LibraryError as exc:
        issues.append(
            ValidationIssue(
                severity="error", path=str(rev_yaml), code="invalid_yaml", message=str(exc)
            )
        )
        return None

    try:
        revision = parse_and_upcast_revision(raw)
    except SchemaVersionError as exc:
        issues.append(
            ValidationIssue(
                severity="error",
                path=str(rev_yaml),
                code="unsupported_schema_version",
                message=str(exc),
            )
        )
        return None
    except ValidationError as exc:
        issues.append(
            ValidationIssue(
                severity="error", path=str(rev_yaml), code="schema_error", message=str(exc)
            )
        )
        return None

    if rev_dir.name != revision.rev_id:
        issues.append(
            ValidationIssue(
                severity="error",
                path=str(rev_dir),
                code="rev_dir_mismatch",
                message=f"Directory {rev_dir.name!r} != rev_id {revision.rev_id!r}",
            )
        )

    try:
        make_export_slug(device_slug, revision.rev_id)
    except ValueError as exc:
        issues.append(
            ValidationIssue(
                severity="error", path=str(rev_yaml), code="export_slug_invalid", message=str(exc)
            )
        )

    for _, _, rel_path in iter_revision_asset_paths(revision):
        try:
            resolved = resolve_contained_path(rev_dir, rel_path)
        except LibraryError as exc:
            issues.append(
                ValidationIssue(
                    severity="error",
                    path=str(rev_dir / rel_path),
                    code="asset_path_escape",
                    message=str(exc),
                )
            )
            continue
        if not resolved.is_file():
            issues.append(
                ValidationIssue(
                    severity="error",
                    path=str(rev_dir / rel_path),
                    code="missing_asset_file",
                    message=f"Referenced asset file does not exist: {rel_path}",
                )
            )

    strict_severity: Literal["error", "warning"] = "error" if strict else "warning"
    front_default = revision.variants.front.default
    if front_default is None or front_default.svg is None:
        issues.append(
            ValidationIssue(
                severity=strict_severity,
                path=str(rev_yaml),
                code="missing_front_svg",
                message=f"Revision {revision.rev_id!r} has no front default SVG faceplate",
            )
        )

    for port in revision.ports:
        if port.dx_mm is None and port.nx is None:
            issues.append(
                ValidationIssue(
                    severity=strict_severity,
                    path=str(rev_yaml),
                    code="unpositioned_port",
                    message=f"Port {port.port_id!r} in {revision.rev_id!r} has no coordinates",
                )
            )

    if len(revision.ports) > RACK_DESIGN_MAX_DEVICE_PORTS:
        issues.append(
            ValidationIssue(
                severity="warning",
                path=str(rev_yaml),
                code="port_count_exceeds_rack_design_limit",
                message=(
                    f"Revision {revision.rev_id!r} defines {len(revision.ports)} ports, "
                    f"exceeding rack-design v2.0.0 MAX_DEVICE_PORTS "
                    f"({RACK_DESIGN_MAX_DEVICE_PORTS})"
                ),
            )
        )

    if revision.ports:
        if revision.u_height == 0:
            cw = revision.width_mm or 55.0
            ch = revision.height_mm or 1485.0
            b_min_x, b_max_x = 0.0, cw
            b_min_y, b_max_y = 0.0, ch
        else:
            cw = PANEL_WIDTH_MM
            ch = revision.u_height * U_HEIGHT_MM
            b_min_x, b_max_x = EAR_WIDTH_MM, PANEL_WIDTH_MM - EAR_WIDTH_MM
            b_min_y, b_max_y = 0.0, ch
        _validate_port_geometry(
            revision.ports,
            path=str(rev_yaml),
            owner_label=f"device {device_slug!r} ({revision.rev_id})",
            canvas_w_mm=cw,
            canvas_h_mm=ch,
            bound_min_x=b_min_x,
            bound_max_x=b_max_x,
            bound_min_y=b_min_y,
            bound_max_y=b_max_y,
            issues=issues,
        )

    return revision


def validate_library(
    library_dir: Path,
    *,
    device_slug: str | None = None,
    strict: bool = False,
) -> ValidationReport:
    """Validate all (or one named) devices and revisions under ``library_dir``."""
    report = ValidationReport()
    if not library_dir.is_dir():
        report.issues.append(
            ValidationIssue(
                severity="error",
                path=str(library_dir),
                code="missing_library_dir",
                message=f"Library directory does not exist: {library_dir}",
            )
        )
        return report

    device_dirs = _iter_device_dirs(library_dir)
    if device_slug is not None:
        device_dirs = [d for d in device_dirs if d.name == device_slug]
        if not device_dirs:
            report.issues.append(
                ValidationIssue(
                    severity="error",
                    path=str(library_dir),
                    code="device_not_found",
                    message=f"Device {device_slug!r} not found in {library_dir}",
                )
            )
            return report

    source_url_occurrences: dict[str, list[tuple[str, bool]]] = {}

    for dev_dir in device_dirs:
        report.devices_checked += 1
        device_yaml = dev_dir / "device.yaml"
        try:
            raw = _safe_load_yaml_mapping(device_yaml)
        except LibraryError as exc:
            report.issues.append(
                ValidationIssue(
                    severity="error", path=str(device_yaml), code="invalid_yaml", message=str(exc)
                )
            )
            continue

        try:
            device = parse_and_upcast_device(raw)
        except SchemaVersionError as exc:
            report.issues.append(
                ValidationIssue(
                    severity="error",
                    path=str(device_yaml),
                    code="unsupported_schema_version",
                    message=str(exc),
                )
            )
            continue
        except ValidationError as exc:
            report.issues.append(
                ValidationIssue(
                    severity="error", path=str(device_yaml), code="schema_error", message=str(exc)
                )
            )
            continue

        if dev_dir.name != device.slug:
            report.issues.append(
                ValidationIssue(
                    severity="error",
                    path=str(dev_dir),
                    code="device_dir_mismatch",
                    message=f"Directory {dev_dir.name!r} != slug {device.slug!r}",
                )
            )
        if dev_dir.parent.name != device.manufacturer_slug:
            report.issues.append(
                ValidationIssue(
                    severity="error",
                    path=str(dev_dir.parent),
                    code="manufacturer_dir_mismatch",
                    message=(
                        f"Directory {dev_dir.parent.name!r} != "
                        f"manufacturer_slug {device.manufacturer_slug!r}"
                    ),
                )
            )

        for source in device.sources:
            norm_url = _normalize_source_url(source.url)
            source_url_occurrences.setdefault(norm_url, []).append(
                (device.slug, source.shared_product_page)
            )

        revisions_root = dev_dir / "revisions"
        if not revisions_root.is_dir():
            report.issues.append(
                ValidationIssue(
                    severity="error",
                    path=str(revisions_root),
                    code="missing_revisions_dir",
                    message=f"Missing revisions directory for {device.slug!r}",
                )
            )
            continue

        found_revisions: set[str] = set()
        for rev_dir in sorted(revisions_root.iterdir(), key=lambda p: p.name):
            if rev_dir.name.startswith(".") or not rev_dir.is_dir():
                continue
            report.revisions_checked += 1
            revision = _validate_revision_dir(
                device.slug, rev_dir, strict=strict, issues=report.issues
            )
            if revision is not None:
                found_revisions.add(revision.rev_id)

        if device.default_revision not in found_revisions:
            report.issues.append(
                ValidationIssue(
                    severity="error",
                    path=str(device_yaml),
                    code="missing_default_revision",
                    message=(
                        f"default_revision {device.default_revision!r} not found in "
                        f"{sorted(found_revisions)}"
                    ),
                )
            )

    for norm_url, occurrences in sorted(source_url_occurrences.items()):
        colliding_slugs = sorted({slug for slug, _ in occurrences})
        if len(colliding_slugs) < 2:
            continue
        if all(shared for _, shared in occurrences):
            continue
        slug_list = ", ".join(colliding_slugs)
        report.issues.append(
            ValidationIssue(
                severity="error",
                path=str(library_dir),
                code="duplicate_source_url",
                message=(
                    f"Source URL {norm_url!r} is shared across multiple devices "
                    f"({slug_list}); use a unique SKU-specific URL per device or set "
                    "'shared_product_page: true' on every sharing entry"
                ),
            )
        )

    if device_slug is None:
        _validate_catalog_dir(library_dir, report)

    return report


def init_revision(
    *,
    library_dir: Path,
    manufacturer: str,
    model: str,
    slug: str,
    rev_id: str,
    label: str,
    u_height: int,
    manufacturer_slug: str | None = None,
    tags: list[str] | None = None,
    overwrite: bool = False,
    device: DeviceDefinition | None = None,
    revision: DeviceRevision | None = None,
) -> Path:
    """Scaffold ``device.yaml`` (if absent) and ``revisions/<rev_id>/revision.yaml``."""
    mfr_slug = validate_slug(manufacturer_slug) if manufacturer_slug else slugify(manufacturer)
    dev_slug = validate_slug(slug)
    clean_rev_id = validate_slug(rev_id)
    make_export_slug(dev_slug, clean_rev_id)

    device_model = device or DeviceDefinition(
        manufacturer=manufacturer,
        manufacturer_slug=mfr_slug,
        model=model,
        slug=dev_slug,
        default_revision=clean_rev_id,
        tags=tags or [],
    )
    revision_model = revision or DeviceRevision(
        rev_id=clean_rev_id,
        label=label,
        u_height=u_height,
    )

    device_dir = library_dir / device_model.manufacturer_slug / device_model.slug
    rev_dir = device_dir / "revisions" / revision_model.rev_id
    rev_yaml = rev_dir / "revision.yaml"

    if rev_yaml.exists() and not overwrite:
        msg = f"Revision already exists: {rev_yaml}"
        raise FileExistsError(msg)

    (rev_dir / "assets").mkdir(parents=True, exist_ok=True)
    device_yaml = device_dir / "device.yaml"
    if not device_yaml.exists() or overwrite:
        device_payload = device_model.model_dump(mode="json", by_alias=True, exclude_none=True)
        device_yaml.write_text(
            yaml.safe_dump(device_payload, sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )

    revision_payload = revision_model.model_dump(mode="json", by_alias=True, exclude_none=True)
    rev_yaml.write_text(
        yaml.safe_dump(revision_payload, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return rev_yaml
