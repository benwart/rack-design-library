"""Tests for multi-revision library storage, loading, validation, and scaffolding."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from rack_design_library.logic.library import (
    LibraryError,
    init_revision,
    list_devices,
    load_catalog,
    load_device,
    resolve_contained_path,
    validate_library,
)


def _create_valid_device(library_dir: Path) -> Path:
    """Create a valid two-revision Dell PowerEdge R740xd device with SVG assets."""
    rev_a_yaml = init_revision(
        library_dir=library_dir,
        manufacturer="Dell",
        model="PowerEdge R740xd",
        slug="dell-poweredge-r740xd",
        rev_id="rev-a-12lff",
        label="Rev A 12x3.5 LFF",
        u_height=2,
        tags=["server", "2u"],
    )
    rev_a_dir = rev_a_yaml.parent
    (rev_a_dir / "assets" / "front.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 482.6 88.9"></svg>',
        encoding="utf-8",
    )
    rev_a_data = yaml.safe_load(rev_a_yaml.read_text(encoding="utf-8"))
    rev_a_data["variants"] = {"front": {"default": {"svg": "assets/front.svg"}}}
    rev_a_data["ports"] = [
        {
            "port_id": "idrac",
            "face": "rear",
            "physical_connector": "rj45-mgmt",
            "dx_mm": 185.0,
            "dy_mm": 62.0,
        }
    ]
    rev_a_yaml.write_text(yaml.safe_dump(rev_a_data, sort_keys=False), encoding="utf-8")

    rev_b_yaml = init_revision(
        library_dir=library_dir,
        manufacturer="Dell",
        model="PowerEdge R740xd",
        slug="dell-poweredge-r740xd",
        rev_id="rev-b-24sff",
        label="Rev B 24x2.5 SFF",
        u_height=2,
    )
    rev_b_dir = rev_b_yaml.parent
    (rev_b_dir / "assets" / "front.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 482.6 88.9"></svg>',
        encoding="utf-8",
    )
    rev_b_data = yaml.safe_load(rev_b_yaml.read_text(encoding="utf-8"))
    rev_b_data["variants"] = {"front": {"default": {"svg": "assets/front.svg"}}}
    rev_b_yaml.write_text(yaml.safe_dump(rev_b_data, sort_keys=False), encoding="utf-8")

    return library_dir / "dell" / "dell-poweredge-r740xd"


def test_init_revision_scaffolds_and_loads_multi_revision_device(tmp_path: Path) -> None:
    library_dir = tmp_path / "library"
    device_dir = _create_valid_device(library_dir)

    loaded = load_device(device_dir)
    assert loaded.device.slug == "dell-poweredge-r740xd"
    assert loaded.device.default_revision == "rev-a-12lff"
    assert sorted(loaded.revisions) == ["rev-a-12lff", "rev-b-24sff"]


def test_init_revision_refuses_overwrite_without_flag(tmp_path: Path) -> None:
    library_dir = tmp_path / "library"
    init_revision(
        library_dir=library_dir,
        manufacturer="Dell",
        model="PowerEdge R640",
        slug="dell-poweredge-r640",
        rev_id="rev-a",
        label="Rev A",
        u_height=1,
    )
    with pytest.raises(FileExistsError):
        init_revision(
            library_dir=library_dir,
            manufacturer="Dell",
            model="PowerEdge R640",
            slug="dell-poweredge-r640",
            rev_id="rev-a",
            label="Rev A updated",
            u_height=1,
        )

    updated = init_revision(
        library_dir=library_dir,
        manufacturer="Dell",
        model="PowerEdge R640",
        slug="dell-poweredge-r640",
        rev_id="rev-a",
        label="Rev A updated",
        u_height=1,
        overwrite=True,
    )
    assert "Rev A updated" in updated.read_text(encoding="utf-8")


def test_init_revision_rejects_combined_slug_over_64_chars(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="64"):
        init_revision(
            library_dir=tmp_path / "library",
            manufacturer="Acme",
            model="Long Model",
            slug="a" * 50,
            rev_id="b" * 15,
            label="Too Long",
            u_height=1,
        )


def test_resolve_contained_path_rejects_traversal_absolute_and_escaping_symlink(
    tmp_path: Path,
) -> None:
    root = tmp_path / "rev-a"
    (root / "assets").mkdir(parents=True)
    outside = tmp_path / "secret.svg"
    outside.write_text("<svg/>", encoding="utf-8")

    with pytest.raises(LibraryError):
        resolve_contained_path(root, "../secret.svg")
    with pytest.raises(LibraryError):
        resolve_contained_path(root, "/etc/passwd")
    with pytest.raises(LibraryError):
        resolve_contained_path(root, "assets\\front.svg")

    escape_link = root / "assets" / "escape.svg"
    escape_link.symlink_to(outside)
    with pytest.raises(LibraryError, match="escape|symlink|outside"):
        resolve_contained_path(root, "assets/escape.svg")


def test_load_device_rejects_directory_slug_mismatch(tmp_path: Path) -> None:
    library_dir = tmp_path / "library"
    device_dir = _create_valid_device(library_dir)
    renamed = device_dir.parent / "wrong-slug-dir"
    device_dir.rename(renamed)

    with pytest.raises(LibraryError, match="slug"):
        load_device(renamed)


def test_load_device_rejects_revision_dir_mismatch(tmp_path: Path) -> None:
    library_dir = tmp_path / "library"
    device_dir = _create_valid_device(library_dir)
    rev_dir = device_dir / "revisions" / "rev-b-24sff"
    rev_dir.rename(device_dir / "revisions" / "rev-z-mismatch")

    with pytest.raises(LibraryError, match="rev_id"):
        load_device(device_dir)


def test_load_device_uses_safe_load_and_rejects_python_yaml_tags(tmp_path: Path) -> None:
    device_dir = tmp_path / "library" / "acme" / "acme-switch"
    device_dir.mkdir(parents=True)
    (device_dir / "device.yaml").write_text(
        "!!python/object/apply:os.system ['echo pwned']\n",
        encoding="utf-8",
    )
    with pytest.raises(LibraryError, match="YAML"):
        load_device(device_dir)


def test_list_devices_deterministic_order_and_filtering(tmp_path: Path) -> None:
    library_dir = tmp_path / "library"
    assert list_devices(library_dir) == []

    init_revision(
        library_dir=library_dir,
        manufacturer="Ubiquiti",
        model="USW-Pro-24",
        slug="ubiquiti-usw-pro-24",
        rev_id="rev-a",
        label="Rev A",
        u_height=1,
        tags=["switch", "1u"],
    )
    _create_valid_device(library_dir)

    all_devices = list_devices(library_dir)
    assert [d.device.slug for d in all_devices] == [
        "dell-poweredge-r740xd",
        "ubiquiti-usw-pro-24",
    ]
    assert [d.device.slug for d in list_devices(library_dir, manufacturer="ubiquiti")] == [
        "ubiquiti-usw-pro-24"
    ]
    assert [d.device.slug for d in list_devices(library_dir, tag="server")] == [
        "dell-poweredge-r740xd"
    ]


def test_validate_library_passes_clean_and_flags_errors_and_strict_warnings(
    tmp_path: Path,
) -> None:
    library_dir = tmp_path / "library"
    device_dir = _create_valid_device(library_dir)

    report = validate_library(library_dir, strict=True)
    assert report.ok
    assert report.devices_checked == 1
    assert report.revisions_checked == 2

    # Add unpositioned port & drop front.svg on rev-b: warning normally, error in strict mode
    rev_b_yaml = device_dir / "revisions" / "rev-b-24sff" / "revision.yaml"
    rev_b_data = yaml.safe_load(rev_b_yaml.read_text(encoding="utf-8"))
    rev_b_data["variants"] = {}
    rev_b_data["ports"] = [
        {"port_id": "nic1", "face": "rear", "physical_connector": "rj45"},
    ]
    rev_b_yaml.write_text(yaml.safe_dump(rev_b_data, sort_keys=False), encoding="utf-8")

    non_strict = validate_library(library_dir, strict=False)
    assert non_strict.ok
    assert any(i.severity == "warning" for i in non_strict.issues)

    strict_report = validate_library(library_dir, strict=True)
    assert not strict_report.ok
    assert any(
        i.code == "unpositioned_port" and i.severity == "error" for i in strict_report.issues
    )
    assert any(
        i.code == "missing_front_svg" and i.severity == "error" for i in strict_report.issues
    )


def test_validate_library_detects_missing_asset_file_and_escaping_symlink(
    tmp_path: Path,
) -> None:
    library_dir = tmp_path / "library"
    device_dir = _create_valid_device(library_dir)

    # Replace rev-a front.svg with escaping symlink
    outside = tmp_path / "outside.svg"
    outside.write_text("<svg/>", encoding="utf-8")
    rev_a_svg = device_dir / "revisions" / "rev-a-12lff" / "assets" / "front.svg"
    rev_a_svg.unlink()
    rev_a_svg.symlink_to(outside)

    # Delete rev-b front.svg so referenced file is missing
    rev_b_svg = device_dir / "revisions" / "rev-b-24sff" / "assets" / "front.svg"
    rev_b_svg.unlink()

    report = validate_library(library_dir)
    assert not report.ok
    codes = {issue.code for issue in report.issues}
    assert "asset_path_escape" in codes
    assert "missing_asset_file" in codes


def test_load_and_validate_component_catalog_and_skip_reserved_dir(tmp_path: Path) -> None:
    library_dir = tmp_path / "library"
    _create_valid_device(library_dir)

    # Missing catalog dir is valid and returns empty catalog
    empty = load_catalog(library_dir)
    assert empty.total_items == 0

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
    (catalog_dir / "adapters.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "items": [
                    {
                        "slug": "sfp+-to-rj45",
                        "name": "SFP+ to RJ45",
                        "from": "sfp+",
                        "to": "rj45",
                        "max_speed_gbps": 10.0,
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    # Reserved `catalog/` dir must NOT be treated as a manufacturer folder
    devices = list_devices(library_dir)
    assert [d.device.slug for d in devices] == ["dell-poweredge-r740xd"]

    loaded_catalog = load_catalog(library_dir)
    assert loaded_catalog.total_items == 2
    assert loaded_catalog.drives[0].slug == "wd-red-pro-3.5-sata"
    assert loaded_catalog.adapters[0].from_connector == "sfp+"

    report = validate_library(library_dir, strict=True)
    assert report.ok
    assert report.catalog_items_checked == 2

    # Duplicate catalog slug flagged as error
    (catalog_dir / "drives.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "items": [
                    {
                        "slug": "dup-drive",
                        "name": "Drive 1",
                        "form_factor": "3.5",
                        "media": "hdd",
                        "interface": "sata",
                    },
                    {
                        "slug": "dup-drive",
                        "name": "Drive 2",
                        "form_factor": "3.5",
                        "media": "hdd",
                        "interface": "sata",
                    },
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    dup_report = validate_library(library_dir)
    assert not dup_report.ok
    assert any(i.code == "duplicate_catalog_slug" for i in dup_report.issues)

    # Unsafe YAML tags rejected
    (catalog_dir / "cards.yaml").write_text(
        "!!python/object/apply:os.system ['id']\n",
        encoding="utf-8",
    )
    with pytest.raises(LibraryError, match="YAML"):
        load_catalog(library_dir)


def test_catalog_component_svg_containment_and_symlink_rejection(tmp_path: Path) -> None:
    library_dir = tmp_path / "library"
    catalog_dir = library_dir / "catalog"
    assets_dir = catalog_dir / "assets" / "modules" / "demo-mod"
    assets_dir.mkdir(parents=True)
    front_svg = assets_dir / "front.svg"
    front_svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 46 36"></svg>',
        encoding="utf-8",
    )
    (catalog_dir / "modules.yaml").write_text(
        yaml.safe_dump(
            {
                "schema_version": "1.1.0",
                "items": [
                    {
                        "slug": "demo-mod",
                        "name": "Demo Module",
                        "width_mm": 46.0,
                        "height_mm": 36.0,
                        "front_svg": "assets/modules/demo-mod/front.svg",
                        "rear_svg": "assets/modules/demo-mod/missing-rear.svg",
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    report = validate_library(library_dir, strict=True)
    assert not report.ok
    assert any(i.code == "missing_asset_file" for i in report.issues)

    # Even an in-tree symlink is rejected for catalog component SVGs
    rear_link = assets_dir / "missing-rear.svg"
    rear_link.symlink_to(front_svg)
    with pytest.raises(LibraryError, match="symlink"):
        load_catalog(library_dir)

    symlink_report = validate_library(library_dir)
    assert not symlink_report.ok
    assert any(i.code == "asset_path_escape" for i in symlink_report.issues)


def _create_device_with_sources(
    library_dir: Path,
    *,
    manufacturer: str,
    model: str,
    slug: str,
    sources: list[dict[str, object]],
) -> Path:
    """Create a minimal valid device with explicit sources and a front SVG."""
    rev_yaml = init_revision(
        library_dir=library_dir,
        manufacturer=manufacturer,
        model=model,
        slug=slug,
        rev_id="rev-a",
        label="Rev A",
        u_height=1,
    )
    rev_dir = rev_yaml.parent
    (rev_dir / "assets" / "front.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 482.6 44.45"></svg>',
        encoding="utf-8",
    )
    rev_data = yaml.safe_load(rev_yaml.read_text(encoding="utf-8"))
    rev_data["variants"] = {"front": {"default": {"svg": "assets/front.svg"}}}
    rev_yaml.write_text(yaml.safe_dump(rev_data, sort_keys=False), encoding="utf-8")

    device_yaml = rev_dir.parent.parent / "device.yaml"
    device_data = yaml.safe_load(device_yaml.read_text(encoding="utf-8"))
    device_data["sources"] = sources
    device_yaml.write_text(yaml.safe_dump(device_data, sort_keys=False), encoding="utf-8")
    return device_yaml


def test_validate_library_rejects_duplicate_source_urls(tmp_path: Path) -> None:
    library_dir = tmp_path / "library"
    _create_device_with_sources(
        library_dir,
        manufacturer="Acme",
        model="Switch 10G",
        slug="acme-switch-10g",
        sources=[{"label": "Acme Switch Family", "url": "https://example.com/products/switches"}],
    )
    _create_device_with_sources(
        library_dir,
        manufacturer="Acme",
        model="Switch 25G",
        slug="acme-switch-25g",
        sources=[{"label": "Acme Switch Family", "url": "https://example.com/products/switches"}],
    )

    report = validate_library(library_dir)
    assert not report.ok
    dup_issues = [i for i in report.issues if i.code == "duplicate_source_url"]
    assert len(dup_issues) == 1
    assert dup_issues[0].severity == "error"
    assert "https://example.com/products/switches" in dup_issues[0].message
    assert "acme-switch-10g" in dup_issues[0].message
    assert "acme-switch-25g" in dup_issues[0].message


def test_validate_library_normalizes_source_urls_for_duplicate_detection(tmp_path: Path) -> None:
    library_dir = tmp_path / "library"
    _create_device_with_sources(
        library_dir,
        manufacturer="Acme",
        model="Router A",
        slug="acme-router-a",
        sources=[{"label": "Spec A", "url": "https://Example.COM/products/routers/"}],
    )
    _create_device_with_sources(
        library_dir,
        manufacturer="Acme",
        model="Router B",
        slug="acme-router-b",
        sources=[{"label": "Spec B", "url": "https://example.com/products/routers"}],
    )

    report = validate_library(library_dir, strict=True)
    assert not report.ok
    dup_issues = [i for i in report.issues if i.code == "duplicate_source_url"]
    assert len(dup_issues) == 1
    assert "https://example.com/products/routers" in dup_issues[0].message
    assert "acme-router-a" in dup_issues[0].message
    assert "acme-router-b" in dup_issues[0].message


def test_validate_library_allows_shared_product_page_opt_in_when_all_devices_declare_it(
    tmp_path: Path,
) -> None:
    library_dir = tmp_path / "library"
    shared_url = "https://store.example.com/products/panel-kit"
    _create_device_with_sources(
        library_dir,
        manufacturer="Acme",
        model="Panel 1U",
        slug="acme-panel-1u",
        sources=[{"label": "Panel Kit", "url": shared_url, "shared_product_page": True}],
    )
    panel_2u_yaml = _create_device_with_sources(
        library_dir,
        manufacturer="Acme",
        model="Panel 2U",
        slug="acme-panel-2u",
        sources=[{"label": "Panel Kit", "url": shared_url}],
    )

    # Partial opt-in (only one device sets shared_product_page: true) still fails
    partial_report = validate_library(library_dir, strict=True)
    assert not partial_report.ok
    assert any(i.code == "duplicate_source_url" for i in partial_report.issues)

    # Full opt-in (every sharing device sets shared_product_page: true) passes
    panel_2u_data = yaml.safe_load(panel_2u_yaml.read_text(encoding="utf-8"))
    panel_2u_data["sources"][0]["shared_product_page"] = True
    panel_2u_yaml.write_text(yaml.safe_dump(panel_2u_data, sort_keys=False), encoding="utf-8")

    full_report = validate_library(library_dir, strict=True)
    assert full_report.ok
    assert not full_report.issues


def test_validate_library_port_overlap_bounds_rotation_and_port_count(tmp_path: Path) -> None:
    lib_dir = tmp_path / "library"
    rev_yaml = init_revision(
        library_dir=lib_dir,
        manufacturer="Acme",
        model="Overlap Switch",
        slug="acme-overlap-switch",
        rev_id="rev-a",
        label="Rev A",
        u_height=1,
    )
    (rev_yaml.parent / "assets" / "front.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 482.6 44.45"></svg>\n',
        encoding="utf-8",
    )

    # 1. Coincident centers (< 1.0 mm) -> error
    data = yaml.safe_load(rev_yaml.read_text(encoding="utf-8"))
    data["variants"] = {"front": {"default": {"svg": "assets/front.svg"}}}
    data["ports"] = [
        {
            "port_id": "p1",
            "face": "front",
            "physical_connector": "rj45",
            "dx_mm": 100.0,
            "dy_mm": 22.0,
        },
        {
            "port_id": "p2",
            "face": "front",
            "physical_connector": "rj45",
            "dx_mm": 100.4,
            "dy_mm": 22.0,
        },
    ]
    rev_yaml.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    report = validate_library(lib_dir, strict=True)
    assert not report.ok
    assert any(i.severity == "error" and i.code == "port_overlap" for i in report.issues)

    # 2. Bounding-box overlap (> 0.05 mm) & out-of-bounds (> 0.5 mm) -> warning (non-fatal)
    # Two C14 inlets (27.0 x 19.8 mm) at dx=22 mm overlap horizontally at rotation_deg=0
    data["ports"] = [
        {
            "port_id": "psu-1",
            "face": "rear",
            "physical_connector": "c14",
            "dx_mm": 100.0,
            "dy_mm": 22.0,
        },
        {
            "port_id": "psu-2",
            "face": "rear",
            "physical_connector": "c14",
            "dx_mm": 122.0,
            "dy_mm": 22.0,
        },
        {
            "port_id": "edge",
            "face": "rear",
            "physical_connector": "rj45",
            "dx_mm": 16.0,
            "dy_mm": 22.0,
        },
    ]
    rev_yaml.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    report_warn = validate_library(lib_dir, strict=True)
    assert report_warn.ok
    assert any(i.severity == "warning" and i.code == "port_overlap" for i in report_warn.issues)
    assert any(
        i.severity == "warning" and i.code == "port_out_of_bounds" for i in report_warn.issues
    )

    # 3. Rotating both C14 inlets to 90 deg (19.8 x 27.0 mm) clears the 22 mm horizontal spacing!
    data["ports"] = [
        {
            "port_id": "psu-1",
            "face": "rear",
            "physical_connector": "c14",
            "dx_mm": 100.0,
            "dy_mm": 22.0,
            "rotation_deg": 90,
        },
        {
            "port_id": "psu-2",
            "face": "rear",
            "physical_connector": "c14",
            "dx_mm": 122.0,
            "dy_mm": 22.0,
            "rotation_deg": 90,
        },
    ]
    rev_yaml.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    report_clean = validate_library(lib_dir, strict=True)
    assert report_clean.ok
    assert not report_clean.issues

    # 4. >128 ports emits non-blocking warning (up to 512 allowed)
    data["u_height"] = 4
    data["ports"] = [
        {
            "port_id": f"sdi-{i + 1}",
            "face": "rear",
            "physical_connector": "micro-bnc",
            "dx_mm": 30.0 + (i % 34) * 12.0,
            "dy_mm": 20.0 + (i // 34) * 20.0,
        }
        for i in range(130)
    ]
    rev_yaml.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    report_many = validate_library(lib_dir, strict=True)
    assert report_many.ok
    assert any(
        i.severity == "warning" and i.code == "port_count_exceeds_rack_design_limit"
        for i in report_many.issues
    )
