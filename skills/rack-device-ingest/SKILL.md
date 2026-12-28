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

## Dimension & Visual Verification Rules (Mandatory)

- **Image/Diagram Dimension Extraction Rule**: Many vendors (e.g. Blackmagic Design `/techspecs/<id>`, Dell/Supermicro mechanical drawings, Ubiquiti spec diagrams) publish width, height, depth, and U-height inside a **diagram image** rather than HTML text. Whenever HTML text omits exact dimensions, U-height, or bay/port geometry, you **MUST** download the vendor's mechanical/dimension diagram image **and** front/rear product photos into `.cache/ingest/<device-slug>/`, then visually inspect them with an image-reading tool (e.g. `read_file` on the PNG/JPG/WebP) to read exact millimeter callouts, U-height, drive-bay orientation (`vertical` vs `horizontal`), and front/rear layout.
- **No Guessing / No Family Placeholders**: Never invent or copy a family placeholder `depth_mm` (e.g. `236.0` or `220.0`) or guess `u_height` from a product name. If an authoritative dimension diagram, datasheet, or product photo cannot be fetched or read, mark the item `blocked` and report it rather than guessing.
- **Batch-Ingest Guardrail**: Even when ingesting multiple devices in a batch, **every single device** MUST have its dimensions (`width_mm`, `depth_mm`), `u_height`, and bay/port orientation verified individually from its own datasheet, dimension diagram image, or product photo before authoring `revision.yaml` or SVGs.
- **Drive-Bay & Physical Geometry Sanity Check**: Always cross-check drive-bay dimensions and orientation against `u_height` and the front product photo (e.g. vertical 3.5" drives require `>= 2U` whereas horizontal 3.5" drives fit in `1U`; confirm actual bay orientation visually from the front photo before writing `drive_bay_arrays` or rendering SVGs).

## Unique SKU-Specific Source URL Rule (Mandatory)

- Every `device.yaml` **must** record a unique, SKU-specific manufacturer spec or product URL under `sources` (for example, `https://www.blackmagicdesign.com/products/<series>/techspecs/<SKU>` or a per-model product page) rather than a generic family/series landing page reused across different devices.
- Do **not** attach a shared family/series landing page URL alongside a SKU-specific URL or reuse it across multiple models. `rack-lib library validate` normalizes `device.sources[].url` (lowercase scheme/host, stripped trailing slash) and fails with `duplicate_source_url` if two or more devices share the same URL.
- **Exception (`shared_product_page: true`)**: Strictly for true multi-SKU single-page kits where the vendor publishes no per-SKU URL and sells multiple variants on one product page (for example, Ubiquiti OCD rack panels at `.../products/uacc-rack-panel-ocd`), set `shared_product_page: true` on that source entry in every sharing `device.yaml`.

## EIA-310-D Mechanical Reference

All port and drive-bay coordinates in `revision.yaml` use the full 19-inch **panel frame** in millimeters:
- Width (`PANEL_WIDTH_MM`): `482.6 mm` (ears: `15.875 mm` each; clear opening: `450.85 mm`)
- Height: `u_height * 44.45 mm` (`1U = 44.45 mm`)
- Exported `rack-design` rasters crop to `clear-opening`: `450.85 mm × (u_height * 44.45 - 4.0) mm` at `4.0 px/mm`.

## Multi-Version SemVer `schema_version` Policy

- Every `device.yaml`, `revision.yaml`, and `library/catalog/*.yaml` declares its own SemVer `schema_version` (`"1.0.0"`, `"1.1.0"`, or `"2.0.0"`). Legacy integer `1` is normalized to `"1.0.0"` on read.
- `"1.0.0"` covers base EIA-310 devices, ports, and drive bays; `"1.1.0"` adds port capabilities, drive-bay interfaces, `pcie_slots`, `module_bays` (up to 48 bays with `front`/`rear`/`both` faces), `width_mm` + `mount_kit`, `shelf`, rack/cabinet enclosures (`racks.yaml`), and `library/catalog/*.yaml`; `"2.0.0"` (`CURRENT_SCHEMA_VERSION`) integrates `rack-design` v2.0.0 standardized physical port dimensions (`PORT_STANDARDS`), all 50 mm-accurate standard port SVG vectors, per-port `rotation_deg` (`0`, `90`, `180`, `270`), and pairwise physical port overlap / container-bounds validation.
- Different devices and revisions in the same `library/` can coexist on `"1.0.0"`, `"1.1.0"`, and `"2.0.0"` simultaneously; `validate` and `export` never mutate files on disk.
- Use `uv run rack-lib library upgrade --to 2.0.0 --path <file-or-dir> [--dry-run]` to explicitly upgrade older YAML files when adopting `2.0.0` fields (such as `rotation_deg`).

## 7-Step Deterministic Ingestion Pipeline

### Step 1: Research Specs & Record Sources
Gather authoritative hardware facts from:
1. Manufacturer technical guide / QuickSpecs PDF / mechanical dimension diagram (U-height, **exact chassis `depth_mm`** and `is_full_depth`, weight kg, airflow, drive-bay layout and orientation, PSU wattage, rear I/O). Always record verified `depth_mm` (`<= 2500 mm`) so `rack-design` v1.1.0 depth validation and side views work accurately; never guess or copy a family placeholder.
2. Vendor dimension diagram images and front/rear product photos: download them into `.cache/ingest/<device-slug>/` (e.g. `dimensions.png`, `front-raw.jpg`, `rear-raw.jpg`) and visually inspect them with `read_file` whenever HTML text omits exact millimeter dimensions, U-height, or bay/port geometry. If the diagram or datasheet cannot be fetched/read, mark the item `blocked` rather than guessing.
3. NetBox `devicetype-library` YAML (if available) for canonical port names and connector types.
4. DMTF Redfish / vendor SKU tables for exact revision identifiers (`rev_id`, `part_numbers`, `release_year`).

Record unique, SKU-specific public documentation URLs in `device.yaml` under `sources` (never reuse a shared family/series landing page across devices; use `shared_product_page: true` only for true multi-SKU single-page vendor kits). Save all downloaded reference photos and dimension diagrams strictly inside `.cache/ingest/<device-slug>/`.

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

### Step 4: Author Exact Ports, Drive Bays, Expansion & Chassis Geometry
Populate `ports`, `drive_bay_arrays`, and optional v1.3+ hardware fields in `library/<manufacturer-slug>/<device-slug>/revisions/<rev-id>/revision.yaml`:
- Use `stamp_port_grid(...)` from `rack_design_library.logic.extraction` for evenly spaced port banks (switch ports, NIC rows, rear I/O) to guarantee exact `dx_mm`, `dy_mm`, `nx`, and `ny`.
- **Standardized `PORT_STANDARDS` Sizing & `rotation_deg` (v2.0.0)**: All 50 standard connectors are sized and rendered at exact real-world millimeter footprints from `src/rack_design_library/data/ports.json` (`rack-design` v2.0.0 `PORT_STANDARDS`). When a connector is mounted sideways or inverted on the hardware (for example, vertical IEC C14/C13, rotated SFP/RJ45, or upside-down RJ45), set `rotation_deg` (`0`, `90`, `180`, or `270`; `90` and `270` swap effective `width_mm`/`height_mm` and `min_pitch_x_mm`/`min_pitch_y_mm`). `library validate` checks pairwise port overlap (coincident centers `< 1.0 mm` = error; bounding-box overlap `> 0.05 mm` or out-of-bounds `> 0.5 mm` = warning) using effective rotated dimensions.
- Annotate port capabilities when known: `direction` (`input`, `output`, `bidirectional`), `category` (`data`, `power`, `video`, `audio`, `lighting`, `av`), `supported_cables` (including `power-dc`, `coax`, `serial-rs232`, `serial-rs422`, `gpi-tally-db25`, `sdi-3g`, `sdi-12g`, `displayport`, `smpte-fiber`, `sync-coax`, `audio-xlr`, `audio-aes-ebu`, `audio-trs`, `audio-unbalanced`, `audio-speaker`, `audio-snake-db25`, `audio-install`, `dmx`), `max_speed_gbps`, `poe_watts`, `max_power_watts`, `max_bandwidth_gbps`, and Pro-AV metadata (`impedance_ohms`, `sdi_standard`: `hd-sdi`|`3g-sdi`|`6g-sdi`|`12g-sdi`, `signal_level`: `mic`|`line`|`speaker`|`aes-ebu`|`dmx`, `balanced`, `phantom_power_48v`, `av_protocol`: `dante`|`aes67`|`aes50`|`ndi`|`sacn`|`artnet`|`sdi`|`dmx`|`smpte-2110`|`madi`, `dmx_universe`).
- Populate `power` (`DevicePowerSpec`: `max_power_watts`, `poe_budget_watts`, `psu_count`, `psu_redundant`, `psu_hot_swap`, `heat_dissipation_btu_hr`, `ups_battery_backup`) when published in the datasheet.
- Use `build_drive_bay_array(...)` for `2.5"` / `3.5"` horizontal or vertical drive-bay grids with exact `bbox`, `slots`, and optional `supported_interfaces`, `max_speed_gbps`, `pcie_gen`, and `pcie_lanes`. Cross-check bay dimensions and orientation against `u_height` and the front product photo (e.g. vertical 3.5" drives require `>= 2U`; horizontal 3.5" drives fit in `1U`).
- Add `pcie_slots` (rear/front expansion slots with `id`, `height`, `orientation`, `max_slot_width`, `lanes`, `pcie_gen`, `max_power_watts`, and `dx_mm`/`dy_mm`) for servers and appliances.
- Always populate `depth_mm` (verified manufacturer chassis depth in mm from datasheet or dimension diagram, `0 < depth_mm <= 2500` — never a guessed or family placeholder value) and consistent `is_full_depth` (`true` for full-depth servers/chassis, `false` for shallow switches, shelves, and carrier trays); `export` writes `depthMm` directly into `DeviceMetadata`.
- Add `module_bays` (`id`, `width_mm`, `height_mm`, `max_bay_span`, `accepted_form_factors`, `face`: `front` | `rear` | `both`, `bay_kind`: `interface` | `psu` | `fan` | `storage`, `hot_swappable`, up to 48 bays) for modular carrier trays, switches, and hot-swap PSU/fan bays.
- For sub-width hardware (`width_mm < 450.85`), set `width_mm` and `mount_kit` (`style`: `rack-ears`, `extended-ear`, or `shelf`; `spans_full_width`; `ear_side`).
- For rack shelves, set `shelf` (`mount_style`, `support_direction`, `support_u`, `deck_thickness_mm`, `usable_width_mm`, `clearance_u`, `max_load_kg`).
- Use specific `physical_connector` strings (`rj45-mgmt`, `sfp28`, `qsfp+`, `qsfp28`, `qsfp-dd`, `usp-rps`, `dc-barrel`, `dc-terminal`, `sma`, `bnc`, `micro-bnc`, `din-1-0-2-3`, `db9`, `c14`, `vga`, `usb-a`, `mini-sas-hd`, plus Pro-AV connectors: `displayport`, `smpte-311m`, `opticalcon`, `xlr-3`, `xlr-4`, `xlr-5`, `trs`, `trs-3-5`, `ts`, `rca`, `speakon`, `db25`, `phoenix`, `ethercon`, `powercon-20a`, `powercon-true1`); all 50 `rack-design` v1.17.0 native connectors are preserved directly on export.
- Tag Pro-AV devices with `video`, `audio`, `lighting`, or `pro-av` in `device.yaml` `tags` so `docs build-pages` classifies them under their respective device-type pages.
- Reusable non-chassis components belong in `library/catalog/{drives,cards,modules,shelf-items,adapters,racks,cables}.yaml` (`schema_version: 1.1.0`, `items: [...]`) and are automatically validated and exported to `catalog/*.json`.
- For `modules.yaml`, `shelf-items.yaml`, and `cards.yaml` (matching `rack-design` v1.11.0):
  - Populate per-port `dx_mm`/`dy_mm` (or normalized `nx`/`ny`) coordinates relative to the component's faceplate bounds (`width_mm × height_mm` for modules/shelf items up to 32 ports; `80 × 22 mm` for M.2 2280 cards with `form_factor: m.2`, `80 × 18*slot_width mm` low-profile or `120 × 18*slot_width mm` full-height for PCIe cards).
  - Generate clean-room front and rear SVGs with `render_module_svg`, `render_shelf_item_svg`, or `render_add_in_card_svg` into `library/catalog/assets/<kind>/<safe-slug>/{front,rear}.svg` (replacing `+` with `-plus` in path segments so exported PNG `imageHref`/`rearImageHref` paths match `rack-design`'s strict raster path regex) and reference them via `front_svg` and `rear_svg`.
  - `library validate` enforces strict path containment and non-symlink checks for all catalog SVG assets; `export rack-design` rasterizes them to PNGs under `assets/catalog/<kind>/<safe-slug>/{front,rear}.png` and emits `imageHref` / `rearImageHref` (zero `.svg` hrefs).
  - `docs build-pages` generates dedicated component detail pages under `docs/catalog/<kind>/<slug>.md` with inline SVG previews, port tables, and bidirectional compatibility cross-links to carrier/host devices.
- Specialty fixed-length vendor cables (RS-232 serial cables, thin/AOC HDMI cables, DACs, SDI/SMPTE/XLR/DMX Pro-AV cables) belong in `library/catalog/cables.yaml` (`CableCatalogSpec` with `slug`, `name`, `manufacturer`, `type`, `length_m`, `from_connector`, `to_connector`, `od_mm`, `min_bend_radius_mm`, `unidirectional`, `max_speed_gbps`, `max_bandwidth_gbps`, `impedance_ohms`, `sdi_standard`, `max_distance_m`). Branded rack/cabinet models (e.g., Ubiquiti, StarTech.com, NavePoint) belong in `library/catalog/racks.yaml` with `u_height`, `width_mm` (`600` or `800`), `depth_mm`, `usable_depth_mm`, `side_cable_clearance_mm`, `finish`, and `enclosure` (front/rear doors, left/right/top panels, and optional `fans`), whereas generic racks live in `rack-design`.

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
- **Bezel / Cover Variants (`with-cover` / `without-cover`)**: Add `with-cover` (and `without-cover` matching the exposed `default` faceplate) **only** when the manufacturer actually ships or sells a front bezel/cover for that SKU (e.g., Dell PowerEdge bezels, Supermicro bezels, Ubiquiti ENVR/UNVR/UNAS bezels). Author an accurate `assets/front-with-cover.svg` matching the vendor photo rather than relying on a generic placeholder cover.
- **Preserving Custom Front Artwork**: When updating port coordinates or v2.0.0 port vectors on an existing SVG that contains custom industrial front-panel artwork groups (e.g. `bmd-front-industrial`, `lcd-panel`, `menu-buttons`), use `rerender_ports_layer(svg_path, revision, face)` from `rack_design_library.logic.faceplate_svg` so only `<g id="front-ports">` / `<g id="rear-ports">` is replaced and custom artwork stays intact.

### Step 7: Validate, Export & Rebuild Docs
Run the full validation and export pipeline before committing:
```bash
uv run rack-lib library validate --strict
uv run rack-lib export rack-design --out-dir .cache/export-check
uv run rack-lib docs build-pages
asdf exec make check
```
Confirm `git status` shows zero files from `.cache/ingest/` and no copyrighted vendor rasters under `library/`.
