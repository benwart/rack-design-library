"""End-to-end tests for all recursive async CLI commands."""

from __future__ import annotations

import json
from pathlib import Path

import anyio
import pytest
from PIL import Image, ImageDraw

from rack_design_library.cli import create_app, run_async

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_LIBRARY = REPO_ROOT / "library"


def _run_cli(tokens: list[str]) -> None:
    cli = create_app()
    anyio.run(lambda: run_async(tokens, app=cli, result_action="return_value"))


def test_cli_discovers_all_expected_command_groups() -> None:
    cli = create_app()
    for group in ("library", "image", "faceplate", "export", "docs"):
        assert group in cli

    assert "list" in cli["library"]
    assert "validate" in cli["library"]
    assert "upgrade" in cli["library"]
    assert "import-netbox" in cli["library"]
    assert "init-revision" in cli["library"]
    assert "rectify" in cli["image"]
    assert "auto-quad" in cli["image"]
    assert "overlay-check" in cli["image"]
    assert "render-svg" in cli["faceplate"]
    assert "rasterize" in cli["faceplate"]
    assert "rack-design" in cli["export"]
    assert "build-pages" in cli["docs"]


def test_library_list_and_validate_on_sample_library(
    capsys: pytest.CaptureFixture[str],
) -> None:
    _run_cli(["library", "list", "--library-dir", str(SAMPLE_LIBRARY), "--json"])
    payload = json.loads(capsys.readouterr().out)
    slugs = [entry["slug"] for entry in payload]
    assert len(slugs) == 121
    assert slugs == sorted(slugs)
    for expected_slug in (
        "dell-poweredge-r640",
        "dell-poweredge-r740xd",
        "generic-1u-cantilever-shelf",
        "generic-1u-module-tray-4bay",
        "supermicro-ssg-6029p",
        "ubiquiti-usp-pdu-hd",
        "ubiquiti-usw-pro-24-poe",
        "ubiquiti-usw-pro-max-16",
        "ubiquiti-uacc-ur-rm",
        "ubiquiti-uacc-rack-panel-blank-1u",
        "ubiquiti-uacc-rack-panel-blank-2u",
        "ubiquiti-uacc-rack-panel-vented-1u",
        "ubiquiti-uacc-rack-panel-vented-2u",
        "ubiquiti-uacc-rack-panel-brush-1u",
        "ubiquiti-eav-fiber",
        "ubiquiti-ecs-core",
        "ubiquiti-usw-wan-rj45",
        "ubiquiti-ef-core",
        "ubiquiti-udm-pro",
        "ubiquiti-envr-core",
        "ubiquiti-unvr",
        "ubiquiti-unas-pro",
        "ubiquiti-usp-pdu-pro",
        "ubiquiti-ups-2u-us",
        "ubiquiti-usp-rps",
    ):
        assert expected_slug in slugs

    _run_cli(
        [
            "library",
            "list",
            "--library-dir",
            str(SAMPLE_LIBRARY),
            "--manufacturer",
            "dell",
        ]
    )
    out = capsys.readouterr().out
    assert "Dell PowerEdge R740xd" in out
    assert "v1.1.0" in out
    assert "Supermicro" not in out

    # Mixed-version sample library has rev-a on 1.0.0 and rev-b on 1.1.0
    ubiq = next(entry for entry in payload if entry["slug"] == "ubiquiti-usw-pro-24-poe")
    assert ubiq["revision_schema_versions"] == {"rev-a": "1.0.0", "rev-b": "1.1.0"}

    _run_cli(["library", "validate", "--library-dir", str(SAMPLE_LIBRARY), "--strict"])
    val_out = capsys.readouterr().out
    assert "Checked 121 device(s), 125 revision(s), 115 catalog item(s)," in val_out
    assert "[ERROR]" not in val_out


def test_library_validate_exits_nonzero_on_invalid_library(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist"
    with pytest.raises(SystemExit) as exc_info:
        _run_cli(["library", "validate", "--library-dir", str(missing)])
    assert exc_info.value.code == 1


def test_library_init_revision_and_import_netbox(tmp_path: Path) -> None:
    lib_dir = tmp_path / "library"
    _run_cli(
        [
            "library",
            "init-revision",
            "--library-dir",
            str(lib_dir),
            "--manufacturer",
            "Acme",
            "--model",
            "RackBox 100",
            "--slug",
            "acme-rackbox-100",
            "--rev-id",
            "rev-a",
            "--label",
            "Rev A",
            "--u-height",
            "1",
        ]
    )
    assert (lib_dir / "acme" / "acme-rackbox-100" / "device.yaml").is_file()
    assert (
        lib_dir / "acme" / "acme-rackbox-100" / "revisions" / "rev-a" / "revision.yaml"
    ).is_file()

    netbox_yaml = tmp_path / "netbox-switch.yaml"
    netbox_yaml.write_text(
        "manufacturer: Juniper\n"
        "model: EX2300-24T\n"
        "slug: juniper-ex2300-24t\n"
        "u_height: 1\n"
        "interfaces:\n"
        "  - name: ge-0/0/0\n"
        "    type: 1000base-t\n"
        "power-ports:\n"
        "  - name: PSU0\n"
        "    type: iec-60320-c14\n",
        encoding="utf-8",
    )
    _run_cli(
        [
            "library",
            "import-netbox",
            str(netbox_yaml),
            "--library-dir",
            str(lib_dir),
            "--rev-id",
            "rev-a",
        ]
    )
    assert (
        lib_dir / "juniper" / "juniper-ex2300-24t" / "revisions" / "rev-a" / "revision.yaml"
    ).is_file()


def test_image_auto_quad_rectify_and_overlay_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw_img = tmp_path / "raw.png"
    img = Image.new("RGB", (600, 200), (15, 23, 42))
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 30, 560, 170], fill=(100, 116, 139), outline=(255, 255, 255), width=3)
    img.save(raw_img)

    preview_path = tmp_path / "quad-preview.png"
    _run_cli(
        [
            "image",
            "auto-quad",
            str(raw_img),
            "--preview-output",
            str(preview_path),
            "--json",
        ]
    )
    quad_data = json.loads(capsys.readouterr().out)
    assert len(quad_data["corners"]) == 4
    assert preview_path.is_file()

    rectified_path = tmp_path / "rectified.png"
    _run_cli(
        [
            "image",
            "rectify",
            str(raw_img),
            "--output",
            str(rectified_path),
            "--quad",
            "40,30,560,30,560,170,40,170",
            "--u-height",
            "2",
            "--crop-frame",
            "panel",
            "--px-per-mm",
            "2.0",
        ]
    )
    assert rectified_path.is_file()
    with Image.open(rectified_path) as rect:
        assert rect.size == (round(482.6 * 2.0), round(2 * 44.45 * 2.0))

    rev_yaml = (
        SAMPLE_LIBRARY
        / "dell"
        / "dell-poweredge-r740xd"
        / "revisions"
        / "rev-a-12lff"
        / "revision.yaml"
    )
    overlay_path = tmp_path / "overlay.png"
    _run_cli(
        [
            "image",
            "overlay-check",
            "--revision-yaml",
            str(rev_yaml),
            "--image",
            str(rectified_path),
            "--face",
            "front",
            "--output",
            str(overlay_path),
        ]
    )
    assert overlay_path.is_file()


def test_faceplate_render_svg_rasterize_and_export_rack_design(tmp_path: Path) -> None:
    rev_yaml = (
        SAMPLE_LIBRARY
        / "dell"
        / "dell-poweredge-r740xd"
        / "revisions"
        / "rev-a-12lff"
        / "revision.yaml"
    )
    svg_out = tmp_path / "front-bezel.svg"
    _run_cli(
        [
            "faceplate",
            "render-svg",
            "--revision-yaml",
            str(rev_yaml),
            "--face",
            "front",
            "--variant",
            "with-cover",
            "--output",
            str(svg_out),
        ]
    )
    assert svg_out.is_file()
    assert "<svg" in svg_out.read_text(encoding="utf-8")

    png_out = tmp_path / "front-clear.png"
    _run_cli(
        [
            "faceplate",
            "rasterize",
            str(svg_out),
            "--output",
            str(png_out),
            "--u-height",
            "2",
            "--crop-frame",
            "clear-opening",
            "--px-per-mm",
            "2.0",
        ]
    )
    assert png_out.is_file()
    with Image.open(png_out) as raster:
        assert raster.size == (round(450.85 * 2.0), round((2 * 44.45 - 4.0) * 2.0))

    bundle_dir = tmp_path / "export-bundle"
    _run_cli(
        [
            "export",
            "rack-design",
            "--library-dir",
            str(SAMPLE_LIBRARY),
            "--out-dir",
            str(bundle_dir),
            "--px-per-mm",
            "2.0",
        ]
    )
    index = json.loads((bundle_dir / "index.json").read_text(encoding="utf-8"))
    assert len(index["devices"]) == 125
    assert index["catalog"]["drives"]["count"] == 3
    assert index["catalog"]["cards"]["count"] == 27
    assert index["catalog"]["modules"]["count"] == 43
    assert index["catalog"]["shelfItems"]["count"] == 30
    assert index["catalog"]["adapters"]["count"] == 3
    assert index["catalog"]["cables"]["count"] == 5
    assert index["catalog"]["zeroUPdus"]["count"] == 2

    shelf_items = json.loads(
        (bundle_dir / "catalog" / "shelf-items.json").read_text(encoding="utf-8")
    )
    usw_lite = next(item for item in shelf_items if item["slug"] == "ubiquiti-usw-lite-16-poe")
    assert usw_lite["widthMm"] == 191.7
    assert usw_lite["heightMm"] == 43.7
    assert usw_lite["depthMm"] == 185.0
    assert len(usw_lite["ports"]) == 16

    pro_max_payload = json.loads(
        (bundle_dir / "devices" / "ubiquiti-usw-pro-max-16--rev-a.json").read_text(encoding="utf-8")
    )
    assert pro_max_payload["metadata"]["widthMm"] == 325.1
    assert pro_max_payload["metadata"]["mountKit"]["slug"] == "uacc-pro-max-16-rm"
    assert pro_max_payload["metadata"]["mountKit"]["style"] == "extended-ear"
    assert pro_max_payload["metadata"]["mountKit"]["earSide"] == "right"

    dell_payload = json.loads(
        (bundle_dir / "devices" / "dell-poweredge-r740xd--rev-a-12lff.json").read_text(
            encoding="utf-8"
        )
    )
    front_href = dell_payload["placementDefaults"]["imageHref"]
    assert front_href.endswith(".png")
    assert not front_href.startswith("/")
    assert ".." not in front_href
    assert (bundle_dir / front_href).is_file()


def test_docs_build_pages_command(tmp_path: Path) -> None:
    docs_out = tmp_path / "docs"
    _run_cli(
        [
            "docs",
            "build-pages",
            "--library-dir",
            str(SAMPLE_LIBRARY),
            "--docs-dir",
            str(docs_out),
        ]
    )
    assert (docs_out / "index.md").is_file()
    assert (docs_out / "devices" / "index.md").is_file()
    assert (docs_out / "devices" / "device-index.json").is_file()
    assert (docs_out / "devices" / "catalog-index.json").is_file()
    assert not (docs_out / "catalog").exists()
    assert (docs_out / "devices" / "dell" / "dell-poweredge-r740xd.md").is_file()
    assert (docs_out / "devices" / "components" / "modules" / "ubiquiti-ur.md").is_file()


def test_library_upgrade_cli_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    import yaml

    lib_dir = tmp_path / "library"
    _run_cli(
        [
            "library",
            "init-revision",
            "--library-dir",
            str(lib_dir),
            "--manufacturer",
            "Acme",
            "--model",
            "UpgradeBox",
            "--slug",
            "acme-upgradebox",
            "--rev-id",
            "rev-a",
            "--label",
            "Rev A",
            "--u-height",
            "1",
        ]
    )
    rev_yaml = lib_dir / "acme" / "acme-upgradebox" / "revisions" / "rev-a" / "revision.yaml"
    data = yaml.safe_load(rev_yaml.read_text(encoding="utf-8"))
    data["schema_version"] = "1.0.0"
    rev_yaml.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    _run_cli(["library", "upgrade", "--to", "1.1.0", "--path", str(rev_yaml), "--dry-run"])
    dry_out = capsys.readouterr().out
    assert "[DRY-RUN]" in dry_out
    assert "1.0.0 -> 1.1.0" in dry_out
    assert yaml.safe_load(rev_yaml.read_text(encoding="utf-8"))["schema_version"] == "1.0.0"

    _run_cli(["library", "upgrade", "--to", "1.1.0", "--path", str(rev_yaml)])
    apply_out = capsys.readouterr().out
    assert "1 upgraded" in apply_out
    assert yaml.safe_load(rev_yaml.read_text(encoding="utf-8"))["schema_version"] == "1.1.0"
