import { api } from "./api.js";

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

      this.bodyEl.innerHTML = devices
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

  // 6. Collectors Status, Warnings & Quick Subnet Scan
  async openCollectors() {
    this.titleEl.textContent = "Discovery Collectors, Warnings & Quick Subnet Scan";
    this.backdrop.classList.remove("hidden");

    const render = async () => {
      const status = await api.getDiscoveryStatus();
      const cols = status.collectors || {};
      const anyMain =
        cols.opnsense ||
        cols.proxmox ||
        cols.snmp_switch ||
        cols.unifi ||
        cols.subnet_scanner;

      const badgesHtml = Object.entries(cols)
        .map(
          ([name, enabled]) =>
            `<div class="event-row" style="margin-bottom:0;">
              <strong>${esc(name)}</strong>
              <span class="tls-badge ${enabled ? "ok" : "warn"}">${
              enabled ? "ENABLED" : "DISABLED"
            }</span>
            </div>`
        )
        .join("");

      const warningsList = status.warnings || [];
      const warningsHtml = warningsList.length
        ? `<div class="event-row" style="border:1px solid #ef4444;background:rgba(239,68,68,0.14);flex-direction:column;gap:4px;">
            <strong>Last Scan Warnings:</strong>
            ${warningsList.map((w) => `<div class="mono svc-meta">${esc(w)}</div>`).join("")}
          </div>`
        : !anyMain
        ? `<div class="event-row" style="border:1px solid #f59e0b;background:rgba(245,158,11,0.12);flex-direction:column;gap:4px;">
            <strong>No discovery collectors are enabled in <code>.env</code>.</strong>
            <div class="svc-meta">Enable OPNsense / Proxmox / SNMP / UniFi / <code>SUBNET_SCAN_ENABLED=true</code> in <code>.env</code> (and recreate <code>neto-app</code>), or run a Quick Subnet Scan below.</div>
          </div>`
        : "";

      const lastSummary = status.last_run_at
        ? `Last run: ${new Date(status.last_run_at).toLocaleString()} • Sources: ${
            (status.sources_run || []).join(", ") || "none"
          } • Nodes: ${status.nodes_upserted ?? 0} • Services: ${status.services_upserted ?? 0}`
        : "No scan executed yet since container start.";

      const defaultCidrs = (status.subnet_scan_cidrs || []).join(", ") || "10.32.0.0/24";

      this.bodyEl.innerHTML = `
        ${warningsHtml}
        <form id="quick-subnet-form" style="display:flex;gap:8px;align-items:center;">
          <input class="form-input mono" style="flex:1;" name="cidrs" required value="${esc(
            defaultCidrs
          )}" placeholder="10.32.0.0/24, 10.10.20.0/24" />
          <button type="submit" id="btn-quick-subnet" class="btn btn-primary">Scan Subnet Now</button>
        </form>
        <div class="svc-meta mono">${esc(lastSummary)}</div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
          ${badgesHtml}
        </div>
      `;

      this.bodyEl.querySelector("#quick-subnet-form").onsubmit = async (e) => {
        e.preventDefault();
        const btn = this.bodyEl.querySelector("#btn-quick-subnet");
        const raw = new FormData(e.target).get("cidrs");
        const cidrs = String(raw)
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean);
        btn.disabled = true;
        btn.textContent = "Scanning...";
        try {
          const res = await api.runDiscovery(cidrs);
          this.cb.onToast(
            `Subnet scan found ${res.nodes_upserted || 0} host(s), ${res.services_upserted || 0} service(s)`
          );
          await this.cb.onRefresh();
          await render();
        } catch (err) {
          this.cb.onToast(`Scan error: ${err.message}`);
          btn.disabled = false;
          btn.textContent = "Scan Subnet Now";
        }
      };
    };
    await render();
  }
}
