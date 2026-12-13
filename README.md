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
- **WebGUI Collector Setup Wizard:** Configure the built-in **Subnet Scanner**, **OPNsense**, **Proxmox VE**, **Managed Switch SNMP**, **UniFi Controller**, **Reverse Proxy**, **Docker Hosts**, and **Webhook Alerts** directly from the **Setup** button in the browser with step-by-step guides and connection testing.

## Deployment (Docker Compose)

> **Proxmox LXC Prerequisite:** Create an unprivileged Ubuntu 24.04 / Debian 12 LXC with **Nesting** enabled (`Options → Features → nesting=1`) and Docker + Docker Compose installed.

1. Clone and start NETO (no `.env` edits required):
   ```bash
   git clone https://github.com/gunnhil25/NETO.git
   cd NETO
   docker compose pull && docker compose up -d
   ```
2. Open `http://<server-ip>:8000` in your browser. On first launch, NETO opens a guided **Setup Page** where you can enter your Subnet CIDRs, OPNsense / Proxmox / SNMP / UniFi credentials, test connections, and click **Save & Start Scanning** directly into the dashboard (or load the 5-VLAN demo).

*(Optional)* If you want to customize `POSTGRES_PASSWORD` or `APP_PORT`, copy `.env.example` to `.env` before starting (`cp .env.example .env`).

### Updating
```bash
docker compose pull && docker compose up -d
```

> [!TIP]
> **Firewall / VLAN Tip:** Allow read-only egress from NETO to your OPNsense API (`443`), Proxmox (`8006`), UniFi (`8443`), Switch SNMP (`udp/161`), and any subnets you want to probe.

## Local Development & Tests

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -v
```
