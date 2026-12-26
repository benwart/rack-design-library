# CLI Reference

`rack-lib` (alias `rack-design-library`) is a deterministic, all-async Python CLI built with `cyclopts` and `anyio`. Commands are discovered recursively from `src/rack_design_library/commands/`.

## Library Commands

```bash
# List all devices (optionally filtered by manufacturer, tag, or with catalog counts)
uv run rack-lib library list
uv run rack-lib library list --manufacturer dell --json
uv run rack-lib library list --catalog

# Validate schemas, asset containment, and strict completeness
uv run rack-lib library validate --strict
uv run rack-lib library validate --device dell-poweredge-r740xd --strict

# Explicitly upgrade older YAML files (1 / "1.0.0") to the latest SemVer schema ("1.1.0")
uv run rack-lib library upgrade --to 1.1.0 --path library --dry-run
uv run rack-lib library upgrade --to 1.1.0 --path library/ubiquiti/ubiquiti-usw-pro-24-poe/revisions/rev-a/revision.yaml

# Import a NetBox devicetype-library YAML file
uv run rack-lib library import-netbox path/to/Device.yaml --rev-id rev-a

# Scaffold a new device or hardware revision
uv run rack-lib library init-revision \
  --manufacturer "Dell" \
  --model "PowerEdge R740xd" \
  --slug "dell-poweredge-r740xd" \
  --rev-id "rev-a-12lff" \
  --label 'Rev A — 12x3.5" LFF Front' \
  --u-height 2
```

## Offline Imaging Commands

```bash
# Suggest clockwise 4-corner chassis quad (TL, TR, BR, BL)
uv run rack-lib image auto-quad .cache/ingest/raw.jpg \
  --preview-output .cache/ingest/quad-preview.png --json

# Rectify 4-corner photo to exact EIA-310 millimeter dimensions
uv run rack-lib image rectify .cache/ingest/raw.jpg \
  --output .cache/ingest/front-rectified.png \
  --quad "12,18,1910,20,1905,375,15,372" \
  --u-height 2 --crop-frame panel --px-per-mm 4.0

# Draw port crosshairs & drive-bay outlines over rectified photo
uv run rack-lib image overlay-check \
  --revision-yaml library/dell/dell-poweredge-r740xd/revisions/rev-a-12lff/revision.yaml \
  --image .cache/ingest/front-rectified.png \
  --face front \
  --output .cache/ingest/front-check.png
```

## Faceplate, Export & Docs Commands

```bash
# Generate sanitized clean-room SVG faceplate
uv run rack-lib faceplate render-svg \
  --revision-yaml library/dell/dell-poweredge-r740xd/revisions/rev-a-12lff/revision.yaml \
  --face front --variant with-cover \
  --output library/dell/dell-poweredge-r740xd/revisions/rev-a-12lff/assets/front-with-cover.svg

# Rasterize SVG to clear-opening PNG for rack-design
uv run rack-lib faceplate rasterize \
  library/dell/dell-poweredge-r740xd/revisions/rev-a-12lff/assets/front.svg \
  --output .cache/front-clear.png --u-height 2 --crop-frame clear-opening

# Export complete rack-design JSON + PNG bundle
uv run rack-lib export rack-design --out-dir .cache/export-bundle

# Rebuild searchable Zensical device documentation pages
uv run rack-lib docs build-pages
```
