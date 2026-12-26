"""Frozen EIA-310 constants, Pydantic v2 schemas, and validators for rack-design-library."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# Mechanical constants (matching rack-design/packages/core/src/standards.ts)
U_HEIGHT_MM: float = 44.45
PANEL_WIDTH_MM: float = 482.6
MOUNTING_PITCH_MM: float = 465.1
CLEAR_OPENING_MM: float = 450.85
EAR_WIDTH_MM: float = 15.875
IMAGE_VERTICAL_INSET_MM: float = 2.0
MAX_DRIVE_BAYS: int = 64
MAX_DRIVE_BAY_TEXT_LEN: int = 64
SLUG_REGEX: str = r"^[a-z0-9_-]{1,64}$"

_SLUG_PATTERN = re.compile(r"\A[a-z0-9_-]{1,64}\Z")
_PORT_ID_PATTERN = re.compile(r"\A[a-zA-Z0-9_.:/-]{1,64}\Z")
_PHYSICAL_CONNECTOR_PATTERN = re.compile(r"\A[a-z0-9+_-]{1,32}\Z")
_BBOX_EPSILON_MM: float = 0.01
_MAX_ASSET_PATH_LEN: int = 512

# Literal type aliases
ViewFace = Literal["front", "rear"]
VariantState = Literal["default", "with-cover", "without-cover"]
CropFrame = Literal["panel", "clear-opening"]
ExitDirection = Literal["up", "down", "left", "right", "out"]
CableCategory = Literal["data", "power", "av"]
PortRole = Literal["interface", "power", "console", "front-port", "rear-port"]
DriveBayFormFactor = Literal["2.5", "3.5"]
DriveBayOrientation = Literal["horizontal", "vertical"]
DriveMediaType = Literal["hdd", "ssd", "nvme", "sas", "sata", "empty"]
AirflowDirection = Literal[
    "front-to-rear",
    "rear-to-front",
    "left-to-right",
    "right-to-left",
    "side-to-rear",
    "rear-to-side",
    "bottom-to-top",
    "top-to-bottom",
    "passive",
    "mixed",
]

# Closed 19-value union matching rack-design/packages/core/src/types.ts PortConnector
RackDesignPortConnector = Literal[
    "rj45",
    "sfp",
    "sfp+",
    "qsfp",
    "lc",
    "sc",
    "hdmi",
    "vga",
    "usb-a",
    "usb-c",
    "sata",
    "mini-sas",
    "c13",
    "c14",
    "c19",
    "c20",
    "nema-5-15",
    "console",
    "other",
]

_CONNECTOR_DOWNCAST_MAP: dict[str, RackDesignPortConnector] = {
    "rj45": "rj45",
    "rj45-mgmt": "rj45",
    "ipmi": "rj45",
    "1000base-t": "rj45",
    "2.5gbase-t": "rj45",
    "10gbase-t": "rj45",
    "sfp": "sfp",
    "1000base-x-sfp": "sfp",
    "sfp+": "sfp+",
    "sfpp": "sfp+",
    "sfp28": "sfp+",
    "sfp56": "sfp+",
    "10gbase-x-sfpp": "sfp+",
    "25gbase-x-sfp28": "sfp+",
    "qsfp": "qsfp",
    "qsfp+": "qsfp",
    "qsfp28": "qsfp",
    "qsfp56": "qsfp",
    "qsfp-dd": "qsfp",
    "osfp": "qsfp",
    "40gbase-x-qsfpp": "qsfp",
    "100gbase-x-qsfp28": "qsfp",
    "lc": "lc",
    "lc-duplex": "lc",
    "lc-apc": "lc",
    "lc-upc": "lc",
    "sc": "sc",
    "sc-duplex": "sc",
    "sc-apc": "sc",
    "sc-upc": "sc",
    "hdmi": "hdmi",
    "mini-hdmi": "hdmi",
    "micro-hdmi": "hdmi",
    "vga": "vga",
    "de-15": "vga",
    "d-sub-15": "vga",
    "usb-a": "usb-a",
    "usb2-a": "usb-a",
    "usb3-a": "usb-a",
    "usb-c": "usb-c",
    "thunderbolt": "usb-c",
    "usb4": "usb-c",
    "sata": "sata",
    "esata": "sata",
    "mini-sas": "mini-sas",
    "mini-sas-hd": "mini-sas",
    "sff-8087": "mini-sas",
    "sff-8088": "mini-sas",
    "sff-8643": "mini-sas",
    "sff-8644": "mini-sas",
    "slim-sas": "mini-sas",
    "oculink": "mini-sas",
    "c13": "c13",
    "iec-60320-c13": "c13",
    "c14": "c14",
    "iec-60320-c14": "c14",
    "c15": "c14",
    "c16": "c14",
    "c19": "c19",
    "iec-60320-c19": "c19",
    "c20": "c20",
    "iec-60320-c20": "c20",
    "nema-5-15": "nema-5-15",
    "nema-5-15p": "nema-5-15",
    "nema-5-15r": "nema-5-15",
    "nema-5-20": "nema-5-15",
    "console": "console",
    "db9": "console",
    "de-9": "console",
    "rs232": "console",
    "rj45-console": "console",
    "usb-mini-b": "console",
}

_POWER_CONNECTORS: frozenset[RackDesignPortConnector] = frozenset(
    {"c13", "c14", "c19", "c20", "nema-5-15"}
)
_AV_CONNECTORS: frozenset[RackDesignPortConnector] = frozenset({"hdmi", "vga", "usb-a", "usb-c"})
_AV_OTHER_PHYSICAL: frozenset[str] = frozenset({"displayport", "mini-dp", "dvi", "bnc", "audio"})


def _has_control_or_whitespace(value: str) -> bool:
    return any(ord(ch) < 32 or ord(ch) == 127 or ch.isspace() for ch in value)


def _validate_drive_bay_text(value: str | None) -> str | None:
    if value is None:
        return None
    if not (1 <= len(value) <= MAX_DRIVE_BAY_TEXT_LEN):
        msg = f"Drive bay text must be 1..{MAX_DRIVE_BAY_TEXT_LEN} characters"
        raise ValueError(msg)
    if "<" in value or ">" in value or any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        msg = "Drive bay text must not contain '<', '>', or ASCII control characters"
        raise ValueError(msg)
    return value


def validate_slug(value: str) -> str:
    """Validate a canonical lowercase slug matching SLUG_REGEX."""
    if not _SLUG_PATTERN.match(value):
        msg = f"Invalid slug {value!r}: must match {SLUG_REGEX}"
        raise ValueError(msg)
    return value


def make_export_slug(device_slug: str, rev_id: str) -> str:
    """Build and validate combined `<device-slug>--<rev-id>` export slug (<= 64 chars)."""
    validate_slug(device_slug)
    validate_slug(rev_id)
    combined = f"{device_slug}--{rev_id}"
    if len(combined) > 64 or not _SLUG_PATTERN.match(combined):
        msg = f"Combined export slug {combined!r} exceeds 64 characters or fails {SLUG_REGEX}"
        raise ValueError(msg)
    return combined


def validate_relative_asset_path(path: str, *, allowed_exts: tuple[str, ...]) -> str:
    """Validate a safe relative POSIX asset path against traversal, URI, and extension rules."""
    if not path or len(path) > _MAX_ASSET_PATH_LEN:
        msg = f"Asset path must be 1..{_MAX_ASSET_PATH_LEN} characters"
        raise ValueError(msg)
    if _has_control_or_whitespace(path):
        msg = f"Asset path {path!r} must not contain whitespace or control characters"
        raise ValueError(msg)
    if path.startswith("/") or any(bad in path for bad in ("\\", ":", "?", "#")):
        msg = (
            f"Asset path {path!r} must be a safe relative POSIX path without ':', '?', '#', or '\\'"
        )
        raise ValueError(msg)
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        msg = f"Asset path {path!r} must not contain empty, '.', or '..' segments"
        raise ValueError(msg)
    lower = path.lower()
    if not any(lower.endswith(ext.lower()) for ext in allowed_exts):
        msg = f"Asset path {path!r} must end with one of {allowed_exts}"
        raise ValueError(msg)
    return path


def downcast_connector(physical_connector: str) -> RackDesignPortConnector:
    """Map a library physical_connector string to rack-design's closed 19-value PortConnector."""
    return _CONNECTOR_DOWNCAST_MAP.get(physical_connector.lower(), "other")


def default_cable_category(physical_connector: str) -> CableCategory:
    """Return the default rack-design CableCategory for a physical connector."""
    normalized = physical_connector.lower()
    downcast = downcast_connector(normalized)
    if downcast in _POWER_CONNECTORS:
        return "power"
    if downcast in _AV_CONNECTORS or normalized in _AV_OTHER_PHYSICAL:
        return "av"
    return "data"


class SourceLink(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=128)
    url: str

    @field_validator("url")
    @classmethod
    def _check_url(cls, value: str) -> str:
        if _has_control_or_whitespace(value):
            msg = "Source URL must not contain whitespace or control characters"
            raise ValueError(msg)
        if any(ch in value for ch in ("<", ">", '"', "'", "(", ")", "`")):
            msg = "Source URL must not contain unsafe HTML or Markdown characters"
            raise ValueError(msg)
        if not (value.startswith("https://") or value.startswith("http://")):
            msg = "Source URL must use http:// or https://"
            raise ValueError(msg)
        scheme_end = value.index("://") + 3
        if len(value) <= scheme_end:
            msg = "Source URL must include a host"
            raise ValueError(msg)
        return value


class AssetRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    svg: str | None = None
    raster: str | None = None
    license: str | None = None
    provenance: str | None = None

    @field_validator("svg")
    @classmethod
    def _check_svg(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_relative_asset_path(value, allowed_exts=(".svg",))

    @field_validator("raster")
    @classmethod
    def _check_raster(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_relative_asset_path(value, allowed_exts=(".png", ".jpg", ".jpeg", ".webp"))

    @model_validator(mode="after")
    def _require_at_least_one_asset(self) -> AssetRef:
        if self.svg is None and self.raster is None:
            msg = "AssetRef must specify at least one of 'svg' or 'raster'"
            raise ValueError(msg)
        return self


class FaceVariants(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    default: AssetRef | None = None
    with_cover: AssetRef | None = Field(default=None, alias="with-cover")
    without_cover: AssetRef | None = Field(default=None, alias="without-cover")


class VariantMap(BaseModel):
    model_config = ConfigDict(extra="forbid")

    front: FaceVariants = Field(default_factory=FaceVariants)
    rear: FaceVariants = Field(default_factory=FaceVariants)


class BoundingBoxMm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x_mm: float = Field(ge=0.0, le=PANEL_WIDTH_MM)
    y_mm: float = Field(ge=0.0)
    w_mm: float = Field(gt=0.0, le=PANEL_WIDTH_MM)
    h_mm: float = Field(gt=0.0)


class DriveBaySlot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bay: int = Field(ge=0)
    populated: bool | None = None
    media: DriveMediaType | None = None
    label: str | None = None
    capacity: str | None = None

    @field_validator("label", "capacity")
    @classmethod
    def _check_text(cls, value: str | None) -> str | None:
        return _validate_drive_bay_text(value)


class DriveBayArray(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    face: ViewFace = "front"
    form_factor: DriveBayFormFactor
    count: int = Field(ge=1, le=MAX_DRIVE_BAYS)
    rows: int | None = Field(default=None, ge=1)
    cols: int | None = Field(default=None, ge=1)
    orientation: DriveBayOrientation = "horizontal"
    media: DriveMediaType | None = None
    bbox: BoundingBoxMm | None = None
    slots: list[DriveBaySlot] = Field(default_factory=list)

    @field_validator("id")
    @classmethod
    def _check_id(cls, value: str) -> str:
        return validate_slug(value)


class PortSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    port_id: str
    face: ViewFace
    physical_connector: str
    category: CableCategory | None = None
    role: PortRole = "interface"
    dx_mm: float | None = Field(default=None, ge=0.0, le=PANEL_WIDTH_MM)
    dy_mm: float | None = Field(default=None, ge=0.0)
    nx: float | None = Field(default=None, ge=0.0, le=1.0)
    ny: float | None = Field(default=None, ge=0.0, le=1.0)
    exit_dir: ExitDirection = "out"
    label: str | None = None

    @field_validator("port_id")
    @classmethod
    def _check_port_id(cls, value: str) -> str:
        if not _PORT_ID_PATTERN.match(value):
            msg = f"Invalid port_id {value!r}: must match ^[a-zA-Z0-9_.:/-]{{1,64}}$"
            raise ValueError(msg)
        return value

    @field_validator("physical_connector")
    @classmethod
    def _check_physical_connector(cls, value: str) -> str:
        if not _PHYSICAL_CONNECTOR_PATTERN.match(value):
            msg = f"Invalid physical_connector {value!r}: must match ^[a-z0-9+_-]{{1,32}}$"
            raise ValueError(msg)
        return value

    @model_validator(mode="after")
    def _check_coordinates(self) -> PortSpec:
        has_x = self.dx_mm is not None or self.nx is not None
        has_y = self.dy_mm is not None or self.ny is not None
        if has_x != has_y:
            msg = "PortSpec must provide both X (dx_mm/nx) and Y (dy_mm/ny), or omit all four"
            raise ValueError(msg)
        return self


class NetBoxProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_slug: str
    source_url: str | None = None
    imported_at: str | None = None
    part_number: str | None = None


class DeviceRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    rev_id: str
    label: str = Field(min_length=1, max_length=128)
    release_year: int | None = Field(default=None, ge=1980, le=2100)
    part_numbers: list[str] = Field(default_factory=list)
    notes: str | None = None
    u_height: int = Field(ge=1, le=60)
    is_full_depth: bool = True
    depth_mm: float | None = Field(default=None, gt=0.0)
    weight_kg: float | None = Field(default=None, gt=0.0)
    airflow: AirflowDirection | None = None
    crop_frame: CropFrame = "panel"
    variants: VariantMap = Field(default_factory=VariantMap)
    ports: list[PortSpec] = Field(default_factory=list)
    drive_bay_arrays: list[DriveBayArray] = Field(default_factory=list)
    netbox: NetBoxProvenance | None = None

    @field_validator("rev_id")
    @classmethod
    def _check_rev_id(cls, value: str) -> str:
        return validate_slug(value)

    @model_validator(mode="after")
    def _validate_geometry_and_ports(self) -> DeviceRevision:
        max_height_mm = self.u_height * U_HEIGHT_MM
        seen_port_ids: set[str] = set()
        for port in self.ports:
            if port.port_id in seen_port_ids:
                msg = f"Duplicate port_id {port.port_id!r} in revision {self.rev_id!r}"
                raise ValueError(msg)
            seen_port_ids.add(port.port_id)
            if port.dy_mm is not None and port.dy_mm > max_height_mm:
                msg = (
                    f"Port {port.port_id!r} dy_mm={port.dy_mm} exceeds "
                    f"u_height * U_HEIGHT_MM ({max_height_mm:.2f} mm)"
                )
                raise ValueError(msg)

        for array in self.drive_bay_arrays:
            if array.bbox is None:
                continue
            if array.bbox.x_mm + array.bbox.w_mm > PANEL_WIDTH_MM + _BBOX_EPSILON_MM:
                msg = f"Drive bay array {array.id!r} bbox exceeds PANEL_WIDTH_MM"
                raise ValueError(msg)
            if array.bbox.y_mm + array.bbox.h_mm > max_height_mm + _BBOX_EPSILON_MM:
                msg = f"Drive bay array {array.id!r} bbox exceeds device height"
                raise ValueError(msg)
        return self


class DeviceDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    manufacturer: str = Field(min_length=1, max_length=128)
    manufacturer_slug: str
    model: str = Field(min_length=1, max_length=128)
    slug: str
    default_revision: str
    summary: str = ""
    tags: list[str] = Field(default_factory=list)
    sources: list[SourceLink] = Field(default_factory=list)

    @field_validator("manufacturer_slug", "slug", "default_revision")
    @classmethod
    def _check_slugs(cls, value: str) -> str:
        return validate_slug(value)

    @field_validator("tags")
    @classmethod
    def _check_tags(cls, values: list[str]) -> list[str]:
        return [validate_slug(tag) for tag in values]


class LoadedDevice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device: DeviceDefinition
    revisions: dict[str, DeviceRevision]
    root_dir: Path = Field(exclude=True)

    @model_validator(mode="after")
    def _validate_revisions(self) -> LoadedDevice:
        if self.device.default_revision not in self.revisions:
            msg = (
                f"default_revision {self.device.default_revision!r} "
                f"not found in revisions {sorted(self.revisions)}"
            )
            raise ValueError(msg)
        for rev_id, revision in self.revisions.items():
            if revision.rev_id != rev_id:
                msg = f"Revision key {rev_id!r} does not match revision.rev_id {revision.rev_id!r}"
                raise ValueError(msg)
            make_export_slug(self.device.slug, rev_id)
        return self
