"""Tests for SemVer multi-version schema_version parsing, upcasting, and library upgrade."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from rack_design_library.logic.docs_gen import build_docs_pages
from rack_design_library.logic.export import export_rack_design
from rack_design_library.logic.library import init_revision, list_devices, validate_library
from rack_design_library.logic.schema_versions import (
    SCHEMA_REGISTRY,
    SchemaVersionError,
    parse_and_upcast_revision,
    upgrade_library_files,
    upgrade_mapping,
)
from rack_design_library.models import (
    CURRENT_SCHEMA_VERSION,
    MAX_SCHEMA_VERSION_LEN,
    RACK_DESIGN_SCHEMA_VERSION,
    SEMVER_PATTERN,
    SUPPORTED_SCHEMA_VERSIONS,
    DeviceDefinition,
    DeviceRevision,
    normalize_schema_version,
    parse_semver,
)


def test_semver_constants_and_parser() -> None:
    assert SEMVER_PATTERN == r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$"
    assert MAX_SCHEMA_VERSION_LEN == 32
    assert CURRENT_SCHEMA_VERSION == "2.0.0"
    assert RACK_DESIGN_SCHEMA_VERSION == "2.0.0"
    assert SUPPORTED_SCHEMA_VERSIONS == ("1.0.0", "1.1.0", "2.0.0")
    assert set(SCHEMA_REGISTRY) == {"1.0.0", "1.1.0", "2.0.0"}

    assert parse_semver("0.0.0") == (0, 0, 0)
    assert parse_semver("1.0.0") == (1, 0, 0)
    assert parse_semver("1.1.0") == (1, 1, 0)
    assert parse_semver("2.0.0") == (2, 0, 0)
    assert parse_semver("12.34.56") == (12, 34, 56)

    for bad in (
        "",
        "1",
        "1.0",
        "01.0.0",
        "1.01.0",
        "v1.0.0",
        "1.0.0-alpha",
        "1.0.0+build",
        "a" * 33,
    ):
        with pytest.raises(ValueError):
            parse_semver(bad)


def test_normalize_schema_version_legacy_and_unsupported() -> None:
    assert normalize_schema_version(1) == "1.0.0"
    assert normalize_schema_version("1.0.0") == "1.0.0"
    assert normalize_schema_version("1.1.0") == "1.1.0"
    assert normalize_schema_version("2.0.0") == "2.0.0"

    for bad in (0, 2, True, "1.2.0", "3.0.0", "bad"):
        with pytest.raises(ValueError, match="1.0.0|SemVer|schema_version"):
            normalize_schema_version(bad)


def test_v1_0_0_rejects_v1_1_0_only_fields() -> None:
    base = {
        "schema_version": "1.0.0",
        "rev_id": "rev-a",
        "label": "Rev A",
        "u_height": 1,
    }
    rev_v1 = parse_and_upcast_revision(base)
    assert rev_v1.schema_version == "1.0.0"

    # Legacy integer 1 normalizes to "1.0.0" and also rejects 1.1.0-only fields
    legacy = parse_and_upcast_revision({**base, "schema_version": 1})
    assert legacy.schema_version == "1.0.0"

    v11_additions = [
        {"width_mm": 200.0},
        {"mount_kit": {"style": "extended-ear"}},
        {"shelf": {"mount_style": "cantilever"}},
        {"pcie_slots": [{"id": "slot-1", "height": "low-profile"}]},
        {"module_bays": [{"id": "bay-1", "width_mm": 108.0}]},
        {
            "ports": [
                {
                    "port_id": "eth0",
                    "face": "front",
                    "physical_connector": "rj45",
                    "max_speed_gbps": 1.0,
                }
            ]
        },
        {
            "drive_bay_arrays": [
                {
                    "id": "front-bays",
                    "form_factor": "3.5",
                    "count": 4,
                    "supported_interfaces": ["sata"],
                }
            ]
        },
        {
            "drive_bay_arrays": [
                {
                    "id": "front-bays",
                    "form_factor": "3.5",
                    "count": 4,
                    "slots": [{"bay": 1, "drive": "wd-red-pro-3.5-sata"}],
                }
            ]
        },
    ]
    for addition in v11_additions:
        with pytest.raises(ValidationError, match="1.1.0"):
            DeviceRevision.model_validate({**base, **addition})
        # Same payload succeeds on 1.1.0
        rev_v11 = DeviceRevision.model_validate({**base, "schema_version": "1.1.0", **addition})
        assert rev_v11.schema_version == "1.1.0"


def test_mixed_version_library_validate_export_and_docs(tmp_path: Path) -> None:
    lib_dir = tmp_path / "library"
    rev_a_yaml = init_revision(
        library_dir=lib_dir,
        manufacturer="Acme",
        model="Mixed Switch",
        slug="acme-mixed-switch",
        rev_id="rev-a",
        label="Rev A (v1.0.0)",
        u_height=1,
    )
    rev_b_yaml = init_revision(
        library_dir=lib_dir,
        manufacturer="Acme",
        model="Mixed Switch",
        slug="acme-mixed-switch",
        rev_id="rev-b",
        label="Rev B (v1.1.0)",
        u_height=1,
    )

    for rev_yaml in (rev_a_yaml, rev_b_yaml):
        (rev_yaml.parent / "assets" / "front.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 482.6 44.45"></svg>\n',
            encoding="utf-8",
        )

    # Put device.yaml on legacy int 1, rev-a on "1.0.0", rev-b on "1.1.0" with port caps
    dev_yaml = lib_dir / "acme" / "acme-mixed-switch" / "device.yaml"
    dev_data = yaml.safe_load(dev_yaml.read_text(encoding="utf-8"))
    dev_data["schema_version"] = 1
    dev_yaml.write_text(yaml.safe_dump(dev_data, sort_keys=False), encoding="utf-8")

    rev_a_data = yaml.safe_load(rev_a_yaml.read_text(encoding="utf-8"))
    rev_a_data["schema_version"] = "1.0.0"
    rev_a_data["variants"] = {"front": {"default": {"svg": "assets/front.svg"}}}
    rev_a_data["ports"] = [
        {
            "port_id": "p1",
            "face": "front",
            "physical_connector": "rj45",
            "dx_mm": 50.0,
            "dy_mm": 22.0,
        }
    ]
    rev_a_yaml.write_text(yaml.safe_dump(rev_a_data, sort_keys=False), encoding="utf-8")
    rev_a_before = rev_a_yaml.read_text(encoding="utf-8")

    rev_b_data = yaml.safe_load(rev_b_yaml.read_text(encoding="utf-8"))
    rev_b_data["schema_version"] = "1.1.0"
    rev_b_data["variants"] = {"front": {"default": {"svg": "assets/front.svg"}}}
    rev_b_data["ports"] = [
        {
            "port_id": "p1",
            "face": "front",
            "physical_connector": "sfp+",
            "dx_mm": 50.0,
            "dy_mm": 22.0,
            "max_speed_gbps": 10.0,
        }
    ]
    rev_b_yaml.write_text(yaml.safe_dump(rev_b_data, sort_keys=False), encoding="utf-8")

    # Validate, list, export, and build docs cleanly without mutating files on disk
    report = validate_library(lib_dir, strict=True)
    assert report.ok
    devices = list_devices(lib_dir)
    assert devices[0].device.schema_version == "1.0.0"
    assert devices[0].revisions["rev-a"].schema_version == "1.0.0"
    assert devices[0].revisions["rev-b"].schema_version == "1.1.0"

    export_dir = tmp_path / "export"
    index = export_rack_design(library_dir=lib_dir, out_dir=export_dir)
    assert index["schemaVersion"] == "2.0.0"
    by_rev = {d["revId"]: d for d in index["devices"]}
    assert by_rev["rev-a"]["sourceSchemaVersion"] == "1.0.0"
    assert by_rev["rev-b"]["sourceSchemaVersion"] == "1.1.0"

    # File on disk was NOT mutated by validate or export
    assert rev_a_yaml.read_text(encoding="utf-8") == rev_a_before

    docs_dir = tmp_path / "docs"
    build_docs_pages(library_dir=lib_dir, docs_dir=docs_dir)
    page_md = (docs_dir / "devices" / "acme" / "acme-mixed-switch.md").read_text(encoding="utf-8")
    assert "Schema Version" in page_md
    assert "<code>1.0.0</code>" in page_md
    assert "<code>1.1.0</code>" in page_md
    meta = json.loads((docs_dir / "devices" / "device-index.json").read_text(encoding="utf-8"))
    revs_meta = {r["rev_id"]: r["schema_version"] for r in meta["devices"][0]["revisions"]}
    assert revs_meta == {"rev-a": "1.0.0", "rev-b": "1.1.0"}


def test_unsupported_schema_version_flagged_in_validate_and_upgrade(tmp_path: Path) -> None:
    lib_dir = tmp_path / "library"
    rev_yaml = init_revision(
        library_dir=lib_dir,
        manufacturer="Acme",
        model="Future Box",
        slug="acme-future-box",
        rev_id="rev-a",
        label="Rev A",
        u_height=1,
    )
    data = yaml.safe_load(rev_yaml.read_text(encoding="utf-8"))
    data["schema_version"] = "3.0.0"
    rev_yaml.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    report = validate_library(lib_dir)
    assert not report.ok
    assert any(i.code == "unsupported_schema_version" for i in report.issues)

    with pytest.raises(SchemaVersionError, match="Unsupported schema_version"):
        upgrade_library_files(rev_yaml, to_version="2.0.0")


def test_upgrade_library_files_dry_run_and_apply(tmp_path: Path) -> None:
    lib_dir = tmp_path / "library"
    rev_yaml = init_revision(
        library_dir=lib_dir,
        manufacturer="Acme",
        model="Legacy Box",
        slug="acme-legacy-box",
        rev_id="rev-a",
        label="Rev A",
        u_height=1,
    )
    dev_yaml = lib_dir / "acme" / "acme-legacy-box" / "device.yaml"

    # Set both files to legacy int 1 / "1.0.0"
    dev_data = yaml.safe_load(dev_yaml.read_text(encoding="utf-8"))
    dev_data["schema_version"] = 1
    dev_yaml.write_text(yaml.safe_dump(dev_data, sort_keys=False), encoding="utf-8")

    rev_data = yaml.safe_load(rev_yaml.read_text(encoding="utf-8"))
    rev_data["schema_version"] = "1.0.0"
    rev_yaml.write_text(yaml.safe_dump(rev_data, sort_keys=False), encoding="utf-8")

    # Dry run must not mutate disk
    dry_results = upgrade_library_files(lib_dir, to_version="1.1.0", dry_run=True)
    assert len(dry_results) == 2
    assert all(
        r.changed and r.from_version == "1.0.0" and r.to_version == "1.1.0" for r in dry_results
    )
    assert yaml.safe_load(dev_yaml.read_text(encoding="utf-8"))["schema_version"] == 1
    assert yaml.safe_load(rev_yaml.read_text(encoding="utf-8"))["schema_version"] == "1.0.0"

    # Real upgrade updates both files to "1.1.0"
    applied = upgrade_library_files(lib_dir, to_version="1.1.0", dry_run=False)
    assert len(applied) == 2
    assert all(r.changed for r in applied)
    assert yaml.safe_load(dev_yaml.read_text(encoding="utf-8"))["schema_version"] == "1.1.0"
    assert yaml.safe_load(rev_yaml.read_text(encoding="utf-8"))["schema_version"] == "1.1.0"

    # Second run is a no-op
    rerun = upgrade_library_files(lib_dir, to_version="1.1.0", dry_run=False)
    assert all(not r.changed for r in rerun)

    # Real upgrade updates both files to "2.0.0" via 1.0.0 -> 1.1.0 -> 2.0.0
    applied_v2 = upgrade_library_files(lib_dir, to_version="2.0.0", dry_run=False)
    assert len(applied_v2) == 2
    assert all(
        r.changed and r.from_version == "1.1.0" and r.to_version == "2.0.0" for r in applied_v2
    )
    assert yaml.safe_load(dev_yaml.read_text(encoding="utf-8"))["schema_version"] == "2.0.0"
    assert yaml.safe_load(rev_yaml.read_text(encoding="utf-8"))["schema_version"] == "2.0.0"

    # Downgrade is rejected
    with pytest.raises(SchemaVersionError, match="downgrade"):
        upgrade_mapping({"schema_version": "2.0.0"}, target_version="1.1.0")
    with pytest.raises(SchemaVersionError, match="downgrade"):
        upgrade_mapping({"schema_version": "1.1.0"}, target_version="1.0.0")

    # rotation_deg requires schema_version 2.0.0
    rotated_payload = {
        "schema_version": "1.1.0",
        "rev_id": "rev-a",
        "label": "Rev A",
        "u_height": 1,
        "ports": [
            {
                "port_id": "psu-1",
                "face": "rear",
                "physical_connector": "c14",
                "dx_mm": 60.0,
                "dy_mm": 22.0,
                "rotation_deg": 90,
            }
        ],
    }
    with pytest.raises(ValidationError, match="2.0.0"):
        DeviceRevision.model_validate(rotated_payload)
    rev_v2 = DeviceRevision.model_validate({**rotated_payload, "schema_version": "2.0.0"})
    assert rev_v2.ports[0].rotation_deg == 90

    # DeviceDefinition accepts legacy int 1
    dev_model = DeviceDefinition.model_validate(
        {
            "schema_version": 1,
            "manufacturer": "Acme",
            "manufacturer_slug": "acme",
            "model": "M1",
            "slug": "acme-m1",
            "default_revision": "rev-a",
        }
    )
    assert dev_model.schema_version == "1.0.0"


def test_upgrade_rejects_symlinks_and_invalid_catalog_files(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    victim_content = "secret_setting: true\n"
    victim = outside / "victim.yaml"
    victim.write_text(victim_content, encoding="utf-8")

    # 1. Symlinked target file rejected
    symlink_target = tmp_path / "linked-device.yaml"
    symlink_target.symlink_to(victim)
    with pytest.raises(SchemaVersionError, match="symlink"):
        upgrade_library_files(symlink_target, to_version="1.1.0")
    assert victim.read_text(encoding="utf-8") == victim_content

    # 2. Symlinked device.yaml inside library rejected (external target untouched)
    lib_dev = tmp_path / "lib-dev"
    dev_dir = lib_dev / "acme" / "acme-box"
    dev_dir.mkdir(parents=True)
    (dev_dir / "device.yaml").symlink_to(victim)
    with pytest.raises(SchemaVersionError, match="symlink"):
        upgrade_library_files(lib_dev, to_version="1.1.0")
    assert victim.read_text(encoding="utf-8") == victim_content

    # 3. Symlinked revision.yaml inside library rejected (external target untouched)
    lib_rev = tmp_path / "lib-rev"
    rev_dir = lib_rev / "acme" / "acme-box" / "revisions" / "rev-a"
    rev_dir.mkdir(parents=True)
    (rev_dir / "revision.yaml").symlink_to(victim)
    with pytest.raises(SchemaVersionError, match="symlink"):
        upgrade_library_files(lib_rev, to_version="1.1.0")
    assert victim.read_text(encoding="utf-8") == victim_content

    # 4. Symlinked catalog/drives.yaml escaping target rejected (external target untouched)
    lib_cat = tmp_path / "lib-cat"
    (lib_cat / "catalog").mkdir(parents=True)
    (lib_cat / "catalog" / "drives.yaml").symlink_to(victim)
    with pytest.raises(SchemaVersionError, match="symlink"):
        upgrade_library_files(lib_cat, to_version="1.1.0")
    assert victim.read_text(encoding="utf-8") == victim_content

    # 5. Invalid catalog YAML under catalog/drives.yaml rejected during upgrade
    lib_bad_cat = tmp_path / "lib-bad-cat"
    (lib_bad_cat / "catalog").mkdir(parents=True)
    bad_drives = lib_bad_cat / "catalog" / "drives.yaml"
    bad_drives.write_text(victim_content, encoding="utf-8")
    with pytest.raises(SchemaVersionError, match="Unexpected keys"):
        upgrade_library_files(lib_bad_cat, to_version="1.1.0")
    assert bad_drives.read_text(encoding="utf-8") == victim_content
