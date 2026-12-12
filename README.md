# NETO — Network Endpoint & Topology Overview

NETO is a self-hosted web application that discovers, maps, and visualizes a multi-VLAN homelab network, combining **Ubiquiti UniFi Topology** visual polish with **Cisco Packet Tracer** freeform diagramming, zone grouping, and inline labelling tools.

## Features

- **UniFi-Style Device Cards & Links:** Dark cards with hardware SVG icons, live status LEDs (`online`, `degraded`, `offline`), VLAN color pills, active service count badges, and distinct edge styles (`trunk`, `ethernet`, `wifi`, `virtual_bridge`).
- **Dual Layout Engine:** Switch between **Auto-Tree** (`dagre` Top-Down / Left-Right), **Cluster Force** (`fCoSE`), and **Freeform Canvas** (`preset` with 20px Snap-to-Grid, node pinning, and persistent `(canvas_x, canvas_y)` coordinates in PostgreSQL).
- **Packet Tracer Tools:** Create resizable, color-tinted **Zone Containers**, drop **Freeform Annotations**, collapse/expand hypervisors (`+N guests`) and zones, Shift+Drag multi-select with alignment/distribution tools, and double-click any node, edge, zone, or note for inline editing.
- **Right-Hand Inspector & Search:** View MACs, cross-VLAN IPs, switch ports, Wi-Fi SSID/BSSID/RSSI, clickable probed HTTP/HTTPS services with TLS expiry countdowns, editable notes, and acknowledgeable state-change events.
- **Blast-Radius Simulator:** Click **Blast** on any node or any occupied port on the **Switch Port Faceplate** to highlight all downstream VMs, LXCs, APs, and web services that will drop offline.
- **IPAM Subnet Heatmap & Collision Guard:** Visual 16×16 (`0–255`) CIDR grid per `/24` VLAN showing Gateway, Static, DHCP, Stale, Free, and Collision IPs with one-click next-free-static suggestion.
- **MAC Randomization & Rogue Device Triage:** Detects locally administered (LAA) randomized MACs, hides ephemeral Wi-Fi clients on demand, and provides a Triage queue (`Trust` / `Ephemeral` / `Quarantine`).
- **Reverse-Proxy, Docker & Firewall Overlays:** Maps Nginx / Traefik / Cloudflare Tunnel domains alongside raw sockets, inspects Docker/Podman containers on host nodes, and displays the OPNsense 5×5 inter-VLAN firewall matrix.
- **Live Link Latency Sparklines, Drift Alerts, Snapshots & Export:** 24h RTT/jitter/loss sparklines on edge hover, MAC-to-IP conflict & VLAN-hop drift events (+ optional webhook), Topology Time-Travel Snapshots/Diff, and one-click Mermaid / Obsidian Markdown export.
- **Modular Read-Only Collectors:** OPNsense (ARP/DHCP/Unbound), Proxmox VE (`PVEAuditor` cluster resources), Managed Switch SNMP (`IF-MIB`/`BRIDGE-MIB`/`Q-BRIDGE-MIB`), UniFi Controller (`stat/device` + `stat/sta`), Reverse-Proxy configs, Docker Engine API, and async TCP/HTTP/TLS/latency probers.

## Quick Start (Docker Compose)

```bash
cp .env.example .env
# Edit .env with your PostgreSQL password and optional collector credentials
docker compose up -d --build
```

Populate the 5-VLAN homelab demo topology:

```bash
docker compose exec neto-app python -m app.cli --seed-demo
```

Open `http://localhost:8000` in your browser (or click **Seed Demo** in the top toolbar).

## Local Development

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

python -m app.cli --seed-demo
uvicorn app.main:app --reload
```

Run tests:

```bash
pytest -v
```
