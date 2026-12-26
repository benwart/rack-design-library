# Component Catalog

Searchable reusable hardware component catalogs exported to `rack-design` (`catalog/*.json`) for storage drives, PCIe add-in cards, carrier modules, shelf items, and cable adapters.

**Catalog Totals:** 3 drives · 3 add-in cards · 2 modules · 3 shelf items · 3 cable adapters.

## Storage Drives

| Slug | Name | Form Factor | Media | Interface | Speed / PCIe | Default Capacity |
|---|---|---|---|---|---|---|
| `samsung-pm9a3-2.5-nvme` | Samsung PM9A3 2.5&quot; U.2 NVMe | 2.5" | nvme | nvme | 32 Gbps · Gen4 x4 | 3.84TB |
| `seagate-exos-3.5-sas` | Seagate Exos X20 3.5&quot; SAS | 3.5" | sas | sas | 12 Gbps | 20TB |
| `wd-red-pro-3.5-sata` | WD Red Pro 3.5&quot; SATA | 3.5" | hdd | sata | 6 Gbps | 18TB |

## PCIe Add-In Cards

| Slug | Name | Height | Width | PCIe | Power | Ports |
|---|---|---|---|---|---|---|
| `broadcom-9500-8e-minisas` | Broadcom HBA 9500-8e Tri-Mode | low-profile | 1-slot | Gen4 x8 | 8.9W | `sas-ext-1` (mini-sas-hd), `sas-ext-2` (mini-sas-hd) |
| `intel-x710-2x10g-sfp+` | Intel X710-DA2 Dual 10GbE SFP+ | low-profile | 1-slot | Gen3 x8 | 7W | `sfp1` (sfp+), `sfp2` (sfp+) |
| `nvidia-l4-lp-1slot` | NVIDIA L4 24GB Low-Profile GPU | low-profile | 1-slot | Gen4 x16 | 72W | — |

## Carrier Modules

| Slug | Name | Dimensions (mm) | Bay Span | Form Factor | Ports |
|---|---|---|---|---|---|
| `jetkvm-compact-module` | JetKVM Compact Rack Module | 106 × 38 | 1 | compact-kvm | `eth0` (1000base-t), `hdmi-in` (hdmi), `usb-c-hid` (usb-c) |
| `rpi5-compute-module` | Raspberry Pi 5 Rack Carrier Sled | 106 × 38 | 1 | mini-module | `eth0` (1000base-t), `usb-c-pwr` (usb-c) |

## Shelf Items

| Slug | Name | Dimensions (W×H×D mm) | Weight | Ports |
|---|---|---|---|---|
| `apple-mac-mini-m4` | Apple Mac mini (M4) | 127×50×127 | 0.73 kg | `eth0` (10gbase-t), `hdmi` (hdmi), `ac-in` (c14) |
| `arris-s33-modem` | ARRIS SURFboard S33 DOCSIS 3.1 Modem | 133.4×133.4×43.2 | 0.45 kg | `eth-2.5g` (rj45), `eth-1g` (1000base-t) |
| `ubiquiti-usw-lite-16-poe` | Ubiquiti UniFi USW-Lite-16-PoE | 191.7×43.7×185 | 1.2 kg | `eth-1` (1000base-t), `eth-2` (1000base-t), `eth-3` (1000base-t), `eth-4` (1000base-t), `eth-5` (1000base-t), `eth-6` (1000base-t), `eth-7` (1000base-t), `eth-8` (1000base-t), `eth-9` (1000base-t), `eth-10` (1000base-t), `eth-11` (1000base-t), `eth-12` (1000base-t), `eth-13` (1000base-t), `eth-14` (1000base-t), `eth-15` (1000base-t), `eth-16` (1000base-t) |

## Cable Adapters

| Slug | Name | Conversion | Capabilities | Manufacturer |
|---|---|---|---|---|
| `c14-to-c13-ext` | IEC C14 to C13 Power Extension Adapter | `c14` → `c13` | 1800W | Tripp Lite |
| `sfp+-to-rj45` | SFP+ 10GBASE-T Copper Transceiver | `sfp+` → `rj45` | 10 Gbps | FS |
| `usb-c-to-hdmi` | USB-C to HDMI 2.1 Active Adapter | `usb-c` → `hdmi` | 48 Gbps BW | Cable Matters |
