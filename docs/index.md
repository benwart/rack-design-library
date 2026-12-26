# Rack Design Library

EIA-310 19-inch rack hardware device library with multi-revision specifications, exact millimeter port coordinates, drive-bay arrays, sanitized clean-room SVG faceplates, and deterministic `rack-design` export bundles.

**Catalog Summary:** 3 devices across 6 hardware revisions.

## Quick Links

- [Device Catalog](devices/index.md) — Browse and compare multi-revision faceplates
- [Standards & Architecture](standards.md) — NetBox, Redfish, EIA-310-D, and copyright boundary
- [CLI Reference](cli.md) — Recursive async `rack-lib` commands
- [AI Ingestion Skill](ingestion-skill.md) — eBay / QuickSpecs to deterministic SVG pipeline

## Devices in Catalog

| Manufacturer | Model | Revisions | Default Summary |
|---|---|---|---|
| Dell | [PowerEdge R740xd](devices/dell/dell-poweredge-r740xd.md) | `rev-a-12lff`, `rev-b-24sff` | 2U · 12x3.5&quot; front · 12 ports |
| Supermicro | [SuperStorage SSG-6029P-E1CR12L](devices/supermicro/supermicro-ssg-6029p.md) | `rev-a-12lff`, `rev-b-12lff-nvme` | 2U · 12x3.5&quot; front · 7 ports |
| Ubiquiti | [UniFi USW-Pro-24-PoE](devices/ubiquiti/ubiquiti-usw-pro-24-poe.md) | `rev-a`, `rev-b` | 1U · 27 ports |
