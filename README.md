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
> **Firewall / VLAN Tip:** Allow read-only egress from NETO to your OPNsense API (`443`), Proxmox (`8006`), UniFi (`8443`/`443`), Switch SNMP (`udp/161`), and any subnets you want to probe.

---

## Collector Setup Guides

All collectors can be configured, tested, and enabled directly in the browser via the **First-Time Setup Page** or the **Setup** button in the top bar.

### 1. Subnet Scanner (Zero-Config Discovery)
Best starting point—discovers active hosts on any IPv4 subnet without needing external API credentials.
1. Open **Setup → Subnet Scanner** and enable the collector.
2. Enter one or more comma-separated IPv4 CIDRs (e.g. `10.32.0.0/24` or `10.10.10.0/24, 10.10.20.0/24`).
3. Ensure NETO's LXC/host firewall allows TCP/ICMP probes to those subnets.
4. Click **Test Connection** → **Save & Scan Now**.

### 2. OPNsense (ARP, Dnsmasq/ISC/Kea DHCP & DNS)
1. **Create a group & user (recommended):**
   - In OPNsense Web UI, go to **System → Access → Groups**, click **`+`**, name it `neto-ro`, and save.
   - Click the **Edit** icon on `neto-ro` → **Assigned Privileges** and select **only** these (leave `Log File`, `Access Lists`, `Advanced`, `General` unchecked):
     - `Diagnostics: ARP Table` *(required)*
     - **DHCP (pick what you run):**
       - **Dnsmasq DHCP/DNS:** `Services: Dnsmasq DNS/DHCP: Settings` *(covers `/api/dnsmasq/leases/search` and static hosts)*
       - **ISC DHCPv4:** `Services: DHCPv4: Leases`
       - **Kea DHCP:** `Services: Kea DHCP`
     - **Unbound DNS** *(if used)*: `Services: Unbound DNS: Edit Host and Domain Override`
   - Go to **System → Access → Users**, click **`+`**, create user `neto`, add it to `neto-ro`, and **Save**.
2. **Generate the API key:**
   - Edit the `neto` user, scroll down to **API keys**, and click **`+`**.
   - Your browser downloads a `.txt` file containing `key=...` and `secret=...`. Click **Save**.
3. **Enter in NETO:**
   - **OPNsense URL:** `https://<opnsense-ip>`
   - **API Key** & **API Secret** from the downloaded file
   - Leave **Verify TLS Certificate** unchecked if OPNsense uses its default self-signed cert, then click **Test Connection**.

### 3. Proxmox VE (Hypervisor → VM & LXC Mapping)
1. In Proxmox Datacenter UI, go to **Datacenter → Permissions → API Tokens** and click **Add**.
2. Choose User `root@pam` (or a dedicated user) and Token ID `neto-auditor`.
   - If **Privilege Separation** is checked, also go to **Datacenter → Permissions → Add → API Token Permission**, select path `/`, your token `root@pam!neto-auditor`, and role **`PVEAuditor`** (read-only).
3. Copy the Token Secret UUID shown once on creation.
4. **Enter in NETO:**
   - **Proxmox URL:** `https://<pve-ip>:8006`
   - **Token ID:** `root@pam!neto-auditor`
   - **Token Secret:** `<uuid-secret>`
   - Leave **Verify TLS Certificate** unchecked for self-signed certs, then click **Test Connection**.

### 4. Managed Switch (SNMP Port-to-MAC Mapping)
1. On your managed switch (Cisco, UniFi, TP-Link Omada, MikroTik, etc.), enable **SNMP v2c** with a read-only community string (e.g. `public` or a custom string).
2. Allow **UDP port `161`** from NETO's IP to your switch management IP.
3. **Enter in NETO:**
   - **Switch IP / Hostname:** e.g. `10.10.10.2`
   - **SNMP Port:** `161`
   - **Community String:** your read-only SNMP v2c community string
   - **SNMP Version:** `2c`

### 5. UniFi Controller / UniFi OS (Wi-Fi AP & Client RSSI)
1. In UniFi Network, go to **Settings → Admins & Users** and create a **Local-Only** admin with **View Only / Read-Only** permissions (do not use a Ubiquiti cloud/SSO account with MFA).
2. **Enter in NETO:**
   - **Controller URL:** `https://<unifi-ip>:8443` (self-hosted controller) or `https://<udm-ip>` (UniFi OS console)
   - **Local Read-Only Username** & **Password**
   - **Site Name:** `default` (unless you created a custom site)
   - Leave **Verify TLS Certificate** unchecked for self-signed certs.

### 6. Reverse Proxy & Cloudflare Tunnels (Friendly Domain Overlay)
Overlays friendly domains (like `grafana.yourdomain.com`) alongside raw `IP:Port` sockets.
- **Traefik:** Enable Traefik's read-only HTTP API (e.g. `--api.insecure=true` on a trusted VLAN) and enter `http://<traefik-ip>:8080`.
- **Nginx / Cloudflare Tunnel:** Bind-mount your config folder/file into `neto-app` in `docker-compose.yml` (under `volumes:`, e.g. `/path/to/nginx/conf.d:/etc/nginx/conf.d:ro` or `/path/to/cloudflared/config.yml:/etc/cloudflared/config.yml:ro`) and enter the container path in NETO.

### 7. Docker / Podman Hosts (Container Inventory Overlay)
1. On each Docker host you want to inspect, run a read-only socket proxy such as `tecnativa/docker-socket-proxy` with `CONTAINERS=1` on port `2375` (restrict access to NETO's IP via firewall).
2. **Enter in NETO:** A JSON array mapping each host's NETO hostname to its proxy URL:
   ```json
   [{"node_hostname":"docker-host-vm","api_url":"http://10.10.20.21:2375"}]
   ```

### 8. Drift Webhook Alerts (Discord / Slack / ntfy)
1. Create an incoming webhook URL in Discord (**Channel Settings → Integrations → Webhooks**), Slack, or your self-hosted ntfy server.
2. Paste the URL under **Setup → Drift Webhook Alerts**, enable it, and click **Test Connection** to send a test alert.

---

## Local Development & Tests

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -v
```
