# Using with `rack-design`

`rack-design-library` supplies verified hardware specifications, exact EIA-310-D millimeter port coordinates, drive-bay layouts, and clean-room SVG faceplates for [rack-design](https://benwart.github.io/rack-design/) (`@rack-design/core`). Together they separate **reusable hardware definitions** (this repository) from **declarative rack layouts and cable routing** (`rack-design` YAML DSL).

## How the Two Repositories Fit Together

| Layer | Repository | Responsibility |
| :--- | :--- | :--- |
| **Hardware catalog & faceplates** | `rack-design-library` | Per-revision `revision.yaml` specs, `PORT_STANDARDS`-aligned port coordinates (`dx_mm`, `dy_mm`), clean-room SVGs, and reusable catalog YAML (`racks`, `drives`, `cards`, `modules`, `shelf-items`, `adapters`, `cables`). |
| **Export bundle** | `rack-lib export rack-design` | Deterministic `schemaVersion: "2.0.0"` JSON payloads (`DeviceMetadata`, `PortOverlay`, `ZeroUPduCatalogSpec`, catalog JSON) plus auto-rasterized `clear-opening` PNG faceplates (`450.85 mm` width, `2.0 mm` vertical inset). |
| **Rack layout, routing & SVG** | `rack-design` (`@rack-design/core`) | Parses `rack-design` YAML (`schemaVersion: "2.2.0"`), resolves ports through `DeviceRegistry`, validates depth/slots/connectors/TIA-569 fill, routes cables with bend-radius fillets, and renders front/rear/side SVGs. |

## 1. Export a Bundle from `rack-design-library`

From a local clone of `rack-design-library`, export the full catalog (or a single device) into a deterministic bundle directory:

```bash
# Export all 125 device revisions, 117 catalog items, and clear-opening PNG faceplates
uv run rack-lib export rack-design --out-dir .cache/export-bundle

# Optional: export a single device slug or adjust rasterization density (default 4.0 px/mm)
uv run rack-lib export rack-design \
  --out-dir .cache/export-bundle \
  --device dell-poweredge-r740xd \
  --px-per-mm 4.0
```

The command writes a self-contained directory:

```text
.cache/export-bundle/
├── index.json                                # Manifest: devices[], defaultAliases{}, catalog{}
├── devices/
│   ├── dell-poweredge-r740xd--rev-a-12lff.json   # Explicit revision payload
│   ├── dell-poweredge-r740xd--rev-b-24sff.json   # Explicit revision payload
│   └── dell-poweredge-r740xd.json                # Default-revision alias -> rev-a-12lff
├── catalog/
│   ├── adapters.json
│   ├── cables.json
│   ├── cards.json
│   ├── drives.json
│   ├── modules.json
│   ├── racks.json
│   ├── shelf-items.json
│   └── zero-u-pdus.json
└── assets/
    ├── <device-slug>--<rev-id>/
    │   ├── front.png                         # Clear-opening rasterized front faceplate
    │   └── rear.png                          # Clear-opening rasterized rear faceplate
    └── catalog/
        ├── cards/<slug>/{front,rear}.png
        ├── modules/<slug>/{front,rear}.png
        └── shelf-items/<slug>/{front,rear}.png
```

Each `devices/*.json` file contains:

- `metadata` — matches `@rack-design/core`'s `DeviceMetadata` (ports, `uHeight`, `depthMm`, `driveBays`, `pcieSlots`, `moduleBays`, `shelf`, `mountKit`, `power`).
- `overlay` — matches `@rack-design/core`'s `PortOverlay` (exact panel/body millimeter port coordinates and capabilities).
- `placementDefaults` — relative `imageHref`, `rearImageHref`, and `variants` (`default`, `with-cover`, `without-cover`) pointing to the exported clear-opening PNGs.
- `zeroUPdu` — present on `uHeight: 0` vertical PDUs, matching `ZeroUPduCatalogSpec`.

## 2. Load the Bundle into `@rack-design/core`

Populate a `DeviceRegistry` from the exported bundle and pass it to `renderRack(yamlSource, { registry })`:

```ts
import fs from "node:fs";
import path from "node:path";
import { DeviceRegistry, renderRack } from "@rack-design/core";

export function loadLibraryRegistry(bundleDir: string): DeviceRegistry {
  const loadJson = <T>(relPath: string): T =>
    JSON.parse(fs.readFileSync(path.join(bundleDir, relPath), "utf8")) as T;

  const index = loadJson<{
    devices: Array<{ payloadPath: string }>;
    defaultAliases?: Record<string, string>;
    catalog: Record<string, { path: string }>;
  }>("index.json");

  // Keep rack-design's built-in generic devices alongside library hardware
  const registry = new DeviceRegistry({ includeBuiltins: true });

  // Register every explicit revision (<device-slug>--<rev-id>)
  for (const entry of index.devices) {
    const payload = loadJson<{ metadata: any; overlay: any }>(entry.payloadPath);
    registry.registerMetadata(payload.metadata);
    registry.registerOverlay(payload.overlay);
  }

  // Register default-revision aliases (<device-slug>)
  for (const aliasSlug of Object.keys(index.defaultAliases ?? {})) {
    const payload = loadJson<{ metadata: any; overlay: any }>(
      path.join("devices", `${aliasSlug}.json`),
    );
    registry.registerMetadata(payload.metadata);
    registry.registerOverlay(payload.overlay);
  }

  // Register reusable catalog components
  for (const rack of loadJson<any[]>(index.catalog.racks.path)) {
    registry.registerRackModel(rack);
  }
  for (const drive of loadJson<any[]>(index.catalog.drives.path)) {
    registry.registerStorageDrive(drive);
  }
  for (const card of loadJson<any[]>(index.catalog.cards.path)) {
    registry.registerAddInCard(card);
  }
  for (const mod of loadJson<any[]>(index.catalog.modules.path)) {
    registry.registerModule(mod);
  }
  for (const item of loadJson<any[]>(index.catalog.shelfItems.path)) {
    registry.registerShelfItem(item);
  }
  for (const cable of loadJson<any[]>(index.catalog.cables.path)) {
    registry.registerCable(cable);
  }
  for (const pdu of loadJson<any[]>(index.catalog.zeroUPdus.path)) {
    registry.registerZeroUPdu(pdu);
  }

  return registry;
}

const registry = loadLibraryRegistry(".cache/export-bundle");
const yamlSource = fs.readFileSync("my-rack.yaml", "utf8");
const result = renderRack(yamlSource, { registry });

if (!result.ok) {
  console.error(result.diagnostics);
  process.exit(1);
}
fs.writeFileSync("my-rack.svg", result.svg!, "utf8");
```

!!! tip "Using rasterized faceplate images"
    To display the exported clear-opening PNG faceplates in `rack-design`, copy `placementDefaults.imageHref` / `placementDefaults.rearImageHref` (or a `variants.front["with-cover"]` path) onto `devices[].imageHref` and `devices[].rearImageHref` in your rack YAML. Relative asset paths resolve against your served site/document base; external `https:` image URLs require `renderRack(yaml, { registry, allowHttpsImages: true })`.

## 3. Finding Devices, Revisions, and Port IDs

Every cable endpoint in `rack-design` references `<deviceId>:<portId>` (or `<deviceId>:<containerId>/<portId>` for cards, modules, and shelf items). You can look up exact slugs and port IDs either in the web catalog or via the `rack-lib` CLI.

### Via the Web Catalog

1. Open the [Device Catalog](devices/index.md) and filter [By Manufacturer](devices/manufacturers/index.md) or [By Device Type](devices/types/index.md).
2. On any device page, use the **Hardware Revision** dropdown to switch between chassis revisions.
3. Copy the **Device Slug** (default revision alias) or **Export Slug** (`<device-slug>--<rev-id>`) from the specification grid, and read the exact `port_id` values, faces (`front` / `rear`), and connectors from the **Ports** table.

### Via the `rack-lib` CLI

```bash
# List all devices with their available revisions
uv run rack-lib library list

# Filter by manufacturer or tag, or emit machine-readable JSON
uv run rack-lib library list --manufacturer ubiquiti
uv run rack-lib library list --tag ups
uv run rack-lib library list --manufacturer dell --json

# Include catalog component counts (drives, cards, modules, shelf_items, adapters, racks)
uv run rack-lib library list --catalog
```

To inspect exact port IDs, PCIe slots, module bays, or shelf dimensions directly in the repository:

- Rack devices: `library/<manufacturer>/<device-slug>/revisions/<rev-id>/revision.yaml`
- Reusable components: `library/catalog/{racks,drives,cards,modules,shelf-items,adapters,cables}.yaml`

## 4. End-to-End Rack Design Example

The following `rack-design` YAML (`schemaVersion: "2.2.0"`) builds a 12U studio/edge rack using real hardware from `rack-design-library`:

- **Rack model**: `startech-4postrack25u` (from `library/catalog/racks.yaml`, overridden to `uTotal: 12` and `widthMm: 800`, providing `914 mm` usable depth for the full-depth PowerEdge server).
- **Devices**: `ubiquiti-udm-pro` (default alias), `ubiquiti-usw-pro-24-poe--rev-b` (pinned revision), `generic-1u-cantilever-shelf` holding `apple-mac-mini-m4` (from `library/catalog/shelf-items.yaml`), `ubiquiti-usp-pdu-pro`, `dell-poweredge-r740xd--rev-a-12lff` (pinned revision), and `ubiquiti-ups-2u-us`.
- **Routing & power**: Front 10G DAC uplink, front-to-rear brush passthrough (`brush-11`) for 10G OM4 fiber, iDRAC, and Mac mini 10GbE (`shelf-1:mac-mini/eth0`), plus rear 14 AWG AC power feeds from the UPS to the PDU, server, and switch.

This example validates and renders cleanly through `@rack-design/core`'s `renderRack(yaml, { registry })` with **0 errors and 0 warnings**:

```yaml
schemaVersion: "2.2.0"
name: Studio Edge 12U Rack
model: startech-4postrack25u
uTotal: 12
widthMm: 800
devices:
  - id: gw-1
    name: UniFi Dream Machine Pro
    slug: ubiquiti-udm-pro
    uStart: 12
    uHeight: 1
    face: front
  - id: sw-core
    name: UniFi USW-Pro-24-PoE (Rev B)
    slug: ubiquiti-usw-pro-24-poe--rev-b
    uStart: 10
    uHeight: 1
    face: front
  - id: shelf-1
    name: 1U Cantilever Shelf (2U Headroom)
    slug: generic-1u-cantilever-shelf
    uStart: 8
    uHeight: 1
    face: front
    shelf:
      clearanceU: 2
    shelfItems:
      - id: mac-mini
        slug: apple-mac-mini-m4
        name: Build Mac mini M4
  - id: pdu-1
    name: UniFi Power Distribution Pro
    slug: ubiquiti-usp-pdu-pro
    uStart: 6
    uHeight: 2
    face: front
  - id: srv-1
    name: Dell PowerEdge R740xd (12x3.5 LFF)
    slug: dell-poweredge-r740xd--rev-a-12lff
    uStart: 4
    uHeight: 2
    face: front
    isFullDepth: true
  - id: ups-1
    name: UniFi UPS 2U
    slug: ubiquiti-ups-2u-us
    uStart: 1
    uHeight: 2
    face: front
hardware:
  - id: brush-11
    kind: brush-passthrough
    face: both
    uStart: 11
    uHeight: 1
    areaMm2: 1800
    label: Front-to-Rear Brush
cables:
  - id: c-uplink
    type: dac-twinax
    from: gw-1:sfpp-11
    to: sw-core:sfpp-1
    label: 10G DAC Uplink
  - id: c-srv-sfp
    type: fiber-om3-om4
    from: sw-core:sfpp-2
    to: srv-1:sfp28-1
    viaPassthroughId: brush-11
    label: Server 10G OM4
  - id: c-srv-idrac
    type: cat6
    from: sw-core:eth-1
    to: srv-1:idrac
    viaPassthroughId: brush-11
    label: iDRAC Mgmt
  - id: c-mac-eth
    type: cat6a-utp
    from: sw-core:eth-2
    to: shelf-1:mac-mini/eth0
    viaPassthroughId: brush-11
    label: Mac mini 10GbE
  - id: c-pwr-pdu
    type: power-ac
    from: ups-1:ups-out-1
    to: pdu-1:ac-in
    gaugeAwg: 14
    label: UPS to PDU
  - id: c-pwr-srv
    type: power-ac
    from: ups-1:ups-out-2
    to: srv-1:psu-1
    gaugeAwg: 14
    label: Server PSU 1
  - id: c-pwr-sw
    type: power-ac
    from: ups-1:ups-out-3
    to: sw-core:ac-in
    gaugeAwg: 14
    label: Core Switch AC
```

### Walkthrough of Key Details

1. **Cabinet depth & bend clearance**: `dell-poweredge-r740xd` is `715.5 mm` deep and requires `35 mm` rear AC boot clearance (`750.5 mm` total). Choosing a deep rack model (`startech-4postrack25u`, `914 mm` usable depth) avoids `CABLE_DEPTH_CLEARANCE_EXCEEDED`, and leaving U3 open between `ups-1` and `pdu-1` gives 14 AWG AC power cords enough vertical run to clear their `48 mm` minimum bend radius.
2. **Shelf headroom (`clearanceU: 2`)**: `apple-mac-mini-m4` is `50.0 mm` tall, which exceeds 1U shelf headroom (`41.45 mm` above a `3 mm` deck). Setting `shelf.clearanceU: 2` reserves U9 above `shelf-1` (U8) so `rack-design` validates height clearance and prevents other devices from colliding with the Mac mini.
3. **Front-to-rear passthrough**: Because `sw-core` has front data ports (`eth-1`, `eth-2`, `sfpp-2`) and `srv-1` / `mac-mini` have rear data ports (`sfp28-1`, `idrac`, `eth0`), `viaPassthroughId: brush-11` routes those runs through the 1U brush panel at U11 with portal markers on both views.

## 5. Revisions, Expansion Hardware & Port Notes

### Hardware Revisions & Export Slugs

Devices with multiple physical SKUs ship separate revisions under `revisions/<rev-id>/`:

- **Default alias (`<device-slug>`)**: Always maps to `default_revision` in `device.yaml` (for example, `dell-poweredge-r740xd` aliases `dell-poweredge-r740xd--rev-a-12lff`).
- **Pinned revision (`<device-slug>--<rev-id>`)**: Pins an exact chassis geometry and port inventory so future default changes cannot break your rack diagram. For example:
  - `dell-poweredge-r740xd--rev-a-12lff` (12×3.5" LFF front bays) vs `dell-poweredge-r740xd--rev-b-24sff` (24×2.5" SFF front bays).
  - `ubiquiti-usw-pro-24-poe--rev-a` (`285.4 mm` depth, rear RPS port `rps-dc-1`) vs `ubiquiti-usw-pro-24-poe--rev-b` (`325.1 mm` depth, rear RPS port `usp-rps`).

### Optional Cards, Modules & Shelves

| Feature | YAML Placement Field | Cable Port Address Format | Library Source |
| :--- | :--- | :--- | :--- |
| **PCIe / M.2 / Mini PCIe cards** | `devices[].cards[]` (`slot`, `slug`) | `<deviceId>:<slotId>/<portId>` (e.g. `srv-1:riser2-slot2/sfp1`) | `library/catalog/cards.yaml` |
| **Carrier tray & keystone modules** | `devices[].modules[]` (`bay` or `bays`, `slug`) | `<deviceId>:<bayId>/<portId>` (e.g. `kvm-tray:bay-1/eth0`) | `library/catalog/modules.yaml` |
| **Desktop shelf items** | `devices[].shelfItems[]` (`id`, `slug`) | `<shelfId>:<itemId>/<portId>` (e.g. `shelf-1:mac-mini/eth0`) | `library/catalog/shelf-items.yaml` |
| **Storage drives** | `devices[].driveBays.slots[].drive` | — (validated for form factor & interface) | `library/catalog/drives.yaml` |

!!! note "Slot validation with custom `DeviceRegistry` in `rack-design` v2.3.x"
    In `rack-design` `v2.3.x`, `resolvePorts()` and `composeRackSvg()` read `pcieSlots` and `moduleBays` from your custom `DeviceRegistry`, while `routeCables()` calls `validateDeviceSlots(rack)` against the default built-in registry. If you install `cards[]` or `modules[]` on a non-builtin library device (such as `dell-poweredge-r740xd` or `ubiquiti-uacc-ur-rm`), copy its `pcieSlots` or `moduleBays` definition inline on the device placement in your YAML to avoid `PCIE_SLOT_UNKNOWN` / `MODULE_BAY_UNKNOWN` diagnostics.

### Port Orientation (`rotationDeg`) & Gender (`gender`)

- **Orientation (`rotationDeg` / `rotation_deg`)**: Library ports store explicit `0`, `90`, `180`, or `270` degree clockwise rotations matching `@rack-design/core`'s `PORT_STANDARDS` (`v2.0.0+`). At `90°` or `270°`, `rack-design` automatically swaps width/height envelopes when checking `PORT_OVERLAP` and `PORT_OUT_OF_BOUNDS` (for example, vertical VGA/USB ports on server ears, rotated HDMI keystones, or vertical 0U PDU strips).
- **Port gender (`gender` in `rack-design` `v2.2.0+`)**: Nine panel-mount connectors in `PORT_STANDARDS` distinguish **male** and **female** physical variants (`xlr-3`, `xlr-4`, `xlr-5`, `powercon-true1`, `db9`, `db25`, `vga`, `smpte-311m`, `sma`). When a library port omits an explicit `gender`, `rack-design`'s `resolvePortGender()` infers the standard-compliant gender from `direction` and signal type (for example, `xlr-3` `input` -> `female`, `output` -> `male`; `powercon-true1` `input` -> `male`, `output` -> `female`). You can override `gender: male` or `gender: female` inline on `devices[].ports[]` when modeling non-standard wiring (such as Sony RS-422 `db9` `gender: female`).

## 6. Adding a Missing Device

If a rack device, cabinet, card, module, or shelf item is not yet in the catalog:

1. Review [Standards & Architecture](standards.md) for EIA-310-D panel-frame coordinates and the clean-room SVG provenance boundary (no vendor rasters or VisioCafe stencils).
2. Follow the 7-step workflow in [AI Ingestion Skill](ingestion-skill.md) (`skills/rack-device-ingest/SKILL.md`) using the `rack-lib` commands in [CLI Reference](cli.md).
3. Validate (`uv run rack-lib library validate --strict`), re-export (`uv run rack-lib export rack-design --out-dir .cache/export-bundle`), and rebuild docs (`uv run rack-lib docs build-pages`).
