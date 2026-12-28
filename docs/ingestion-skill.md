# AI Ingestion Skill (`rack-device-ingest`)

The repository ships a reusable AI ingestion skill at `skills/rack-device-ingest/SKILL.md` that converts an eBay listing, vendor QuickSpecs PDF, or local rack photo into a verified, clean-room `rack-design-library` revision using deterministic CLI primitives.

## 7-Step Pipeline

1. **Research & Provenance Check:** Gather authoritative specs (U-height, depth, weight, airflow, part numbers, port inventory, drive-bay layout) from vendor technical guides or NetBox. Record a unique, SKU-specific manufacturer spec/product URL per device in `device.yaml` under `sources` (use `shared_product_page: true` only for true multi-SKU single-page kits where the vendor publishes no per-SKU URL). Store any temporary reference photos strictly in gitignored `.cache/ingest/<slug>/`.
2. **Scaffold Revision:** Run `rack-lib library import-netbox` or `rack-lib library init-revision`.
3. **Offline Rectification:** Detect candidate corners with `rack-lib image auto-quad` and warp with `rack-lib image rectify` to exact EIA-310 dimensions.
4. **Deterministic Port, Bay, Expansion & Chassis Placement:** Author `schema_version: "2.0.0"` `ports` (with `PORT_STANDARDS` mm sizing, optional `rotation_deg` in `0|90|180|270`, `supported_cables`, `max_speed_gbps`, `poe_watts`, `max_power_watts`), `drive_bay_arrays` (with `supported_interfaces`, `max_speed_gbps`, `pcie_gen`/`pcie_lanes`), `pcie_slots`, `module_bays`, sub-width `width_mm` + `mount_kit`, and `shelf` specs in `revision.yaml` using `stamp_port_grid(...)` and `build_drive_bay_array(...)` in panel-frame millimeters. Reusable drives, add-in cards, modules, shelf items, and cable adapters live in `library/catalog/*.yaml`.
5. **Visual Alignment Verification:** Run `rack-lib image overlay-check` against the rectified reference photo and confirm every port crosshair and bay box aligns within `<= 2 mm`.
6. **Clean-Room SVG Faceplates:** Generate sanitized v2.0.0 SVGs for `front`/`rear` (and `with-cover`/`without-cover` bezel variants only when the manufacturer ships or sells a bezel for that SKU) via `rack-lib faceplate render-svg`, or update only the ports layer with `rerender_ports_layer(...)` when preserving custom front-panel artwork.
7. **Validate, Export & Rebuild Docs:** Run `rack-lib library validate --strict`, `rack-lib export rack-design`, `rack-lib docs build-pages`, and `asdf exec make check`.

See `skills/rack-device-ingest/SKILL.md` for the full promptable skill specification.
