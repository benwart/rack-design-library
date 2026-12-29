"""Tests for sanitized SVG faceplate generation and resvg_py rasterization."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from rack_design_library.logic.extraction import build_drive_bay_array, stamp_port_grid
from rack_design_library.logic.faceplate_svg import (
    rasterize_svg_to_png,
    render_device_depth_svg,
    render_faceplate_svg,
    render_rack_profile_svg,
    sanitize_svg,
)
from rack_design_library.logic.imaging import target_dimensions_px
from rack_design_library.models import (
    CLEAR_OPENING_MM,
    PANEL_WIDTH_MM,
    U_HEIGHT_MM,
    DeviceDefinition,
    DeviceMountKitSpec,
    DeviceRevision,
    ModuleBaySpec,
    PcieSlotSpec,
    PortSpec,
    RackShelfSpec,
)


def _sample_device_and_revision() -> tuple[DeviceDefinition, DeviceRevision]:
    device = DeviceDefinition(
        manufacturer="Dell",
        manufacturer_slug="dell",
        model='PowerEdge R740xd <Test & "Safe">',
        slug="dell-poweredge-r740xd",
        default_revision="rev-a-12lff",
    )
    front_bays = build_drive_bay_array(
        array_id="front-lff",
        form_factor="3.5",
        rows=3,
        cols=4,
        u_height=2,
        face="front",
        media="sas",
        populated=True,
    )
    rear_ports = stamp_port_grid(
        rows=1,
        cols=4,
        start_x_mm=150.0,
        start_y_mm=60.0,
        pitch_x_mm=18.0,
        pitch_y_mm=0.0,
        u_height=2,
        face="rear",
        physical_connector="rj45",
        name_pattern="nic-{index}",
    ) + [
        PortSpec(
            port_id="psu-1",
            face="rear",
            physical_connector="c14",
            category="power",
            role="power",
            dx_mm=60.0,
            dy_mm=44.0,
        ),
        PortSpec(
            port_id="psu-2",
            face="rear",
            physical_connector="c14",
            category="power",
            role="power",
            dx_mm=420.0,
            dy_mm=44.0,
        ),
    ]
    revision = DeviceRevision(
        rev_id="rev-a-12lff",
        label='Rev A — 12x3.5" LFF',
        u_height=2,
        ports=rear_ports,
        drive_bay_arrays=[front_bays],
    )
    return device, revision


@pytest.mark.parametrize("face", ["front", "rear"])
@pytest.mark.parametrize("variant", ["default", "with-cover", "without-cover"])
def test_render_faceplate_svg_all_faces_and_variants(face: str, variant: str) -> None:
    device, revision = _sample_device_and_revision()
    svg = render_faceplate_svg(device, revision, face=face, variant=variant)  # type: ignore[arg-type]
    assert svg.startswith("<svg ")
    assert f'viewBox="0 0 {PANEL_WIDTH_MM} {2 * U_HEIGHT_MM:.2f}"' in svg
    # XML escaping of < & "
    assert "<Test" not in svg
    # Must pass sanitizer cleanly
    sanitized = sanitize_svg(svg)
    assert sanitized.startswith("<svg ")
    # Outer canvas stays transparent (no opaque full-panel backdrop rect covering clearance gaps)
    assert f'width="{PANEL_WIDTH_MM:.2f}" height="{2 * U_HEIGHT_MM:.2f}"' not in sanitized


def test_with_cover_differs_from_without_cover() -> None:
    device, revision = _sample_device_and_revision()
    with_cover = render_faceplate_svg(device, revision, face="front", variant="with-cover")
    without_cover = render_faceplate_svg(device, revision, face="front", variant="without-cover")
    assert with_cover != without_cover
    assert "bezel-cover" in with_cover
    assert "drive-bay-array" in without_cover


@pytest.mark.parametrize(
    "malicious_svg",
    [
        '<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
        (
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<rect width="10" height="10" onload="alert(1)"/></svg>'
        ),
        '<svg xmlns="http://www.w3.org/2000/svg"><foreignObject><div>hi</div></foreignObject></svg>',
        '<svg xmlns="http://www.w3.org/2000/svg"><use href="#x"/></svg>',
        (
            '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">'
            '<rect xlink:href="javascript:alert(1)"/></svg>'
        ),
        '<svg xmlns="http://www.w3.org/2000/svg"><rect fill="javascript:alert(1)"/></svg>',
        (
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<rect fill="data:text/html;base64,PHNjcmlwdD4="/></svg>'
        ),
        (
            '<svg xmlns="http://www.w3.org/2000/svg">'
            "<style>body{background:url(https://evil.test)}</style></svg>"
        ),
        (
            '<!DOCTYPE svg [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
            '<svg xmlns="http://www.w3.org/2000/svg"/>'
        ),
        (
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'style="position:fixed;inset:0;'
            'background:\\75 rl(\\68 ttps\\3a \\2f \\2f evil.example/x)">'
            '<rect width="10" height="10"/></svg>'
        ),
        (
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<rect width="10" height="10" style="fill:red"/></svg>'
        ),
        (
            '<svg xmlns="http://www.w3.org/2000/svg" xml:base="https://evil.example/">'
            '<rect width="10" height="10"/></svg>'
        ),
        (
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<rect width="10" height="10" fill="\\75 rl(https://evil.example/x)"/></svg>'
        ),
        (
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<rect width="10" height="10" clip-path="url(#a\\29 )"/></svg>'
        ),
    ],
)
def test_sanitize_svg_rejects_unsafe_constructs(malicious_svg: str) -> None:
    with pytest.raises(ValueError):
        sanitize_svg(malicious_svg)


def test_render_subwidth_pcie_module_bays_and_rack_shelf_svgs() -> None:
    device = DeviceDefinition(
        manufacturer="Generic",
        manufacturer_slug="generic",
        model="Archetype Unit",
        slug="generic-archetype",
        default_revision="rev-a",
    )

    sub_rev = DeviceRevision(
        rev_id="rev-a",
        label="Sub-width Switch",
        u_height=1,
        width_mm=200.0,
        mount_kit=DeviceMountKitSpec(style="extended-ear", spans_full_width=True, ear_side="both"),
        pcie_slots=[
            PcieSlotSpec(
                id="slot-1",
                height="low-profile",
                orientation="horizontal",
                dx_mm=120.0,
                dy_mm=22.0,
            )
        ],
    )
    sub_front = render_faceplate_svg(device, sub_rev, face="front")
    assert 'id="subwidth-chassis"' in sub_front
    assert sanitize_svg(sub_front).startswith("<svg ")

    sub_rear = render_faceplate_svg(device, sub_rev, face="rear")
    assert 'id="rear-pcie-slots"' in sub_rear
    assert 'id="pcie-slot-slot-1"' in sub_rear
    assert sanitize_svg(sub_rear).startswith("<svg ")

    mod_rev = DeviceRevision(
        rev_id="rev-a",
        label="Carrier Tray",
        u_height=1,
        module_bays=[
            ModuleBaySpec(id="bay-1", width_mm=108.0, face="front"),
            ModuleBaySpec(id="bay-2", width_mm=108.0, face="front"),
        ],
    )
    mod_svg = render_faceplate_svg(device, mod_rev, face="front")
    assert 'id="front-module-bays"' in mod_svg
    assert 'id="module-bay-bay-1"' in mod_svg
    assert sanitize_svg(mod_svg).startswith("<svg ")

    shelf_rev = DeviceRevision(
        rev_id="rev-a",
        label="Cantilever Shelf",
        u_height=1,
        shelf=RackShelfSpec(
            mount_style="cantilever",
            support_direction="below",
            deck_thickness_mm=3.0,
            usable_width_mm=440.0,
            max_load_kg=20.0,
        ),
    )
    shelf_svg = render_faceplate_svg(device, shelf_rev, face="front")
    assert 'id="rack-shelf"' in shelf_svg
    assert "max 20 kg" in shelf_svg
    assert sanitize_svg(shelf_svg).startswith("<svg ")


def test_extended_ear_right_mount_flush_left_and_mirrored_rear() -> None:
    import xml.etree.ElementTree as ET

    from rack_design_library.commands._helpers import load_device_and_revision
    from rack_design_library.models import EAR_WIDTH_MM

    repo_root = Path(__file__).resolve().parent.parent
    rev_path = (
        repo_root
        / "library"
        / "ubiquiti"
        / "ubiquiti-usw-pro-max-16"
        / "revisions"
        / "rev-a"
        / "revision.yaml"
    )
    device, revision = load_device_and_revision(rev_path)

    assert revision.mount_kit is not None
    assert revision.mount_kit.style == "extended-ear"
    assert revision.mount_kit.spans_full_width is True
    assert revision.mount_kit.ear_side == "right"

    front_svg = render_faceplate_svg(device, revision, face="front")
    rear_svg = render_faceplate_svg(device, revision, face="rear")
    assert sanitize_svg(front_svg).startswith("<svg ")
    assert sanitize_svg(rear_svg).startswith("<svg ")

    ns = {"svg": "http://www.w3.org/2000/svg"}
    front_root = ET.fromstring(front_svg)
    front_body = front_root.find(".//svg:rect[@id='subwidth-chassis-body']", ns)
    front_ear = front_root.find(".//svg:rect[@id='extended-ear-faceplate']", ns)
    assert front_body is not None and front_ear is not None
    # Switch chassis flush left, flat extended ear faceplate on the right (not centered)
    assert float(front_body.attrib["x"]) == pytest.approx(EAR_WIDTH_MM, abs=0.05)
    assert float(front_ear.attrib["x"]) == pytest.approx(EAR_WIDTH_MM + 325.1, abs=0.05)
    assert float(front_ear.attrib["width"]) == pytest.approx(CLEAR_OPENING_MM - 325.1, abs=0.05)

    # All front ports stay inside the flush-left switch chassis bounds
    for port in revision.ports:
        if port.face == "front":
            assert EAR_WIDTH_MM < port.dx_mm < EAR_WIDTH_MM + 325.1

    rear_root = ET.fromstring(rear_svg)
    rear_body = rear_root.find(".//svg:rect[@id='subwidth-chassis-body']", ns)
    rear_cavity = rear_root.find(".//svg:g[@id='extended-ear-cavity']", ns)
    assert rear_body is not None and rear_cavity is not None
    # Mirrored on rear: hollow extended ear cavity on the left, switch chassis flush right
    cavity_rect = rear_cavity.find("svg:rect", ns)
    assert cavity_rect is not None
    assert float(cavity_rect.attrib["x"]) == pytest.approx(EAR_WIDTH_MM, abs=0.05)
    assert float(cavity_rect.attrib["width"]) == pytest.approx(CLEAR_OPENING_MM - 325.1, abs=0.05)
    rear_chassis_left = EAR_WIDTH_MM + CLEAR_OPENING_MM - 325.1
    assert float(rear_body.attrib["x"]) == pytest.approx(rear_chassis_left, abs=0.05)

    # Rear power port stays inside the flush-right rear switch chassis bounds
    for port in revision.ports:
        if port.face == "rear":
            assert rear_chassis_left < port.dx_mm < EAR_WIDTH_MM + CLEAR_OPENING_MM


def test_all_committed_library_svgs_pass_strict_sanitizer() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    svg_files = sorted((repo_root / "library").rglob("*.svg"))
    assert len(svg_files) >= 18
    for svg_path in svg_files:
        cleaned = sanitize_svg(svg_path.read_text(encoding="utf-8"))
        assert cleaned.startswith("<svg ")


def test_sanitize_svg_allows_safe_svg_with_clip_path() -> None:
    safe = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50">'
        "<title>Safe &amp; Clean</title>"
        '<defs><clipPath id="clip-1"><rect x="0" y="0" width="100" height="50"/></clipPath></defs>'
        '<g clip-path="url(#clip-1)"><rect x="2" y="2" width="96" height="46" fill="#1e293b"/></g>'
        "</svg>"
    )
    cleaned = sanitize_svg(safe)
    assert "<title>Safe &amp; Clean</title>" in cleaned
    assert 'clip-path="url(#clip-1)"' in cleaned


def test_rasterize_svg_to_png_clear_opening_and_panel(tmp_path: Path) -> None:
    device, revision = _sample_device_and_revision()
    svg = render_faceplate_svg(device, revision, face="front", variant="default")
    svg_path = tmp_path / "front.svg"
    svg_path.write_text(svg, encoding="utf-8")

    clear_png = tmp_path / "front-clear.png"
    rasterize_svg_to_png(svg_path, clear_png, u_height=2, crop_frame="clear-opening", px_per_mm=4.0)
    assert clear_png.exists() and clear_png.stat().st_size > 0
    with Image.open(clear_png) as img:
        assert img.format == "PNG"
        assert img.size == (
            round(CLEAR_OPENING_MM * 4.0),
            round((2 * U_HEIGHT_MM - 4.0) * 4.0),
        )

    panel_png = tmp_path / "front-panel.png"
    rasterize_svg_to_png(svg_path, panel_png, u_height=2, crop_frame="panel", px_per_mm=2.0)
    with Image.open(panel_png) as img:
        assert img.size == target_dimensions_px(2, "panel", 2.0)


def test_dual_face_module_bay_and_side_profile_svgs() -> None:
    from rack_design_library.models import (
        EnclosureFanSpec,
        EnclosurePanelSpec,
        ModuleBaySpec,
        RackEnclosureSpec,
        RackModelSpec,
    )

    device, revision = _sample_device_and_revision()
    dual_rev = revision.model_copy(
        update={
            "depth_mm": 450.0,
            "is_full_depth": False,
            "module_bays": [ModuleBaySpec(id="dual-bay-1", width_mm=108.0, face="both")],
        }
    )
    front_svg = render_faceplate_svg(device, dual_rev, face="front")
    rear_svg = render_faceplate_svg(device, dual_rev, face="rear")
    assert 'id="module-bay-dual-bay-1"' in front_svg
    assert 'id="module-bay-dual-bay-1"' in rear_svg

    depth_svg = render_device_depth_svg(device, dual_rev)
    assert sanitize_svg(depth_svg).startswith("<svg ")
    assert 'class="rdl-depth-svg"' in depth_svg
    assert "450 mm (17.7 in)" in depth_svg

    rack = RackModelSpec(
        slug="test-12u-cab",
        manufacturer="Acme",
        name="Acme 12U Cabinet",
        u_height=12,
        width_mm=600,
        depth_mm=900.0,
        usable_depth_mm=780.0,
        enclosure=RackEnclosureSpec(
            front_door=EnclosurePanelSpec(material="glass", opacity=0.35, lockable=True),
            rear_door=EnclosurePanelSpec(material="mesh", lockable=True),
            left_panel=EnclosurePanelSpec(material="solid"),
            right_panel=EnclosurePanelSpec(material="solid"),
            top_panel=EnclosurePanelSpec(
                material="perforated",
                fans=EnclosureFanSpec(count=2, diameter_mm=120.0, airflow="exhaust"),
            ),
        ),
    )
    rack_svg = render_rack_profile_svg(rack)
    assert sanitize_svg(rack_svg).startswith("<svg ")
    assert 'class="rdl-rack-profile-svg"' in rack_svg
    assert "900 mm (35.4 in)" in rack_svg
    assert "780 mm usable" in rack_svg


def test_v1_10_connector_and_psu_bay_svg_glyphs() -> None:
    from rack_design_library.models import ModuleBaySpec

    device = DeviceDefinition(
        manufacturer="Test",
        manufacturer_slug="test",
        model="v1.10 Switch",
        slug="test-v1-10-switch",
        default_revision="rev-a",
    )
    rev = DeviceRevision(
        schema_version="1.1.0",
        rev_id="rev-a",
        label="Rev A",
        u_height=1,
        module_bays=[
            ModuleBaySpec(
                id="psu-1",
                width_mm=80.0,
                face="rear",
                bay_kind="psu",
                hot_swappable=True,
                dx_mm=10.0,
            )
        ],
        ports=[
            PortSpec(
                port_id="p-sfp28", face="front", physical_connector="sfp28", dx_mm=40.0, dy_mm=22.0
            ),
            PortSpec(
                port_id="p-qsfp-dd",
                face="front",
                physical_connector="qsfp-dd",
                dx_mm=70.0,
                dy_mm=22.0,
            ),
            PortSpec(
                port_id="p-sma", face="front", physical_connector="sma", dx_mm=100.0, dy_mm=22.0
            ),
            PortSpec(
                port_id="p-bnc", face="front", physical_connector="bnc", dx_mm=120.0, dy_mm=22.0
            ),
            PortSpec(
                port_id="p-db9", face="front", physical_connector="db9", dx_mm=150.0, dy_mm=22.0
            ),
            PortSpec(
                port_id="p-rps",
                face="rear",
                physical_connector="usp-rps",
                role="power",
                dx_mm=200.0,
                dy_mm=22.0,
            ),
            PortSpec(
                port_id="p-barrel",
                face="rear",
                physical_connector="dc-barrel",
                role="power",
                dx_mm=240.0,
                dy_mm=22.0,
            ),
            PortSpec(
                port_id="p-term",
                face="rear",
                physical_connector="dc-terminal",
                role="power",
                dx_mm=280.0,
                dy_mm=22.0,
            ),
        ],
    )
    front_svg = render_faceplate_svg(device, rev, face="front")
    rear_svg = render_faceplate_svg(device, rev, face="rear")
    assert sanitize_svg(front_svg).startswith("<svg ")
    assert sanitize_svg(rear_svg).startswith("<svg ")
    for pid in ("p-sfp28", "p-qsfp-dd", "p-sma", "p-bnc", "p-db9"):
        assert f'id="port-{pid}"' in front_svg
    assert "<polygon " in front_svg
    for pid in ("p-rps", "p-barrel", "p-term"):
        assert f'id="port-{pid}"' in rear_svg
    assert 'id="module-bay-psu-1"' in rear_svg
    assert 'stroke="#f59e0b"' in rear_svg


def test_v1_11_component_faceplate_svg_renderers_and_png_rasterization(tmp_path: Path) -> None:
    from PIL import Image

    from rack_design_library.logic.faceplate_svg import (
        card_bracket_dimensions_mm,
        module_dimensions_mm,
        rasterize_component_svg_to_png,
        render_add_in_card_svg,
        render_module_svg,
        render_shelf_item_svg,
    )
    from rack_design_library.logic.library import load_catalog

    repo_root = Path(__file__).resolve().parent.parent
    catalog = load_catalog(repo_root / "library")

    ur_mod = next(m for m in catalog.modules if m.slug == "ubiquiti-ur")
    ur_front = render_module_svg(ur_mod, face="front")
    ur_rear = render_module_svg(ur_mod, face="rear")
    assert sanitize_svg(ur_front).startswith("<svg ")
    assert sanitize_svg(ur_rear).startswith("<svg ")
    assert 'id="ur-touchscreen"' in ur_front
    assert 'id="port-eth0"' in ur_rear
    assert 'id="port-hdmi-in"' in ur_rear
    assert 'id="port-pwr-usb-c"' in ur_rear

    svg_file = tmp_path / "ur-front.svg"
    svg_file.write_text(ur_front, encoding="utf-8")
    png_file = tmp_path / "ur-front.png"
    w_mm, h_mm = module_dimensions_mm(ur_mod)
    rasterize_component_svg_to_png(svg_file, png_file, width_mm=w_mm, height_mm=h_mm, px_per_mm=6.0)
    assert png_file.is_file()
    with Image.open(png_file) as img:
        assert img.width == round(w_mm * 6.0)
        assert img.height == round(h_mm * 6.0)

    for item in catalog.shelf_items:
        assert sanitize_svg(render_shelf_item_svg(item, face="front")).startswith("<svg ")
        assert sanitize_svg(render_shelf_item_svg(item, face="rear")).startswith("<svg ")

    for card in catalog.cards:
        cw, ch = card_bracket_dimensions_mm(card)
        if card.form_factor == "m.2":
            assert (cw, ch) == (80.0, 22.0)
        elif card.form_factor == "mini-pcie":
            assert (cw, ch) == (50.8, 30.0)
        else:
            assert cw in (80.0, 120.0)
            assert card.slot_width is not None
            assert ch == 18.0 * card.slot_width
        assert sanitize_svg(render_add_in_card_svg(card, face="front")).startswith("<svg ")
        assert sanitize_svg(render_add_in_card_svg(card, face="rear")).startswith("<svg ")


def test_mini_pcie_card_dimensions_and_svg_rendering() -> None:
    from rack_design_library.logic.faceplate_svg import (
        card_bracket_dimensions_mm,
        render_add_in_card_svg,
    )
    from rack_design_library.models import (
        MINI_PCIE_LENGTH_MM,
        MINI_PCIE_WIDTH_MM,
        AddInCardSpec,
    )

    card = AddInCardSpec(
        slug="test-mini-pcie-card",
        name="Test Mini PCIe Card",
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
                dx_mm=10.0,
                dy_mm=20.0,
            ),
            PortSpec(
                port_id="hdmi-in",
                face="front",
                physical_connector="hdmi",
                category="video",
                dx_mm=12.0,
                dy_mm=8.0,
            ),
        ],
    )
    assert card_bracket_dimensions_mm(card) == (MINI_PCIE_LENGTH_MM, MINI_PCIE_WIDTH_MM)
    assert card_bracket_dimensions_mm(card) == (50.8, 30.0)

    front_svg = render_add_in_card_svg(card, face="front")
    rear_svg = render_add_in_card_svg(card, face="rear")
    assert 'viewBox="0 0 50.80 30.00"' in front_svg
    assert 'width="50.80mm"' in front_svg
    assert 'height="30.00mm"' in front_svg
    assert 'id="port-sdi-in"' in front_svg
    assert 'id="port-hdmi-in"' in front_svg
    assert sanitize_svg(front_svg).startswith("<svg ")
    assert sanitize_svg(rear_svg).startswith("<svg ")


def test_v1_12_zero_u_pdu_and_ac_connector_icons() -> None:
    from rack_design_library.logic.faceplate_svg import render_device_depth_svg

    device = DeviceDefinition(
        manufacturer="Ubiquiti",
        manufacturer_slug="ubiquiti",
        model="USP-PDU-HD",
        slug="ubiquiti-usp-pdu-hd",
        default_revision="rev-a",
    )
    revision = DeviceRevision(
        schema_version="1.1.0",
        rev_id="rev-a",
        label="Rev A",
        u_height=0,
        width_mm=55.0,
        height_mm=1485.0,
        depth_mm=56.0,
        ports=[
            PortSpec(
                port_id="ac-out-1",
                face="front",
                physical_connector="nema-5-20r",
                role="power",
                dx_mm=27.5,
                dy_mm=80.0,
            ),
            PortSpec(
                port_id="ac-c8",
                face="front",
                physical_connector="c8",
                role="power",
                dx_mm=27.5,
                dy_mm=200.0,
            ),
            PortSpec(
                port_id="ac-in",
                face="front",
                physical_connector="nema-l5-30p",
                role="power",
                dx_mm=27.5,
                dy_mm=1435.0,
            ),
        ],
    )
    front_svg = render_faceplate_svg(device, revision, face="front")
    assert sanitize_svg(front_svg).startswith("<svg ")
    assert 'viewBox="0 0 55.00 1485.00"' in front_svg
    assert 'id="zero-u-chassis"' in front_svg
    assert 'id="port-ac-out-1"' in front_svg
    assert 'id="port-ac-c8"' in front_svg
    assert 'id="port-ac-in"' in front_svg

    depth_svg = render_device_depth_svg(device, revision)
    assert sanitize_svg(depth_svg).startswith("<svg ")
    assert "0U" in depth_svg


def test_render_pro_av_connectors_faceplate_and_component_sanitized() -> None:
    from rack_design_library.logic.faceplate_svg import render_shelf_item_svg
    from rack_design_library.models import ShelfItemCatalogSpec

    pro_av_connectors = [
        "hdmi",
        "vga",
        "displayport",
        "smpte-311m",
        "opticalcon",
        "xlr-3",
        "xlr-4",
        "xlr-5",
        "trs",
        "trs-3-5",
        "ts",
        "rca",
        "speakon",
        "db25",
        "phoenix",
        "ethercon",
        "powercon-20a",
        "powercon-true1",
        "12g-sdi",
        "micro-bnc",
        "din-1-0-2-3",
    ]
    ports = [
        PortSpec(
            port_id=f"p-{idx}-{conn}",
            face="rear",
            physical_connector=conn,
            dx_mm=30.0 + (idx % 9) * 48.0,
            dy_mm=22.0 + (idx // 9) * 42.0,
        )
        for idx, conn in enumerate(pro_av_connectors)
    ]
    device = DeviceDefinition(
        manufacturer="Blackmagic",
        manufacturer_slug="blackmagic",
        model="ATEM Pro-AV Matrix",
        slug="blackmagic-atem-pro-av-matrix",
        default_revision="rev-a",
        tags=["video", "audio"],
    )
    revision = DeviceRevision(
        rev_id="rev-a",
        label="Rev A",
        u_height=3,
        ports=ports,
    )
    rear_svg = render_faceplate_svg(device, revision, face="rear", variant="default")
    sanitized = sanitize_svg(rear_svg)
    assert sanitized.startswith("<svg ")
    for port in ports:
        assert f'id="port-{port.port_id}"' in sanitized

    shelf_item = ShelfItemCatalogSpec(
        slug="test-pro-av-stagebox",
        manufacturer="Neutrik",
        name="Test Pro-AV Stagebox",
        width_mm=200.0,
        height_mm=44.0,
        ports=[
            PortSpec(
                port_id="xlr-1", face="front", physical_connector="xlr-3", dx_mm=25.0, dy_mm=22.0
            ),
            PortSpec(
                port_id="dmx-1", face="front", physical_connector="xlr-5", dx_mm=55.0, dy_mm=22.0
            ),
            PortSpec(
                port_id="spk-1", face="front", physical_connector="speakon", dx_mm=85.0, dy_mm=22.0
            ),
            PortSpec(
                port_id="opt-1",
                face="front",
                physical_connector="opticalcon",
                dx_mm=115.0,
                dy_mm=22.0,
            ),
            PortSpec(
                port_id="eth-1",
                face="front",
                physical_connector="ethercon",
                dx_mm=145.0,
                dy_mm=22.0,
            ),
            PortSpec(
                port_id="pwr-1",
                face="front",
                physical_connector="powercon-true1",
                dx_mm=175.0,
                dy_mm=22.0,
            ),
        ],
    )
    comp_svg = render_shelf_item_svg(shelf_item, face="front")
    sanitized_comp = sanitize_svg(comp_svg)
    assert sanitized_comp.startswith("<svg ")
    for port in shelf_item.ports:
        assert f'id="port-{port.port_id}"' in sanitized_comp


def test_port_standards_all_50_connectors_and_effective_dimensions() -> None:
    from typing import get_args

    from rack_design_library.logic.port_standards import (
        PORT_STANDARDS_SCHEMA_VERSION,
        get_port_effective_dimensions,
        get_port_standard,
        load_port_standards,
    )
    from rack_design_library.models import RackDesignPortConnector

    assert PORT_STANDARDS_SCHEMA_VERSION == "2.2.0"
    standards = load_port_standards()
    expected_connectors = set(get_args(RackDesignPortConnector))
    assert len(expected_connectors) == 50
    assert set(standards.keys()) == expected_connectors

    # Rotation by 90 / 270 swaps width/height and min_pitch_x/min_pitch_y
    c14 = get_port_standard("c14")
    assert c14.width_mm == 27.0
    assert c14.height_mm == 19.8
    d0 = get_port_effective_dimensions("c14", 0)
    d90 = get_port_effective_dimensions("c14", 90)
    d180 = get_port_effective_dimensions("c14", 180)
    d270 = get_port_effective_dimensions("c14", 270)
    assert (d0.width_mm, d0.height_mm) == (27.0, 19.8)
    assert (d180.width_mm, d180.height_mm) == (27.0, 19.8)
    assert (d90.width_mm, d90.height_mm) == (19.8, 27.0)
    assert (d270.width_mm, d270.height_mm) == (19.8, 27.0)
    assert (d90.min_pitch_x_mm, d90.min_pitch_y_mm) == (c14.min_pitch_y_mm, c14.min_pitch_x_mm)

    # Alias downcasting works (e.g. iec-60320-c14 -> c14)
    assert get_port_standard("iec-60320-c14").connector == "c14"


def test_draw_standard_port_all_50_connectors_sanitized_and_rotated() -> None:
    import xml.etree.ElementTree as ET
    from typing import get_args

    from rack_design_library.logic.faceplate_svg import SVG_NS, draw_standard_port
    from rack_design_library.models import RackDesignPortConnector

    root = ET.Element(
        f"{{{SVG_NS}}}svg",
        {"viewBox": "0 0 1000 500", "width": "1000mm", "height": "500mm"},
    )
    all_connectors = sorted(get_args(RackDesignPortConnector))
    for idx, conn in enumerate(all_connectors):
        col = idx % 10
        row = idx // 10
        cx = 50.0 + col * 90.0
        cy = 50.0 + row * 90.0
        rot = (idx % 4) * 90
        draw_standard_port(
            root,
            conn,
            cx,
            cy,
            rotation_deg=rot,
            port_id=f"port-{conn}",
        )

    ET.register_namespace("", SVG_NS)
    raw = ET.tostring(root, encoding="unicode")
    sanitized = sanitize_svg(raw)
    assert sanitized.startswith("<svg ")
    assert "data-gender=" in sanitized
    assert "data-" not in sanitized.replace('data-gender="male"', "").replace(
        'data-gender="female"', ""
    )
    assert "var(--" not in sanitized
    for idx, conn in enumerate(all_connectors):
        assert f'id="port-{conn}"' in sanitized
        rot = (idx % 4) * 90
        if rot != 0:
            col = idx % 10
            row = idx // 10
            cx = 50 + col * 90
            cy = 50 + row * 90
            assert f'transform="rotate({rot} {cx} {cy})"' in sanitized


def test_rerender_ports_layer_preserves_custom_artwork(tmp_path: Path) -> None:
    from rack_design_library.logic.faceplate_svg import rerender_ports_layer

    svg_path = tmp_path / "front.svg"
    svg_path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" '
        'viewBox="0 0 482.6 44.45" width="482.6mm" height="44.45mm">'
        '<g id="chassis-frame">'
        '<rect x="0" y="0" width="15.875" height="44.45" fill="#334155"/>'
        "</g>"
        '<g id="front-details">'
        '<g id="bmd-front-industrial">'
        '<rect id="lcd-panel" x="40" y="5" width="60" height="34" fill="#000000"/>'
        "</g>"
        '<g id="front-ports">'
        '<g id="port-stale"><rect x="100" y="10" width="5" height="5" fill="#ff0000"/></g>'
        "</g>"
        "</g></svg>",
        encoding="utf-8",
    )
    revision = DeviceRevision(
        schema_version="2.0.0",
        rev_id="rev-a",
        label="Rev A",
        u_height=1,
        ports=[
            PortSpec(
                port_id="sdi-1",
                face="front",
                physical_connector="bnc",
                dx_mm=200.0,
                dy_mm=22.0,
            ),
            PortSpec(
                port_id="psu-1",
                face="rear",
                physical_connector="c14",
                dx_mm=400.0,
                dy_mm=22.0,
                rotation_deg=90,
            ),
        ],
    )

    updated = rerender_ports_layer(svg_path, revision, "front")
    assert sanitize_svg(updated).startswith("<svg ")
    # Custom industrial artwork preserved
    assert 'id="bmd-front-industrial"' in updated
    assert 'id="lcd-panel"' in updated
    # Stale port removed and new front port rendered (rear port excluded)
    assert 'id="port-stale"' not in updated
    assert 'id="port-sdi-1"' in updated
    assert 'id="port-psu-1"' not in updated
    # File updated on disk
    assert svg_path.read_text(encoding="utf-8").strip() == updated.strip()
