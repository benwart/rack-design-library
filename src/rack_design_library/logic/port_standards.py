"""Standardized physical port dimensions vendored from rack-design v2.0.0."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from typing import Literal, cast

from rack_design_library.models import (
    PortRotationDeg,
    RackDesignPortConnector,
    downcast_connector,
)

PORT_STANDARDS_SCHEMA_VERSION: str = "2.0.0"

PortShape = Literal["rect", "circle", "d-sub", "flange"]


@dataclass(frozen=True)
class PortStandard:
    connector: RackDesignPortConnector
    label: str
    width_mm: float
    height_mm: float
    min_pitch_x_mm: float
    min_pitch_y_mm: float
    shape: PortShape
    allow_rotation: bool
    standard: str
    cutout_width_mm: float | None = None
    cutout_height_mm: float | None = None
    cutout_diameter_mm: float | None = None


@dataclass(frozen=True)
class EffectivePortDimensions:
    width_mm: float
    height_mm: float
    min_pitch_x_mm: float
    min_pitch_y_mm: float


@lru_cache(maxsize=1)
def load_port_standards() -> dict[RackDesignPortConnector, PortStandard]:
    """Load the vendored v2.0.0 physical port standards catalog from package data."""
    data_path = resources.files("rack_design_library").joinpath("data", "ports.json")
    raw = json.loads(data_path.read_text(encoding="utf-8"))
    if raw.get("schemaVersion") != PORT_STANDARDS_SCHEMA_VERSION:
        msg = (
            f"Unexpected ports.json schemaVersion {raw.get('schemaVersion')!r}; "
            f"expected {PORT_STANDARDS_SCHEMA_VERSION!r}"
        )
        raise ValueError(msg)

    standards: dict[RackDesignPortConnector, PortStandard] = {}
    for key, entry in raw["connectors"].items():
        connector = cast(RackDesignPortConnector, key)
        standards[connector] = PortStandard(
            connector=connector,
            label=str(entry["label"]),
            width_mm=float(entry["widthMm"]),
            height_mm=float(entry["heightMm"]),
            cutout_width_mm=(float(entry["cutoutWidthMm"]) if "cutoutWidthMm" in entry else None),
            cutout_height_mm=(
                float(entry["cutoutHeightMm"]) if "cutoutHeightMm" in entry else None
            ),
            cutout_diameter_mm=(
                float(entry["cutoutDiameterMm"]) if "cutoutDiameterMm" in entry else None
            ),
            min_pitch_x_mm=float(entry["minPitchXMm"]),
            min_pitch_y_mm=float(entry["minPitchYMm"]),
            shape=cast(PortShape, entry["shape"]),
            allow_rotation=bool(entry["allowRotation"]),
            standard=str(entry["standard"]),
        )
    return standards


def get_port_standard(connector: str | None) -> PortStandard:
    """Return the v2.0.0 PortStandard for a connector (downcasting aliases, defaulting to other)."""
    standards = load_port_standards()
    if not connector:
        return standards["other"]
    canonical = downcast_connector(connector)
    return standards.get(canonical, standards["other"])


def get_port_effective_dimensions(
    connector: str | None,
    rotation_deg: PortRotationDeg | int | None = 0,
) -> EffectivePortDimensions:
    """Return effective (width_mm, height_mm, min_pitch_x_mm, min_pitch_y_mm) after rotation."""
    spec = get_port_standard(connector)
    if rotation_deg in (90, 270):
        return EffectivePortDimensions(
            width_mm=spec.height_mm,
            height_mm=spec.width_mm,
            min_pitch_x_mm=spec.min_pitch_y_mm,
            min_pitch_y_mm=spec.min_pitch_x_mm,
        )
    return EffectivePortDimensions(
        width_mm=spec.width_mm,
        height_mm=spec.height_mm,
        min_pitch_x_mm=spec.min_pitch_x_mm,
        min_pitch_y_mm=spec.min_pitch_y_mm,
    )
