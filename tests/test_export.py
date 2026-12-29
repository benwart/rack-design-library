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
    rev_a_data["depth_mm"] = 715.5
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
            "rotation_deg": 90,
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

    assert index["schemaVersion"] == "2.0.0"
    assert index["generatedBy"] == "rack-design-library"
    assert len(index["devices"]) == 1
    assert index["devices"][0]["sourceSchemaVersion"] == "2.0.0"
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
    assert metadata["depthMm"] == 715.5
    assert metadata["driveBays"]["formFactor"] == "3.5"
    assert metadata["driveBays"]["count"] == 12
    assert metadata["driveBays"]["slots"][0]["label"] == "Bay 0"

    # Check downcast connectors & categories
    ifaces = {p["name"]: p for p in metadata["interfaces"]}
    assert ifaces["idrac"]["connector"] == "rj45"
    assert ifaces["idrac"]["category"] == "data"
    assert ifaces["sfp28-1"]["connector"] == "sfp28"
    assert metadata["powerPorts"][0]["connector"] == "c14"
    assert metadata["powerPorts"][0]["category"] == "power"
    assert metadata["powerPorts"][0]["rotationDeg"] == 90
    assert "rotationDeg" not in ifaces["idrac"]
    assert metadata["consolePorts"][0]["connector"] == "db9"
    assert metadata["rearPorts"][0]["connector"] == "displayport"
    assert metadata["rearPorts"][0]["category"] == "video"

    for group_key in ("interfaces", "powerPorts", "consolePorts", "frontPorts", "rearPorts"):
        for port in metadata[group_key]:
            assert port["connector"] in _VALID_CONNECTORS

    # Overlay omits unpositioned port
    overlay_ports = payload["overlay"]["ports"]
    assert len(overlay_ports) == 4
    assert all(p["portId"] != "unplaced-dp" for p in overlay_ports)
    assert all(p["connector"] in _VALID_CONNECTORS for p in overlay_ports)
    overlay_by_id = {p["portId"]: p for p in overlay_ports}
    assert overlay_by_id["psu1"]["rotationDeg"] == 90
    assert "rotationDeg" not in overlay_by_id["idrac"]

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


def test_export_v1_4_fields_1based_bays_and_catalog_json(tmp_path: Path) -> None:
    library_dir = _build_rich_library(tmp_path)
    rev_yaml = (
        library_dir
        / "dell"
        / "dell-poweredge-r740xd"
        / "revisions"
        / "rev-a-12lff"
        / "revision.yaml"
    )
    rev_data = yaml.safe_load(rev_yaml.read_text(encoding="utf-8"))
    rev_data["width_mm"] = 220.0
    rev_data["mount_kit"] = {
        "slug": "rack-ear-kit",
        "name": "Extended Ear Kit",
        "style": "extended-ear",
        "spans_full_width": True,
        "ear_side": "both",
    }
    rev_data["shelf"] = {
        "mount_style": "cantilever",
        "support_direction": "below",
        "deck_thickness_mm": 3.0,
        "usable_width_mm": 440.0,
        "max_load_kg": 20.0,
    }
    rev_data["pcie_slots"] = [
        {
            "id": "slot-1",
            "height": "half-height",
            "orientation": "horizontal",
            "max_slot_width": 1,
            "lanes": 8,
            "pcie_gen": 3,
            "max_power_watts": 75.0,
            "dx_mm": 120.0,
            "dy_mm": 30.0,
        }
    ]
    rev_data["module_bays"] = [
        {
            "id": "bay-1",
            "width_mm": 108.0,
            "height_mm": 40.0,
            "max_bay_span": 1,
            "accepted_form_factors": ["compact-kvm"],
            "face": "front",
        }
    ]
    rev_data["ports"][1]["supported_cables"] = ["dac-twinax", "fiber-om3-om4"]
    rev_data["ports"][1]["max_speed_gbps"] = 25.0
    rev_data["ports"][2]["max_power_watts"] = 750.0
    rev_data["drive_bay_arrays"][0]["supported_interfaces"] = ["sas", "sata"]
    rev_data["drive_bay_arrays"][0]["max_speed_gbps"] = 12.0
    rev_data["drive_bay_arrays"][0]["slots"][0]["drive"] = "wd-red-pro-3.5-sata"
    rev_yaml.write_text(yaml.safe_dump(rev_data, sort_keys=False), encoding="utf-8")

    # Add catalog files
    catalog_dir = library_dir / "catalog"
    catalog_dir.mkdir(parents=True)
    (catalog_dir / "drives.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "items": [
                    {
                        "slug": "wd-red-pro-3.5-sata",
                        "name": 'WD Red Pro 3.5" SATA',
                        "form_factor": "3.5",
                        "media": "hdd",
                        "interface": "sata",
                        "speed_gbps": 6.0,
                        "default_capacity": "18TB",
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (catalog_dir / "cards.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "items": [
                    {
                        "slug": "intel-x710-2x10g-sfp+",
                        "name": "Intel X710-DA2",
                        "height": "low-profile",
                        "slot_width": 1,
                        "lanes": 8,
                        "pcie_gen": 3,
                        "power_watts": 7.0,
                        "ports": [
                            {
                                "port_id": "sfp1",
                                "face": "rear",
                                "physical_connector": "sfp+",
                                "max_speed_gbps": 10.0,
                            }
                        ],
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    (catalog_dir / "racks.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": "1.1.0",
                "items": [
                    {
                        "slug": "startech-rk1236bkf",
                        "manufacturer": "StarTech.com",
                        "name": "StarTech.com 12U Enclosed Cabinet",
                        "u_height": 12,
                        "width_mm": 600,
                        "depth_mm": 914.0,
                        "usable_depth_mm": 787.0,
                        "side_cable_clearance_mm": 58.7,
                        "finish": "powder-coated",
                        "enclosure": {
                            "front_door": {
                                "material": "mesh",
                                "lockable": True,
                                "hinge_side": "left",
                            },
                            "top_panel": {
                                "material": "perforated",
                                "fans": {
                                    "count": 2,
                                    "diameter_mm": 120.0,
                                    "placement": "top",
                                    "airflow": "exhaust",
                                },
                            },
                        },
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    out_dir = tmp_path / "export-v14"
    index = export_rack_design(library_dir=library_dir, out_dir=out_dir)

    assert index["schemaVersion"] == "2.0.0"
    assert index["catalog"]["drives"] == {"count": 1, "path": "catalog/drives.json"}
    assert index["catalog"]["cards"] == {"count": 1, "path": "catalog/cards.json"}
    assert index["catalog"]["modules"] == {"count": 0, "path": "catalog/modules.json"}
    assert index["catalog"]["shelfItems"] == {"count": 0, "path": "catalog/shelf-items.json"}
    assert index["catalog"]["adapters"] == {"count": 0, "path": "catalog/adapters.json"}
    assert index["catalog"]["racks"] == {"count": 1, "path": "catalog/racks.json"}

    racks_json = json.loads((out_dir / "catalog" / "racks.json").read_text(encoding="utf-8"))
    assert len(racks_json) == 1
    assert racks_json[0]["slug"] == "startech-rk1236bkf"
    assert racks_json[0]["uHeight"] == 12
    assert racks_json[0]["widthMm"] == 600
    assert racks_json[0]["depthMm"] == 914.0
    assert racks_json[0]["usableDepthMm"] == 787.0
    assert racks_json[0]["sideCableClearanceMm"] == 58.7
    assert racks_json[0]["finish"] == "powder-coated"
    assert racks_json[0]["enclosure"]["frontDoor"]["hingeSide"] == "left"
    assert racks_json[0]["enclosure"]["topPanel"]["fans"] == {
        "count": 2,
        "diameterMm": 120.0,
        "placement": "top",
        "airflow": "exhaust",
    }

    drives_json = json.loads((out_dir / "catalog" / "drives.json").read_text(encoding="utf-8"))
    assert drives_json[0]["formFactor"] == "3.5"
    assert drives_json[0]["speedGbps"] == 6.0

    cards_json = json.loads((out_dir / "catalog" / "cards.json").read_text(encoding="utf-8"))
    assert cards_json[0]["slotWidth"] == 1
    assert cards_json[0]["ports"][0]["maxSpeedGbps"] == 10.0

    payload = json.loads(
        (out_dir / "devices" / "dell-poweredge-r740xd--rev-a-12lff.json").read_text(
            encoding="utf-8"
        )
    )
    meta = payload["metadata"]
    assert meta["widthMm"] == 220.0
    assert meta["mountKit"]["spansFullWidth"] is True
    assert meta["shelf"]["mountStyle"] == "cantilever"
    assert meta["pcieSlots"][0]["height"] == "low-profile"
    assert meta["pcieSlots"][0]["maxSlotWidth"] == 1
    assert meta["moduleBays"][0]["acceptedFormFactors"] == ["compact-kvm"]

    # 0-based bay normalized to 1-based on export!
    assert meta["driveBays"]["slots"][0]["bay"] == 1
    assert meta["driveBays"]["slots"][0]["drive"] == "wd-red-pro-3.5-sata"
    assert meta["driveBays"]["supportedInterfaces"] == ["sas", "sata"]

    # Port capabilities emitted in both metadata and overlay
    sfp_meta = next(p for p in meta["interfaces"] if p["name"] == "sfp28-1")
    assert sfp_meta["maxSpeedGbps"] == 25.0
    assert sfp_meta["supportedCables"] == ["dac-twinax", "fiber-om3-om4"]
    sfp_overlay = next(p for p in payload["overlay"]["ports"] if p["portId"] == "sfp28-1")
    assert sfp_overlay["maxSpeedGbps"] == 25.0


def test_export_v1_10_power_bays_direction_and_cables_catalog(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    out_dir = tmp_path / "export-v1-10"
    index = export_rack_design(
        library_dir=repo_root / "library",
        out_dir=out_dir,
        include_default_aliases=False,
    )

    assert index["catalog"]["cables"]["count"] == 5
    assert index["catalog"]["cables"]["path"] == "catalog/cables.json"
    cables_json = json.loads((out_dir / "catalog" / "cables.json").read_text(encoding="utf-8"))
    by_slug = {c["slug"]: c for c in cables_json}
    assert by_slug["ubiquiti-uacc-ur-cable-rs232-db9-1-8m"]["type"] == "serial-rs232"
    assert by_slug["ubiquiti-uacc-ur-cable-rs232-db9-1-8m"]["fromConnector"] == "usb-c"
    assert by_slug["ubiquiti-uacc-ur-cable-rs232-db9-1-8m"]["toConnector"] == "db9"
    assert by_slug["ubiquiti-uacc-cable-uhs-5m"]["unidirectional"] is True
    assert by_slug["ubiquiti-uacc-cable-uhs-5m"]["odMm"] == 3.3
    assert by_slug["ubiquiti-uacc-cable-uhs-5m"]["minBendRadiusMm"] == 26.4
    assert by_slug["ubiquiti-uacc-cable-uhs-5m"]["maxBandwidthGbps"] == 48.0

    # Backfilled switch: power metadata, hot-swap PSU bays, native qsfp28 & sma/coax
    eav_payload = json.loads(
        (out_dir / "devices" / "ubiquiti-eav-fiber--rev-a.json").read_text(encoding="utf-8")
    )
    eav_meta = eav_payload["metadata"]
    assert eav_meta["power"]["psuCount"] == 2
    assert eav_meta["power"]["psuHotSwap"] is True
    assert eav_meta["moduleBays"][0]["bayKind"] == "psu"
    assert eav_meta["moduleBays"][0]["hotSwappable"] is True
    gps = next(p for p in eav_meta["interfaces"] if p["name"] == "gps-1pps")
    assert gps["connector"] == "sma"
    assert gps["direction"] == "input"
    assert gps["supportedCables"] == ["coax"]

    # Backfilled USP-RPS switch (previously 'other' -> now native 'usp-rps' + power-dc)
    pro_max_48 = json.loads(
        (out_dir / "devices" / "ubiquiti-usw-pro-max-48-poe--rev-a.json").read_text(
            encoding="utf-8"
        )
    )
    rps = next(p for p in pro_max_48["metadata"]["powerPorts"] if p["name"] == "usp-rps")
    assert rps["connector"] == "usp-rps"
    assert rps["direction"] == "input"
    assert rps["supportedCables"] == ["power-dc"]
    assert pro_max_48["metadata"]["power"]["poeBudgetWatts"] == 720.0


def test_export_v1_11_component_faceplate_pngs_and_port_coords(tmp_path: Path) -> None:
    from rack_design_library.logic.faceplate_svg import rasterize_component_svg_to_png

    repo_root = Path(__file__).resolve().parent.parent
    out_dir = tmp_path / "export-v1-11"

    def _rasterize_component(svg_p: Path, png_p: Path, w_mm: float, h_mm: float) -> None:
        rasterize_component_svg_to_png(svg_p, png_p, width_mm=w_mm, height_mm=h_mm, px_per_mm=4.0)

    export_rack_design(
        library_dir=repo_root / "library",
        out_dir=out_dir,
        device_slug="ubiquiti-uacc-ur-rm",
        include_default_aliases=False,
        rasterize_component_svg_fn=_rasterize_component,
    )

    for filename in ("modules.json", "shelf-items.json", "cards.json"):
        raw_text = (out_dir / "catalog" / filename).read_text(encoding="utf-8")
        assert ".svg" not in raw_text.lower()
        entries = json.loads(raw_text)
        assert len(entries) > 0
        for entry in entries:
            _assert_valid_rack_design_image_href(entry["imageHref"])
            _assert_valid_rack_design_image_href(entry["rearImageHref"])
            assert (out_dir / entry["imageHref"]).is_file()
            assert (out_dir / entry["rearImageHref"]).is_file()
            for port in entry["ports"]:
                assert "dxMm" in port and "dyMm" in port

    cards_by_slug = {
        c["slug"]: c
        for c in json.loads((out_dir / "catalog" / "cards.json").read_text(encoding="utf-8"))
    }
    assert cards_by_slug["intel-x710-2x10g-sfp+"]["rearImageHref"] == (
        "assets/catalog/cards/intel-x710-2x10g-sfp-plus/rear.png"
    )

    # Without rasterizer, catalog JSON omits imageHref/rearImageHref and never emits .svg
    out_no_raster = tmp_path / "export-v1-11-no-raster"
    export_rack_design(
        library_dir=repo_root / "library",
        out_dir=out_no_raster,
        device_slug="ubiquiti-uacc-ur-rm",
        include_default_aliases=False,
        rasterize_svg_fn=None,
    )
    for filename in ("modules.json", "shelf-items.json", "cards.json"):
        raw_text = (out_no_raster / "catalog" / filename).read_text(encoding="utf-8")
        assert ".svg" not in raw_text.lower()
        for entry in json.loads(raw_text):
            assert "imageHref" not in entry
            assert "rearImageHref" not in entry


def test_export_v1_12_zero_u_pdu_ac_connectors_multi_array_and_shelf_items(
    tmp_path: Path,
) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    out_dir = tmp_path / "export-v1-12"
    index = export_rack_design(
        library_dir=repo_root / "library",
        out_dir=out_dir,
        include_default_aliases=False,
    )

    # #8: 0U vertical PDU catalog and payload
    assert index["catalog"]["zeroUPdus"]["count"] >= 1
    assert index["catalog"]["zeroUPdus"]["path"] == "catalog/zero-u-pdus.json"
    zero_u_pdus = json.loads((out_dir / "catalog" / "zero-u-pdus.json").read_text(encoding="utf-8"))
    pdu_hd = next(p for p in zero_u_pdus if p["slug"] == "ubiquiti-usp-pdu-hd--rev-a")
    assert pdu_hd["widthMm"] == 55.0
    assert pdu_hd["heightMm"] == 1485.0
    assert pdu_hd["power"]["maxPowerWatts"] == 3750.0
    assert pdu_hd["power"]["nominalVoltageV"] == 125.0
    assert pdu_hd["power"]["maxInputAmps"] == 30.0
    ac_in = next(p for p in pdu_hd["ports"] if p["portId"] == "ac-in")
    assert ac_in["connector"] == "nema-l5-30"
    out_1 = next(p for p in pdu_hd["ports"] if p["portId"] == "ac-out-1")
    assert out_1["outletBank"] == "bank-1"
    assert out_1["switched"] is True

    # #8: UPS-2U-Pro-US native nema-5-20 and UPS power metadata
    ups_pro = json.loads(
        (out_dir / "devices" / "ubiquiti-ups-2u-pro-us--rev-a.json").read_text(encoding="utf-8")
    )
    ups_meta = ups_pro["metadata"]
    assert ups_meta["power"]["upsCapacityVa"] == 1920.0
    assert ups_meta["power"]["upsBatteryWh"] == 720.0
    assert ups_meta["power"]["upsRuntimeFullLoadMin"] == 9.0
    assert ups_meta["power"]["upsRuntimeHalfLoadMin"] == 22.0
    assert ups_meta["power"]["nominalVoltageV"] == 120.0
    assert ups_meta["power"]["maxInputAmps"] == 16.0
    ups_out_1 = next(p for p in ups_meta["powerPorts"] if p["name"] == "ac-out-1")
    assert ups_out_1["connector"] == "nema-5-20"
    assert ups_out_1["batteryBacked"] is True
    assert ups_out_1["surgeProtected"] is True
    assert ups_out_1["switched"] is True

    # #9: ENAS exports multi-array driveBays (front 3.5/2.5 combo + rear M.2 NVMe)
    enas = json.loads(
        (out_dir / "devices" / "ubiquiti-enas--rev-a.json").read_text(encoding="utf-8")
    )
    enas_bays = enas["metadata"]["driveBays"]
    assert isinstance(enas_bays, list)
    assert len(enas_bays) == 2
    assert enas_bays[0]["acceptedFormFactors"] == ["3.5", "2.5"]
    assert enas_bays[0]["hotSwap"] is True
    assert enas_bays[1]["formFactor"] == "m.2"
    assert enas_bays[1]["face"] == "rear"
    assert enas_bays[1]["count"] == 2

    # #9: Shelf items export driveBays, power, and native c8 connector
    shelf_items = {
        s["slug"]: s
        for s in json.loads((out_dir / "catalog" / "shelf-items.json").read_text(encoding="utf-8"))
    }
    unas_4 = shelf_items["ubiquiti-unas-4"]
    assert isinstance(unas_4["driveBays"], list)
    assert len(unas_4["driveBays"]) == 2
    assert unas_4["driveBays"][0]["acceptedFormFactors"] == ["3.5", "2.5"]
    assert unas_4["driveBays"][1]["formFactor"] == "m.2"
    assert unas_4["power"]["maxPowerWatts"] == 90.0

    ups_tower = shelf_items["ubiquiti-ups-tower-us"]
    assert ups_tower["power"]["upsCapacityVa"] == 1000.0
    assert ups_tower["power"]["upsBatteryWh"] == 108.0

    udr7 = shelf_items["ubiquiti-udr7"]
    udr7_ac = next(p for p in udr7["ports"] if p["portId"] == "ac-in")
    assert udr7_ac["connector"] == "c8"
    assert udr7["power"]["maxPowerWatts"] == 26.0


def test_export_pro_av_ports_and_cables(tmp_path: Path) -> None:
    library_dir = tmp_path / "library"
    rev_yaml = init_revision(
        library_dir=library_dir,
        manufacturer="Blackmagic",
        model="Pro-AV Switcher",
        slug="blackmagic-pro-av-switcher",
        rev_id="rev-a",
        label="Rev A",
        u_height=1,
        tags=["video"],
    )
    rev_data = yaml.safe_load(rev_yaml.read_text(encoding="utf-8"))
    rev_data["ports"] = [
        {
            "port_id": "sdi-1",
            "face": "rear",
            "physical_connector": "bnc",
            "category": "video",
            "role": "rear-port",
            "direction": "input",
            "supported_cables": ["sdi-12g", "sdi-3g"],
            "impedance_ohms": 75.0,
            "sdi_standard": "12g-sdi",
            "av_protocol": "sdi",
            "dx_mm": 40.0,
            "dy_mm": 22.0,
        },
        {
            "port_id": "mic-1",
            "face": "rear",
            "physical_connector": "xlr-3",
            "role": "rear-port",
            "direction": "input",
            "supported_cables": ["audio-xlr"],
            "signal_level": "mic",
            "balanced": True,
            "phantom_power_48v": True,
            "dx_mm": 80.0,
            "dy_mm": 22.0,
        },
        {
            "port_id": "dmx-1",
            "face": "rear",
            "physical_connector": "xlr-5",
            "role": "rear-port",
            "direction": "output",
            "supported_cables": ["dmx"],
            "signal_level": "dmx",
            "av_protocol": "dmx",
            "dmx_universe": 2,
            "dx_mm": 120.0,
            "dy_mm": 22.0,
        },
        {
            "port_id": "dante-pri",
            "face": "rear",
            "physical_connector": "ethercon",
            "role": "interface",
            "av_protocol": "dante",
            "dx_mm": 160.0,
            "dy_mm": 22.0,
        },
        {
            "port_id": "ac-in",
            "face": "rear",
            "physical_connector": "powercon-true1",
            "role": "power",
            "direction": "input",
            "dx_mm": 200.0,
            "dy_mm": 22.0,
        },
    ]
    rev_yaml.write_text(yaml.safe_dump(rev_data, sort_keys=False), encoding="utf-8")

    catalog_dir = library_dir / "catalog"
    catalog_dir.mkdir(parents=True, exist_ok=True)
    (catalog_dir / "cables.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": "1.1.0",
                "items": [
                    {
                        "slug": "belden-4794r-12g-sdi-10m",
                        "name": "Belden 4794R 12G-SDI 10m",
                        "manufacturer": "Belden",
                        "type": "sdi-12g",
                        "length_m": 10.0,
                        "from_connector": "bnc",
                        "to_connector": "bnc",
                        "impedance_ohms": 75.0,
                        "sdi_standard": "12g-sdi",
                        "max_distance_m": 70.0,
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    out_dir = tmp_path / "export-pro-av"
    export_rack_design(library_dir=library_dir, out_dir=out_dir, include_default_aliases=False)

    payload = json.loads(
        (out_dir / "devices" / "blackmagic-pro-av-switcher--rev-a.json").read_text(encoding="utf-8")
    )
    rear_ports = {p["name"]: p for p in payload["metadata"]["rearPorts"]}
    assert rear_ports["sdi-1"]["connector"] == "bnc"
    assert rear_ports["sdi-1"]["category"] == "video"
    assert rear_ports["sdi-1"]["impedanceOhms"] == 75.0
    assert rear_ports["sdi-1"]["sdiStandard"] == "12g-sdi"
    assert rear_ports["sdi-1"]["avProtocol"] == "sdi"

    assert rear_ports["mic-1"]["connector"] == "xlr-3"
    assert rear_ports["mic-1"]["category"] == "audio"
    assert rear_ports["mic-1"]["signalLevel"] == "mic"
    assert rear_ports["mic-1"]["balanced"] is True
    assert rear_ports["mic-1"]["phantomPower48v"] is True

    assert rear_ports["dmx-1"]["connector"] == "xlr-5"
    assert rear_ports["dmx-1"]["category"] == "lighting"
    assert rear_ports["dmx-1"]["dmxUniverse"] == 2

    assert payload["metadata"]["interfaces"][0]["connector"] == "ethercon"
    assert payload["metadata"]["interfaces"][0]["category"] == "data"
    assert payload["metadata"]["interfaces"][0]["avProtocol"] == "dante"

    assert payload["metadata"]["powerPorts"][0]["connector"] == "powercon-true1"
    assert payload["metadata"]["powerPorts"][0]["category"] == "power"

    overlay_sdi = next(p for p in payload["overlay"]["ports"] if p["portId"] == "sdi-1")
    assert overlay_sdi["sdiStandard"] == "12g-sdi"
    assert overlay_sdi["impedanceOhms"] == 75.0

    cables = json.loads((out_dir / "catalog" / "cables.json").read_text(encoding="utf-8"))
    assert cables[0]["impedanceOhms"] == 75.0
    assert cables[0]["sdiStandard"] == "12g-sdi"
    assert cables[0]["maxDistanceM"] == 70.0


def test_export_v1_17_m2_cards_32_port_models_and_native_pro_av(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    out_dir = tmp_path / "export-v1-17"
    index = export_rack_design(
        library_dir=repo_root / "library",
        out_dir=out_dir,
        include_default_aliases=False,
    )

    assert index["catalog"]["cards"]["count"] == 27
    cards = json.loads((out_dir / "catalog" / "cards.json").read_text(encoding="utf-8"))
    cards_by_slug = {c["slug"]: c for c in cards}

    micro_rec = cards_by_slug["blackmagic-decklink-micro-recorder"]
    assert micro_rec["formFactor"] == "mini-pcie"
    assert "height" not in micro_rec
    assert "slotWidth" not in micro_rec
    assert micro_rec["ports"][0]["connector"] == "micro-bnc"
    assert all(p["face"] == "front" for p in micro_rec["ports"])

    sdi_micro = cards_by_slug["blackmagic-decklink-sdi-micro"]
    assert sdi_micro["formFactor"] == "m.2"
    assert len(sdi_micro["ports"]) == 3
    assert all(p["connector"] == "micro-bnc" for p in sdi_micro["ports"])
    assert all(p["face"] == "front" for p in sdi_micro["ports"])

    duo_mini = cards_by_slug["blackmagic-decklink-duo-2-mini"]
    assert all(p["connector"] == "din-1-0-2-3" for p in duo_mini["ports"])

    modules = json.loads((out_dir / "catalog" / "modules.json").read_text(encoding="utf-8"))
    mods_by_slug = {m["slug"]: m for m in modules}
    hd_8k = mods_by_slug["blackmagic-hyperdeck-extreme-8k-hdr"]
    assert len(hd_8k["ports"]) == 32
    hd_8k_ports = {p["portId"]: p for p in hd_8k["ports"]}
    assert hd_8k_ports["dc-in"]["connector"] == "xlr-4"
    assert hd_8k_ports["remote-in"]["supportedCables"] == ["serial-rs422"]
    assert hd_8k_ports["remote-out"]["supportedCables"] == ["serial-rs422"]

    shelf_items = json.loads((out_dir / "catalog" / "shelf-items.json").read_text(encoding="utf-8"))
    si_by_slug = {s["slug"]: s for s in shelf_items}
    g2 = si_by_slug["blackmagic-atem-mini-extreme-iso-g2"]
    assert len(g2["ports"]) == 21
    g2_ports = {p["portId"]: p for p in g2["ports"]}
    assert g2_ports["madi-in"]["avProtocol"] == "madi"

    gpi = si_by_slug["blackmagic-gpi-and-tally-interface"]
    gpi_ports = {p["portId"]: p for p in gpi["ports"]}
    assert gpi_ports["gpi-tally"]["supportedCables"] == ["gpi-tally-db25"]

    mini_ext = si_by_slug["blackmagic-atem-mini-extreme"]
    assert len(mini_ext["ports"]) == 17
    mini_ext_ports = {p["portId"]: p for p in mini_ext["ports"]}
    assert mini_ext_ports["headphone"]["connector"] == "trs-3-5"
