"""Tests for frozen EIA-310 constants, Pydantic v2 models, and validators."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from rack_design_library.models import (
    CATALOG_SLUG_REGEX,
    CLEAR_OPENING_MM,
    EAR_WIDTH_MM,
    IMAGE_VERTICAL_INSET_MM,
    MAX_BANDWIDTH_GBPS,
    MAX_CARD_PORTS,
    MAX_DEVICE_DEPTH_MM,
    MAX_DRIVE_BAY_TEXT_LEN,
    MAX_DRIVE_BAYS,
    MAX_ENCLOSURE_FANS,
    MAX_FAN_DIAMETER_MM,
    MAX_MODULE_BAYS,
    MAX_PCIE_GEN,
    MAX_PCIE_SLOTS,
    MAX_POWER_WATTS,
    MAX_RACK_DEPTH_MM,
    MAX_SHELF_DECK_THICKNESS_MM,
    MAX_SHELF_LOAD_KG,
    MAX_SPEED_GBPS,
    MIN_FAN_DIAMETER_MM,
    MOUNTING_PITCH_MM,
    PANEL_WIDTH_MM,
    SLUG_REGEX,
    U_HEIGHT_MM,
    AddInCardSpec,
    AssetRef,
    BoundingBoxMm,
    CableAdapterCatalogSpec,
    CableAdapterSpec,
    ComponentCatalog,
    DeviceDefinition,
    DeviceMountKitSpec,
    DeviceRevision,
    DriveBayArray,
    DriveBaySlot,
    EnclosureFanSpec,
    EnclosurePanelSpec,
    FaceVariants,
    InlineDriveSpec,
    InstalledCardSpec,
    InstalledModuleSpec,
    LoadedDevice,
    ModuleBaySpec,
    ModuleSpec,
    NetBoxProvenance,
    PcieSlotSpec,
    PortSpec,
    RackCatalogFile,
    RackEnclosureSpec,
    RackModelSpec,
    RackShelfSpec,
    ShelfItemCatalogSpec,
    ShelfItemSpec,
    SourceLink,
    StorageDriveSpec,
    VariantMap,
    default_cable_category,
    downcast_connector,
    make_export_slug,
    validate_catalog_slug,
    validate_id,
    validate_relative_asset_path,
    validate_slug,
)


def _sample_device_definition(**overrides: object) -> DeviceDefinition:
    payload: dict[str, object] = {
        "manufacturer": "Dell",
        "manufacturer_slug": "dell",
        "model": "PowerEdge R740xd",
        "slug": "dell-poweredge-r740xd",
        "default_revision": "rev-a-12lff",
        "summary": "2U dual-socket rack server.",
        "tags": ["server", "2u", "storage"],
        "sources": [
            {
                "label": "Dell Technical Guide",
                "url": "https://www.dell.com/support/manuals/en-us/poweredge-r740xd",
            }
        ],
    }
    payload.update(overrides)
    return DeviceDefinition.model_validate(payload)


def _sample_device_revision(**overrides: object) -> DeviceRevision:
    payload: dict[str, object] = {
        "rev_id": "rev-a-12lff",
        "label": 'Rev A — 12x3.5" LFF Front',
        "release_year": 2017,
        "part_numbers": ["R740XD-12LFF"],
        "u_height": 2,
        "is_full_depth": True,
        "depth_mm": 715.5,
        "weight_kg": 33.1,
        "airflow": "front-to-rear",
        "crop_frame": "panel",
        "variants": {
            "front": {
                "default": {
                    "svg": "assets/front.svg",
                    "raster": "assets/front-photo.png",
                    "license": "CC0-1.0",
                    "provenance": "synthetic-reference",
                },
                "with-cover": {"svg": "assets/front-with-cover.svg"},
                "without-cover": {"svg": "assets/front-without-cover.svg"},
            },
            "rear": {
                "default": {"svg": "assets/rear.svg"},
            },
        },
        "ports": [
            {
                "port_id": "idrac",
                "face": "rear",
                "physical_connector": "rj45-mgmt",
                "category": "data",
                "role": "interface",
                "dx_mm": 185.0,
                "dy_mm": 62.0,
                "exit_dir": "out",
                "label": "iDRAC9",
            }
        ],
        "drive_bay_arrays": [
            {
                "id": "front-lff",
                "face": "front",
                "form_factor": "3.5",
                "count": 12,
                "rows": 3,
                "cols": 4,
                "orientation": "horizontal",
                "media": "sas",
                "bbox": {"x_mm": 24.0, "y_mm": 6.0, "w_mm": 434.6, "h_mm": 76.9},
                "slots": [
                    {
                        "bay": 0,
                        "populated": True,
                        "media": "sas",
                        "label": "Bay 0",
                        "capacity": "12TB",
                    }
                ],
            }
        ],
        "netbox": {
            "source_slug": "poweredge-r740xd",
            "source_url": "https://github.com/netbox-community/devicetype-library",
            "imported_at": "2026-12-26",
        },
    }
    payload.update(overrides)
    return DeviceRevision.model_validate(payload)


def test_eia310_constants_match_contract() -> None:
    assert U_HEIGHT_MM == 44.45
    assert PANEL_WIDTH_MM == 482.6
    assert MOUNTING_PITCH_MM == 465.1
    assert CLEAR_OPENING_MM == 450.85
    assert pytest.approx((PANEL_WIDTH_MM - CLEAR_OPENING_MM) / 2) == EAR_WIDTH_MM
    assert EAR_WIDTH_MM == 15.875
    assert IMAGE_VERTICAL_INSET_MM == 2.0
    assert MAX_DRIVE_BAYS == 64
    assert MAX_DRIVE_BAY_TEXT_LEN == 64
    assert SLUG_REGEX == r"^[a-z0-9_-]{1,64}$"


@pytest.mark.parametrize(
    ("physical", "expected_connector", "expected_category"),
    [
        ("rj45", "rj45", "data"),
        ("rj45-mgmt", "rj45", "data"),
        ("ipmi", "rj45", "data"),
        ("1000base-t", "rj45", "data"),
        ("2.5gbase-t", "rj45", "data"),
        ("10gbase-t", "rj45", "data"),
        ("sfp", "sfp", "data"),
        ("1000base-x-sfp", "sfp", "data"),
        ("sfp+", "sfp+", "data"),
        ("sfpp", "sfp+", "data"),
        ("sfp28", "sfp28", "data"),
        ("sfp56", "sfp28", "data"),
        ("10gbase-x-sfpp", "sfp+", "data"),
        ("25gbase-x-sfp28", "sfp28", "data"),
        ("qsfp", "qsfp", "data"),
        ("qsfp+", "qsfp+", "data"),
        ("qsfp28", "qsfp28", "data"),
        ("qsfp56", "qsfp28", "data"),
        ("qsfp-dd", "qsfp-dd", "data"),
        ("400gbase-x-qsfp-dd", "qsfp-dd", "data"),
        ("osfp", "qsfp-dd", "data"),
        ("40gbase-x-qsfpp", "qsfp+", "data"),
        ("100gbase-x-qsfp28", "qsfp28", "data"),
        ("lc", "lc", "data"),
        ("lc-duplex", "lc", "data"),
        ("lc-apc", "lc", "data"),
        ("lc-upc", "lc", "data"),
        ("sc", "sc", "data"),
        ("sc-duplex", "sc", "data"),
        ("sc-apc", "sc", "data"),
        ("sc-upc", "sc", "data"),
        ("hdmi", "hdmi", "video"),
        ("mini-hdmi", "hdmi", "video"),
        ("micro-hdmi", "hdmi", "video"),
        ("vga", "vga", "video"),
        ("de-15", "vga", "video"),
        ("d-sub-15", "vga", "video"),
        ("usb-a", "usb-a", "data"),
        ("usb2-a", "usb-a", "data"),
        ("usb3-a", "usb-a", "data"),
        ("usb-c", "usb-c", "data"),
        ("thunderbolt", "usb-c", "data"),
        ("usb4", "usb-c", "data"),
        ("sata", "sata", "data"),
        ("esata", "sata", "data"),
        ("mini-sas", "mini-sas", "data"),
        ("mini-sas-hd", "mini-sas", "data"),
        ("sff-8087", "mini-sas", "data"),
        ("sff-8088", "mini-sas", "data"),
        ("sff-8643", "mini-sas", "data"),
        ("sff-8644", "mini-sas", "data"),
        ("slim-sas", "mini-sas", "data"),
        ("oculink", "mini-sas", "data"),
        ("c8", "c8", "power"),
        ("iec-60320-c8", "c8", "power"),
        ("c7", "c8", "power"),
        ("c13", "c13", "power"),
        ("iec-60320-c13", "c13", "power"),
        ("c14", "c14", "power"),
        ("iec-60320-c14", "c14", "power"),
        ("c15", "c14", "power"),
        ("c16", "c14", "power"),
        ("c19", "c19", "power"),
        ("iec-60320-c19", "c19", "power"),
        ("c20", "c20", "power"),
        ("iec-60320-c20", "c20", "power"),
        ("nema-5-15", "nema-5-15", "power"),
        ("nema-5-15p", "nema-5-15", "power"),
        ("nema-5-15r", "nema-5-15", "power"),
        ("nema-5-20", "nema-5-20", "power"),
        ("nema-5-20p", "nema-5-20", "power"),
        ("nema-5-20r", "nema-5-20", "power"),
        ("nema-l5-30", "nema-l5-30", "power"),
        ("nema-l5-30p", "nema-l5-30", "power"),
        ("nema-l5-30r", "nema-l5-30", "power"),
        ("usp-rps", "usp-rps", "power"),
        ("dc-barrel", "dc-barrel", "power"),
        ("dc-terminal", "dc-terminal", "power"),
        ("sma", "sma", "data"),
        ("bnc", "bnc", "data"),
        ("sdi", "bnc", "video"),
        ("12g-sdi", "bnc", "video"),
        ("console", "console", "data"),
        ("db9", "db9", "data"),
        ("de-9", "db9", "data"),
        ("rs232", "console", "data"),
        ("rj45-console", "console", "data"),
        ("usb-mini-b", "console", "data"),
        ("displayport", "displayport", "video"),
        ("dp", "displayport", "video"),
        ("mini-dp", "displayport", "video"),
        ("smpte-311m", "smpte-311m", "video"),
        ("opticalcon", "opticalcon", "video"),
        ("opticalcon-duo", "opticalcon", "video"),
        ("xlr-3", "xlr-3", "audio"),
        ("xlr", "xlr-3", "audio"),
        ("xlr-5", "xlr-5", "lighting"),
        ("dmx-5", "xlr-5", "lighting"),
        ("trs", "trs", "audio"),
        ("ts", "ts", "audio"),
        ("rca", "rca", "audio"),
        ("speakon", "speakon", "audio"),
        ("nl4", "speakon", "audio"),
        ("db25", "db25", "audio"),
        ("phoenix", "phoenix", "audio"),
        ("euroblock", "phoenix", "audio"),
        ("ethercon", "ethercon", "data"),
        ("powercon-20a", "powercon-20a", "power"),
        ("powercon-true1", "powercon-true1", "power"),
        ("dvi", "other", "video"),
        ("audio", "other", "audio"),
        ("proprietary-bus", "other", "data"),
    ],
)
def test_downcast_connector_and_default_category(
    physical: str, expected_connector: str, expected_category: str
) -> None:
    assert downcast_connector(physical) == expected_connector
    assert default_cable_category(physical) == expected_category


@pytest.mark.parametrize("good_slug", ["a", "dell", "poweredge-r740xd", "rev_a-12lff", "a" * 64])
def test_validate_slug_accepts_valid(good_slug: str) -> None:
    assert validate_slug(good_slug) == good_slug


@pytest.mark.parametrize(
    "bad_slug",
    [
        "",
        "Dell",
        "bad slug",
        "bad.slug",
        "bad/slug",
        "a" * 65,
        "valid\n",
    ],
)
def test_validate_slug_rejects_invalid(bad_slug: str) -> None:
    with pytest.raises(ValueError):
        validate_slug(bad_slug)


def test_make_export_slug_bounds() -> None:
    assert make_export_slug("dell-r740xd", "rev-a") == "dell-r740xd--rev-a"
    exact_64 = make_export_slug("a" * 50, "b" * 12)
    assert len(exact_64) == 64

    with pytest.raises(ValueError, match="64"):
        make_export_slug("a" * 51, "b" * 12)


@pytest.mark.parametrize(
    "bad_path",
    [
        "",
        "../secret.svg",
        "assets/../secret.svg",
        "/etc/passwd.svg",
        "/etc/passwd",
        "a.svg?x=1",
        "a.svg#frag",
        r"assets\front.svg",
        "https://example.com/front.svg",
        "assets/front.png",
        "assets/with space.svg",
        "assets/ctrl\x00.svg",
        "assets//front.svg",
        "./front.svg",
        "a" * 510 + ".svg",
    ],
)
def test_validate_relative_asset_path_rejects_unsafe(bad_path: str) -> None:
    with pytest.raises(ValueError):
        validate_relative_asset_path(bad_path, allowed_exts=(".svg",))


def test_validate_relative_asset_path_accepts_safe() -> None:
    assert validate_relative_asset_path("assets/front.svg", allowed_exts=(".svg",)) == (
        "assets/front.svg"
    )
    assert (
        validate_relative_asset_path(
            "assets/front-photo.WEBP", allowed_exts=(".png", ".jpg", ".jpeg", ".webp")
        )
        == "assets/front-photo.WEBP"
    )


def test_valid_full_models_roundtrip() -> None:
    device = _sample_device_definition()
    revision = _sample_device_revision()
    loaded = LoadedDevice(
        device=device,
        revisions={revision.rev_id: revision},
        root_dir=Path("/tmp/library/dell/dell-poweredge-r740xd"),
    )

    assert loaded.device.slug == "dell-poweredge-r740xd"
    assert loaded.revisions["rev-a-12lff"].variants.front.with_cover is not None
    assert loaded.revisions["rev-a-12lff"].variants.front.with_cover.svg == (
        "assets/front-with-cover.svg"
    )
    dumped = loaded.model_dump(mode="json")
    assert "root_dir" not in dumped


def test_models_forbid_extra_fields() -> None:
    with pytest.raises(ValidationError):
        SourceLink(label="Docs", url="https://example.com", extra_field="nope")  # type: ignore[call-arg]

    with pytest.raises(ValidationError):
        AssetRef(svg="assets/front.svg", unknown="nope")  # type: ignore[call-arg]

    with pytest.raises(ValidationError):
        FaceVariants(default=AssetRef(svg="assets/front.svg"), bad=None)  # type: ignore[call-arg]

    with pytest.raises(ValidationError):
        VariantMap(side=FaceVariants())  # type: ignore[call-arg]

    with pytest.raises(ValidationError):
        NetBoxProvenance(source_slug="x", bogus=1)  # type: ignore[call-arg]


def test_source_link_url_validation() -> None:
    valid = SourceLink(label="Manual", url="https://example.com/manual.pdf")
    assert valid.url == "https://example.com/manual.pdf"

    with pytest.raises(ValidationError):
        SourceLink(label="Bad", url="javascript:alert(1)")

    with pytest.raises(ValidationError):
        SourceLink(label="Bad", url="https://example.com/with space")


def test_asset_ref_requires_svg_or_raster_and_validates_paths() -> None:
    with pytest.raises(ValidationError):
        AssetRef()

    with pytest.raises(ValidationError):
        AssetRef(svg="../secret.svg")

    with pytest.raises(ValidationError):
        AssetRef(raster="/etc/passwd")

    with pytest.raises(ValidationError):
        AssetRef(svg="a.svg?x=1")


def test_drive_bay_array_limits_and_slot_sanitization() -> None:
    valid = DriveBayArray(id="front-sff", form_factor="2.5", count=64)
    assert valid.count == 64

    with pytest.raises(ValidationError):
        DriveBayArray(id="too-many", form_factor="2.5", count=65)

    with pytest.raises(ValidationError):
        DriveBayArray(id="zero", form_factor="3.5", count=0)

    with pytest.raises(ValidationError):
        DriveBaySlot(bay=0, label="<script>alert(1)</script>")

    with pytest.raises(ValidationError):
        DriveBaySlot(bay=0, capacity="12TB\x07")

    with pytest.raises(ValidationError):
        DriveBaySlot(bay=0, label="x" * (MAX_DRIVE_BAY_TEXT_LEN + 1))


def test_port_spec_coordinate_rules() -> None:
    # Unpositioned port (all four None) allowed for NetBox imports
    unpositioned = PortSpec(port_id="eth0", face="rear", physical_connector="rj45")
    assert unpositioned.dx_mm is None

    # Normalized coordinates allowed
    norm = PortSpec(port_id="eth1", face="rear", physical_connector="sfp+", nx=0.5, ny=0.5)
    assert norm.nx == 0.5

    # Partial X without Y rejected
    with pytest.raises(ValidationError):
        PortSpec(port_id="eth2", face="rear", physical_connector="rj45", dx_mm=10.0)

    # Partial Y without X rejected
    with pytest.raises(ValidationError):
        PortSpec(port_id="eth3", face="rear", physical_connector="rj45", ny=0.5)

    # Bad physical connector rejected
    with pytest.raises(ValidationError):
        PortSpec(port_id="eth4", face="rear", physical_connector="RJ45 BAD")


def test_device_revision_cross_field_validators() -> None:
    # Duplicate port_id rejected
    with pytest.raises(ValidationError, match="Duplicate port_id"):
        _sample_device_revision(
            ports=[
                {
                    "port_id": "p1",
                    "face": "front",
                    "physical_connector": "rj45",
                    "dx_mm": 50.0,
                    "dy_mm": 20.0,
                },
                {
                    "port_id": "p1",
                    "face": "rear",
                    "physical_connector": "rj45",
                    "dx_mm": 50.0,
                    "dy_mm": 20.0,
                },
            ]
        )

    # Port dy_mm exceeding u_height * U_HEIGHT_MM rejected
    with pytest.raises(ValidationError, match="dy_mm"):
        _sample_device_revision(
            u_height=1,
            ports=[
                {
                    "port_id": "p1",
                    "face": "rear",
                    "physical_connector": "rj45",
                    "dx_mm": 50.0,
                    "dy_mm": 45.0,
                }
            ],
            drive_bay_arrays=[],
        )

    # Drive bay bbox exceeding panel width or device height rejected
    with pytest.raises(ValidationError, match="bbox"):
        _sample_device_revision(
            u_height=1,
            ports=[],
            drive_bay_arrays=[
                {
                    "id": "front-bays",
                    "form_factor": "2.5",
                    "count": 8,
                    "bbox": BoundingBoxMm(x_mm=10.0, y_mm=10.0, w_mm=100.0, h_mm=40.0),
                }
            ],
        )


def test_loaded_device_validates_default_revision_and_export_slug_length() -> None:
    revision = _sample_device_revision()

    # Missing default_revision
    with pytest.raises(ValidationError, match="default_revision"):
        LoadedDevice(
            device=_sample_device_definition(default_revision="rev-missing"),
            revisions={revision.rev_id: revision},
            root_dir=Path("/tmp/x"),
        )

    # Combined export slug > 64 chars rejected
    long_device_slug = "d" * 50
    long_rev_id = "r" * 13  # 50 + 2 + 13 = 65 > 64
    with pytest.raises(ValidationError, match="64"):
        LoadedDevice(
            device=_sample_device_definition(slug=long_device_slug, default_revision=long_rev_id),
            revisions={long_rev_id: _sample_device_revision(rev_id=long_rev_id)},
            root_dir=Path("/tmp/x"),
        )


def test_validate_catalog_slug_and_id() -> None:
    assert CATALOG_SLUG_REGEX == r"^[a-z0-9._+-]{1,64}$"
    for good in ("wd-red-3.5-sata", "intel-x710-2x10g-sfp+", "a_b+c.1"):
        assert validate_catalog_slug(good) == good
    for bad in ("", "BadUpper", "bad..slug", "../escape", "bad/slug", "a" * 65):
        with pytest.raises(ValueError):
            validate_catalog_slug(bad)

    for good_id in ("slot-1", "Bay_A", "ITEM01"):
        assert validate_id(good_id) == good_id
    for bad_id in ("", "bad id", "bad/id", "bad.id", "x" * 65):
        with pytest.raises(ValueError):
            validate_id(bad_id)


def test_port_spec_capabilities_and_dedup() -> None:
    port = PortSpec(
        port_id="sfp1",
        face="front",
        physical_connector="sfp+",
        dx_mm=100.0,
        dy_mm=20.0,
        supported_cables=["dac-twinax", "fiber-om3-om4", "dac-twinax"],
        max_speed_gbps=10.0,
        max_power_watts=15.0,
        poe_watts=30.0,
        max_bandwidth_gbps=10.0,
    )
    assert port.supported_cables == ["dac-twinax", "fiber-om3-om4"]
    assert port.max_speed_gbps == 10.0
    assert port.poe_watts == 30.0

    with pytest.raises(ValidationError):
        PortSpec(
            port_id="bad",
            face="front",
            physical_connector="rj45",
            max_speed_gbps=MAX_SPEED_GBPS + 1,
        )
    with pytest.raises(ValidationError):
        PortSpec(
            port_id="bad2",
            face="front",
            physical_connector="rj45",
            max_bandwidth_gbps=MAX_BANDWIDTH_GBPS + 1,
        )
    with pytest.raises(ValidationError):
        PortSpec(
            port_id="bad3",
            face="front",
            physical_connector="c14",
            max_power_watts=MAX_POWER_WATTS + 1,
        )


def test_drive_bay_array_enriched_fields_and_grid_capacity() -> None:
    arr = DriveBayArray(
        id="front-nvme",
        form_factor="2.5",
        count=8,
        rows=2,
        cols=4,
        supported_interfaces=["nvme", "sas", "nvme"],
        max_speed_gbps=32.0,
        pcie_gen=4,
        pcie_lanes=4,
        slots=[
            DriveBaySlot(bay=1, drive="samsung-pm9a3-2.5-nvme", adapter="u2-to-m2"),
            DriveBaySlot(
                bay=2,
                drive=InlineDriveSpec(
                    name="Custom NVMe",
                    form_factor="2.5",
                    interface="nvme",
                    pcie_gen=4,
                    pcie_lanes=4,
                ),
            ),
        ],
    )
    assert arr.supported_interfaces == ["nvme", "sas"]
    assert arr.slots[0].drive == "samsung-pm9a3-2.5-nvme"

    with pytest.raises(ValidationError, match="cannot hold count"):
        DriveBayArray(id="too-small", form_factor="3.5", count=12, rows=2, cols=4)

    with pytest.raises(ValidationError):
        DriveBayArray(id="bad-gen", form_factor="2.5", count=4, pcie_gen=MAX_PCIE_GEN + 1)

    with pytest.raises(ValidationError):
        DriveBaySlot(bay=1, drive="bad..slug")


def test_cable_adapter_and_storage_drive_models() -> None:
    inline = CableAdapterSpec.model_validate(
        {
            "from": "usb-c",
            "to": "hdmi",
            "label": "USB-C to HDMI 2.1",
            "max_bandwidth_gbps": 48.0,
        }
    )
    assert inline.from_connector == "usb-c"
    assert inline.to_connector == "hdmi"

    cat = CableAdapterCatalogSpec.model_validate(
        {
            "slug": "sfp+-to-rj45",
            "name": "SFP+ 10GBASE-T Transceiver",
            "from": "sfp+",
            "to": "rj45",
            "max_speed_gbps": 10.0,
            "manufacturer": "FS",
        }
    )
    assert cat.slug == "sfp+-to-rj45"

    drive = StorageDriveSpec(
        slug="wd-red-pro-3.5-sata",
        name='WD Red Pro 3.5" SATA',
        form_factor="3.5",
        media="hdd",
        interface="sata",
        speed_gbps=6.0,
        default_capacity="18TB",
    )
    assert drive.interface == "sata"

    with pytest.raises(ValidationError):
        StorageDriveSpec(
            slug="bad-name",
            name="<script>bad</script>",
            form_factor="3.5",
            media="hdd",
            interface="sata",
        )


def test_pcie_slots_and_cards_validation() -> None:
    slot = PcieSlotSpec.model_validate(
        {
            "id": "slot-1",
            "height": "half-height",
            "orientation": "horizontal",
            "max_slot_width": 1,
            "lanes": 8,
            "pcie_gen": 4,
            "max_power_watts": 75.0,
            "dx_mm": 120.0,
            "dy_mm": 30.0,
        }
    )
    assert slot.height == "low-profile"

    with pytest.raises(ValidationError):
        PcieSlotSpec(id="slot-bad", height="full-height", dx_mm=50.0)

    card = AddInCardSpec.model_validate(
        {
            "slug": "intel-x710-2x10g-sfp+",
            "name": "Intel X710-DA2",
            "height": "half-height",
            "slot_width": 1,
            "lanes": 8,
            "pcie_gen": 3,
            "power_watts": 7.0,
            "ports": [
                {"port_id": "sfp1", "face": "rear", "physical_connector": "sfp+"},
                {"port_id": "sfp2", "face": "rear", "physical_connector": "sfp+"},
            ],
        }
    )
    assert card.height == "low-profile"

    with pytest.raises(ValidationError, match="Duplicate port_id"):
        AddInCardSpec(
            slug="dup-card",
            name="Dup",
            height="full-height",
            slot_width=1,
            ports=[
                PortSpec(port_id="p1", face="rear", physical_connector="sfp+"),
                PortSpec(port_id="p1", face="rear", physical_connector="sfp+"),
            ],
        )

    installed = InstalledCardSpec(slot="slot-1", slug="intel-x710-2x10g-sfp+")
    assert installed.slot == "slot-1"
    assert MAX_CARD_PORTS == 16
    assert MAX_PCIE_SLOTS == 32


def test_mount_kit_module_bays_and_shelf_models() -> None:
    kit = DeviceMountKitSpec(
        slug="ubiquiti-ext-ear",
        name="Extended Rack Ear",
        style="extended-ear",
        spans_full_width=True,
        ear_side="both",
    )
    bay = ModuleBaySpec(
        id="bay-1",
        width_mm=108.0,
        height_mm=40.0,
        max_bay_span=1,
        accepted_form_factors=["compact-kvm", "mini-module", "compact-kvm"],
        face="front",
    )
    assert bay.accepted_form_factors == ["compact-kvm", "mini-module"]

    mod = ModuleSpec(
        slug="jetkvm-compact-module",
        name="JetKVM Module",
        width_mm=106.0,
        form_factor="compact-kvm",
        ports=[PortSpec(port_id="eth0", face="front", physical_connector="rj45")],
    )
    inst_mod = InstalledModuleSpec(bay="bay-1", slug=mod.slug)
    assert inst_mod.bay == "bay-1"

    shelf = RackShelfSpec(
        mount_style="cantilever",
        support_direction="below",
        support_u=1,
        deck_thickness_mm=3.0,
        usable_width_mm=440.0,
        clearance_u=1,
        max_load_kg=20.0,
    )
    item_cat = ShelfItemCatalogSpec(
        slug="apple-mac-mini-m4",
        name="Apple Mac mini M4",
        width_mm=127.0,
        height_mm=50.0,
        depth_mm=127.0,
        weight_kg=0.73,
        ports=[PortSpec(port_id="eth0", face="rear", physical_connector="10gbase-t")],
    )
    item = ShelfItemSpec(id="mini-1", slug=item_cat.slug, align="left")
    assert item.align == "left"
    assert kit.style == "extended-ear"
    assert shelf.max_load_kg == 20.0
    assert MAX_MODULE_BAYS == 48

    dual_face_bay = ModuleBaySpec(id="bay-both", width_mm=108.0, face="both")
    assert dual_face_bay.face == "both"

    bays_48 = [{"id": f"bay-{i}", "width_mm": 10.0, "face": "both"} for i in range(48)]
    rev_48 = _sample_device_revision(module_bays=bays_48)
    assert len(rev_48.module_bays) == 48

    with pytest.raises(ValidationError):
        _sample_device_revision(
            module_bays=[{"id": f"bay-{i}", "width_mm": 10.0} for i in range(49)]
        )

    assert _sample_device_revision(depth_mm=MAX_DEVICE_DEPTH_MM).depth_mm == MAX_DEVICE_DEPTH_MM
    with pytest.raises(ValidationError):
        _sample_device_revision(depth_mm=MAX_DEVICE_DEPTH_MM + 1.0)

    with pytest.raises(ValidationError):
        RackShelfSpec(deck_thickness_mm=MAX_SHELF_DECK_THICKNESS_MM + 1)
    with pytest.raises(ValidationError):
        RackShelfSpec(max_load_kg=MAX_SHELF_LOAD_KG + 1)


def test_device_revision_new_validators_and_component_catalog() -> None:
    rev = _sample_device_revision(
        width_mm=200.0,
        mount_kit={"style": "extended-ear", "spans_full_width": True, "ear_side": "both"},
        pcie_slots=[
            {"id": "slot-1", "height": "low-profile", "dx_mm": 100.0, "dy_mm": 30.0},
        ],
        module_bays=[
            {"id": "bay-1", "width_mm": 108.0, "dy_mm": 10.0},
        ],
    )
    assert rev.width_mm == 200.0

    # Duplicate PCIe slot ID
    with pytest.raises(ValidationError, match="Duplicate pcie_slot id"):
        _sample_device_revision(
            pcie_slots=[
                {"id": "slot-1", "height": "low-profile"},
                {"id": "slot-1", "height": "full-height"},
            ]
        )

    # PCIe slot dy_mm out of range
    with pytest.raises(ValidationError, match="PCIe slot"):
        _sample_device_revision(
            u_height=1,
            ports=[],
            drive_bay_arrays=[],
            pcie_slots=[{"id": "slot-1", "height": "low-profile", "dx_mm": 50.0, "dy_mm": 50.0}],
        )

    # Duplicate module bay ID
    with pytest.raises(ValidationError, match="Duplicate module_bay id"):
        _sample_device_revision(
            module_bays=[
                {"id": "bay-1", "width_mm": 100.0},
                {"id": "bay-1", "width_mm": 100.0},
            ]
        )

    # ComponentCatalog deduplication and sorting
    catalog = ComponentCatalog(
        drives=[
            StorageDriveSpec(
                slug="z-drive",
                name="Z Drive",
                form_factor="3.5",
                media="hdd",
                interface="sata",
            ),
            StorageDriveSpec(
                slug="a-drive",
                name="A Drive",
                form_factor="2.5",
                media="ssd",
                interface="sata",
            ),
        ]
    )
    assert [d.slug for d in catalog.drives] == ["a-drive", "z-drive"]
    assert catalog.total_items == 2

    with pytest.raises(ValidationError, match="Duplicate catalog slug"):
        ComponentCatalog(
            drives=[
                StorageDriveSpec(
                    slug="dup", name="One", form_factor="3.5", media="hdd", interface="sata"
                ),
                StorageDriveSpec(
                    slug="dup", name="Two", form_factor="3.5", media="hdd", interface="sata"
                ),
            ]
        )


def test_rack_model_and_enclosure_validation() -> None:
    rack = RackModelSpec(
        slug="acme-42u-cabinet",
        manufacturer="Acme",
        name="Acme 42U Enclosed Cabinet",
        u_height=42,
        width_mm=600,
        depth_mm=1000.0,
        usable_depth_mm=850.0,
        side_cable_clearance_mm=58.7,
        color="#111827",
        finish="matte-black",
        enclosure=RackEnclosureSpec(
            front_door=EnclosurePanelSpec(
                material="glass",
                color="slategray",
                opacity=0.35,
                lockable=True,
                hinge_side="left",
                label="Tempered Glass",
            ),
            rear_door=EnclosurePanelSpec(material="mesh", lockable=True, hinge_side="split"),
            left_panel="solid",  # type: ignore[arg-type]
            right_panel="none",  # type: ignore[arg-type]
            top_panel=EnclosurePanelSpec(
                material="perforated",
                fans=EnclosureFanSpec(
                    count=4,
                    diameter_mm=120.0,
                    placement="top",
                    airflow="exhaust",
                ),
            ),
        ),
    )
    assert rack.enclosure.left_panel is not None
    assert rack.enclosure.left_panel.material == "solid"
    assert rack.enclosure.right_panel is not None
    assert rack.enclosure.right_panel.material == "open"

    catalog_file = RackCatalogFile(schema_version="1.1.0", items=[rack])
    assert len(catalog_file.items) == 1

    # Duplicate slug in RackCatalogFile rejected
    with pytest.raises(ValidationError, match="Duplicate rack slug"):
        RackCatalogFile(schema_version="1.1.0", items=[rack, rack])

    # usable_depth_mm > depth_mm rejected
    with pytest.raises(ValidationError, match="usable_depth_mm"):
        RackModelSpec(
            slug="bad-depth",
            name="Bad Depth",
            u_height=42,
            width_mm=600,
            depth_mm=800.0,
            usable_depth_mm=850.0,
        )

    # depth_mm > MAX_RACK_DEPTH_MM rejected
    with pytest.raises(ValidationError):
        RackModelSpec(
            slug="too-deep",
            name="Too Deep",
            u_height=42,
            width_mm=600,
            depth_mm=MAX_RACK_DEPTH_MM + 1.0,
            usable_depth_mm=1000.0,
        )

    # Invalid color, opacity, fan count, fan diameter, and unsafe label rejected
    with pytest.raises(ValidationError, match="Invalid color"):
        EnclosurePanelSpec(material="solid", color="javascript:alert(1)")
    with pytest.raises(ValidationError):
        EnclosurePanelSpec(material="glass", opacity=0.0)
    with pytest.raises(ValidationError):
        EnclosurePanelSpec(material="glass", opacity=1.5)
    with pytest.raises(ValidationError):
        EnclosurePanelSpec(material="solid", label="<script>x</script>")
    with pytest.raises(ValidationError):
        EnclosureFanSpec(count=MAX_ENCLOSURE_FANS + 1)
    with pytest.raises(ValidationError):
        EnclosureFanSpec(count=2, diameter_mm=MIN_FAN_DIAMETER_MM)
    with pytest.raises(ValidationError):
        EnclosureFanSpec(count=2, diameter_mm=MAX_FAN_DIAMETER_MM + 1.0)


def test_sample_library_racks_and_all_component_depths() -> None:
    from rack_design_library.logic.library import list_devices, load_catalog

    library_dir = Path(__file__).resolve().parent.parent / "library"
    devices = list_devices(library_dir)
    assert len(devices) >= 6
    for loaded in devices:
        for rev_id, rev in loaded.revisions.items():
            assert rev.depth_mm is not None and 0 < rev.depth_mm <= MAX_DEVICE_DEPTH_MM, (
                f"{loaded.device.slug}/{rev_id} missing valid depth_mm"
            )

    catalog = load_catalog(library_dir)
    assert len(catalog.shelf_items) >= 3
    for item in catalog.shelf_items:
        assert item.depth_mm is not None and item.depth_mm > 0, (
            f"shelf item {item.slug} missing positive depth_mm"
        )

    assert len(catalog.racks) >= 4
    rack_slugs = {r.slug for r in catalog.racks}
    assert {
        "navepoint-42u-600x1000",
        "startech-4postrack25u",
        "startech-rk1236bkf",
        "ubiquiti-u-rack-6u-tl",
    }.issubset(rack_slugs)

    assert len(catalog.cables) == 5
    cable_slugs = {c.slug for c in catalog.cables}
    assert cable_slugs == {
        "ubiquiti-uacc-ur-cable-rs232-rj45-1-8m",
        "ubiquiti-uacc-ur-cable-rs232-db9-1-8m",
        "ubiquiti-uacc-cable-uhs-1m",
        "ubiquiti-uacc-cable-uhs-2m",
        "ubiquiti-uacc-cable-uhs-5m",
    }


def test_v1_10_power_direction_bay_kind_and_cable_catalog_models() -> None:
    from rack_design_library.models import (
        CableCatalogSpec,
        ComponentCatalog,
        DevicePowerSpec,
        ModuleBaySpec,
    )

    power = DevicePowerSpec(
        max_power_watts=820.0,
        poe_budget_watts=720.0,
        psu_count=2,
        psu_redundant=True,
        psu_hot_swap=True,
        heat_dissipation_btu_hr=341.2,
        ups_battery_backup=False,
    )
    bay = ModuleBaySpec(
        id="psu-1",
        width_mm=80.0,
        face="rear",
        bay_kind="psu",
        hot_swappable=True,
    )
    port = PortSpec(
        port_id="usp-rps",
        face="rear",
        physical_connector="usp-rps",
        role="power",
        direction="input",
        supported_cables=["power-dc"],
        dx_mm=100.0,
        dy_mm=22.0,
    )
    rev = DeviceRevision(
        schema_version="1.1.0",
        rev_id="rev-a",
        label="Rev A",
        u_height=1,
        ports=[port],
        module_bays=[bay],
        power=power,
    )
    assert rev.power is not None
    assert rev.power.psu_hot_swap is True
    assert rev.module_bays[0].bay_kind == "psu"
    assert rev.ports[0].direction == "input"

    # Legacy 1.0.0 rejects power & port direction
    with pytest.raises(ValidationError):
        DeviceRevision(
            schema_version="1.0.0",
            rev_id="rev-a",
            label="Rev A",
            u_height=1,
            power=power,
        )
    with pytest.raises(ValidationError):
        DeviceRevision(
            schema_version="1.0.0",
            rev_id="rev-a",
            label="Rev A",
            u_height=1,
            ports=[
                PortSpec(port_id="p1", face="front", physical_connector="rj45", direction="input")
            ],
        )

    cable = CableCatalogSpec(
        slug="test-aoc-5m",
        name="Test AOC HDMI 5m",
        manufacturer="Acme",
        type="hdmi",
        length_m=5.0,
        from_connector="hdmi",
        to_connector="hdmi",
        od_mm=3.3,
        min_bend_radius_mm=26.4,
        unidirectional=True,
        max_bandwidth_gbps=48.0,
    )
    catalog = ComponentCatalog(cables=[cable])
    assert catalog.total_items == 1
    with pytest.raises(ValidationError):
        CableCatalogSpec(
            slug="bad-cable",
            name="<script>bad</script>",
            manufacturer="Acme",
            type="serial-rs232",
            length_m=1.8,
            from_connector="usb-c",
            to_connector="db9",
        )
    with pytest.raises(ValidationError):
        DevicePowerSpec(psu_count=0)


def test_v1_12_zero_u_pdu_ups_power_m2_combo_and_shelf_item_models() -> None:
    from rack_design_library.models import DevicePowerSpec

    # #8: 0U vertical PDU validation
    zero_u = DeviceRevision(
        schema_version="1.1.0",
        rev_id="rev-a",
        label="0U Vertical PDU",
        u_height=0,
        width_mm=55.0,
        height_mm=1485.0,
        depth_mm=56.0,
        ports=[
            PortSpec(
                port_id="ac-in",
                face="front",
                physical_connector="nema-l5-30p",
                role="power",
                direction="input",
                dx_mm=27.5,
                dy_mm=1435.0,
            ),
            PortSpec(
                port_id="out-1",
                face="front",
                physical_connector="nema-5-20r",
                role="power",
                direction="output",
                dx_mm=27.5,
                dy_mm=80.0,
                outlet_bank="bank-1",
                switched=True,
                battery_backed=False,
                surge_protected=True,
            ),
        ],
        power=DevicePowerSpec(
            max_power_watts=3750.0,
            ups_capacity_va=1920.0,
            ups_battery_wh=720.0,
            ups_runtime_full_load_min=9.0,
            ups_runtime_half_load_min=22.0,
            nominal_voltage_v=125.0,
            max_input_amps=30.0,
        ),
    )
    assert zero_u.u_height == 0
    assert zero_u.height_mm == 1485.0
    assert zero_u.ports[1].outlet_bank == "bank-1"

    # 0U vertical PDU requires width_mm and height_mm
    with pytest.raises(ValidationError, match="width_mm and height_mm"):
        DeviceRevision(schema_version="1.1.0", rev_id="rev-a", label="Bad 0U", u_height=0)

    # 0U vertical PDU rejects port dx_mm > width_mm
    with pytest.raises(ValidationError, match="dx_mm"):
        DeviceRevision(
            schema_version="1.1.0",
            rev_id="rev-a",
            label="Bad 0U Port",
            u_height=0,
            width_mm=55.0,
            height_mm=1485.0,
            ports=[
                PortSpec(
                    port_id="bad-x",
                    face="front",
                    physical_connector="nema-5-15r",
                    dx_mm=60.0,
                    dy_mm=100.0,
                )
            ],
        )

    # Legacy 1.0.0 rejects 0U vertical PDU
    with pytest.raises(ValidationError, match="1.0.0"):
        DeviceRevision(
            schema_version="1.0.0",
            rev_id="rev-a",
            label="Legacy 0U",
            u_height=0,
            width_mm=55.0,
            height_mm=1485.0,
        )

    # #9: M.2 & combo drive bay arrays + ShelfItemCatalogSpec drive_bays/power
    combo = DriveBayArray(
        id="front-combo",
        face="front",
        form_factor="3.5",
        accepted_form_factors=["3.5", "2.5", "3.5"],
        count=4,
        rows=1,
        cols=4,
        hot_swap=True,
    )
    assert combo.accepted_form_factors == ["3.5", "2.5"]
    assert combo.hot_swap is True

    m2 = DriveBayArray(
        id="rear-m2",
        face="rear",
        form_factor="m.2",
        count=2,
        rows=1,
        cols=2,
        hot_swap=False,
        supported_interfaces=["nvme"],
    )
    shelf_item = ShelfItemCatalogSpec(
        slug="test-unas-4",
        manufacturer="Ubiquiti",
        name="Test UNAS 4",
        width_mm=129.0,
        height_mm=224.5,
        depth_mm=246.0,
        drive_bays=[combo, m2],
        power=DevicePowerSpec(max_power_watts=90.0, psu_count=1),
    )
    assert len(shelf_item.drive_bays) == 2
    assert shelf_item.power is not None and shelf_item.power.max_power_watts == 90.0


def test_v1_16_pro_av_schema_models() -> None:
    from typing import get_args

    from rack_design_library.models import (
        CableCatalogSpec,
        CableCategory,
        CableType,
        RackDesignPortConnector,
        ViewMode,
    )

    assert len(get_args(RackDesignPortConnector)) == 50
    assert len(get_args(CableType)) == 30
    assert set(get_args(CableCategory)) == {"data", "power", "av", "video", "audio", "lighting"}
    assert {"1x2", "1x4"}.issubset(set(get_args(ViewMode)))

    sdi_port = PortSpec(
        port_id="sdi-in-1",
        face="rear",
        physical_connector="bnc",
        category="video",
        direction="input",
        supported_cables=["sdi-12g", "sdi-3g", "sync-coax"],
        impedance_ohms=75.0,
        sdi_standard="12g-sdi",
        av_protocol="sdi",
        dx_mm=40.0,
        dy_mm=22.0,
    )
    assert sdi_port.impedance_ohms == 75.0
    assert sdi_port.sdi_standard == "12g-sdi"

    mic_port = PortSpec(
        port_id="mic-1",
        face="rear",
        physical_connector="xlr-3",
        direction="input",
        supported_cables=["audio-xlr", "audio-aes-ebu"],
        signal_level="mic",
        balanced=True,
        phantom_power_48v=True,
        dx_mm=80.0,
        dy_mm=22.0,
    )
    assert mic_port.phantom_power_48v is True
    assert mic_port.balanced is True

    dmx_port = PortSpec(
        port_id="dmx-out-1",
        face="rear",
        physical_connector="xlr-5",
        direction="output",
        supported_cables=["dmx"],
        signal_level="dmx",
        av_protocol="dmx",
        dmx_universe=1,
        dx_mm=120.0,
        dy_mm=22.0,
    )
    assert dmx_port.dmx_universe == 1

    with pytest.raises(ValidationError):
        PortSpec(
            port_id="bad-z",
            face="rear",
            physical_connector="bnc",
            impedance_ohms=1500.0,
        )

    with pytest.raises(ValidationError):
        PortSpec(
            port_id="bad-dmx",
            face="rear",
            physical_connector="xlr-5",
            dmx_universe=0,
        )

    with pytest.raises(ValidationError):
        PortSpec(
            port_id="bad-dmx-high",
            face="rear",
            physical_connector="xlr-5",
            dmx_universe=64_000,
        )

    # Legacy 1.0.0 rejects Pro-AV port fields
    with pytest.raises(ValidationError, match="1.0.0"):
        DeviceRevision(
            schema_version="1.0.0",
            rev_id="rev-a",
            label="Legacy Pro-AV",
            u_height=1,
            ports=[sdi_port],
        )

    # CableCatalogSpec Pro-AV fields
    sdi_cable = CableCatalogSpec(
        slug="belden-4794r-12g-sdi-10m",
        name="Belden 4794R 12G-SDI 10m",
        manufacturer="Belden",
        type="sdi-12g",
        length_m=10.0,
        from_connector="bnc",
        to_connector="bnc",
        od_mm=7.0,
        impedance_ohms=75.0,
        sdi_standard="12g-sdi",
        max_distance_m=70.0,
    )
    assert sdi_cable.impedance_ohms == 75.0
    assert sdi_cable.sdi_standard == "12g-sdi"
    assert sdi_cable.max_distance_m == 70.0

    with pytest.raises(ValidationError):
        CableCatalogSpec(
            slug="bad-dist",
            name="Bad Distance",
            manufacturer="Belden",
            type="sdi-12g",
            length_m=10.0,
            from_connector="bnc",
            to_connector="bnc",
            max_distance_m=5000.0,
        )


def test_v1_17_m2_cards_32_port_caps_and_pro_av_connectors() -> None:
    from rack_design_library.models import (
        MAX_MODULE_PORTS,
        MAX_SHELF_ITEM_PORTS,
        AddInCardSpec,
        ModuleSpec,
        PcieSlotSpec,
        ShelfItemCatalogSpec,
    )

    assert MAX_MODULE_PORTS == 32
    assert MAX_SHELF_ITEM_PORTS == 32

    # New v1.17.0 connectors downcast cleanly and map to right default categories
    assert downcast_connector("xlr-4") == "xlr-4"
    assert default_cable_category("xlr-4") == "power"
    assert downcast_connector("trs-3-5") == "trs-3-5"
    assert default_cable_category("trs-3-5") == "audio"
    assert downcast_connector("micro-bnc") == "micro-bnc"
    assert downcast_connector("hd-bnc") == "micro-bnc"
    assert downcast_connector("din-1-0-2-3") == "din-1-0-2-3"

    # M.2 add-in card & slot accept omitted height/slot_width
    m2_slot = PcieSlotSpec(id="m2-1", form_factor="m.2", lanes=1, pcie_gen=3)
    assert m2_slot.form_factor == "m.2"
    assert m2_slot.height is None

    m2_card = AddInCardSpec(
        slug="test-m2-sdi",
        name="Test M.2 SDI Capture",
        form_factor="m.2",
        lanes=1,
        pcie_gen=3,
        power_watts=4.0,
        ports=[
            PortSpec(
                port_id="sdi-in",
                face="rear",
                physical_connector="micro-bnc",
                category="video",
                sdi_standard="3g-sdi",
                av_protocol="sdi",
                supported_cables=["sdi-3g"],
                dx_mm=28.0,
                dy_mm=11.0,
            )
        ],
    )
    assert m2_card.form_factor == "m.2"
    assert m2_card.height is None
    assert m2_card.slot_width is None

    with pytest.raises(ValidationError, match="slot_width"):
        AddInCardSpec(slug="bad-m2", name="Bad M.2", form_factor="m.2", slot_width=2)

    # Mini PCIe add-in card & slot accept omitted height/slot_width
    mini_slot = PcieSlotSpec(id="mini-1", form_factor="mini-pcie", lanes=1, pcie_gen=1)
    assert mini_slot.form_factor == "mini-pcie"
    assert mini_slot.height is None

    mini_card = AddInCardSpec(
        slug="test-mini-pcie-capture",
        name="Test Mini PCIe Capture",
        form_factor="mini-pcie",
        lanes=1,
        pcie_gen=1,
        power_watts=3.0,
        ports=[
            PortSpec(
                port_id="sdi-in",
                face="front",
                physical_connector="micro-bnc",
                category="video",
                sdi_standard="hd-sdi",
                av_protocol="sdi",
                supported_cables=["sdi-3g"],
                dx_mm=12.0,
                dy_mm=20.0,
            )
        ],
    )
    assert mini_card.form_factor == "mini-pcie"
    assert mini_card.height is None
    assert mini_card.slot_width is None

    with pytest.raises(ValidationError, match="slot_width"):
        AddInCardSpec(
            slug="bad-mini-pcie",
            name="Bad Mini PCIe",
            form_factor="mini-pcie",
            slot_width=2,
        )

    with pytest.raises(ValidationError, match="height"):
        AddInCardSpec(slug="bad-pcie", name="Bad PCIe", slot_width=1)

    with pytest.raises(ValidationError, match="height"):
        PcieSlotSpec(id="bad-pcie-slot")

    # 32-port caps on ModuleSpec and ShelfItemCatalogSpec
    ports_32 = [
        PortSpec(
            port_id=f"p-{idx}",
            face="rear",
            physical_connector="bnc",
            av_protocol="madi" if idx == 0 else "smpte-2110",
            supported_cables=["serial-rs422"]
            if idx == 1
            else ["gpi-tally-db25"]
            if idx == 2
            else ["sdi-12g"],
        )
        for idx in range(32)
    ]
    mod_32 = ModuleSpec(slug="mod-32", name="32-Port Module", width_mm=280.0, ports=ports_32)
    assert len(mod_32.ports) == 32
    si_32 = ShelfItemCatalogSpec(
        slug="si-32", name="32-Port Shelf Item", width_mm=370.0, height_mm=40.0, ports=ports_32
    )
    assert len(si_32.ports) == 32

    ports_33 = [*ports_32, PortSpec(port_id="p-32", face="rear", physical_connector="bnc")]
    with pytest.raises(ValidationError):
        ModuleSpec(slug="mod-33", name="33-Port Module", width_mm=280.0, ports=ports_33)
    with pytest.raises(ValidationError):
        ShelfItemCatalogSpec(
            slug="si-33", name="33-Port Shelf Item", width_mm=370.0, height_mm=40.0, ports=ports_33
        )
