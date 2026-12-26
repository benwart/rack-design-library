"""Tests for NetBox devicetype-library YAML importer."""

from __future__ import annotations

from pathlib import Path

import pytest

from rack_design_library.models import downcast_connector
from rack_design_library.providers.netbox import (
    NetBoxImportError,
    convert_weight_to_kg,
    import_netbox_file,
    parse_netbox_yaml,
)

_SAMPLE_NETBOX_YAML = """
manufacturer: Dell
model: PowerEdge R740xd
slug: dell-poweredge-r740xd
part_number: R740XD-12LFF
u_height: 2.0
is_full_depth: true
airflow: front-to-rear
weight: 73.0
weight_unit: lb
comments: 2U storage server
interfaces:
  - name: iDRAC
    type: 1000base-t
    mgmt_only: true
  - name: GigabitEthernet 1/0/1
    type: 2.5gbase-t
  - name: SFP28-1
    type: 25gbase-x-sfp28
  - name: QSFP28-1
    type: 100gbase-x-qsfp28
  - name: MysteryPort
    type: vendor-proprietary-9000
power-ports:
  - name: PSU 1
    type: iec-60320-c14
    maximum_draw: 750
console-ports:
  - name: Serial 1
    type: de-9
front-ports:
  - name: Patch 1
    type: 8p8c
rear-ports:
  - name: Patch 1
    type: lc
"""


@pytest.mark.parametrize(
    ("weight", "unit", "expected"),
    [
        (10.0, "kg", 10.0),
        (2500.0, "g", 2.5),
        (10.0, "lb", 4.5359),
        (16.0, "oz", 0.4536),
    ],
)
def test_convert_weight_to_kg(weight: float, unit: str, expected: float) -> None:
    assert convert_weight_to_kg(weight, unit) == pytest.approx(expected, abs=1e-4)


def test_convert_weight_rejects_unknown_unit_and_non_positive() -> None:
    with pytest.raises(NetBoxImportError, match="weight_unit"):
        convert_weight_to_kg(10.0, "stones")
    with pytest.raises(NetBoxImportError, match="positive"):
        convert_weight_to_kg(0.0, "kg")


def test_import_netbox_file_maps_fields_ports_and_deduplicates(tmp_path: Path) -> None:
    src = tmp_path / "PowerEdge-R740xd.yaml"
    src.write_text(_SAMPLE_NETBOX_YAML, encoding="utf-8")

    device, revision = import_netbox_file(
        src, rev_id="rev-a", source_url="https://example.com/nb.yaml"
    )

    assert device.manufacturer == "Dell"
    assert device.manufacturer_slug == "dell"
    assert device.model == "PowerEdge R740xd"
    assert device.slug == "dell-poweredge-r740xd"
    assert device.default_revision == "rev-a"

    assert revision.rev_id == "rev-a"
    assert revision.u_height == 2
    assert revision.is_full_depth is True
    assert revision.airflow == "front-to-rear"
    assert revision.weight_kg == pytest.approx(33.1122, abs=1e-3)
    assert revision.part_numbers == ["R740XD-12LFF"]
    assert revision.netbox is not None
    assert revision.netbox.source_slug == "dell-poweredge-r740xd"

    ports_by_id = {p.port_id: p for p in revision.ports}
    assert len(ports_by_id) == 9

    assert ports_by_id["iDRAC"].physical_connector == "rj45-mgmt"
    assert ports_by_id["iDRAC"].face == "rear"
    assert ports_by_id["iDRAC"].role == "interface"

    # Space-containing name sanitized, original preserved in label, 2.5gbase-t -> rj45
    assert ports_by_id["GigabitEthernet-1/0/1"].physical_connector == "rj45"
    assert ports_by_id["GigabitEthernet-1/0/1"].label == "GigabitEthernet 1/0/1"

    assert downcast_connector(ports_by_id["SFP28-1"].physical_connector) == "sfp+"
    assert downcast_connector(ports_by_id["QSFP28-1"].physical_connector) == "qsfp"
    assert ports_by_id["MysteryPort"].physical_connector == "other"
    assert downcast_connector(ports_by_id["PSU-1"].physical_connector) == "c14"
    assert ports_by_id["PSU-1"].role == "power"
    assert downcast_connector(ports_by_id["Serial-1"].physical_connector) == "console"
    assert ports_by_id["Serial-1"].role == "console"

    # Duplicate "Patch 1" across front-ports and rear-ports deduplicated cleanly
    assert "Patch-1" in ports_by_id
    assert ports_by_id["Patch-1"].role == "front-port"
    rear_patch = [p for p in revision.ports if p.role == "rear-port"]
    assert len(rear_patch) == 1
    assert rear_patch[0].port_id != "Patch-1"
    assert rear_patch[0].physical_connector == "lc"


def test_parse_netbox_rejects_zero_u_and_fractional_u() -> None:
    base = {"manufacturer": "APC", "model": "PDU", "slug": "apc-pdu", "u_height": 0}
    with pytest.raises(NetBoxImportError, match="u_height"):
        parse_netbox_yaml(base)

    fractional = {**base, "u_height": 1.5}
    with pytest.raises(NetBoxImportError, match="u_height"):
        parse_netbox_yaml(fractional)


def test_import_netbox_file_rejects_unsafe_yaml_tags(tmp_path: Path) -> None:
    bad_file = tmp_path / "bad.yaml"
    bad_file.write_text("!!python/object/apply:os.system ['id']\n", encoding="utf-8")
    with pytest.raises(NetBoxImportError, match="YAML"):
        import_netbox_file(bad_file)


def test_parse_netbox_imports_module_bays_and_infers_port_speeds() -> None:
    data = {
        "manufacturer": "Generic",
        "model": "Modular Tray 4",
        "slug": "generic-modular-tray-4",
        "u_height": 1,
        "interfaces": [
            {"name": "eth0", "type": "1000base-t"},
            {"name": "sfp1", "type": "10gbase-x-sfpp"},
            {"name": "qsfp1", "type": "100gbase-x-qsfp28"},
        ],
        "module-bays": [
            {"name": "Bay 1"},
            {"name": "Bay 2", "width_mm": 112.0},
            {"name": "Bay 1"},
        ],
    }
    _, revision = parse_netbox_yaml(data)
    ports = {p.port_id: p for p in revision.ports}
    assert ports["eth0"].max_speed_gbps == 1.0
    assert ports["sfp1"].max_speed_gbps == 10.0
    assert ports["qsfp1"].max_speed_gbps == 100.0

    assert len(revision.module_bays) == 3
    assert [b.id for b in revision.module_bays] == ["Bay-1", "Bay-2", "Bay-1-2"]
    assert revision.module_bays[1].width_mm == 112.0
