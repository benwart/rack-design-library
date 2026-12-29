"""TDD tests for rack-design v2.3.0+ port gender (male/female) support."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import get_args

import pytest
import yaml
from pydantic import ValidationError

from rack_design_library.logic.docs_gen import _format_port_capabilities, _render_ports_list_table
from rack_design_library.logic.export import build_device_metadata, build_port_overlay
from rack_design_library.logic.faceplate_svg import (
    SVG_NS,
    draw_standard_port,
    render_add_in_card_svg,
    render_faceplate_svg,
    sanitize_svg,
)
from rack_design_library.logic.library import validate_library
from rack_design_library.logic.port_standards import (
    PORT_STANDARDS_SCHEMA_VERSION,
    get_port_standard,
    load_port_standards,
    resolve_port_gender,
)
from rack_design_library.models import (
    AddInCardSpec,
    DeviceDefinition,
    DeviceRevision,
    ModuleSpec,
    PortSpec,
    RackDesignPortConnector,
    ShelfItemCatalogSpec,
)

GENDERED_DEFAULTS: dict[str, str] = {
    "vga": "female",
    "sma": "female",
    "db9": "male",
    "db25": "female",
    "smpte-311m": "female",
    "xlr-3": "female",
    "xlr-4": "male",
    "xlr-5": "female",
    "powercon-true1": "male",
}


def _render_port_svg(
    connector: str,
    *,
    gender: str | None = None,
    direction: str | None = None,
    category: str | None = None,
    signal_level: str | None = None,
    av_protocol: str | None = None,
    rotation_deg: int = 0,
) -> str:
    root = ET.Element(
        f"{{{SVG_NS}}}svg",
        {"viewBox": "0 0 100 100", "width": "100mm", "height": "100mm"},
    )
    draw_standard_port(
        root,
        connector,
        50.0,
        50.0,
        rotation_deg=rotation_deg,
        port_id=f"port-{connector}",
        category=category,
        gender=gender,  # type: ignore[arg-type]
        direction=direction,  # type: ignore[arg-type]
        signal_level=signal_level,  # type: ignore[arg-type]
        av_protocol=av_protocol,  # type: ignore[arg-type]
    )
    ET.register_namespace("", SVG_NS)
    return ET.tostring(root, encoding="unicode")


# --- 1. Port standards metadata & resolve_port_gender ---


def test_ports_json_schema_version_and_gender_metadata() -> None:
    assert PORT_STANDARDS_SCHEMA_VERSION == "2.2.0"
    standards = load_port_standards()
    all_connectors = set(get_args(RackDesignPortConnector))
    assert set(standards.keys()) == all_connectors

    gendered = {k: v for k, v in standards.items() if v.supports_gender}
    assert set(gendered.keys()) == set(GENDERED_DEFAULTS.keys())
    for conn, expected_default in GENDERED_DEFAULTS.items():
        assert gendered[conn].default_gender == expected_default

    non_gendered = {k: v for k, v in standards.items() if not v.supports_gender}
    assert len(non_gendered) == 41
    for spec in non_gendered.values():
        assert spec.default_gender is None

    # Alias downcasting preserves gender metadata
    assert get_port_standard("xlr").supports_gender is True
    assert get_port_standard("de-15").default_gender == "female"
    assert get_port_standard("true1").default_gender == "male"


def test_resolve_port_gender_non_gendered_returns_none() -> None:
    non_gendered = [
        c for c in get_args(RackDesignPortConnector) if c not in GENDERED_DEFAULTS
    ]
    for conn in non_gendered:
        assert resolve_port_gender(conn) is None
        assert resolve_port_gender(conn, gender="male") is None
        assert resolve_port_gender(conn, gender="female") is None
        assert resolve_port_gender(conn, direction="input") is None
    assert resolve_port_gender(None) is None
    assert resolve_port_gender(None, gender="male") is None
    assert resolve_port_gender("unknown-connector", gender="female") is None


@pytest.mark.parametrize(("connector", "expected_default"), sorted(GENDERED_DEFAULTS.items()))
def test_resolve_port_gender_defaults_and_explicit_override(
    connector: str,
    expected_default: str,
) -> None:
    assert resolve_port_gender(connector) == expected_default
    assert resolve_port_gender(connector, gender="male") == "male"
    assert resolve_port_gender(connector, gender="female") == "female"
    # Explicit gender overrides direction
    assert resolve_port_gender(connector, gender="male", direction="input") == "male"
    assert resolve_port_gender(connector, gender="female", direction="output") == "female"


def test_resolve_port_gender_direction_inference() -> None:
    # AES14 XLR-3
    assert resolve_port_gender("xlr-3", direction="input") == "female"
    assert resolve_port_gender("xlr-3", direction="output") == "male"
    assert resolve_port_gender("xlr-3", direction="bidirectional") == "female"
    assert resolve_port_gender("xlr", direction="output") == "male"  # alias

    # XLR-5 audio/intercom (no DMX markers)
    assert resolve_port_gender("xlr-5", direction="input") == "female"
    assert resolve_port_gender("xlr-5", direction="output") == "male"
    assert resolve_port_gender("xlr-5", direction="bidirectional") == "female"

    # XLR-5 DMX (ANSI E1.11: output=female, input=male)
    assert resolve_port_gender("xlr-5", direction="input", category="lighting") == "male"
    assert resolve_port_gender("xlr-5", direction="output", category="lighting") == "female"
    assert resolve_port_gender("xlr-5", direction="input", signal_level="dmx") == "male"
    assert resolve_port_gender("xlr-5", direction="output", signal_level="dmx") == "female"
    assert resolve_port_gender("xlr-5", direction="input", av_protocol="dmx") == "male"
    assert resolve_port_gender("xlr-5", direction="output", av_protocol="dmx") == "female"

    # Broadcast 12V DC XLR-4
    assert resolve_port_gender("xlr-4", direction="input") == "male"
    assert resolve_port_gender("xlr-4", direction="output") == "female"
    assert resolve_port_gender("xlr-4", direction="bidirectional") == "male"

    # Neutrik powerCON TRUE1
    assert resolve_port_gender("powercon-true1", direction="input") == "male"
    assert resolve_port_gender("powercon-true1", direction="output") == "female"
    assert resolve_port_gender("true1", direction="output") == "female"  # alias

    # Non-direction-inferred gendered connectors fall back to defaultGender
    for conn in ("vga", "sma", "db9", "db25", "smpte-311m"):
        expected = GENDERED_DEFAULTS[conn]
        assert resolve_port_gender(conn, direction="input") == expected
        assert resolve_port_gender(conn, direction="output") == expected


# --- 2. PortSpec schema, validation, and export ---


def test_port_spec_gender_validation_and_backward_compat() -> None:
    omitted = PortSpec(port_id="xlr-1", face="rear", physical_connector="xlr-3")
    assert omitted.gender is None

    male = PortSpec(port_id="xlr-out", face="rear", physical_connector="xlr-3", gender="male")
    assert male.gender == "male"

    female = PortSpec(port_id="xlr-in", face="rear", physical_connector="xlr-3", gender="female")
    assert female.gender == "female"

    for bad in ("other", "Male", "FEMALE", "", "m", 123):
        with pytest.raises(ValidationError):
            PortSpec(
                port_id="bad",
                face="rear",
                physical_connector="xlr-3",
                gender=bad,  # type: ignore[arg-type]
            )


def test_catalog_component_ports_accept_and_validate_gender() -> None:
    card = AddInCardSpec(
        slug="test-audio-card",
        name="Test Audio Card",
        height="low-profile",
        slot_width=1,
        ports=[PortSpec(port_id="aes-1", face="rear", physical_connector="db25", gender="female")],
    )
    assert card.ports[0].gender == "female"

    module = ModuleSpec(
        slug="test-xlr-mod",
        name="Test XLR Module",
        width_mm=80.0,
        ports=[PortSpec(port_id="in-1", face="front", physical_connector="xlr-3", gender="female")],
    )
    assert module.ports[0].gender == "female"

    shelf_item = ShelfItemCatalogSpec(
        slug="test-di-box",
        name="Test DI Box",
        width_mm=120.0,
        height_mm=40.0,
        ports=[PortSpec(port_id="out-1", face="rear", physical_connector="xlr-3", gender="male")],
    )
    assert shelf_item.ports[0].gender == "male"


def test_validate_library_strict_accepts_valid_and_rejects_invalid_gender(tmp_path: Path) -> None:
    rev_dir = tmp_path / "acme" / "acme-mixer" / "revisions" / "rev-a"
    assets_dir = rev_dir / "assets"
    assets_dir.mkdir(parents=True)

    (tmp_path / "acme" / "acme-mixer" / "device.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": "2.0.0",
                "slug": "acme-mixer",
                "manufacturer": "Acme",
                "manufacturer_slug": "acme",
                "model": "Mixer 1",
                "default_revision": "rev-a",
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (assets_dir / "front.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 482.6 44.45"/>',
        encoding="utf-8",
    )

    rev_yaml = rev_dir / "revision.yaml"
    rev_data = {
        "schema_version": "2.0.0",
        "rev_id": "rev-a",
        "label": "Rev A",
        "u_height": 1,
        "variants": {"front": {"default": {"svg": "assets/front.svg"}}},
        "ports": [
            {
                "port_id": "xlr-out-1",
                "face": "rear",
                "physical_connector": "xlr-3",
                "gender": "male",
                "dx_mm": 100.0,
                "dy_mm": 22.0,
            }
        ],
    }
    rev_yaml.write_text(yaml.safe_dump(rev_data, sort_keys=False), encoding="utf-8")
    ok_report = validate_library(tmp_path, strict=True)
    assert ok_report.ok, ok_report.issues

    rev_data["ports"][0]["gender"] = "hermaphroditic"
    rev_yaml.write_text(yaml.safe_dump(rev_data, sort_keys=False), encoding="utf-8")
    bad_report = validate_library(tmp_path, strict=True)
    assert not bad_report.ok
    assert any(i.code == "schema_error" for i in bad_report.issues)


def test_export_includes_gender_only_when_set() -> None:
    device = DeviceDefinition(
        slug="acme-audio",
        manufacturer="Acme",
        manufacturer_slug="acme",
        model="Audio 1",
        default_revision="rev-a",
    )
    rev = DeviceRevision(
        rev_id="rev-a",
        label="Rev A",
        u_height=1,
        ports=[
            PortSpec(
                port_id="xlr-1",
                face="rear",
                physical_connector="xlr-3",
                gender="male",
                dx_mm=80.0,
                dy_mm=22.0,
            ),
            PortSpec(
                port_id="eth-1",
                face="rear",
                physical_connector="rj45",
                dx_mm=140.0,
                dy_mm=22.0,
            ),
        ],
    )
    meta = build_device_metadata(device, rev)
    assert meta["interfaces"][0]["gender"] == "male"
    assert "gender" not in meta["interfaces"][1]

    overlay = build_port_overlay(device, rev)
    assert overlay["ports"][0]["gender"] == "male"
    assert "gender" not in overlay["ports"][1]


# --- 3. SVG rendering for all 9 gendered connectors & sanitize_svg ---


@pytest.mark.parametrize("connector", sorted(GENDERED_DEFAULTS.keys()))
def test_gendered_connector_svg_male_vs_female_differs_and_sanitizes(connector: str) -> None:
    male_svg = _render_port_svg(connector, gender="male")
    female_svg = _render_port_svg(connector, gender="female")

    assert 'data-gender="male"' in male_svg
    assert 'data-gender="female"' in female_svg
    assert male_svg != female_svg

    # Strip data-gender attribute to verify underlying SVG geometry itself differs
    male_geom = male_svg.replace(' data-gender="male"', "")
    female_geom = female_svg.replace(' data-gender="female"', "")
    assert male_geom != female_geom

    # Both pass strict sanitize_svg
    sanitized_male = sanitize_svg(male_svg)
    sanitized_female = sanitize_svg(female_svg)
    assert 'data-gender="male"' in sanitized_male
    assert 'data-gender="female"' in sanitized_female


def test_non_gendered_connector_omits_data_gender_attribute() -> None:
    for conn in ("rj45", "bnc", "sfp+", "c14", "hdmi", "speakon"):
        svg = _render_port_svg(conn, gender="male")
        assert "data-gender" not in svg
        assert sanitize_svg(svg).startswith("<svg ")


def test_sanitize_svg_rejects_invalid_data_gender_and_other_data_attrs() -> None:
    bad_gender_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
        '<g data-gender="invalid"/>'
        "</svg>"
    )
    with pytest.raises(ValueError, match="data-gender"):
        sanitize_svg(bad_gender_svg)

    bad_attr_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
        '<g data-other="foo"/>'
        "</svg>"
    )
    with pytest.raises(ValueError, match="Disallowed attribute"):
        sanitize_svg(bad_attr_svg)


def test_render_faceplate_and_card_svg_propagate_port_gender() -> None:
    device = DeviceDefinition(
        slug="acme-xlr",
        manufacturer="Acme",
        manufacturer_slug="acme",
        model="XLR Box",
        default_revision="rev-a",
    )
    rev = DeviceRevision(
        rev_id="rev-a",
        label="Rev A",
        u_height=1,
        ports=[
            PortSpec(
                port_id="in-1",
                face="front",
                physical_connector="xlr-3",
                direction="input",
                dx_mm=80.0,
                dy_mm=22.0,
            ),
            PortSpec(
                port_id="out-1",
                face="front",
                physical_connector="xlr-3",
                direction="output",
                dx_mm=140.0,
                dy_mm=22.0,
            ),
            PortSpec(
                port_id="pwr-in",
                face="front",
                physical_connector="powercon-true1",
                gender="male",
                dx_mm=200.0,
                dy_mm=22.0,
            ),
        ],
    )
    svg = render_faceplate_svg(device, rev, face="front")
    sanitized = sanitize_svg(svg)
    assert 'id="port-in-1"' in sanitized
    assert 'data-gender="female"' in sanitized
    assert 'data-gender="male"' in sanitized

    card = AddInCardSpec(
        slug="acme-db9-card",
        name="Acme DB9 Card",
        height="low-profile",
        slot_width=1,
        ports=[
            PortSpec(
                port_id="rs422",
                face="rear",
                physical_connector="db9",
                gender="female",
                dx_mm=40.0,
                dy_mm=10.0,
            )
        ],
    )
    card_svg = sanitize_svg(render_add_in_card_svg(card, face="rear"))
    assert 'data-gender="female"' in card_svg


# --- 4. Docs generator port table ---


def test_docs_port_table_shows_gender_when_resolved_and_omits_for_non_gendered() -> None:
    ports = [
        PortSpec(
            port_id="xlr-in",
            face="rear",
            physical_connector="xlr-3",
            direction="input",
            dx_mm=80.0,
            dy_mm=22.0,
        ),
        PortSpec(
            port_id="xlr-out",
            face="rear",
            physical_connector="xlr-3",
            gender="male",
            dx_mm=120.0,
            dy_mm=22.0,
        ),
        PortSpec(
            port_id="eth-1",
            face="rear",
            physical_connector="rj45",
            max_speed_gbps=1.0,
            dx_mm=180.0,
            dy_mm=22.0,
        ),
    ]
    assert "female" in _format_port_capabilities(ports[0])
    assert "male" in _format_port_capabilities(ports[1])
    assert "male" not in _format_port_capabilities(ports[2])
    assert "female" not in _format_port_capabilities(ports[2])

    table_html = _render_ports_list_table(ports)
    assert "female · input" in table_html
    assert "<td>male</td>" in table_html
    assert "<td>1 Gbps</td>" in table_html
