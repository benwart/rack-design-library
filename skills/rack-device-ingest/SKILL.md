---
name: rack-device-ingest
description: >-
  Deterministically ingest a 19-inch rack hardware device or revision from an eBay
  listing, vendor datasheet/QuickSpecs, or NetBox devicetype-library entry into
  rack-design-library with rectified local references, verified EIA-310 port/bay
  coordinates, and clean-room SVG faceplates.
---

# Rack Device Ingestion Skill (`rack-device-ingest`)

Use this skill when adding a new 19-inch rack device or hardware revision to `rack-design-library` from an eBay listing, manufacturer product page, QuickSpecs PDF, or local rack photo.

## Copyright & Provenance Rule (Mandatory)

- **Never commit** scraped eBay listing photos, manufacturer product photography, QuickSpecs figures, or VisioCafe stencils into `library/`.
- Store all downloaded reference photos and temporary check overlays strictly inside the gitignored scratch directory `.cache/ingest/<device-slug>/`.
- Commit only clean-room derived vector SVG faceplates (`assets/*.svg`), YAML metadata (`device.yaml`, `revision.yaml`), and optional user-owned/CC0/synthetic rasters with explicit `license` and `provenance` fields.

## EIA-310-D Mechanical Reference

All port and drive-bay coordinates in `revision.yaml` use the full 19-inch **panel frame** in millimeters:
- Width (`PANEL_WIDTH_MM`): `482.6 mm` (ears: `15.875 mm` each; clear opening: `450.85 mm`)
- Height: `u_height * 44.45 mm` (`1U = 44.45 mm`)
- Exported `rack-design` rasters crop to `clear-opening`: `450.85 mm × (u_height * 44.45 - 4.0) mm` at `4.0 px/mm`.

## 7-Step Deterministic Ingestion Pipeline

### Step 1: Research Specs & Record Sources
Gather authoritative hardware facts from:
1. Manufacturer technical guide / QuickSpecs PDF (U-height, depth mm, weight kg, airflow, drive-bay layout, PSU wattage, rear I/O).
2. NetBox `devicetype-library` YAML (if available) for canonical port names and connector types.
3. DMTF Redfish / vendor SKU tables for exact revision identifiers (`rev_id`, `part_numbers`, `release_year`).

Record public documentation URLs in `device.yaml` under `sources`. Save any reference photos from listings strictly to `.cache/ingest/<device-slug>/front-raw.jpg` and `rear-raw.jpg`.

### Step 2: Scaffold Device & Revision
If a NetBox YAML exists:
```bash
uv run rack-lib library import-netbox path/to/NetBox-Device.yaml --rev-id <rev-id>
```
Otherwise scaffold directly:
```bash
uv run rack-lib library init-revision \
  --manufacturer "<Manufacturer>" \
  --model "<Model>" \
  --slug "<device-slug>" \
  --rev-id "<rev-id>" \
  --label "<Revision Label>" \
  --u-height <U>
```
Verify combined export slug `<device-slug>--<rev-id>` is `<= 64` characters and matches `^[a-z0-9_-]{1,64}$`.

### Step 3: Rectify Local Reference Photo (Offline)
Identify the 4 clockwise corners `(TL, TR, BR, BL)` of the chassis face (or run `suggest_auto_quad` + `render_quad_preview` from `rack_design_library.logic.imaging` to inspect corners first), then rectify to exact EIA-310 dimensions:
```bash
uv run rack-lib image rectify .cache/ingest/<device-slug>/front-raw.jpg \
  --output .cache/ingest/<device-slug>/front-rectified.png \
  --quad "x1,y1,x2,y2,x3,y3,x4,y4" \
  --u-height <U> \
  --crop-frame panel \
  --px-per-mm 4.0
```
Use `--crop-frame clear-opening` when the 4 corners trace the inner chassis excluding mounting ears; port coordinates in `revision.yaml` remain in full panel mm (`[0, 482.6]`).

### Step 4: Author Exact Ports & Drive-Bay Arrays
Populate `ports` and `drive_bay_arrays` in `library/<manufacturer-slug>/<device-slug>/revisions/<rev-id>/revision.yaml`:
- Use `stamp_port_grid(...)` from `rack_design_library.logic.extraction` for evenly spaced port banks (switch ports, NIC rows, rear I/O) to guarantee exact `dx_mm`, `dy_mm`, `nx`, and `ny`.
- Use `build_drive_bay_array(...)` for `2.5"` / `3.5"` horizontal or vertical drive-bay grids with exact `bbox` and `slots`.
- Use specific `physical_connector` strings (`rj45-mgmt`, `sfp28`, `qsfp28`, `c14`, `vga`, `usb-a`, `mini-sas-hd`, etc.); `rack-design` downcasting happens automatically on export.

### Step 5: Verify Alignment Offline
Overlay the authored ports and drive bays onto the rectified reference photo:
```bash
uv run rack-lib image overlay-check \
  --revision-yaml library/<mfg>/<slug>/revisions/<rev-id>/revision.yaml \
  --image .cache/ingest/<device-slug>/front-rectified.png \
  --face front \
  --output .cache/ingest/<device-slug>/front-check.png
```
Inspect `front-check.png` (and `rear-check.png`) to confirm every port crosshair and drive-bay box aligns within `<= 2 mm`. Adjust coordinates in `revision.yaml` and re-run until aligned.

### Step 6: Generate Sanitized Clean-Room SVG Faceplates & Test Rasterization
Render clean-room SVG faceplates directly into the revision's `assets/` directory:
```bash
uv run rack-lib faceplate render-svg \
  --revision-yaml library/<mfg>/<slug>/revisions/<rev-id>/revision.yaml \
  --face front --variant default \
  --output library/<mfg>/<slug>/revisions/<rev-id>/assets/front.svg

uv run rack-lib faceplate render-svg \
  --revision-yaml library/<mfg>/<slug>/revisions/<rev-id>/revision.yaml \
  --face front --variant with-cover \
  --output library/<mfg>/<slug>/revisions/<rev-id>/assets/front-with-cover.svg

uv run rack-lib faceplate render-svg \
  --revision-yaml library/<mfg>/<slug>/revisions/<rev-id>/revision.yaml \
  --face rear --variant default \
  --output library/<mfg>/<slug>/revisions/<rev-id>/assets/rear.svg
```
Optionally verify `clear-opening` raster output for `rack-design`:
```bash
uv run rack-lib faceplate rasterize \
  library/<mfg>/<slug>/revisions/<rev-id>/assets/front.svg \
  --output .cache/ingest/<device-slug>/front-clear.png \
  --u-height <U> --crop-frame clear-opening --px-per-mm 4.0
```
Update `variants` in `revision.yaml` to reference `assets/front.svg`, `assets/rear.svg`, and any cover variants with `license: CC0-1.0` and `provenance: derived-svg`.

### Step 7: Validate, Export & Rebuild Docs
Run the full validation and export pipeline before committing:
```bash
uv run rack-lib library validate --strict
uv run rack-lib export rack-design --out-dir .cache/export-check
uv run rack-lib docs build-pages
asdf exec make check
```
Confirm `git status` shows zero files from `.cache/ingest/` and no copyrighted vendor rasters under `library/`.
