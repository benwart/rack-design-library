# Rack Design Library

EIA-310 19-inch rack hardware device library with multi-revision specifications, exact millimeter port coordinates, drive-bay arrays, sanitized clean-room SVG faceplates, and deterministic `rack-design` export bundles.

**Catalog Summary:** 6 devices across 9 hardware revisions and 14 reusable catalog components.

## Quick Links

- [Device Catalog](devices/index.md) — Browse by [Manufacturer](devices/manufacturers/index.md) or [Device Type](devices/types/index.md), or compare multi-revision faceplates
- [Component Catalog](catalog/index.md) — Reusable storage drives, PCIe cards, modules, shelf items, and cable adapters
- [Standards & Architecture](standards.md) — NetBox, Redfish, EIA-310-D, and copyright boundary
- [CLI Reference](cli.md) — Recursive async `rack-lib` commands
- [AI Ingestion Skill](ingestion-skill.md) — eBay / QuickSpecs to deterministic SVG pipeline

## Devices in Catalog

| Manufacturer | Model | Revisions | Default Summary |
|---|---|---|---|
| Dell | [PowerEdge R740xd](devices/dell/dell-poweredge-r740xd.md) | `rev-a-12lff`, `rev-b-24sff` | 2U · 12x3.5&quot; front · 2 PCIe slots · 12 ports |
| Generic | [1U Vented Cantilever Rack Shelf](devices/generic/generic-1u-cantilever-shelf.md) | `rev-a` | 1U · cantilever shelf |
| Generic | [1U 4-Bay Modular Carrier Tray](devices/generic/generic-1u-module-tray-4bay.md) | `rev-a` | 1U · 4 module bays |
| Supermicro | [SuperStorage SSG-6029P-E1CR12L](devices/supermicro/supermicro-ssg-6029p.md) | `rev-a-12lff`, `rev-b-12lff-nvme` | 2U · 12x3.5&quot; front · 2 PCIe slots · 7 ports |
| Ubiquiti | [UniFi USW-Pro-24-PoE](devices/ubiquiti/ubiquiti-usw-pro-24-poe.md) | `rev-a`, `rev-b` | 1U · 27 ports |
| Ubiquiti | [UniFi USW-Pro-Max-16](devices/ubiquiti/ubiquiti-usw-pro-max-16.md) | `rev-a` | 1U · 325.1 mm · 19 ports |
