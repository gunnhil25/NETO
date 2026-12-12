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
docker compose pull
docker compose up -d
```

To build from local source instead of pulling the prebuilt GHCR image:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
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

---

## Deployment Guides

NETO's collectors use standard Layer-3 HTTP/HTTPS, SNMP (`UDP/161`), and TCP socket checks (no raw packet capture or `CAP_NET_RAW` required), so it runs cleanly inside an **unprivileged Proxmox LXC** or directly on **Windows 11**.

### Proxmox LXC Deployment

#### Option A — Docker Compose inside an LXC (Recommended)
1. Create an **unprivileged** Ubuntu 24.04 or Debian 12 LXC in Proxmox with **Nesting** enabled (`Options → Features → nesting=1`).
2. Install Docker & Docker Compose in the LXC, then clone and start NETO:
   ```bash
   git clone https://github.com/gunnhil25/NETO.git
   cd NETO
   cp .env.example .env
   # Edit .env: set POSTGRES_PASSWORD and your OPNsense / Proxmox / SNMP / UniFi credentials
   docker compose pull
   docker compose up -d
   docker compose exec neto-app python -m app.cli --seed-demo   # optional demo data
   ```
   To update later without pulling git or rebuilding:
   ```bash
   docker compose pull && docker compose up -d
   ```
3. Open `http://<lxc-ip>:8000`.

#### Option B — Native Python + PostgreSQL (Lightest Footprint, No Docker)
1. Install packages in the LXC:
   ```bash
   sudo apt update && sudo apt install -y git python3 python3-venv postgresql
   ```
2. Create a PostgreSQL user & database (`neto`), clone the repo, and install dependencies:
   ```bash
   git clone https://github.com/gunnhil25/NETO.git
   cd NETO
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   cp .env.example .env
   # Set DATABASE_URL=postgresql+asyncpg://neto:<password>@localhost:5432/neto in .env
   .venv/bin/alembic upgrade head
   ```
3. Run via `systemd` (`/etc/systemd/system/neto.service`):
   ```ini
   [Unit]
   Description=NETO Topology Service
   After=network.target postgresql.service

   [Service]
   WorkingDirectory=/opt/NETO
   EnvironmentFile=/opt/NETO/.env
   ExecStart=/opt/NETO/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
   Restart=always

   [Install]
   WantedBy=multi-user.target
   ```

> [!TIP]
> **OPNsense / VLAN Firewall Tip:** Place the LXC on your Servers/Lab VLAN (e.g. VLAN 20) and allow read-only egress from the NETO LXC to OPNsense (`443`), Proxmox (`8006`), UniFi (`8443`), Managed Switch SNMP (`udp/161`), and target VLANs you want the async service/latency prober to check.

---

### Windows 11 Deployment

#### Option A — Full Stack with PostgreSQL (Docker Desktop)
```powershell
git clone https://github.com/gunnhil25/NETO.git
cd NETO
copy .env.example .env
docker compose pull
docker compose up -d
docker compose exec neto-app python -m app.cli --seed-demo
```

#### Option B — Instant Local Run with SQLite (No Docker Needed)
When `.env` does not override `DATABASE_URL`, NETO defaults to a local `neto.db` SQLite file:
```powershell
cd NETO
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe -m app.cli --seed-demo
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000 --reload
```
Open `http://localhost:8000` in your browser.
