import { api } from "./api.js";

const COLLECTOR_CATALOG = [
  {
    key: "subnet_scanner",
    title: "Subnet Scanner",
    desc: "Zero-config TCP/ICMP host & rDNS scanner for any IPv4 subnet.",
    steps: [
      "Enter one or more comma-separated IPv4 CIDR subnets (e.g. <code>10.32.0.0/24</code> or <code>10.10.10.0/24, 10.10.20.0/24</code>).",
      "Ensure your LXC/firewall allows TCP/ICMP probes from NETO to those subnets.",
      "Enable this collector and click <strong>Test Connection</strong> or <strong>Save &amp; Start Scanning</strong>.",
    ],
    fields: [
      { name: "subnet_scan_cidrs", label: "Subnets (comma-separated CIDRs)", type: "text", placeholder: "10.32.0.0/24, 10.10.20.0/24" },
    ],
  },
  {
    key: "opnsense",
    title: "OPNsense",
    desc: "Polls ARP table, DHCP leases (Dnsmasq, ISC & Kea), and DNS overrides for MACs, OUIs & VLANs.",
    steps: [
      "In OPNsense Web UI, open <strong>System &rarr; Access &rarr; Groups</strong> and create a group (e.g. <code>neto-ro</code>) with <code>Diagnostics: ARP Table</code> plus your DHCP/DNS privilege: <code>Services: Dnsmasq DNS/DHCP: Settings</code> (for Dnsmasq), <code>Services: DHCPv4: Leases</code> (for ISC), or <code>Services: Kea DHCP</code> (for Kea), and <code>Services: Unbound DNS: Edit Host and Domain Override</code> (if using Unbound).",
      "Open <strong>System &rarr; Access &rarr; Users</strong>, create user <code>neto</code>, add it to <code>neto-ro</code>, and click <strong>Create and download API key</strong>.",
      "Paste your OPNsense URL, API Key, and API Secret below, then click <strong>Test Connection</strong>.",
    ],
    fields: [
      { name: "opnsense_url", label: "OPNsense URL", type: "text", placeholder: "https://10.10.10.1" },
      { name: "opnsense_api_key", label: "API Key", type: "text", placeholder: "OPNsense API key" },
      { name: "opnsense_api_secret", label: "API Secret", type: "password", placeholder: "OPNsense API secret" },
      { name: "opnsense_verify_ssl", label: "Verify TLS Certificate", type: "checkbox" },
    ],
  },
  {
    key: "proxmox",
    title: "Proxmox VE",
    desc: "Maps physical Proxmox hypervisors and attaches child QEMU VMs & LXC containers.",
    steps: [
      "In Proxmox UI, go to <strong>Datacenter &rarr; Permissions &rarr; API Tokens</strong> and click <strong>Add</strong>.",
      "Select user <code>root@pam</code>, enter Token ID <code>neto-auditor</code>, and (if Privilege Separation is checked) grant <code>PVEAuditor</code> on path <code>/</code> under <strong>Permissions</strong>.",
      "Enter your Proxmox URL (<code>https://ip:8006</code>), full Token ID (<code>root@pam!neto-auditor</code>), and Token Secret UUID below.",
    ],
    fields: [
      { name: "proxmox_url", label: "Proxmox URL", type: "text", placeholder: "https://10.10.20.10:8006" },
      { name: "proxmox_token_id", label: "Token ID", type: "text", placeholder: "root@pam!neto-auditor" },
      { name: "proxmox_token_secret", label: "Token Secret", type: "password", placeholder: "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx" },
      { name: "proxmox_verify_ssl", label: "Verify TLS Certificate", type: "checkbox" },
    ],
  },
  {
    key: "snmp_switch",
    title: "Managed Switch (SNMP)",
    desc: "Walks IF-MIB, BRIDGE-MIB & Q-BRIDGE-MIB to map physical switch ports to MACs.",
    steps: [
      "On your managed switch (Cisco / UniFi / Omada / MikroTik), enable <strong>SNMP v2c</strong> with a read-only community string.",
      "Permit <code>UDP/161</code> traffic from NETO's IP to your switch management IP.",
      "Enter the switch IP and community string below, then click <strong>Test Connection</strong>.",
    ],
    fields: [
      { name: "snmp_host", label: "Switch IP / Hostname", type: "text", placeholder: "10.10.10.2" },
      { name: "snmp_port", label: "SNMP Port", type: "number", placeholder: "161" },
      { name: "snmp_community", label: "Community String", type: "password", placeholder: "public" },
      { name: "snmp_version", label: "SNMP Version", type: "text", placeholder: "2c" },
    ],
  },
  {
    key: "unifi",
    title: "UniFi Controller",
    desc: "Polls APs and wireless station RSSI/SSID associations (stat/device & stat/sta).",
    steps: [
      "In UniFi Network, go to <strong>Settings &rarr; Admins &amp; Users</strong> and create a <strong>Local-Only Read-Only</strong> admin (no cloud MFA).",
      "Use <code>https://&lt;ip&gt;:8443</code> for self-hosted controllers (or port <code>443</code> for UniFi OS consoles).",
      "Enter URL, username, password, and site name (<code>default</code>) below.",
    ],
    fields: [
      { name: "unifi_url", label: "Controller URL", type: "text", placeholder: "https://10.10.10.3:8443" },
      { name: "unifi_username", label: "Local Read-Only Username", type: "text", placeholder: "neto-ro" },
      { name: "unifi_password", label: "Password", type: "password", placeholder: "Password" },
      { name: "unifi_site", label: "Site Name", type: "text", placeholder: "default" },
      { name: "unifi_verify_ssl", label: "Verify TLS Certificate", type: "checkbox" },
    ],
  },
  {
    key: "reverse_proxy",
    title: "Reverse Proxy & Tunnels",
    desc: "Overlays friendly domains (Traefik, Nginx, Cloudflare Tunnel) onto service cards.",
    steps: [
      "For <strong>Traefik</strong>, enable its read-only HTTP API and enter <code>http://&lt;traefik-ip&gt;:8080</code>.",
      "For <strong>Nginx</strong> or <strong>Cloudflare Tunnel</strong>, bind-mount the config path into <code>neto-app</code> and enter the container path.",
    ],
    fields: [
      { name: "traefik_api_url", label: "Traefik API URL (optional)", type: "text", placeholder: "http://10.10.20.20:8080" },
      { name: "nginx_config_dir", label: "Nginx Config Dir (optional)", type: "text", placeholder: "/etc/nginx/conf.d" },
      { name: "cloudflare_tunnel_config", label: "Cloudflared config.yml Path (optional)", type: "text", placeholder: "/etc/cloudflared/config.yml" },
    ],
  },
  {
    key: "docker_host",
    title: "Docker / Podman Hosts",
    desc: "Lists running containers and published ports inside VM/server inspector drawers.",
    steps: [
      "Deploy a read-only Docker socket proxy (e.g. <code>tecnativa/docker-socket-proxy</code> with <code>CONTAINERS=1</code>) on your Docker host.",
      "Provide a JSON array mapping each host's NETO hostname to its API URL.",
    ],
    fields: [
      { name: "docker_hosts_json", label: "Docker Hosts JSON Array", type: "textarea", placeholder: '[{"node_hostname":"docker-host-vm","api_url":"http://10.10.20.21:2375"}]' },
    ],
  },
  {
    key: "alerts",
    title: "Drift Webhook Alerts",
    desc: "Pushes Discord, Slack, or ntfy notifications on MAC/IP conflicts, VLAN hops & rogue MACs.",
    steps: [
      "Create an incoming webhook URL in Discord, Slack, or your self-hosted ntfy server.",
      "Paste the URL below, enable alerts, and click <strong>Test Connection</strong> to send a test message.",
    ],
    fields: [
      { name: "webhook_url", label: "Webhook URL", type: "password", placeholder: "https://discord.com/api/webhooks/..." },
    ],
  },
];

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export class FeatureModals {
  constructor(callbacks) {
    this.cb = callbacks;
    this.backdrop = document.getElementById("feature-modal-backdrop");
    this.titleEl = document.getElementById("feature-modal-title");
    this.bodyEl = document.getElementById("feature-modal-body");

    document.getElementById("feature-modal-close").addEventListener("click", () => this.close());
    this.backdrop.addEventListener("click", (e) => {
      if (e.target === this.backdrop) this.close();
    });
  }

  close() {
    this.backdrop.classList.add("hidden");
    this.bodyEl.innerHTML = "";
  }

  // 1. IPAM Subnet Heatmap & Collision Guard
  async openIpam() {
    this.titleEl.textContent = "IPAM Subnet Heatmap & Collision Guard";
    this.bodyEl.innerHTML = `<div class="svc-meta">Loading /24 VLAN heatmaps...</div>`;
    this.backdrop.classList.remove("hidden");

    const heatmaps = await api.getIpamHeatmap();
    if (!heatmaps.length) {
      this.bodyEl.innerHTML = `<div class="svc-meta">No IPv4 /24 VLANs configured.</div>`;
      return;
    }

    let activeIdx = 0;
    const renderTab = () => {
      const hm = heatmaps[activeIdx];
      const tabsHtml = heatmaps
        .map(
          (v, idx) => `<button class="vlan-pill ${idx === activeIdx ? "active" : ""}" data-ipam-tab="${idx}">
            <span class="vlan-dot" style="background:${esc(v.color_hex)}"></span>
            VLAN ${v.vlan_tag} (${esc(v.name)})
          </button>`
        )
        .join("");

      const conflictBanner = hm.conflict_ips.length
        ? `<div class="event-row" style="border:1px solid #ef4444;background:rgba(239,68,68,0.14);">
            <strong>IP Collision Detected:</strong> <span class="mono">${esc(
              hm.conflict_ips.join(", ")
            )}</span>
          </div>`
        : "";

      const cellsHtml = hm.cells
        .map((c) => {
          const tip = [
            c.ip_address,
            c.state.toUpperCase(),
            c.hostname ? `Host: ${c.hostname}` : null,
            c.mac_addresses.length ? `MACs: ${c.mac_addresses.join(", ")}` : null,
            c.dns_name ? `DNS: ${c.dns_name}` : null,
          ]
            .filter(Boolean)
            .join(" | ");
          return `<div class="ipam-cell ipam-${c.state}" data-ipam-node="${
            c.node_id || ""
          }" title="${esc(tip)}">.${c.octet}</div>`;
        })
        .join("");

      this.bodyEl.innerHTML = `
        <div class="ipam-tabs">${tabsHtml}</div>
        ${conflictBanner}
        <div class="ipam-summary">
          <div>
            <strong>${esc(hm.cidr)}</strong> &bull; Used: <strong>${hm.used_count}</strong> &bull; Free: <strong>${hm.free_count}</strong>
          </div>
          <div style="display:flex;align-items:center;gap:8px;">
            ${
              hm.next_free_static
                ? `<span class="svc-meta mono">Next Static: <strong>${esc(
                    hm.next_free_static
                  )}</strong></span>
                   <button id="btn-copy-next-ip" class="btn btn-primary">Copy IP</button>`
                : ""
            }
          </div>
        </div>
        <div style="display:flex;gap:10px;flex-wrap:wrap;font-size:11px;color:var(--text-secondary);">
          <span><i class="ipam-cell ipam-gateway" style="padding:1px 6px;">GW</i> Gateway</span>
          <span><i class="ipam-cell ipam-static" style="padding:1px 6px;">ST</i> Static</span>
          <span><i class="ipam-cell ipam-dhcp" style="padding:1px 6px;">DH</i> DHCP</span>
          <span><i class="ipam-cell ipam-stale" style="padding:1px 6px;">OF</i> Stale/Offline</span>
          <span><i class="ipam-cell ipam-conflict" style="padding:1px 6px;">!!</i> Collision</span>
          <span><i class="ipam-cell ipam-free" style="padding:1px 6px;">..</i> Free</span>
        </div>
        <div class="ipam-grid">${cellsHtml}</div>
      `;

      this.bodyEl.querySelectorAll("[data-ipam-tab]").forEach((btn) => {
        btn.onclick = () => {
          activeIdx = Number(btn.dataset.ipamTab);
          renderTab();
        };
      });

      const copyBtn = this.bodyEl.querySelector("#btn-copy-next-ip");
      if (copyBtn && hm.next_free_static) {
        copyBtn.onclick = async () => {
          await navigator.clipboard?.writeText(hm.next_free_static);
          this.cb.onToast(`Copied ${hm.next_free_static} to clipboard`);
        };
      }

      this.bodyEl.querySelectorAll("[data-ipam-node]").forEach((cell) => {
        const nid = Number(cell.dataset.ipamNode);
        if (nid) {
          cell.onclick = () => {
            this.close();
            this.cb.onFocusNode(nid);
          };
        }
      });
    };
    renderTab();
  }

  // 2. MAC Randomization & Rogue Device Triage
  async openTriage() {
    this.titleEl.textContent = "MAC Randomization & Rogue Device Triage";
    this.backdrop.classList.remove("hidden");

    const render = async () => {
      const devices = await api.getTriage();
      if (!devices.length) {
        this.bodyEl.innerHTML = `<div class="svc-meta">All discovered devices are trusted and verified.</div>`;
        return;
      }

      this.bodyEl.innerHTML =
        `<div style="display:flex;justify-content:space-between;align-items:center;">
          <span class="svc-meta">${devices.length} device(s) in triage</span>
          <button id="btn-trust-all-hw" class="btn btn-primary">Trust All Hardware MACs</button>
        </div>` +
        devices
          .map((n) => {
            const macs = (n.interfaces || [])
              .map((i) => `${i.mac_address}${i.is_randomized_mac ? " (LAA/Random)" : ""}`)
              .join(", ");
          const ips = (n.interfaces || [])
            .flatMap((i) => i.ip_addresses || [])
            .map((ip) => ip.ip_address)
            .join(", ");
          return `<div class="event-row" style="align-items:center;">
            <div>
              <strong>${esc(n.custom_label || n.hostname)}</strong>
              <span class="uc-mini-tag ${
                n.trust_status === "ephemeral" ? "uc-tag-rand" : "uc-tag-rogue"
              }" style="margin-left:6px;">${esc(n.trust_status)}</span>
              <div class="svc-meta mono">${esc(macs)} &bull; ${esc(ips || "no IP")}</div>
              <div class="svc-meta">${esc(n.vendor_oui || "Unknown OUI")} ${
            n.notes ? `• ${esc(n.notes)}` : ""
          }</div>
            </div>
            <div style="display:flex;gap:6px;">
              <button class="btn btn-primary" data-trust-id="${n.id}" data-trust="trusted">Trust</button>
              <button class="btn btn-secondary" data-trust-id="${n.id}" data-trust="ephemeral">Ephemeral</button>
              <button class="btn btn-danger" data-trust-id="${n.id}" data-trust="quarantined">Quarantine</button>
            </div>
          </div>`;
        })
        .join("");

      const trustAllBtn = this.bodyEl.querySelector("#btn-trust-all-hw");
      if (trustAllBtn) {
        trustAllBtn.onclick = async () => {
          const res = await api.trustAllHardware();
          this.cb.onToast(`Trusted ${res.trusted || 0} hardware device(s)`);
          await this.cb.onRefresh();
          await render();
        };
      }

      this.bodyEl.querySelectorAll("[data-trust-id]").forEach((btn) => {
        btn.onclick = async () => {
          await api.setNodeTrust(Number(btn.dataset.trustId), btn.dataset.trust);
          this.cb.onToast(`Updated trust status -> ${btn.dataset.trust}`);
          await this.cb.onRefresh();
          await render();
        };
      });
    };
    await render();
  }

  // 3. Inter-VLAN Firewall Matrix
  async openFirewallMatrix() {
    this.titleEl.textContent = "OPNsense Inter-VLAN Firewall Matrix";
    this.backdrop.classList.remove("hidden");
    const data = await api.getFirewallMatrix();
    const vlans = data.vlans || [];
    const rules = data.rules || [];

    const ruleMap = new Map();
    for (const r of rules) {
      ruleMap.set(`${r.source_vlan_id}->${r.dest_vlan_id}`, r);
    }

    const headerCols = vlans
      .map(
        (v) =>
          `<th><span class="vlan-dot" style="background:${esc(
            v.color_hex
          )};display:inline-block;margin-right:4px;"></span>V${v.vlan_tag}<br/><span class="svc-meta">${esc(
            v.name
          )}</span></th>`
      )
      .join("");

    const rowsHtml = vlans
      .map((src) => {
        const cells = vlans
          .map((dst) => {
            if (src.id === dst.id) {
              return `<td class="fw-self">Intra-VLAN</td>`;
            }
            const r = ruleMap.get(`${src.id}->${dst.id}`);
            if (!r) {
              return `<td class="fw-block" title="Default deny">BLOCK</td>`;
            }
            const cls = r.action === "allow" ? "fw-allow" : "fw-block";
            const portInfo = r.port_range === "any" ? "any" : `${r.protocol}/${r.port_range}`;
            return `<td class="${cls}" title="${esc(r.description || "")}">
              ${esc(r.action.toUpperCase())}<br/><span class="svc-meta mono">${esc(portInfo)}</span>
            </td>`;
          })
          .join("");
        return `<tr><th>From V${src.vlan_tag} (${esc(src.name)})</th>${cells}</tr>`;
      })
      .join("");

    this.bodyEl.innerHTML = `
      <div class="svc-meta">Row = Source VLAN &rarr; Column = Destination VLAN. Hover cells for OPNsense rule descriptions.</div>
      <table class="fw-table">
        <thead><tr><th>Source \\ Dest</th>${headerCols}</tr></thead>
        <tbody>${rowsHtml}</tbody>
      </table>
    `;
  }

  // 4. Topology Snapshots & Time-Travel Diff
  async openSnapshots() {
    this.titleEl.textContent = "Topology Snapshots & Time-Travel Diff";
    this.backdrop.classList.remove("hidden");

    const render = async () => {
      const snaps = await api.getSnapshots();
      const listHtml = snaps.length
        ? snaps
            .map(
              (s) => `<div class="event-row" style="align-items:center;">
                <div>
                  <strong>${esc(s.label)}</strong>
                  <div class="svc-meta mono">${new Date(s.created_at).toLocaleString()} &bull; ${
                s.node_count
              } nodes</div>
                </div>
                <div style="display:flex;gap:6px;">
                  <button class="btn btn-primary" data-snap-diff="${s.id}">Compare on Map</button>
                  <button class="btn btn-danger" data-snap-del="${s.id}">Delete</button>
                </div>
              </div>`
            )
            .join("")
        : `<div class="svc-meta">No snapshots saved yet.</div>`;

      this.bodyEl.innerHTML = `
        <form id="snap-create-form" style="display:flex;gap:8px;">
          <input class="form-input" style="flex:1;" name="label" required placeholder="Snapshot label (e.g. Before Proxmox 8.4 kernel upgrade)" />
          <button type="submit" class="btn btn-primary">Capture Snapshot</button>
        </form>
        <div id="snap-diff-detail"></div>
        <div>${listHtml}</div>
      `;

      this.bodyEl.querySelector("#snap-create-form").onsubmit = async (e) => {
        e.preventDefault();
        const label = new FormData(e.target).get("label");
        await api.createSnapshot(label);
        this.cb.onToast(`Saved snapshot "${label}"`);
        await render();
      };

      this.bodyEl.querySelectorAll("[data-snap-diff]").forEach((btn) => {
        btn.onclick = async () => {
          const diff = await api.diffSnapshot(Number(btn.dataset.snapDiff));
          this.cb.onApplyDiffOverlay(diff);
          this.close();
        };
      });

      this.bodyEl.querySelectorAll("[data-snap-del]").forEach((btn) => {
        btn.onclick = async () => {
          await api.deleteSnapshot(Number(btn.dataset.snapDel));
          await render();
        };
      });
    };
    await render();
  }

  // 5. One-Click Obsidian / Mermaid Export
  openExport(topology, activeFilters) {
    this.titleEl.textContent = "Export Topology — Mermaid & Obsidian Markdown";
    this.backdrop.classList.remove("hidden");

    const vlanMap = new Map(topology.vlans.map((v) => [v.id, v]));
    const zoneMap = new Map(topology.zones.map((z) => [z.id, z]));

    const visibleNodes = topology.nodes.filter((n) => {
      if (!activeFilters.showOffline && !n.is_online) return false;
      return true;
    });
    const visibleIds = new Set(visibleNodes.map((n) => n.id));

    // Mermaid Flowchart TD
    const mLines = ["```mermaid", "flowchart TD"];
    const byZone = new Map();
    const unzoned = [];
    for (const n of visibleNodes) {
      if (n.zone_id && zoneMap.has(n.zone_id)) {
        const arr = byZone.get(n.zone_id) || [];
        arr.push(n);
        byZone.set(n.zone_id, arr);
      } else {
        unzoned.push(n);
      }
    }

    const fmtNode = (n) => {
      const ip = n.interfaces?.[0]?.ip_addresses?.[0]?.ip_address || "";
      const lbl = `${n.custom_label || n.hostname}${ip ? `\\n${ip}` : ""}`.replace(/"/g, "'");
      return `  n${n.id}["${lbl}"]`;
    };

    for (const [zid, nodes] of byZone.entries()) {
      const z = zoneMap.get(zid);
      mLines.push(`  subgraph z${zid}["${z.name.replace(/"/g, "'")}"]`);
      nodes.forEach((n) => mLines.push("  " + fmtNode(n)));
      mLines.push("  end");
    }
    unzoned.forEach((n) => mLines.push(fmtNode(n)));

    for (const l of topology.links) {
      if (!visibleIds.has(l.source_node_id) || !visibleIds.has(l.target_node_id)) continue;
      const lbl = (l.custom_label || l.port_label || l.link_type).replace(/"/g, "'");
      const arrow =
        l.link_type === "trunk"
          ? "==="
          : l.link_type === "wifi" || l.link_type === "virtual_bridge"
          ? "-.-"
          : "---";
      mLines.push(`  n${l.source_node_id} ${arrow}|"${lbl}"| n${l.target_node_id}`);
    }
    mLines.push("```");
    const mermaidText = mLines.join("\n");

    // Obsidian Markdown Inventory Table
    const mdLines = [
      `# NETO Homelab Inventory (${new Date().toISOString().slice(0, 10)})`,
      "",
      "| Hostname | Type | Status | Zone | IP(s) | VLAN | Routes / Services |",
      "|---|---|---|---|---|---|---|",
    ];
    for (const n of visibleNodes) {
      const ips = [];
      const vlans = new Set();
      const svcs = [];
      for (const ifc of n.interfaces || []) {
        for (const ip of ifc.ip_addresses || []) {
          ips.push(ip.ip_address);
          const v = vlanMap.get(ip.vlan_id);
          if (v) vlans.add(`V${v.vlan_tag}`);
          for (const s of ip.services || []) {
            svcs.push(`${s.port}/${s.service_name || s.protocol}`);
          }
        }
      }
      for (const r of n.proxy_routes || []) {
        svcs.push(r.domain);
      }
      const zName = n.zone_id ? zoneMap.get(n.zone_id)?.name || "" : "—";
      mdLines.push(
        `| ${n.custom_label || n.hostname} | ${n.node_type} | ${n.status} | ${zName} | ${
          ips.join(", ") || "—"
        } | ${Array.from(vlans).join(", ") || "—"} | ${svcs.join(", ") || "—"} |`
      );
    }
    const markdownText = mdLines.join("\n");

    let mode = "mermaid";
    const render = () => {
      const content = mode === "mermaid" ? mermaidText : markdownText;
      this.bodyEl.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <div style="display:flex;gap:6px;">
            <button id="exp-tab-mermaid" class="toggle-btn ${
              mode === "mermaid" ? "active" : ""
            }">Mermaid Diagram</button>
            <button id="exp-tab-md" class="toggle-btn ${
              mode === "markdown" ? "active" : ""
            }">Obsidian Markdown Table</button>
          </div>
          <div style="display:flex;gap:8px;">
            <button id="exp-copy" class="btn btn-primary">Copy</button>
            <button id="exp-dl" class="btn btn-secondary">Download .md</button>
          </div>
        </div>
        <textarea id="exp-textarea" class="export-pre" readonly></textarea>
      `;
      this.bodyEl.querySelector("#exp-textarea").value = content;
      this.bodyEl.querySelector("#exp-tab-mermaid").onclick = () => {
        mode = "mermaid";
        render();
      };
      this.bodyEl.querySelector("#exp-tab-md").onclick = () => {
        mode = "markdown";
        render();
      };
      this.bodyEl.querySelector("#exp-copy").onclick = async () => {
        await navigator.clipboard?.writeText(content);
        this.cb.onToast("Copied export to clipboard");
      };
      this.bodyEl.querySelector("#exp-dl").onclick = () => {
        const blob = new Blob([content], { type: "text/markdown" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = mode === "mermaid" ? "neto-topology.md" : "neto-inventory.md";
        a.click();
      };
    };
    render();
  }

  // 6. Collector Setup Wizard, Step-by-Step Guides & Quick Scan
  async openCollectors() {
    this.titleEl.textContent = "Collector Setup Wizard & Step-by-Step Guide";
    this.backdrop.classList.remove("hidden");

    const CATALOG = COLLECTOR_CATALOG;

    let activeKey = "subnet_scanner";
    let testFeedback = null;

    const render = async () => {
      this.bodyEl.innerHTML = `<div class="svc-meta">Loading collector settings...</div>`;
      let status, configs;
      try {
        [status, configs] = await Promise.all([
          api.getDiscoveryStatus(),
          api.getCollectorConfigs(),
        ]);
      } catch (err) {
        this.bodyEl.innerHTML = `<div class="test-result-box err"><strong>Failed to load collector settings:</strong> ${esc(
          err.message
        )}</div>`;
        return;
      }

      const navHtml = CATALOG.map((item) => {
        const isOn = configs[item.key]?.enabled;
        return `<button type="button" class="wizard-nav-item ${
          item.key === activeKey ? "active" : ""
        }" data-wiz-tab="${item.key}">
          <span>${esc(item.title)}</span>
          <span class="tls-badge ${isOn ? "ok" : "warn"}">${isOn ? "ON" : "OFF"}</span>
        </button>`;
      }).join("");

      const spec = CATALOG.find((c) => c.key === activeKey) || CATALOG[0];
      const entry = configs[spec.key] || { enabled: false, source: "env", config: {} };

      const stepsHtml = spec.steps.map((s) => `<li>${s}</li>`).join("");
      const fieldsHtml = spec.fields
        .map((f) => {
          const val = entry.config[f.name];
          if (f.type === "checkbox") {
            return `<label class="check-row"><input type="checkbox" name="${f.name}" ${
              val ? "checked" : ""
            } /> ${esc(f.label)}</label>`;
          }
          if (f.type === "textarea") {
            return `<div class="form-field">
              <label>${esc(f.label)}</label>
              <textarea class="form-textarea mono" rows="3" name="${f.name}" placeholder="${esc(
                f.placeholder || ""
              )}">${esc(val ?? "")}</textarea>
            </div>`;
          }
          return `<div class="form-field">
            <label>${esc(f.label)}</label>
            <input class="form-input ${f.type !== "password" ? "mono" : ""}" type="${
              f.type
            }" name="${f.name}" value="${esc(val ?? "")}" placeholder="${esc(
              f.placeholder || ""
            )}" autocomplete="off" />
          </div>`;
        })
        .join("");

      const warningsList = status.warnings || [];
      const warningsBar = warningsList.length
        ? `<div class="test-result-box err"><strong>Last Scan Warning:</strong> ${esc(
            warningsList.join(" | ")
          )}</div>`
        : "";

      const testBox = testFeedback
        ? `<div class="test-result-box ${testFeedback.ok ? "ok" : "err"}">${esc(
            testFeedback.summary
          )}</div>`
        : "";

      const lastSummary = status.last_run_at
        ? `Last scan: ${new Date(status.last_run_at).toLocaleString()} • Sources: ${
            (status.sources_run || []).join(", ") || "none"
          } • Nodes: ${status.nodes_upserted ?? 0}`
        : "No scan run yet since container start.";

      this.bodyEl.innerHTML = `
        <div class="svc-meta mono">${esc(lastSummary)}</div>
        ${warningsBar}
        <div class="wizard-layout">
          <div class="wizard-nav">${navHtml}</div>
          <div class="wizard-content">
            <div class="guide-box">
              <h4>${esc(spec.title)} — Step-by-Step Setup</h4>
              <div class="svc-meta" style="margin-bottom:6px;">${esc(spec.desc)}</div>
              <ol class="guide-steps">${stepsHtml}</ol>
            </div>
            <form id="wizard-form" style="display:flex;flex-direction:column;gap:9px;">
              <label class="check-row" style="font-weight:600;">
                <input type="checkbox" name="__enabled" ${entry.enabled ? "checked" : ""} />
                Enable ${esc(spec.title)} Collector
                <span class="svc-meta" style="margin-left:auto;">Source: ${esc(
                  entry.source.toUpperCase()
                )}</span>
              </label>
              ${fieldsHtml}
              ${testBox}
              <div class="modal-footer">
                <button type="button" id="wiz-test-btn" class="btn btn-secondary">Test Connection</button>
                <div style="display:flex;gap:8px;">
                  <button type="submit" id="wiz-save-btn" class="btn btn-secondary">Save</button>
                  <button type="button" id="wiz-save-scan-btn" class="btn btn-primary">Save &amp; Scan Now</button>
                </div>
              </div>
            </form>
          </div>
        </div>
      `;

      const readFormPayload = () => {
        const form = this.bodyEl.querySelector("#wizard-form");
        const enabled = form.querySelector('[name="__enabled"]').checked;
        const cfg = {};
        for (const f of spec.fields) {
          const el = form.querySelector(`[name="${f.name}"]`);
          if (!el) continue;
          if (f.type === "checkbox") cfg[f.name] = el.checked;
          else if (f.type === "number") cfg[f.name] = Number(el.value || 161);
          else cfg[f.name] = el.value.trim();
        }
        return { enabled, config: cfg };
      };

      this.bodyEl.querySelectorAll("[data-wiz-tab]").forEach((btn) => {
        btn.onclick = () => {
          activeKey = btn.dataset.wizTab;
          testFeedback = null;
          render();
        };
      });

      this.bodyEl.querySelector("#wiz-test-btn").onclick = async () => {
        const btn = this.bodyEl.querySelector("#wiz-test-btn");
        btn.disabled = true;
        btn.textContent = "Testing...";
        try {
          testFeedback = await api.testCollector(spec.key, readFormPayload());
        } catch (err) {
          testFeedback = { ok: false, summary: err.message };
        }
        await render();
      };

      this.bodyEl.querySelector("#wizard-form").onsubmit = async (e) => {
        e.preventDefault();
        await api.saveCollectorConfig(spec.key, readFormPayload());
        this.cb.onToast(`Saved ${spec.title} configuration`);
        testFeedback = { ok: true, summary: `Saved ${spec.title} configuration to database.` };
        await render();
      };

      this.bodyEl.querySelector("#wiz-save-scan-btn").onclick = async () => {
        const btn = this.bodyEl.querySelector("#wiz-save-scan-btn");
        btn.disabled = true;
        btn.textContent = "Scanning...";
        try {
          const payload = readFormPayload();
          await api.saveCollectorConfig(spec.key, { ...payload, enabled: true });
          const scanRes = await api.runDiscovery();
          this.cb.onToast(
            `Scan complete: ${scanRes.nodes_upserted || 0} nodes, ${scanRes.services_upserted || 0} services`
          );
          await this.cb.onRefresh();
          testFeedback = {
            ok: !(scanRes.warnings || []).length,
            summary: (scanRes.warnings || []).length
              ? `Warnings: ${scanRes.warnings.join(" | ")}`
              : `Saved & scanned cleanly (${scanRes.nodes_upserted || 0} nodes synced).`,
          };
          await render();
        } catch (err) {
          testFeedback = { ok: false, summary: err.message };
          await render();
        }
      };
    };

    await render();
  }

  // 7. Full-Screen First-Run Onboarding Setup Page
  async openOnboarding(onComplete) {
    const overlay = document.getElementById("onboarding-overlay");
    const bodyEl = document.getElementById("onboarding-body");
    const skipTop = document.getElementById("onboard-skip-top");
    overlay.classList.remove("hidden");

    const draftState = {};
    let existingConfigs = {};
    try {
      existingConfigs = await api.getCollectorConfigs();
    } catch {
      existingConfigs = {};
    }

    for (const spec of COLLECTOR_CATALOG) {
      const entry = existingConfigs[spec.key] || { enabled: false, config: {} };
      draftState[spec.key] = {
        enabled: Boolean(entry.enabled),
        config: { ...(entry.config || {}) },
      };
    }

    let activeKey = "subnet_scanner";
    let testFeedback = null;

    const persistCurrentForm = () => {
      const form = bodyEl.querySelector("#onboard-form");
      if (!form) return;
      const spec = COLLECTOR_CATALOG.find((c) => c.key === activeKey);
      if (!spec) return;
      const enabled = form.querySelector('[name="__enabled"]').checked;
      const cfg = {};
      for (const f of spec.fields) {
        const el = form.querySelector(`[name="${f.name}"]`);
        if (!el) continue;
        if (f.type === "checkbox") cfg[f.name] = el.checked;
        else if (f.type === "number") cfg[f.name] = Number(el.value || 161);
        else cfg[f.name] = el.value.trim();
      }
      draftState[spec.key] = { enabled, config: cfg };
    };

    const finish = async (payload, msg) => {
      try {
        const res = await api.completeSetup(payload);
        overlay.classList.add("hidden");
        onComplete(res, msg);
      } catch (err) {
        testFeedback = { ok: false, summary: err.message };
        render();
      }
    };

    skipTop.onclick = () =>
      finish({ collectors: [], run_scan: false, load_demo: false }, "Skipped initial setup");

    const render = () => {
      const spec = COLLECTOR_CATALOG.find((c) => c.key === activeKey) || COLLECTOR_CATALOG[0];
      const state = draftState[spec.key];

      const navHtml = COLLECTOR_CATALOG.map((item) => {
        const isOn = draftState[item.key]?.enabled;
        return `<button type="button" class="wizard-nav-item ${
          item.key === activeKey ? "active" : ""
        }" data-ob-tab="${item.key}">
          <span>${esc(item.title)}</span>
          <span class="tls-badge ${isOn ? "ok" : "warn"}">${isOn ? "ON" : "OFF"}</span>
        </button>`;
      }).join("");

      const stepsHtml = spec.steps.map((s) => `<li>${s}</li>`).join("");
      const fieldsHtml = spec.fields
        .map((f) => {
          const val = state.config[f.name];
          if (f.type === "checkbox") {
            return `<label class="check-row"><input type="checkbox" name="${f.name}" ${
              val ? "checked" : ""
            } /> ${esc(f.label)}</label>`;
          }
          if (f.type === "textarea") {
            return `<div class="form-field">
              <label>${esc(f.label)}</label>
              <textarea class="form-textarea mono" rows="3" name="${f.name}" placeholder="${esc(
                f.placeholder || ""
              )}">${esc(val ?? "")}</textarea>
            </div>`;
          }
          return `<div class="form-field">
            <label>${esc(f.label)}</label>
            <input class="form-input ${f.type !== "password" ? "mono" : ""}" type="${
              f.type
            }" name="${f.name}" value="${esc(val ?? "")}" placeholder="${esc(
              f.placeholder || ""
            )}" autocomplete="off" />
          </div>`;
        })
        .join("");

      const testBox = testFeedback
        ? `<div class="test-result-box ${testFeedback.ok ? "ok" : "err"}">${esc(
            testFeedback.summary
          )}</div>`
        : "";

      bodyEl.innerHTML = `
        <div class="svc-meta">
          Enable one or more collectors below (for example, enter your LAN subnet like <span class="mono">10.32.0.0/24</span> in <strong>Subnet Scanner</strong> and/or add your OPNsense, Proxmox, SNMP, or UniFi credentials). You can change these anytime via the <strong>Setup</strong> button.
        </div>
        <div class="wizard-layout">
          <div class="wizard-nav">${navHtml}</div>
          <div class="wizard-content">
            <div class="guide-box">
              <h4>${esc(spec.title)} — Step-by-Step Setup</h4>
              <div class="svc-meta" style="margin-bottom:6px;">${esc(spec.desc)}</div>
              <ol class="guide-steps">${stepsHtml}</ol>
            </div>
            <form id="onboard-form" style="display:flex;flex-direction:column;gap:9px;">
              <label class="check-row" style="font-weight:600;">
                <input type="checkbox" name="__enabled" ${state.enabled ? "checked" : ""} />
                Enable ${esc(spec.title)}
              </label>
              ${fieldsHtml}
              ${testBox}
              <div style="display:flex;justify-content:flex-start;">
                <button type="button" id="ob-test-btn" class="btn btn-secondary">Test Connection</button>
              </div>
            </form>
          </div>
        </div>
        <div class="onboarding-footer">
          <button type="button" id="ob-demo-btn" class="btn btn-secondary">Load 5-VLAN Demo Instead</button>
          <button type="button" id="ob-start-btn" class="btn btn-primary" style="padding:8px 16px;font-size:13px;">
            Save &amp; Start Scanning &rarr;
          </button>
        </div>
      `;

      bodyEl.querySelectorAll("[data-ob-tab]").forEach((btn) => {
        btn.onclick = () => {
          persistCurrentForm();
          activeKey = btn.dataset.obTab;
          testFeedback = null;
          render();
        };
      });

      bodyEl.querySelector("#onboard-form [name='__enabled']").onchange = () => {
        persistCurrentForm();
        render();
      };

      bodyEl.querySelector("#ob-test-btn").onclick = async () => {
        persistCurrentForm();
        const btn = bodyEl.querySelector("#ob-test-btn");
        btn.disabled = true;
        btn.textContent = "Testing...";
        try {
          testFeedback = await api.testCollector(spec.key, draftState[spec.key]);
        } catch (err) {
          testFeedback = { ok: false, summary: err.message };
        }
        render();
      };

      bodyEl.querySelector("#ob-demo-btn").onclick = async () => {
        const btn = bodyEl.querySelector("#ob-demo-btn");
        btn.disabled = true;
        btn.textContent = "Loading Demo...";
        await finish(
          { collectors: [], run_scan: false, load_demo: true },
          "Loaded 5-VLAN homelab demo topology"
        );
      };

      bodyEl.querySelector("#ob-start-btn").onclick = async () => {
        persistCurrentForm();
        const btn = bodyEl.querySelector("#ob-start-btn");
        btn.disabled = true;
        btn.textContent = "Saving & Scanning Network...";
        const collectors = Object.entries(draftState).map(([name, val]) => ({
          name,
          enabled: val.enabled,
          config: val.config,
        }));
        await finish(
          { collectors, run_scan: true, load_demo: false },
          "Setup complete"
        );
      };
    };

    render();
  }
}
