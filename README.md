# rack-design-library

EIA-310 19-inch rack hardware device library with multi-revision specifications, exact millimeter port coordinates, drive-bay arrays, sanitized clean-room SVG faceplates, and deterministic `rack-design` export bundles.

**Live documentation:** [https://benwart.github.io/rack-design-library/](https://benwart.github.io/rack-design-library/) (automatically built and deployed to GitHub Pages from `main` via `.github/workflows/docs.yml`).

## Quickstart

```bash
asdf exec make install
asdf exec make check
```

Serve the searchable Zensical documentation locally on `http://127.0.0.1:8005`:

```bash
asdf exec make docs-serve
```

## CLI Commands (`rack-lib`)

```bash
uv run rack-lib library list
uv run rack-lib library validate --strict
uv run rack-lib library import-netbox path/to/NetBox-Device.yaml --rev-id rev-a
uv run rack-lib library init-revision --manufacturer Dell --model "PowerEdge R740xd" \
  --slug dell-poweredge-r740xd --rev-id rev-a-12lff --label 'Rev A — 12x3.5" LFF' --u-height 2

uv run rack-lib image auto-quad raw.jpg --preview-output preview.png
uv run rack-lib image rectify raw.jpg --output rectified.png --quad "x1,y1,x2,y2,x3,y3,x4,y4" --u-height 2
uv run rack-lib image overlay-check --revision-yaml revision.yaml --image rectified.png --face front --output check.png

uv run rack-lib faceplate render-svg --revision-yaml revision.yaml --face front --variant default --output front.svg
uv run rack-lib faceplate rasterize front.svg --output front-clear.png --u-height 2 --crop-frame clear-opening

uv run rack-lib export rack-design --out-dir .cache/export-bundle
uv run rack-lib docs build-pages
```

## AI Ingestion Skill

Use [`skills/rack-device-ingest/SKILL.md`](skills/rack-device-ingest/SKILL.md) to ingest new hardware revisions from eBay listings, manufacturer QuickSpecs, or NetBox YAML files into clean-room derived SVGs and validated YAML metadata without committing copyrighted vendor photos.
