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
MAX_DEVICE_PORTS: int = 512
RACK_DESIGN_MAX_DEVICE_PORTS: int = 128
MAX_DRIVE_BAYS: int = 64
MAX_DRIVE_BAY_TEXT_LEN: int = 64
MAX_PCIE_SLOTS: int = 32
MAX_INSTALLED_CARDS: int = 32
MAX_CARD_PORTS: int = 16
MAX_MODULE_BAYS: int = 48
MAX_INSTALLED_MODULES: int = 48
MAX_MODULE_PORTS: int = 32
MAX_MODULE_FORM_FACTORS: int = 16
MAX_MODULE_BAY_SPAN: int = 16
MAX_MODULE_DIMENSION_MM: float = 2000.0
MAX_SHELF_ITEMS: int = 16
MAX_SHELF_ITEM_PORTS: int = 32
M2_2280_LENGTH_MM: float = 80.0
M2_2280_WIDTH_MM: float = 22.0
M2_SLOT_PITCH_MM: float = 24.0
MINI_PCIE_LENGTH_MM: float = 50.8
MINI_PCIE_WIDTH_MM: float = 30.0
MINI_PCIE_SLOT_PITCH_MM: float = 32.0
MAX_SHELF_ITEM_DIMENSION_MM: float = 2000.0
MAX_SHELF_DECK_THICKNESS_MM: float = 25.0
MAX_SHELF_LOAD_KG: float = 500.0
MAX_SHELF_CLEARANCE_U: int = 12
MAX_PCIE_GEN: int = 7
MAX_PCIE_LANES: int = 16
MAX_SPEED_GBPS: float = 10_000.0
MAX_BANDWIDTH_GBPS: float = 10_000.0
MAX_POWER_WATTS: float = 100_000.0
MAX_PSU_COUNT: int = 16
MAX_HEAT_DISSIPATION_BTU_HR: float = 500_000.0
MAX_CABLE_LENGTH_M: float = 1000.0
MAX_CABLE_DISTANCE_M: float = 2000.0
MAX_CABLE_OD_MM: float = 100.0
MAX_CABLE_BEND_RADIUS_MM: float = 1000.0
MAX_IMPEDANCE_OHMS: float = 1000.0
MAX_DMX_UNIVERSE: int = 63_999
MAX_ADAPTER_LABEL_LEN: int = 64
MAX_RACK_DEPTH_MM: float = 2500.0
MAX_DEVICE_DEPTH_MM: float = 2500.0
MAX_DEVICE_HEIGHT_MM: float = 2500.0
MAX_UPS_BATTERY_WH: float = 1_000_000.0
MAX_UPS_RUNTIME_MIN: float = 100_000.0
MAX_NOMINAL_VOLTAGE_V: float = 1000.0
MAX_INPUT_AMPS: float = 1000.0
MAX_SIDE_CLEARANCE_MM: float = 500.0
MAX_ENCLOSURE_FANS: int = 12
MIN_FAN_DIAMETER_MM: float = 20.0
MAX_FAN_DIAMETER_MM: float = 250.0
MAX_ENCLOSURE_LABEL_LEN: int = 64
SLUG_REGEX: str = r"^[a-z0-9_-]{1,64}$"
CATALOG_SLUG_REGEX: str = r"^[a-z0-9._+-]{1,64}$"
SEMVER_PATTERN: str = r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$"
MAX_SCHEMA_VERSION_LEN: int = 32
SupportedSchemaVersion = Literal["1.0.0", "1.1.0", "2.0.0"]
LEGACY_SCHEMA_VERSION: SupportedSchemaVersion = "1.0.0"
CURRENT_SCHEMA_VERSION: SupportedSchemaVersion = "2.0.0"
RACK_DESIGN_SCHEMA_VERSION: str = "2.0.0"
SUPPORTED_SCHEMA_VERSIONS: tuple[SupportedSchemaVersion, ...] = ("1.0.0", "1.1.0", "2.0.0")

_SLUG_PATTERN = re.compile(r"\A[a-z0-9_-]{1,64}\Z")
_CATALOG_SLUG_PATTERN = re.compile(r"\A[a-z0-9._+-]{1,64}\Z")
_SEMVER_RE = re.compile(r"\A(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)\Z")
_ID_PATTERN = re.compile(r"\A[a-zA-Z0-9_-]{1,64}\Z")
_PORT_ID_PATTERN = re.compile(r"\A[a-zA-Z0-9_.:/-]{1,64}\Z")
_PHYSICAL_CONNECTOR_PATTERN = re.compile(r"\A[a-z0-9+_-]{1,32}\Z")
_HEX_COLOR_PATTERN = re.compile(r"\A#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})\Z")
_BBOX_EPSILON_MM: float = 0.01
_MAX_ASSET_PATH_LEN: int = 512

SAFE_CSS_COLORS: frozenset[str] = frozenset(
    {
        "aqua",
        "black",
        "blue",
        "coral",
        "crimson",
        "cyan",
        "darkblue",
        "darkcyan",
        "darkgray",
        "darkgreen",
        "darkgrey",
        "darkorange",
        "darkred",
        "darkslategray",
        "darkslategrey",
        "dimgray",
        "dimgrey",
        "dodgerblue",
        "firebrick",
        "forestgreen",
        "fuchsia",
        "gold",
        "goldenrod",
        "gray",
        "green",
        "grey",
        "indigo",
        "ivory",
        "khaki",
        "lavender",
        "lightblue",
        "lightgray",
        "lightgreen",
        "lightgrey",
        "lightslategray",
        "lightslategrey",
        "lime",
        "limegreen",
        "magenta",
        "maroon",
        "mediumblue",
        "mediumseagreen",
        "mediumslateblue",
        "navy",
        "olive",
        "orange",
        "orangered",
        "orchid",
        "plum",
        "purple",
        "red",
        "royalblue",
        "salmon",
        "seagreen",
        "sienna",
        "silver",
        "skyblue",
        "slateblue",
        "slategray",
        "slategrey",
        "steelblue",
        "tan",
        "teal",
        "tomato",
        "turquoise",
        "violet",
        "white",
        "yellow",
        "yellowgreen",
    }
)

# Literal type aliases
ViewFace = Literal["front", "rear"]
SideFace = Literal["left", "right"]
ElevationFace = Literal["front", "rear", "left", "right"]
ViewMode = Literal["front", "rear", "left", "right", "side-by-side", "4-wide", "2x2", "1x2", "1x4"]
RackWidthMm = Literal[600, 800]
RackFinish = Literal[
    "matte-black",
    "powder-coated",
    "anodized-silver",
    "brushed-aluminum",
    "raw-steel",
    "white",
]
EnclosureMaterial = Literal["open", "solid", "mesh", "perforated", "glass", "acrylic"]
EnclosureFanPlacement = Literal["top", "bottom", "center", "front", "rear", "distributed"]
EnclosureFanAirflow = Literal["intake", "exhaust"]
EnclosureHingeSide = Literal["left", "right", "split"]
ModuleBayFace = Literal["front", "rear", "both"]
VariantState = Literal["default", "with-cover", "without-cover"]
CropFrame = Literal["panel", "clear-opening"]
ExitDirection = Literal["up", "down", "left", "right", "out"]
CableCategory = Literal["data", "power", "av", "video", "audio", "lighting"]
CableType = Literal[
    "cat6",
    "cat6a-utp",
    "cat6a-shielded",
    "cat6-slim",
    "fiber-om3-om4",
    "fiber-os2",
    "hdmi",
    "vga",
    "usb",
    "sata-sas",
    "dac-twinax",
    "power-ac",
    "power-dc",
    "coax",
    "serial-rs232",
    "serial-rs422",
    "gpi-tally-db25",
    "sdi-3g",
    "sdi-12g",
    "displayport",
    "smpte-fiber",
    "sync-coax",
    "audio-xlr",
    "audio-aes-ebu",
    "audio-trs",
    "audio-unbalanced",
    "audio-speaker",
    "audio-snake-db25",
    "audio-install",
    "dmx",
]
SdiStandard = Literal["hd-sdi", "3g-sdi", "6g-sdi", "12g-sdi"]
AudioSignalLevel = Literal["mic", "line", "speaker", "aes-ebu", "dmx"]
AvProtocol = Literal[
    "dante", "aes67", "aes50", "ndi", "sacn", "artnet", "sdi", "dmx", "smpte-2110", "madi"
]
CableLengthMode = Literal["standard", "custom"]
CableLengthUnit = Literal["metric", "imperial"]
CableTermination = Literal["factory", "field"]
ExternalExitEdge = Literal["top", "bottom", "left", "right", "rear"]
PortDirection = Literal["input", "output", "bidirectional"]
PortGender = Literal["male", "female"]
PortRotationDeg = Literal[0, 90, 180, 270]
ModuleBayKind = Literal["interface", "psu", "fan", "storage"]
PortRole = Literal["interface", "power", "console", "front-port", "rear-port"]
DriveBayFormFactor = Literal["2.5", "3.5", "m.2"]
DriveBayOrientation = Literal["horizontal", "vertical"]
DriveMediaType = Literal["hdd", "ssd", "nvme", "sas", "sata", "empty"]
DriveInterface = Literal["sata", "sas", "nvme"]
StorageDriveMediaType = Literal["hdd", "ssd", "nvme", "sas", "sata"]
CardFormFactor = Literal["pcie", "m.2", "mini-pcie"]


def is_bracketless_card_form_factor(form_factor: CardFormFactor) -> bool:
    """Return True for PCB card form factors without a PCIe rear I/O bracket."""
    return form_factor in ("m.2", "mini-pcie")


PcieBracketHeight = Literal["full-height", "low-profile"]
PcieSlotWidth = Literal[1, 2, 3, 4]
PcieLanes = Literal[1, 2, 4, 8, 16]
PcieSlotOrientation = Literal["horizontal", "vertical"]
DeviceHorizontalAlign = Literal["left", "center", "right"]
DeviceMountKitStyle = Literal["rack-ears", "extended-ear", "shelf"]
DeviceMountKitEarSide = Literal["left", "right", "both"]
RackShelfMountStyle = Literal["cantilever", "four-post", "sliding"]
RackShelfSupportDirection = Literal["below", "flush", "above"]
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

# Closed 50-value union matching rack-design/packages/core/src/types.ts PortConnector (v1.17.0)
RackDesignPortConnector = Literal[
    "rj45",
    "sfp",
    "sfp+",
    "sfp28",
    "qsfp",
    "qsfp+",
    "qsfp28",
    "qsfp-dd",
    "lc",
    "sc",
    "hdmi",
    "vga",
    "usb-a",
    "usb-c",
    "sata",
    "mini-sas",
    "c8",
    "c13",
    "c14",
    "c19",
    "c20",
    "nema-5-15",
    "nema-5-20",
    "nema-l5-30",
    "usp-rps",
    "dc-barrel",
    "dc-terminal",
    "sma",
    "bnc",
    "micro-bnc",
    "din-1-0-2-3",
    "db9",
    "console",
    "displayport",
    "smpte-311m",
    "opticalcon",
    "xlr-3",
    "xlr-4",
    "xlr-5",
    "trs",
    "trs-3-5",
    "ts",
    "rca",
    "speakon",
    "db25",
    "phoenix",
    "ethercon",
    "powercon-20a",
    "powercon-true1",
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
    "10gbase-x-sfpp": "sfp+",
    "sfp28": "sfp28",
    "sfp56": "sfp28",
    "25gbase-x-sfp28": "sfp28",
    "qsfp": "qsfp",
    "qsfp+": "qsfp+",
    "40gbase-x-qsfpp": "qsfp+",
    "qsfp28": "qsfp28",
    "qsfp56": "qsfp28",
    "100gbase-x-qsfp28": "qsfp28",
    "qsfp-dd": "qsfp-dd",
    "400gbase-x-qsfp-dd": "qsfp-dd",
    "osfp": "qsfp-dd",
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
    "c8": "c8",
    "iec-60320-c8": "c8",
    "c7": "c8",
    "iec-60320-c7": "c8",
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
    "nema-5-20": "nema-5-20",
    "nema-5-20p": "nema-5-20",
    "nema-5-20r": "nema-5-20",
    "nema-l5-30": "nema-l5-30",
    "nema-l5-30p": "nema-l5-30",
    "nema-l5-30r": "nema-l5-30",
    "usp-rps": "usp-rps",
    "dc-barrel": "dc-barrel",
    "dc-terminal": "dc-terminal",
    "sma": "sma",
    "bnc": "bnc",
    "micro-bnc": "micro-bnc",
    "hd-bnc": "micro-bnc",
    "microbnc": "micro-bnc",
    "din-1-0-2-3": "din-1-0-2-3",
    "din1023": "din-1-0-2-3",
    "sdi": "bnc",
    "hd-sdi": "bnc",
    "3g-sdi": "bnc",
    "6g-sdi": "bnc",
    "12g-sdi": "bnc",
    "db9": "db9",
    "de-9": "db9",
    "console": "console",
    "rs232": "console",
    "rj45-console": "console",
    "usb-mini-b": "console",
    "displayport": "displayport",
    "dp": "displayport",
    "mini-dp": "displayport",
    "mini-displayport": "displayport",
    "smpte-311m": "smpte-311m",
    "smpte-304m": "smpte-311m",
    "lemo-3k93c": "smpte-311m",
    "opticalcon": "opticalcon",
    "opticalcon-duo": "opticalcon",
    "opticalcon-quad": "opticalcon",
    "xlr-3": "xlr-3",
    "xlr": "xlr-3",
    "xlr3": "xlr-3",
    "xlr-combo": "xlr-3",
    "xlr-4": "xlr-4",
    "xlr4": "xlr-4",
    "xlr-5": "xlr-5",
    "xlr5": "xlr-5",
    "dmx-5": "xlr-5",
    "trs": "trs",
    "trs-1-4": "trs",
    "trs-3-5": "trs-3-5",
    "3-5mm": "trs-3-5",
    "minijack": "trs-3-5",
    "jack-trs": "trs",
    "ts": "ts",
    "ts-1-4": "ts",
    "jack-ts": "ts",
    "rca": "rca",
    "phono": "rca",
    "cinch": "rca",
    "speakon": "speakon",
    "nl2": "speakon",
    "nl4": "speakon",
    "nl8": "speakon",
    "db25": "db25",
    "d-sub-25": "db25",
    "tascam-db25": "db25",
    "phoenix": "phoenix",
    "euroblock": "phoenix",
    "ethercon": "ethercon",
    "neutrik-ethercon": "ethercon",
    "powercon-20a": "powercon-20a",
    "powercon": "powercon-20a",
    "nac3mpa": "powercon-20a",
    "nac3mpb": "powercon-20a",
    "powercon-true1": "powercon-true1",
    "true1": "powercon-true1",
    "nac3px": "powercon-true1",
}

_POWER_CONNECTORS: frozenset[RackDesignPortConnector] = frozenset(
    {
        "c8",
        "c13",
        "c14",
        "c19",
        "c20",
        "nema-5-15",
        "nema-5-20",
        "nema-l5-30",
        "usp-rps",
        "dc-barrel",
        "dc-terminal",
        "xlr-4",
        "powercon-20a",
        "powercon-true1",
    }
)
_VIDEO_CONNECTORS: frozenset[RackDesignPortConnector] = frozenset(
    {"hdmi", "vga", "displayport", "smpte-311m", "opticalcon"}
)
_VIDEO_OTHER_PHYSICAL: frozenset[str] = frozenset(
    {"dvi", "sdi", "hd-sdi", "3g-sdi", "6g-sdi", "12g-sdi"}
)
_AUDIO_CONNECTORS: frozenset[RackDesignPortConnector] = frozenset(
    {"xlr-3", "trs", "trs-3-5", "ts", "rca", "speakon", "db25", "phoenix"}
)
_AUDIO_OTHER_PHYSICAL: frozenset[str] = frozenset({"audio"})
_LIGHTING_CONNECTORS: frozenset[RackDesignPortConnector] = frozenset({"xlr-5"})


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


def _validate_safe_label(
    value: str | None,
    *,
    max_len: int = MAX_ADAPTER_LABEL_LEN,
) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not (1 <= len(stripped) <= max_len):
        msg = f"Label must be 1..{max_len} characters"
        raise ValueError(msg)
    if "<" in stripped or ">" in stripped or any(ord(ch) < 32 or ord(ch) == 127 for ch in stripped):
        msg = "Label must not contain '<', '>', or ASCII control characters"
        raise ValueError(msg)
    return stripped


def _validate_required_safe_label(
    value: str,
    *,
    max_len: int = MAX_ADAPTER_LABEL_LEN,
) -> str:
    validated = _validate_safe_label(value, max_len=max_len)
    if validated is None:
        msg = "Label must not be empty"
        raise ValueError(msg)
    return validated


def validate_slug(value: str) -> str:
    """Validate a canonical lowercase slug matching SLUG_REGEX."""
    if not _SLUG_PATTERN.match(value):
        msg = f"Invalid slug {value!r}: must match {SLUG_REGEX}"
        raise ValueError(msg)
    return value


def validate_catalog_slug(value: str) -> str:
    """Validate a catalog/form-factor slug matching CATALOG_SLUG_REGEX without '..'."""
    if not _CATALOG_SLUG_PATTERN.match(value) or ".." in value:
        msg = f"Invalid catalog slug {value!r}: must match {CATALOG_SLUG_REGEX} without '..'"
        raise ValueError(msg)
    return value


def validate_id(value: str) -> str:
    """Validate a slot, bay, or shelf-item identifier."""
    if not _ID_PATTERN.match(value):
        msg = f"Invalid identifier {value!r}: must match ^[a-zA-Z0-9_-]{{1,64}}$"
        raise ValueError(msg)
    return value


def validate_color(value: str | None) -> str | None:
    """Validate a CSS hex (#RGB/#RRGGBB) or safe named CSS color matching rack-design."""
    if value is None:
        return None
    stripped = value.strip()
    if stripped != value or not stripped:
        msg = f"Invalid color {value!r}: must not have leading/trailing whitespace or be empty"
        raise ValueError(msg)
    if _HEX_COLOR_PATTERN.match(stripped) or stripped.lower() in SAFE_CSS_COLORS:
        return stripped
    msg = f"Invalid color {value!r}: expected #RGB, #RRGGBB, or a safe CSS color name"
    raise ValueError(msg)


def parse_semver(value: str) -> tuple[int, int, int]:
    """Parse a strict SemVer string (MAJOR.MINOR.PATCH) into an integer 3-tuple."""
    if not isinstance(value, str) or not (1 <= len(value) <= MAX_SCHEMA_VERSION_LEN):
        msg = f"Invalid SemVer {value!r}: expected string of length 1..{MAX_SCHEMA_VERSION_LEN}"
        raise ValueError(msg)
    match = _SEMVER_RE.match(value)
    if match is None:
        msg = f"Invalid SemVer {value!r}: must match {SEMVER_PATTERN}"
        raise ValueError(msg)
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def normalize_schema_version(value: object) -> SupportedSchemaVersion:
    """Normalize legacy integer `1` to '1.0.0' and validate against SUPPORTED_SCHEMA_VERSIONS."""
    if isinstance(value, int) and not isinstance(value, bool):
        if value == 1:
            return "1.0.0"
        supported = ", ".join(SUPPORTED_SCHEMA_VERSIONS)
        msg = (
            f"Unsupported integer schema_version {value!r}; "
            f"supported versions are: {supported} (or legacy integer 1)"
        )
        raise ValueError(msg)
    if not isinstance(value, str):
        supported = ", ".join(SUPPORTED_SCHEMA_VERSIONS)
        msg = (
            f"Invalid schema_version {value!r}; "
            f"expected SemVer string in ({supported}) or legacy integer 1"
        )
        raise ValueError(msg)
    parse_semver(value)
    if value not in SUPPORTED_SCHEMA_VERSIONS:
        supported = ", ".join(SUPPORTED_SCHEMA_VERSIONS)
        msg = f"Unsupported schema_version {value!r}; supported versions are: {supported}"
        raise ValueError(msg)
    return value  # type: ignore[return-value]


def _normalize_pcie_height(value: object) -> object:
    if isinstance(value, str) and value.strip().lower() == "half-height":
        return "low-profile"
    return value


def _dedupe_preserving_order[T](values: list[T] | None) -> list[T] | None:
    if values is None:
        return None
    seen: set[T] = set()
    out: list[T] = []
    for item in values:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _check_unique_port_ids(ports: list[PortSpec], *, context: str) -> None:
    seen: set[str] = set()
    for port in ports:
        if port.port_id in seen:
            msg = f"Duplicate port_id {port.port_id!r} in {context}"
            raise ValueError(msg)
        seen.add(port.port_id)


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


def catalog_asset_slug(slug: str) -> str:
    """Return a URL- and rack-design-imageHref-safe path segment for a catalog slug."""
    return slug.replace("+", "-plus")


def downcast_connector(physical_connector: str) -> RackDesignPortConnector:
    """Map a library physical_connector string to rack-design's closed 50-value PortConnector."""
    return _CONNECTOR_DOWNCAST_MAP.get(physical_connector.lower(), "other")


def default_cable_category(physical_connector: str) -> CableCategory:
    """Return the default rack-design CableCategory for a physical connector."""
    normalized = physical_connector.lower()
    downcast = downcast_connector(normalized)
    if downcast in _POWER_CONNECTORS:
        return "power"
    if downcast in _VIDEO_CONNECTORS or normalized in _VIDEO_OTHER_PHYSICAL:
        return "video"
    if downcast in _AUDIO_CONNECTORS or normalized in _AUDIO_OTHER_PHYSICAL:
        return "audio"
    if downcast in _LIGHTING_CONNECTORS:
        return "lighting"
    return "data"


class SourceLink(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=128)
    url: str
    shared_product_page: bool = False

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


class InlineDriveSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str | None = None
    name: str | None = None
    form_factor: DriveBayFormFactor | None = None
    interface: DriveInterface | None = None
    speed_gbps: float | None = Field(default=None, gt=0.0, le=MAX_SPEED_GBPS)
    pcie_gen: int | None = Field(default=None, ge=1, le=MAX_PCIE_GEN)
    pcie_lanes: PcieLanes | None = None
    adapter: str | None = None

    @field_validator("slug", "adapter")
    @classmethod
    def _check_slugs(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_catalog_slug(value)

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str | None) -> str | None:
        return _validate_drive_bay_text(value)


class DriveBaySlot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bay: int = Field(ge=0)
    populated: bool | None = None
    media: DriveMediaType | None = None
    label: str | None = None
    capacity: str | None = None
    drive: str | InlineDriveSpec | None = None
    adapter: str | None = None

    @field_validator("label", "capacity")
    @classmethod
    def _check_text(cls, value: str | None) -> str | None:
        return _validate_drive_bay_text(value)

    @field_validator("drive")
    @classmethod
    def _check_drive(cls, value: str | InlineDriveSpec | None) -> str | InlineDriveSpec | None:
        if isinstance(value, str):
            return validate_catalog_slug(value)
        return value

    @field_validator("adapter")
    @classmethod
    def _check_adapter(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_catalog_slug(value)


class DriveBayArray(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    face: ViewFace = "front"
    form_factor: DriveBayFormFactor
    accepted_form_factors: list[DriveBayFormFactor] | None = Field(default=None, max_length=3)
    count: int = Field(ge=1, le=MAX_DRIVE_BAYS)
    rows: int | None = Field(default=None, ge=1)
    cols: int | None = Field(default=None, ge=1)
    orientation: DriveBayOrientation = "horizontal"
    hot_swap: bool | None = None
    media: DriveMediaType | None = None
    supported_interfaces: list[DriveInterface] | None = Field(default=None, max_length=3)
    max_speed_gbps: float | None = Field(default=None, gt=0.0, le=MAX_SPEED_GBPS)
    pcie_gen: int | None = Field(default=None, ge=1, le=MAX_PCIE_GEN)
    pcie_lanes: PcieLanes | None = None
    bbox: BoundingBoxMm | None = None
    slots: list[DriveBaySlot] = Field(default_factory=list)

    @field_validator("id")
    @classmethod
    def _check_id(cls, value: str) -> str:
        return validate_slug(value)

    @field_validator("accepted_form_factors")
    @classmethod
    def _check_accepted_form_factors(
        cls, value: list[DriveBayFormFactor] | None
    ) -> list[DriveBayFormFactor] | None:
        return _dedupe_preserving_order(value)

    @field_validator("supported_interfaces")
    @classmethod
    def _check_supported_interfaces(
        cls, value: list[DriveInterface] | None
    ) -> list[DriveInterface] | None:
        return _dedupe_preserving_order(value)

    @model_validator(mode="after")
    def _check_grid_capacity(self) -> DriveBayArray:
        if self.rows is not None and self.cols is not None and self.rows * self.cols < self.count:
            msg = (
                f"Drive bay array {self.id!r} grid {self.rows}x{self.cols} "
                f"cannot hold count={self.count}"
            )
            raise ValueError(msg)
        return self


class PortSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    port_id: str
    face: ViewFace
    physical_connector: str
    category: CableCategory | None = None
    role: PortRole = "interface"
    direction: PortDirection | None = None
    gender: PortGender | None = None
    dx_mm: float | None = Field(default=None, ge=0.0, le=PANEL_WIDTH_MM)
    dy_mm: float | None = Field(default=None, ge=0.0)
    nx: float | None = Field(default=None, ge=0.0, le=1.0)
    ny: float | None = Field(default=None, ge=0.0, le=1.0)
    rotation_deg: PortRotationDeg | None = None
    exit_dir: ExitDirection = "out"
    label: str | None = None
    supported_cables: list[CableType] | None = Field(default=None, max_length=30)
    max_speed_gbps: float | None = Field(default=None, gt=0.0, le=MAX_SPEED_GBPS)
    max_power_watts: float | None = Field(default=None, gt=0.0, le=MAX_POWER_WATTS)
    poe_watts: float | None = Field(default=None, gt=0.0, le=MAX_POWER_WATTS)
    max_bandwidth_gbps: float | None = Field(default=None, gt=0.0, le=MAX_BANDWIDTH_GBPS)
    outlet_bank: str | None = None
    switched: bool | None = None
    battery_backed: bool | None = None
    surge_protected: bool | None = None
    impedance_ohms: float | None = Field(default=None, gt=0.0, le=MAX_IMPEDANCE_OHMS)
    sdi_standard: SdiStandard | None = None
    signal_level: AudioSignalLevel | None = None
    balanced: bool | None = None
    phantom_power_48v: bool | None = None
    av_protocol: AvProtocol | None = None
    dmx_universe: int | None = Field(default=None, ge=1, le=MAX_DMX_UNIVERSE)

    @field_validator("outlet_bank")
    @classmethod
    def _check_outlet_bank(cls, value: str | None) -> str | None:
        return _validate_safe_label(value, max_len=MAX_ADAPTER_LABEL_LEN)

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

    @field_validator("supported_cables")
    @classmethod
    def _check_supported_cables(cls, value: list[CableType] | None) -> list[CableType] | None:
        return _dedupe_preserving_order(value)

    @model_validator(mode="after")
    def _check_coordinates(self) -> PortSpec:
        has_x = self.dx_mm is not None or self.nx is not None
        has_y = self.dy_mm is not None or self.ny is not None
        if has_x != has_y:
            msg = "PortSpec must provide both X (dx_mm/nx) and Y (dy_mm/ny), or omit all four"
            raise ValueError(msg)
        return self


class CableAdapterSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    from_connector: RackDesignPortConnector = Field(alias="from")
    to_connector: RackDesignPortConnector = Field(alias="to")
    label: str | None = None
    max_speed_gbps: float | None = Field(default=None, gt=0.0, le=MAX_SPEED_GBPS)
    max_bandwidth_gbps: float | None = Field(default=None, gt=0.0, le=MAX_BANDWIDTH_GBPS)
    max_power_watts: float | None = Field(default=None, gt=0.0, le=MAX_POWER_WATTS)

    @field_validator("label")
    @classmethod
    def _check_label(cls, value: str | None) -> str | None:
        return _validate_safe_label(value)


class CableAdapterCatalogSpec(CableAdapterSpec):
    slug: str
    name: str
    manufacturer: str | None = None
    notes: str | None = None

    @field_validator("slug")
    @classmethod
    def _check_slug(cls, value: str) -> str:
        return validate_catalog_slug(value)

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str) -> str:
        return _validate_required_safe_label(value)

    @field_validator("manufacturer")
    @classmethod
    def _check_manufacturer(cls, value: str | None) -> str | None:
        return _validate_safe_label(value, max_len=128)


class CableCatalogSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str
    name: str
    manufacturer: str
    type: CableType
    length_m: float = Field(gt=0.0, le=MAX_CABLE_LENGTH_M)
    from_connector: RackDesignPortConnector
    to_connector: RackDesignPortConnector
    od_mm: float | None = Field(default=None, gt=0.0, le=MAX_CABLE_OD_MM)
    min_bend_radius_mm: float | None = Field(default=None, gt=0.0, le=MAX_CABLE_BEND_RADIUS_MM)
    unidirectional: bool | None = None
    max_speed_gbps: float | None = Field(default=None, gt=0.0, le=MAX_SPEED_GBPS)
    max_bandwidth_gbps: float | None = Field(default=None, gt=0.0, le=MAX_BANDWIDTH_GBPS)
    impedance_ohms: float | None = Field(default=None, gt=0.0, le=MAX_IMPEDANCE_OHMS)
    sdi_standard: SdiStandard | None = None
    max_distance_m: float | None = Field(default=None, gt=0.0, le=MAX_CABLE_DISTANCE_M)
    notes: str | None = None

    @field_validator("slug")
    @classmethod
    def _check_slug(cls, value: str) -> str:
        return validate_catalog_slug(value)

    @field_validator("name", "manufacturer")
    @classmethod
    def _check_labels(cls, value: str) -> str:
        return _validate_required_safe_label(value, max_len=128)


class DevicePowerSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_power_watts: float | None = Field(default=None, ge=0.0, le=MAX_POWER_WATTS)
    poe_budget_watts: float | None = Field(default=None, ge=0.0, le=MAX_POWER_WATTS)
    psu_count: int | None = Field(default=None, ge=1, le=MAX_PSU_COUNT)
    psu_redundant: bool | None = None
    psu_hot_swap: bool | None = None
    heat_dissipation_btu_hr: float | None = Field(
        default=None, ge=0.0, le=MAX_HEAT_DISSIPATION_BTU_HR
    )
    ups_battery_backup: bool | None = None
    ups_capacity_va: float | None = Field(default=None, ge=0.0, le=MAX_POWER_WATTS)
    ups_battery_wh: float | None = Field(default=None, ge=0.0, le=MAX_UPS_BATTERY_WH)
    ups_runtime_full_load_min: float | None = Field(default=None, ge=0.0, le=MAX_UPS_RUNTIME_MIN)
    ups_runtime_half_load_min: float | None = Field(default=None, ge=0.0, le=MAX_UPS_RUNTIME_MIN)
    nominal_voltage_v: float | None = Field(default=None, gt=0.0, le=MAX_NOMINAL_VOLTAGE_V)
    max_input_amps: float | None = Field(default=None, gt=0.0, le=MAX_INPUT_AMPS)


class StorageDriveSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str
    name: str
    form_factor: DriveBayFormFactor
    media: StorageDriveMediaType
    interface: DriveInterface
    speed_gbps: float | None = Field(default=None, gt=0.0, le=MAX_SPEED_GBPS)
    pcie_gen: int | None = Field(default=None, ge=1, le=MAX_PCIE_GEN)
    pcie_lanes: PcieLanes | None = None
    default_capacity: str | None = None

    @field_validator("slug")
    @classmethod
    def _check_slug(cls, value: str) -> str:
        return validate_catalog_slug(value)

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str) -> str:
        return _validate_required_safe_label(value)

    @field_validator("default_capacity")
    @classmethod
    def _check_default_capacity(cls, value: str | None) -> str | None:
        return _validate_drive_bay_text(value)


class PcieSlotSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    form_factor: CardFormFactor = "pcie"
    height: PcieBracketHeight | None = None
    orientation: PcieSlotOrientation | None = None
    max_slot_width: PcieSlotWidth | None = None
    lanes: PcieLanes | None = None
    pcie_gen: int | None = Field(default=None, ge=1, le=MAX_PCIE_GEN)
    max_power_watts: float | None = Field(default=None, gt=0.0, le=MAX_POWER_WATTS)
    face: ViewFace | None = None
    dx_mm: float | None = Field(default=None, ge=0.0, le=PANEL_WIDTH_MM)
    dy_mm: float | None = Field(default=None, ge=0.0)
    nx: float | None = Field(default=None, ge=0.0, le=1.0)
    ny: float | None = Field(default=None, ge=0.0, le=1.0)

    @field_validator("id")
    @classmethod
    def _check_id(cls, value: str) -> str:
        return validate_id(value)

    @field_validator("height", mode="before")
    @classmethod
    def _check_height(cls, value: object) -> object:
        return _normalize_pcie_height(value)

    @model_validator(mode="after")
    def _check_coordinates(self) -> PcieSlotSpec:
        if not is_bracketless_card_form_factor(self.form_factor) and self.height is None:
            msg = f"PCIe slot {self.id!r} requires 'height' when form_factor is 'pcie'"
            raise ValueError(msg)
        has_x = self.dx_mm is not None or self.nx is not None
        has_y = self.dy_mm is not None or self.ny is not None
        if has_x != has_y:
            msg = "PcieSlotSpec must provide both X (dx_mm/nx) and Y (dy_mm/ny), or omit all four"
            raise ValueError(msg)
        return self


class AddInCardSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str
    name: str
    form_factor: CardFormFactor = "pcie"
    height: PcieBracketHeight | None = None
    slot_width: PcieSlotWidth | None = None
    lanes: PcieLanes | None = None
    pcie_gen: int | None = Field(default=None, ge=1, le=MAX_PCIE_GEN)
    power_watts: float | None = Field(default=None, gt=0.0, le=MAX_POWER_WATTS)
    front_svg: str | None = None
    rear_svg: str | None = None
    ports: list[PortSpec] = Field(default_factory=list, max_length=MAX_CARD_PORTS)

    @field_validator("slug")
    @classmethod
    def _check_slug(cls, value: str) -> str:
        return validate_catalog_slug(value)

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str) -> str:
        return _validate_required_safe_label(value)

    @field_validator("height", mode="before")
    @classmethod
    def _check_height(cls, value: object) -> object:
        return _normalize_pcie_height(value)

    @field_validator("front_svg", "rear_svg")
    @classmethod
    def _check_svg_paths(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_relative_asset_path(value, allowed_exts=(".svg",))

    @model_validator(mode="after")
    def _check_ports(self) -> AddInCardSpec:
        if is_bracketless_card_form_factor(self.form_factor):
            if self.slot_width is not None and self.slot_width > 1:
                label = "M.2" if self.form_factor == "m.2" else "Mini PCIe"
                msg = f"{label} add-in card {self.slug!r} cannot exceed slot_width=1"
                raise ValueError(msg)
        else:
            if self.height is None:
                msg = f"PCIe add-in card {self.slug!r} requires 'height'"
                raise ValueError(msg)
            if self.slot_width is None:
                msg = f"PCIe add-in card {self.slug!r} requires 'slot_width'"
                raise ValueError(msg)
        _check_unique_port_ids(self.ports, context=f"add-in card {self.slug!r}")
        return self


class InstalledCardSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slot: str
    slug: str | None = None
    name: str | None = None
    form_factor: CardFormFactor | None = None
    height: PcieBracketHeight | None = None
    slot_width: PcieSlotWidth | None = None
    lanes: PcieLanes | None = None
    pcie_gen: int | None = Field(default=None, ge=1, le=MAX_PCIE_GEN)
    power_watts: float | None = Field(default=None, gt=0.0, le=MAX_POWER_WATTS)
    image_href: str | None = None
    rear_image_href: str | None = None
    ports: list[PortSpec] | None = Field(default=None, max_length=MAX_CARD_PORTS)

    @field_validator("slot")
    @classmethod
    def _check_slot(cls, value: str) -> str:
        return validate_id(value)

    @field_validator("slug")
    @classmethod
    def _check_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_catalog_slug(value)

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str | None) -> str | None:
        return _validate_safe_label(value)

    @field_validator("height", mode="before")
    @classmethod
    def _check_height(cls, value: object) -> object:
        return _normalize_pcie_height(value)

    @field_validator("image_href", "rear_image_href")
    @classmethod
    def _check_image_hrefs(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_relative_asset_path(value, allowed_exts=(".png", ".jpg", ".jpeg", ".webp"))

    @model_validator(mode="after")
    def _check_ports(self) -> InstalledCardSpec:
        if self.ports:
            _check_unique_port_ids(self.ports, context=f"installed card in slot {self.slot!r}")
        return self


class DeviceMountKitSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str | None = None
    name: str | None = None
    style: DeviceMountKitStyle | None = None
    spans_full_width: bool | None = None
    ear_side: DeviceMountKitEarSide | None = None

    @field_validator("slug")
    @classmethod
    def _check_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_catalog_slug(value)

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str | None) -> str | None:
        return _validate_safe_label(value)


class ModuleBaySpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    width_mm: float = Field(gt=0.0, le=CLEAR_OPENING_MM)
    height_mm: float | None = Field(default=None, gt=0.0, le=MAX_MODULE_DIMENSION_MM)
    max_bay_span: int | None = Field(default=None, ge=1, le=MAX_MODULE_BAY_SPAN)
    accepted_form_factors: list[str] | None = Field(
        default=None, max_length=MAX_MODULE_FORM_FACTORS
    )
    face: ModuleBayFace | None = None
    bay_kind: ModuleBayKind | None = None
    hot_swappable: bool | None = None
    dx_mm: float | None = Field(default=None, ge=0.0, le=CLEAR_OPENING_MM)
    dy_mm: float | None = Field(default=None, ge=0.0, le=MAX_MODULE_DIMENSION_MM)

    @field_validator("id")
    @classmethod
    def _check_id(cls, value: str) -> str:
        return validate_id(value)

    @field_validator("accepted_form_factors")
    @classmethod
    def _check_form_factors(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        validated = [validate_catalog_slug(item) for item in value]
        return _dedupe_preserving_order(validated)


class ModuleSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str
    name: str
    width_mm: float = Field(gt=0.0, le=MAX_MODULE_DIMENSION_MM)
    height_mm: float | None = Field(default=None, gt=0.0, le=MAX_MODULE_DIMENSION_MM)
    bay_span: int | None = Field(default=None, ge=1, le=MAX_MODULE_BAY_SPAN)
    form_factor: str | None = None
    front_svg: str | None = None
    rear_svg: str | None = None
    ports: list[PortSpec] = Field(default_factory=list, max_length=MAX_MODULE_PORTS)

    @field_validator("slug")
    @classmethod
    def _check_slug(cls, value: str) -> str:
        return validate_catalog_slug(value)

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str) -> str:
        return _validate_required_safe_label(value)

    @field_validator("form_factor")
    @classmethod
    def _check_form_factor(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_catalog_slug(value)

    @field_validator("front_svg", "rear_svg")
    @classmethod
    def _check_svg_paths(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_relative_asset_path(value, allowed_exts=(".svg",))

    @model_validator(mode="after")
    def _check_ports(self) -> ModuleSpec:
        _check_unique_port_ids(self.ports, context=f"module {self.slug!r}")
        return self


class InstalledModuleSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bay: str
    slug: str | None = None
    name: str | None = None
    width_mm: float | None = Field(default=None, gt=0.0, le=MAX_MODULE_DIMENSION_MM)
    height_mm: float | None = Field(default=None, gt=0.0, le=MAX_MODULE_DIMENSION_MM)
    bay_span: int | None = Field(default=None, ge=1, le=MAX_MODULE_BAY_SPAN)
    form_factor: str | None = None
    image_href: str | None = None
    rear_image_href: str | None = None
    ports: list[PortSpec] | None = Field(default=None, max_length=MAX_MODULE_PORTS)

    @field_validator("bay")
    @classmethod
    def _check_bay(cls, value: str) -> str:
        return validate_id(value)

    @field_validator("slug", "form_factor")
    @classmethod
    def _check_slugs(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_catalog_slug(value)

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str | None) -> str | None:
        return _validate_safe_label(value)

    @field_validator("image_href", "rear_image_href")
    @classmethod
    def _check_image_hrefs(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_relative_asset_path(value, allowed_exts=(".png", ".jpg", ".jpeg", ".webp"))

    @model_validator(mode="after")
    def _check_ports(self) -> InstalledModuleSpec:
        if self.ports:
            _check_unique_port_ids(self.ports, context=f"installed module in bay {self.bay!r}")
        return self


class RackShelfSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mount_style: RackShelfMountStyle | None = None
    support_direction: RackShelfSupportDirection | None = None
    support_u: int | None = Field(default=None, ge=1, le=MAX_SHELF_CLEARANCE_U)
    deck_thickness_mm: float | None = Field(default=None, gt=0.0, le=MAX_SHELF_DECK_THICKNESS_MM)
    usable_width_mm: float | None = Field(default=None, gt=0.0, le=CLEAR_OPENING_MM)
    clearance_u: int | None = Field(default=None, ge=1, le=MAX_SHELF_CLEARANCE_U)
    max_load_kg: float | None = Field(default=None, gt=0.0, le=MAX_SHELF_LOAD_KG)


class ShelfItemCatalogSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str
    manufacturer: str | None = None
    name: str
    width_mm: float = Field(gt=0.0, le=MAX_SHELF_ITEM_DIMENSION_MM)
    height_mm: float = Field(gt=0.0, le=MAX_SHELF_ITEM_DIMENSION_MM)
    depth_mm: float | None = Field(default=None, gt=0.0, le=MAX_SHELF_ITEM_DIMENSION_MM)
    weight_kg: float | None = Field(default=None, gt=0.0, le=MAX_SHELF_LOAD_KG)
    front_svg: str | None = None
    rear_svg: str | None = None
    drive_bays: list[DriveBayArray] = Field(default_factory=list)
    power: DevicePowerSpec | None = None
    ports: list[PortSpec] = Field(default_factory=list, max_length=MAX_SHELF_ITEM_PORTS)

    @field_validator("slug")
    @classmethod
    def _check_slug(cls, value: str) -> str:
        return validate_catalog_slug(value)

    @field_validator("manufacturer")
    @classmethod
    def _check_manufacturer(cls, value: str | None) -> str | None:
        return _validate_safe_label(value, max_len=128)

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str) -> str:
        return _validate_required_safe_label(value)

    @field_validator("front_svg", "rear_svg")
    @classmethod
    def _check_svg_paths(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_relative_asset_path(value, allowed_exts=(".svg",))

    @model_validator(mode="after")
    def _check_ports(self) -> ShelfItemCatalogSpec:
        _check_unique_port_ids(self.ports, context=f"shelf item {self.slug!r}")
        return self


class ShelfItemSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    slug: str | None = None
    manufacturer: str | None = None
    name: str | None = None
    width_mm: float | None = Field(default=None, gt=0.0, le=MAX_SHELF_ITEM_DIMENSION_MM)
    height_mm: float | None = Field(default=None, gt=0.0, le=MAX_SHELF_ITEM_DIMENSION_MM)
    depth_mm: float | None = Field(default=None, gt=0.0, le=MAX_SHELF_ITEM_DIMENSION_MM)
    weight_kg: float | None = Field(default=None, gt=0.0, le=MAX_SHELF_LOAD_KG)
    align: DeviceHorizontalAlign | None = None
    x_offset_mm: float | None = Field(default=None, ge=0.0, le=CLEAR_OPENING_MM)
    face: ViewFace | None = None
    image_href: str | None = None
    rear_image_href: str | None = None
    drive_bays: list[DriveBayArray] | None = None
    power: DevicePowerSpec | None = None
    ports: list[PortSpec] | None = Field(default=None, max_length=MAX_SHELF_ITEM_PORTS)

    @field_validator("id")
    @classmethod
    def _check_id(cls, value: str) -> str:
        return validate_id(value)

    @field_validator("slug")
    @classmethod
    def _check_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_catalog_slug(value)

    @field_validator("manufacturer")
    @classmethod
    def _check_manufacturer(cls, value: str | None) -> str | None:
        return _validate_safe_label(value, max_len=128)

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str | None) -> str | None:
        return _validate_safe_label(value)

    @field_validator("image_href", "rear_image_href")
    @classmethod
    def _check_image_hrefs(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_relative_asset_path(value, allowed_exts=(".png", ".jpg", ".jpeg", ".webp"))

    @model_validator(mode="after")
    def _check_ports(self) -> ShelfItemSpec:
        if self.ports:
            _check_unique_port_ids(self.ports, context=f"shelf item {self.id!r}")
        return self


class EnclosureFanSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    count: int = Field(ge=1, le=MAX_ENCLOSURE_FANS)
    diameter_mm: float | None = Field(default=None, gt=MIN_FAN_DIAMETER_MM, le=MAX_FAN_DIAMETER_MM)
    placement: EnclosureFanPlacement | None = None
    airflow: EnclosureFanAirflow | None = None


class EnclosurePanelSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    material: EnclosureMaterial
    color: str | None = None
    opacity: float | None = Field(default=None, gt=0.0, le=1.0)
    lockable: bool | None = None
    hinge_side: EnclosureHingeSide | None = None
    fans: EnclosureFanSpec | None = None
    label: str | None = None

    @field_validator("material", mode="before")
    @classmethod
    def _normalize_material(cls, value: object) -> object:
        if isinstance(value, str) and value == "none":
            return "open"
        return value

    @field_validator("color")
    @classmethod
    def _check_color(cls, value: str | None) -> str | None:
        return validate_color(value)

    @field_validator("label")
    @classmethod
    def _check_label(cls, value: str | None) -> str | None:
        return _validate_safe_label(value, max_len=MAX_ENCLOSURE_LABEL_LEN)


class RackEnclosureSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    front_door: EnclosurePanelSpec | None = None
    rear_door: EnclosurePanelSpec | None = None
    left_panel: EnclosurePanelSpec | None = None
    right_panel: EnclosurePanelSpec | None = None
    top_panel: EnclosurePanelSpec | None = None

    @field_validator(
        "front_door", "rear_door", "left_panel", "right_panel", "top_panel", mode="before"
    )
    @classmethod
    def _coerce_material_shorthand(cls, value: object) -> object:
        if isinstance(value, str):
            return {"material": value}
        return value


class RackModelSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str
    manufacturer: str | None = None
    name: str
    u_height: int = Field(ge=1, le=60)
    width_mm: RackWidthMm = 600
    depth_mm: float = Field(gt=0.0, le=MAX_RACK_DEPTH_MM)
    usable_depth_mm: float = Field(gt=0.0, le=MAX_RACK_DEPTH_MM)
    side_cable_clearance_mm: float | None = Field(default=None, ge=0.0, le=MAX_SIDE_CLEARANCE_MM)
    left_cable_clearance_mm: float | None = Field(default=None, ge=0.0, le=MAX_SIDE_CLEARANCE_MM)
    right_cable_clearance_mm: float | None = Field(default=None, ge=0.0, le=MAX_SIDE_CLEARANCE_MM)
    color: str | None = None
    finish: RackFinish | None = None
    enclosure: RackEnclosureSpec = Field(default_factory=RackEnclosureSpec)
    notes: str | None = None

    @field_validator("slug")
    @classmethod
    def _check_slug(cls, value: str) -> str:
        return validate_catalog_slug(value)

    @field_validator("manufacturer")
    @classmethod
    def _check_manufacturer(cls, value: str | None) -> str | None:
        return _validate_safe_label(value, max_len=128)

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str) -> str:
        return _validate_required_safe_label(value, max_len=128)

    @field_validator("color")
    @classmethod
    def _check_color(cls, value: str | None) -> str | None:
        return validate_color(value)

    @model_validator(mode="after")
    def _check_depth_bounds(self) -> RackModelSpec:
        if self.usable_depth_mm > self.depth_mm:
            msg = (
                f"usable_depth_mm ({self.usable_depth_mm}) cannot exceed "
                f"outer depth_mm ({self.depth_mm})"
            )
            raise ValueError(msg)
        return self


class RackCatalogFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: SupportedSchemaVersion = CURRENT_SCHEMA_VERSION
    items: list[RackModelSpec] = Field(default_factory=list)

    @field_validator("schema_version", mode="before")
    @classmethod
    def _check_schema_version(cls, value: object) -> SupportedSchemaVersion:
        return normalize_schema_version(value)

    @model_validator(mode="after")
    def _check_unique_slugs(self) -> RackCatalogFile:
        seen: set[str] = set()
        for item in self.items:
            if item.slug in seen:
                msg = f"Duplicate rack slug {item.slug!r} in rack catalog"
                raise ValueError(msg)
            seen.add(item.slug)
        return self


class ComponentCatalog(BaseModel):
    model_config = ConfigDict(extra="forbid")

    drives: list[StorageDriveSpec] = Field(default_factory=list)
    cards: list[AddInCardSpec] = Field(default_factory=list)
    modules: list[ModuleSpec] = Field(default_factory=list)
    shelf_items: list[ShelfItemCatalogSpec] = Field(default_factory=list)
    adapters: list[CableAdapterCatalogSpec] = Field(default_factory=list)
    racks: list[RackModelSpec] = Field(default_factory=list)
    cables: list[CableCatalogSpec] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_unique_and_sort(self) -> ComponentCatalog:
        for category_name in (
            "drives",
            "cards",
            "modules",
            "shelf_items",
            "adapters",
            "racks",
            "cables",
        ):
            items = getattr(self, category_name)
            seen: set[str] = set()
            for item in items:
                if item.slug in seen:
                    msg = f"Duplicate catalog slug {item.slug!r} in {category_name}"
                    raise ValueError(msg)
                seen.add(item.slug)
            items.sort(key=lambda item: item.slug)
        return self

    @property
    def total_items(self) -> int:
        return (
            len(self.drives)
            + len(self.cards)
            + len(self.modules)
            + len(self.shelf_items)
            + len(self.adapters)
            + len(self.racks)
            + len(self.cables)
        )


class NetBoxProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_slug: str
    source_url: str | None = None
    imported_at: str | None = None
    part_number: str | None = None


class DeviceRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: SupportedSchemaVersion = CURRENT_SCHEMA_VERSION
    rev_id: str
    label: str = Field(min_length=1, max_length=128)
    release_year: int | None = Field(default=None, ge=1980, le=2100)
    part_numbers: list[str] = Field(default_factory=list)
    notes: str | None = None
    u_height: int = Field(ge=0, le=60)
    is_full_depth: bool = True
    depth_mm: float | None = Field(default=None, gt=0.0, le=MAX_DEVICE_DEPTH_MM)
    weight_kg: float | None = Field(default=None, gt=0.0)
    width_mm: float | None = Field(default=None, gt=0.0, le=CLEAR_OPENING_MM)
    height_mm: float | None = Field(default=None, gt=0.0, le=MAX_DEVICE_HEIGHT_MM)
    mount_kit: DeviceMountKitSpec | None = None
    shelf: RackShelfSpec | None = None
    airflow: AirflowDirection | None = None
    crop_frame: CropFrame = "panel"
    variants: VariantMap = Field(default_factory=VariantMap)
    ports: list[PortSpec] = Field(default_factory=list, max_length=MAX_DEVICE_PORTS)
    drive_bay_arrays: list[DriveBayArray] = Field(default_factory=list)
    pcie_slots: list[PcieSlotSpec] = Field(default_factory=list, max_length=MAX_PCIE_SLOTS)
    module_bays: list[ModuleBaySpec] = Field(default_factory=list, max_length=MAX_MODULE_BAYS)
    power: DevicePowerSpec | None = None
    netbox: NetBoxProvenance | None = None

    @field_validator("schema_version", mode="before")
    @classmethod
    def _check_schema_version(cls, value: object) -> SupportedSchemaVersion:
        return normalize_schema_version(value)

    @field_validator("rev_id")
    @classmethod
    def _check_rev_id(cls, value: str) -> str:
        return validate_slug(value)

    @model_validator(mode="after")
    def _validate_geometry_and_ports(self) -> DeviceRevision:
        if self.schema_version == "1.0.0":
            v1_1_violations: list[str] = []
            if self.u_height == 0:
                v1_1_violations.append("u_height=0 (0U vertical PDU)")
            if self.width_mm is not None:
                v1_1_violations.append("width_mm")
            if self.height_mm is not None:
                v1_1_violations.append("height_mm")
            if self.mount_kit is not None:
                v1_1_violations.append("mount_kit")
            if self.shelf is not None:
                v1_1_violations.append("shelf")
            if self.pcie_slots:
                v1_1_violations.append("pcie_slots")
            if self.module_bays:
                v1_1_violations.append("module_bays")
            if self.power is not None:
                v1_1_violations.append("power")
            for port in self.ports:
                if any(
                    val is not None
                    for val in (
                        port.direction,
                        port.supported_cables,
                        port.max_speed_gbps,
                        port.max_power_watts,
                        port.poe_watts,
                        port.max_bandwidth_gbps,
                        port.outlet_bank,
                        port.switched,
                        port.battery_backed,
                        port.surge_protected,
                        port.impedance_ohms,
                        port.sdi_standard,
                        port.signal_level,
                        port.balanced,
                        port.phantom_power_48v,
                        port.av_protocol,
                        port.dmx_universe,
                        port.rotation_deg,
                    )
                ):
                    v1_1_violations.append(f"ports[{port.port_id}] capability fields")
                    break
            for array in self.drive_bay_arrays:
                if (
                    any(
                        val is not None
                        for val in (
                            array.accepted_form_factors,
                            array.hot_swap,
                            array.supported_interfaces,
                            array.max_speed_gbps,
                            array.pcie_gen,
                            array.pcie_lanes,
                        )
                    )
                    or array.form_factor == "m.2"
                ):
                    v1_1_violations.append(f"drive_bay_arrays[{array.id}] interface fields")
                    break
                if any(slot.drive is not None or slot.adapter is not None for slot in array.slots):
                    v1_1_violations.append(f"drive_bay_arrays[{array.id}].slots drive/adapter")
                    break
            if v1_1_violations:
                fields_str = ", ".join(v1_1_violations)
                msg = (
                    f"schema_version '1.0.0' does not support 1.1.0+ fields ({fields_str}); "
                    f"upgrade schema_version to '{CURRENT_SCHEMA_VERSION}'"
                )
                raise ValueError(msg)

        if self.schema_version == "1.1.0":
            rotated = [p.port_id for p in self.ports if p.rotation_deg is not None]
            if rotated:
                msg = (
                    f"schema_version '1.1.0' does not support 2.0.0+ port rotation_deg "
                    f"({', '.join(rotated[:5])}); upgrade schema_version to "
                    f"'{CURRENT_SCHEMA_VERSION}'"
                )
                raise ValueError(msg)

        if self.u_height == 0:
            if self.width_mm is None or self.height_mm is None:
                msg = "0U vertical devices (u_height=0) must specify both width_mm and height_mm"
                raise ValueError(msg)
            max_width_mm = self.width_mm
            max_height_mm = self.height_mm
        else:
            max_width_mm = PANEL_WIDTH_MM
            max_height_mm = self.u_height * U_HEIGHT_MM

        seen_port_ids: set[str] = set()
        for port in self.ports:
            if port.port_id in seen_port_ids:
                msg = f"Duplicate port_id {port.port_id!r} in revision {self.rev_id!r}"
                raise ValueError(msg)
            seen_port_ids.add(port.port_id)
            if port.dx_mm is not None and port.dx_mm > max_width_mm:
                msg = (
                    f"Port {port.port_id!r} dx_mm={port.dx_mm} exceeds "
                    f"device width ({max_width_mm:.2f} mm)"
                )
                raise ValueError(msg)
            if port.dy_mm is not None and port.dy_mm > max_height_mm:
                msg = (
                    f"Port {port.port_id!r} dy_mm={port.dy_mm} exceeds "
                    f"device height ({max_height_mm:.2f} mm)"
                )
                raise ValueError(msg)

        for array in self.drive_bay_arrays:
            if array.bbox is None:
                continue
            if array.bbox.x_mm + array.bbox.w_mm > max_width_mm + _BBOX_EPSILON_MM:
                msg = f"Drive bay array {array.id!r} bbox exceeds device width"
                raise ValueError(msg)
            if array.bbox.y_mm + array.bbox.h_mm > max_height_mm + _BBOX_EPSILON_MM:
                msg = f"Drive bay array {array.id!r} bbox exceeds device height"
                raise ValueError(msg)

        seen_pcie_ids: set[str] = set()
        for slot in self.pcie_slots:
            if slot.id in seen_pcie_ids:
                msg = f"Duplicate pcie_slot id {slot.id!r} in revision {self.rev_id!r}"
                raise ValueError(msg)
            seen_pcie_ids.add(slot.id)
            if slot.dy_mm is not None and slot.dy_mm > max_height_mm:
                msg = (
                    f"PCIe slot {slot.id!r} dy_mm={slot.dy_mm} exceeds "
                    f"u_height * U_HEIGHT_MM ({max_height_mm:.2f} mm)"
                )
                raise ValueError(msg)

        seen_bay_ids: set[str] = set()
        for bay in self.module_bays:
            if bay.id in seen_bay_ids:
                msg = f"Duplicate module_bay id {bay.id!r} in revision {self.rev_id!r}"
                raise ValueError(msg)
            seen_bay_ids.add(bay.id)
            if bay.dy_mm is not None and bay.dy_mm > max_height_mm:
                msg = (
                    f"Module bay {bay.id!r} dy_mm={bay.dy_mm} exceeds "
                    f"u_height * U_HEIGHT_MM ({max_height_mm:.2f} mm)"
                )
                raise ValueError(msg)
        return self


class DeviceDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: SupportedSchemaVersion = CURRENT_SCHEMA_VERSION
    manufacturer: str = Field(min_length=1, max_length=128)
    manufacturer_slug: str
    model: str = Field(min_length=1, max_length=128)
    slug: str
    default_revision: str
    summary: str = ""
    tags: list[str] = Field(default_factory=list)
    sources: list[SourceLink] = Field(default_factory=list)

    @field_validator("schema_version", mode="before")
    @classmethod
    def _check_schema_version(cls, value: object) -> SupportedSchemaVersion:
        return normalize_schema_version(value)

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
