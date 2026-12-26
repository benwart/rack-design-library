# Standards & Architecture

`rack-design-library` combines community rack-hardware metadata standards with exact EIA-310-D mechanical geometry and a strict clean-room visual asset boundary.

## Hardware Metadata Standards

| Standard / Ecosystem | Role in `rack-design-library` |
|---|---|
| **NetBox `devicetype-library`** | Primary upstream metadata importer (`rack-lib library import-netbox`) covering interfaces, power ports, console ports, airflow, U-height, and weights. |
| **DMTF Redfish / Swordfish** | Hardware revision & SKU taxonomy (`rev_id`, `part_numbers`, `release_year`, drive-bay `form_factor` and `media` types). |
| **EIA-310-D / IEC 60297-3-100** | Authoritative 19-inch mechanical coordinate system matching `rack-design`. |
| **OpenRack (OCP OU)** | Out of scope for v1 (21-inch / 48 mm OU). |
| **VisioCafe `.vssx` / Vendor Rasters** | Restrictive copyright — never ingested or redistributed. |

## EIA-310-D Coordinate System

All port coordinates and drive-bay bounding boxes in `revision.yaml` are stored in the full 19-inch **panel frame** in millimeters:

| Constant | Value (mm) | Meaning |
|---|---|---|
| `U_HEIGHT_MM` | `44.45` | `1.750 in` per rack unit (1U) |
| `PANEL_WIDTH_MM` | `482.6` | `19.000 in` full front panel width (ear-to-ear) |
| `MOUNTING_PITCH_MM` | `465.1` | `18.312 in` horizontal mounting-hole center pitch |
| `CLEAR_OPENING_MM` | `450.85` | `17.750 in` clear chassis width between vertical rails |
| `EAR_WIDTH_MM` | `15.875` | `(PANEL_WIDTH_MM - CLEAR_OPENING_MM) / 2` per mounting ear |
| `IMAGE_VERTICAL_INSET_MM` | `2.0` | Top & bottom inset used by `rack-design` `<image>` slots |

When exporting to `rack-design`, SVG faceplates are sanitized and auto-rasterized via `resvg-py` cropped to the `clear-opening` frame (`450.85 mm × (u_height * 44.45 - 4.0) mm` at `4.0 px/mm`), ensuring port overlays align cleanly with zero 15.875 mm ear drift.

## Copyright & Provenance Boundary

- Scraped eBay listing photos, manufacturer product photography, QuickSpecs figures, and VisioCafe stencils are **never** committed to `library/`.
- Reference photos live strictly in gitignored local scratch directories (`.cache/ingest/`).
- Committed visual assets are clean-room derived vector SVGs (`assets/*.svg`) or explicitly licensed user-owned / CC0 / synthetic reference rasters with `license` and `provenance` fields in `revision.yaml`.
- Every SVG passes a strict XML allowlist sanitizer (`svg`, `g`, `rect`, `circle`, `ellipse`, `line`, `polyline`, `polygon`, `path`, `text`, `title`, `defs`, `clipPath`) rejecting `<script>`, `<foreignObject>`, `<use>`, `<style>`, `on*` handlers, and external URIs.
