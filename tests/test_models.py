"""Tests for frozen EIA-310 constants, Pydantic v2 models, and validators."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from rack_design_library.models import (
    CLEAR_OPENING_MM,
    EAR_WIDTH_MM,
    IMAGE_VERTICAL_INSET_MM,
    MAX_DRIVE_BAY_TEXT_LEN,
    MAX_DRIVE_BAYS,
    MOUNTING_PITCH_MM,
    PANEL_WIDTH_MM,
    SLUG_REGEX,
    U_HEIGHT_MM,
    AssetRef,
    BoundingBoxMm,
    DeviceDefinition,
    DeviceRevision,
    DriveBayArray,
    DriveBaySlot,
    FaceVariants,
    LoadedDevice,
    NetBoxProvenance,
    PortSpec,
    SourceLink,
    VariantMap,
    default_cable_category,
    downcast_connector,
    make_export_slug,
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
        ("sfp28", "sfp+", "data"),
        ("sfp56", "sfp+", "data"),
        ("10gbase-x-sfpp", "sfp+", "data"),
        ("25gbase-x-sfp28", "sfp+", "data"),
        ("qsfp", "qsfp", "data"),
        ("qsfp+", "qsfp", "data"),
        ("qsfp28", "qsfp", "data"),
        ("qsfp56", "qsfp", "data"),
        ("qsfp-dd", "qsfp", "data"),
        ("osfp", "qsfp", "data"),
        ("40gbase-x-qsfpp", "qsfp", "data"),
        ("100gbase-x-qsfp28", "qsfp", "data"),
        ("lc", "lc", "data"),
        ("lc-duplex", "lc", "data"),
        ("lc-apc", "lc", "data"),
        ("lc-upc", "lc", "data"),
        ("sc", "sc", "data"),
        ("sc-duplex", "sc", "data"),
        ("sc-apc", "sc", "data"),
        ("sc-upc", "sc", "data"),
        ("hdmi", "hdmi", "av"),
        ("mini-hdmi", "hdmi", "av"),
        ("micro-hdmi", "hdmi", "av"),
        ("vga", "vga", "av"),
        ("de-15", "vga", "av"),
        ("d-sub-15", "vga", "av"),
        ("usb-a", "usb-a", "av"),
        ("usb2-a", "usb-a", "av"),
        ("usb3-a", "usb-a", "av"),
        ("usb-c", "usb-c", "av"),
        ("thunderbolt", "usb-c", "av"),
        ("usb4", "usb-c", "av"),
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
        ("nema-5-20", "nema-5-15", "power"),
        ("console", "console", "data"),
        ("db9", "console", "data"),
        ("de-9", "console", "data"),
        ("rs232", "console", "data"),
        ("rj45-console", "console", "data"),
        ("usb-mini-b", "console", "data"),
        ("displayport", "other", "av"),
        ("mini-dp", "other", "av"),
        ("dvi", "other", "av"),
        ("bnc", "other", "av"),
        ("audio", "other", "av"),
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
