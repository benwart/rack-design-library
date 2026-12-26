"""Tests for deterministic rack-design export bundle generation."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import get_args

import yaml
from PIL import Image

from rack_design_library.logic.export import export_rack_design
from rack_design_library.logic.library import init_revision
from rack_design_library.models import (
    CropFrame,
    RackDesignPortConnector,
)

_VALID_CONNECTORS = set(get_args(RackDesignPortConnector))
_RELATIVE_RASTER_RE = re.compile(r"^(?:\./)?[a-zA-Z0-9._~/-]+\.(?:png|jpe?g|webp)$")


def _assert_valid_rack_design_image_href(href: str) -> None:
    assert 1 <= len(href) <= 512
    assert ".svg" not in href.lower()
    assert ".." not in href
    assert "\\" not in href
    assert ":" not in href
    assert "?" not in href
    assert "#" not in href
    assert not href.startswith("/")
    assert _RELATIVE_RASTER_RE.match(href), f"Invalid rack-design imageHref: {href!r}"


def _build_rich_library(tmp_path: Path) -> Path:
    library_dir = tmp_path / "library"
    rev_a_yaml = init_revision(
        library_dir=library_dir,
        manufacturer="Dell",
        model="PowerEdge R740xd",
        slug="dell-poweredge-r740xd",
        rev_id="rev-a-12lff",
        label="Rev A 12x3.5 LFF",
        u_height=2,
        tags=["server"],
    )
    rev_a_dir = rev_a_yaml.parent
    (rev_a_dir / "assets" / "front.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 482.6 88.9"></svg>',
        encoding="utf-8",
    )
    (rev_a_dir / "assets" / "front-with-cover.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 482.6 88.9"></svg>',
        encoding="utf-8",
    )
    (rev_a_dir / "assets" / "rear.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 482.6 88.9"></svg>',
        encoding="utf-8",
    )
    # Create a panel-framed raster photo for rear fallback testing
    img = Image.new("RGB", (483, 89), color=(40, 44, 52))
    img.save(rev_a_dir / "assets" / "rear-photo.png")

    rev_a_data = yaml.safe_load(rev_a_yaml.read_text(encoding="utf-8"))
    rev_a_data["variants"] = {
        "front": {
            "default": {"svg": "assets/front.svg"},
            "with-cover": {"svg": "assets/front-with-cover.svg"},
        },
        "rear": {
            "default": {"svg": "assets/rear.svg", "raster": "assets/rear-photo.png"},
        },
    }
    rev_a_data["ports"] = [
        {
            "port_id": "idrac",
            "face": "rear",
            "physical_connector": "rj45-mgmt",
            "role": "interface",
            "dx_mm": 185.0,
            "dy_mm": 62.0,
            "exit_dir": "out",
        },
        {
            "port_id": "sfp28-1",
            "face": "rear",
            "physical_connector": "sfp28",
            "role": "interface",
            "dx_mm": 220.0,
            "dy_mm": 62.0,
            "exit_dir": "out",
        },
        {
            "port_id": "psu1",
            "face": "rear",
            "physical_connector": "iec-60320-c14",
            "role": "power",
            "dx_mm": 420.0,
            "dy_mm": 44.0,
            "exit_dir": "out",
        },
        {
            "port_id": "tty0",
            "face": "rear",
            "physical_connector": "de-9",
            "role": "console",
            "dx_mm": 150.0,
            "dy_mm": 62.0,
        },
        {
            "port_id": "unplaced-dp",
            "face": "rear",
            "physical_connector": "displayport",
            "role": "rear-port",
        },
    ]
    rev_a_data["drive_bay_arrays"] = [
        {
            "id": "front-lff",
            "face": "front",
            "form_factor": "3.5",
            "count": 12,
            "rows": 3,
            "cols": 4,
            "orientation": "horizontal",
            "media": "sas",
            "slots": [{"bay": 0, "populated": True, "media": "sas", "label": "Bay 0"}],
        }
    ]
    rev_a_yaml.write_text(yaml.safe_dump(rev_a_data, sort_keys=False), encoding="utf-8")
    return library_dir


def test_export_rack_design_with_svg_rasterizer_and_default_alias(tmp_path: Path) -> None:
    library_dir = _build_rich_library(tmp_path)
    out_dir = tmp_path / "export"
    raster_calls: list[tuple[str, int, CropFrame]] = []

    def fake_rasterize(
        svg_path: Path, png_path: Path, u_height: int, crop_frame: CropFrame
    ) -> None:
        raster_calls.append((svg_path.name, u_height, crop_frame))
        png_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGBA", (180, 34), color=(10, 20, 30, 255)).save(png_path)

    index = export_rack_design(
        library_dir=library_dir,
        out_dir=out_dir,
        include_default_aliases=True,
        rasterize_svg_fn=fake_rasterize,
    )

    assert index["schemaVersion"] == 1
    assert index["generatedBy"] == "rack-design-library"
    assert len(index["devices"]) == 1
    assert index["defaultAliases"] == {
        "dell-poweredge-r740xd": "dell-poweredge-r740xd--rev-a-12lff"
    }

    # Verify rasterizer was called with clear-opening crop frame for all 3 SVGs
    assert len(raster_calls) == 3
    assert all(u == 2 and cf == "clear-opening" for _, u, cf in raster_calls)

    # Verify per-revision payload
    payload_path = out_dir / "devices" / "dell-poweredge-r740xd--rev-a-12lff.json"
    assert payload_path.is_file()
    payload = json.loads(payload_path.read_text(encoding="utf-8"))

    metadata = payload["metadata"]
    assert metadata["slug"] == "dell-poweredge-r740xd--rev-a-12lff"
    assert metadata["uHeight"] == 2
    assert metadata["isFullDepth"] is True
    assert metadata["driveBays"]["formFactor"] == "3.5"
    assert metadata["driveBays"]["count"] == 12
    assert metadata["driveBays"]["slots"][0]["label"] == "Bay 0"

    # Check downcast connectors & categories
    ifaces = {p["name"]: p for p in metadata["interfaces"]}
    assert ifaces["idrac"]["connector"] == "rj45"
    assert ifaces["idrac"]["category"] == "data"
    assert ifaces["sfp28-1"]["connector"] == "sfp+"
    assert metadata["powerPorts"][0]["connector"] == "c14"
    assert metadata["powerPorts"][0]["category"] == "power"
    assert metadata["consolePorts"][0]["connector"] == "console"
    assert metadata["rearPorts"][0]["connector"] == "other"
    assert metadata["rearPorts"][0]["category"] == "av"

    for group_key in ("interfaces", "powerPorts", "consolePorts", "frontPorts", "rearPorts"):
        for port in metadata[group_key]:
            assert port["connector"] in _VALID_CONNECTORS

    # Overlay omits unpositioned port
    overlay_ports = payload["overlay"]["ports"]
    assert len(overlay_ports) == 4
    assert all(p["portId"] != "unplaced-dp" for p in overlay_ports)
    assert all(p["connector"] in _VALID_CONNECTORS for p in overlay_ports)

    # Placement defaults have valid rack-design PNG hrefs (never SVG)
    placement = payload["placementDefaults"]
    _assert_valid_rack_design_image_href(placement["imageHref"])
    _assert_valid_rack_design_image_href(placement["rearImageHref"])
    _assert_valid_rack_design_image_href(placement["variants"]["front"]["with-cover"])
    assert (out_dir / placement["imageHref"]).is_file()

    # Default alias file emitted
    alias_path = out_dir / "devices" / "dell-poweredge-r740xd.json"
    assert alias_path.is_file()
    alias_payload = json.loads(alias_path.read_text(encoding="utf-8"))
    assert alias_payload["metadata"]["slug"] == "dell-poweredge-r740xd"
    assert alias_payload["overlay"]["slug"] == "dell-poweredge-r740xd"
    assert alias_payload["aliasOf"] == "dell-poweredge-r740xd--rev-a-12lff"


def test_export_without_rasterizer_never_emits_svg_and_crops_panel_raster(tmp_path: Path) -> None:
    library_dir = _build_rich_library(tmp_path)
    out_dir = tmp_path / "export-no-svg"

    export_rack_design(
        library_dir=library_dir,
        out_dir=out_dir,
        include_default_aliases=False,
        rasterize_svg_fn=None,
    )

    index = json.loads((out_dir / "index.json").read_text(encoding="utf-8"))
    assert index["defaultAliases"] == {}
    assert not (out_dir / "devices" / "dell-poweredge-r740xd.json").exists()

    payload = json.loads(
        (out_dir / "devices" / "dell-poweredge-r740xd--rev-a-12lff.json").read_text(
            encoding="utf-8"
        )
    )
    placement = payload["placementDefaults"]
    # Front only had SVG and rasterize_svg_fn=None -> imageHref must be omitted, never .svg
    assert "imageHref" not in placement
    # Rear had a panel-framed raster photo -> cropped to clear-opening PNG
    _assert_valid_rack_design_image_href(placement["rearImageHref"])
    rear_out = out_dir / placement["rearImageHref"]
    assert rear_out.is_file()
    with Image.open(rear_out) as cropped:
        assert cropped.width < 483
        assert cropped.height < 89


def test_export_is_deterministic_across_repeated_runs(tmp_path: Path) -> None:
    library_dir = _build_rich_library(tmp_path)
    out_1 = tmp_path / "out1"
    out_2 = tmp_path / "out2"

    export_rack_design(library_dir=library_dir, out_dir=out_1)
    export_rack_design(library_dir=library_dir, out_dir=out_2)

    assert (out_1 / "index.json").read_bytes() == (out_2 / "index.json").read_bytes()
    assert (out_1 / "devices" / "dell-poweredge-r740xd--rev-a-12lff.json").read_bytes() == (
        out_2 / "devices" / "dell-poweredge-r740xd--rev-a-12lff.json"
    ).read_bytes()
