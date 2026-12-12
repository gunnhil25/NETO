import { api } from "./api.js";
import { getDeviceIcon } from "./icons.js";

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export class InspectorDrawer {
  constructor(callbacks) {
    this.cb = callbacks;
    this.drawer = document.getElementById("inspector-drawer");
    this.titleEl = document.getElementById("insp-title");
    this.subEl = document.getElementById("insp-subtitle");
    this.iconEl = document.getElementById("insp-icon");
    this.ledEl = document.getElementById("insp-led");
    this.bodyEl = document.getElementById("inspector-body");
    this.blastBtn = document.getElementById("insp-blast-btn");
    this.pinBtn = document.getElementById("insp-pin-btn");
    this.editBtn = document.getElementById("insp-edit-btn");
    this.closeBtn = document.getElementById("insp-close-btn");

    this.currentNode = null;
    this.closeBtn.addEventListener("click", () => this.close());
    this.blastBtn.addEventListener("click", () => {
      if (this.currentNode) this.cb.onBlastRadius(this.currentNode.id);
    });
    this.editBtn.addEventListener("click", () => {
      if (this.currentNode) this.cb.onEditNode(this.currentNode);
    });
    this.pinBtn.addEventListener("click", async () => {
      if (!this.currentNode) return;
      const updated = await api.updateNode(this.currentNode.id, {
        is_pinned: !this.currentNode.is_pinned,
      });
      this.cb.onNodeUpdated(updated);
      this.open(updated, this.topology);
    });
  }

  close() {
    this.currentNode = null;
    this.drawer.classList.add("hidden");
  }

  _buildSwitchFaceplate(node, topology) {
    if (node.node_type !== "switch") return "";
    const portMap = new Map();
    const nodeMap = new Map(topology.nodes.map((n) => [n.id, n]));

    for (const lnk of topology.links || []) {
      if (lnk.source_node_id === node.id && lnk.port_label) {
        const m = lnk.port_label.match(/(gi\d+|sfp\+\d+)/i);
        if (m) {
          const peer = nodeMap.get(lnk.target_node_id);
          portMap.set(m[1].toLowerCase(), { peer, online: lnk.is_online, link: lnk });
        }
      }
      if (lnk.target_node_id === node.id && lnk.port_label) {
        const m = lnk.port_label.match(/(gi\d+|sfp\+\d+)/i);
        if (m) {
          const peer = nodeMap.get(lnk.source_node_id);
          portMap.set(m[1].toLowerCase(), { peer, online: lnk.is_online, link: lnk });
        }
      }
    }

    const ports = [];
    for (let i = 1; i <= 24; i++) ports.push(`gi${i}`);
    ports.push("sfp+1", "sfp+2");

    const cells = ports
      .map((p) => {
        const info = portMap.get(p);
        let cls = "fp-port";
        let title = `${p}: unused`;
        let dataAttr = "";
        if (info) {
          cls += !info.online ? " down" : p.startsWith("sfp") ? " sfp-up" : " up";
          const peerName = info.peer ? info.peer.custom_label || info.peer.hostname : "device";
          title = `${p} -> ${peerName} (${info.online ? "UP" : "DOWN"}) • Click to simulate port blast radius`;
          dataAttr = `data-fp-port="${esc(p)}"`;
        }
        return `<div class="${cls}" ${dataAttr} title="${esc(title)}">${esc(p)}</div>`;
      })
      .join("");

    return `
      <section class="insp-section">
        <h4>Switch Faceplate (Click occupied port for Blast Radius)</h4>
        <div class="faceplate-chassis">
          <div class="faceplate-grid">${cells}</div>
        </div>
      </section>
    `;
  }

  open(node, topology) {
    this.currentNode = node;
    this.topology = topology;
    this.drawer.classList.remove("hidden");

    const vlanMap = new Map((topology.vlans || []).map((v) => [v.id, v]));
    const zoneMap = new Map((topology.zones || []).map((z) => [z.id, z]));
    const nodeMap = new Map((topology.nodes || []).map((n) => [n.id, n]));

    this.titleEl.textContent = node.custom_label || node.hostname;
    this.subEl.textContent = `${node.hostname} • ${node.node_type.toUpperCase()} • ${node.trust_status}`;
    this.iconEl.innerHTML = getDeviceIcon(node.node_type, node.icon_override);
    this.ledEl.className =
      "dot " +
      (node.status === "offline" || !node.is_online
        ? "dot-offline"
        : node.status === "degraded"
        ? "dot-degraded"
        : "dot-online");
    this.pinBtn.style.opacity = node.is_pinned ? "1" : "0.4";

    const zone = node.zone_id ? zoneMap.get(node.zone_id) : null;
    const parent = node.parent_node_id ? nodeMap.get(node.parent_node_id) : null;

    // Reverse proxy routes indexed by service_id
    const routeByService = new Map();
    const unlinkedRoutes = [];
    for (const r of node.proxy_routes || []) {
      if (r.service_id) {
        const arr = routeByService.get(r.service_id) || [];
        arr.push(r);
        routeByService.set(r.service_id, arr);
      } else {
        unlinkedRoutes.push(r);
      }
    }

    const ifacesHtml = (node.interfaces || []).length
      ? node.interfaces
          .map((iface) => {
            const ipsHtml = (iface.ip_addresses || [])
              .map((ip) => {
                const v = vlanMap.get(ip.vlan_id);
                const vBadge = v
                  ? `<span class="vlan-pill"><span class="vlan-dot" style="background:${esc(
                      v.color_hex
                    )}"></span>VLAN ${v.vlan_tag}</span>`
                  : "";
                return `<div class="ip-row">
                  <span class="mono">${esc(ip.ip_address)}</span>
                  <div style="display:flex;align-items:center;gap:6px;">
                    ${vBadge}
                    <span class="svc-meta">${esc(ip.allocation_type)}</span>
                  </div>
                </div>`;
              })
              .join("");

            const attachParts = [];
            if (iface.is_randomized_mac) attachParts.push("Randomized MAC (LAA)");
            if (iface.switch_port) attachParts.push(`Port: ${iface.switch_port}`);
            if (iface.ssid) attachParts.push(`SSID: ${iface.ssid}`);
            if (iface.rssi !== null && iface.rssi !== undefined)
              attachParts.push(`${iface.rssi} dBm`);

            return `<div class="iface-card">
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <strong class="mono">${esc(iface.mac_address)}</strong>
                <span class="svc-meta">${esc(iface.interface_name || "eth")}</span>
              </div>
              ${
                attachParts.length
                  ? `<div class="svc-meta" style="margin-top:3px;">${esc(attachParts.join(" • "))}</div>`
                  : ""
              }
              ${ipsHtml}
            </div>`;
          })
          .join("")
      : `<div class="svc-meta">No interfaces recorded.</div>`;

    const nowMs = Date.now();
    const allServices = [];
    for (const iface of node.interfaces || []) {
      for (const ip of iface.ip_addresses || []) {
        for (const svc of ip.services || []) {
          allServices.push({ ...svc, ip: ip.ip_address });
        }
      }
    }
    const svcsHtml = allServices.length
      ? allServices
          .map((svc) => {
            const title = svc.http_title || svc.service_name || `Port ${svc.port}`;
            const linkHtml = svc.url
              ? `<a href="${esc(svc.url)}" target="_blank" rel="noopener noreferrer">${esc(
                  title
                )} &#8599;</a>`
              : `<strong>${esc(title)}</strong>`;

            let tlsBadge = "";
            if (svc.tls_expires_at) {
              const days = Math.round((new Date(svc.tls_expires_at).getTime() - nowMs) / 86400000);
              const cls = days <= 14 ? "warn" : "ok";
              tlsBadge = `<span class="tls-badge ${cls}">TLS ${days}d</span>`;
            }

            const routes = routeByService.get(svc.id) || [];
            const routePills = routes
              .map(
                (r) => `<div class="route-pill">
                  <a href="${r.tls_enabled ? "https" : "http"}://${esc(
                  r.domain
                )}" target="_blank" rel="noopener noreferrer">${esc(r.domain)} &#8599;</a>
                  <span class="provider-tag">${esc(r.provider.replace("_", " "))}</span>
                </div>`
              )
              .join("");

            const meta = [
              `${svc.ip}:${svc.port}/${svc.protocol}`,
              svc.tls_cn ? `CN: ${svc.tls_cn}` : null,
            ]
              .filter(Boolean)
              .join(" • ");

            return `<div class="svc-item">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                ${linkHtml}
                ${tlsBadge}
              </div>
              <span class="svc-meta mono">${esc(meta)}</span>
              ${routePills}
            </div>`;
          })
          .join("")
      : `<div class="svc-meta">No active services probed.</div>`;

    const unlinkedRoutesHtml = unlinkedRoutes.length
      ? `<div style="margin-top:6px;">${unlinkedRoutes
          .map(
            (r) => `<div class="route-pill"><span>${esc(r.domain)}</span><span class="provider-tag">${esc(
              r.provider
            )}</span></div>`
          )
          .join("")}</div>`
      : "";

    const containersHtml = (node.containers || []).length
      ? `<section class="insp-section">
          <h4>Containers (${node.containers.length})</h4>
          ${node.containers
            .map(
              (c) => `<div class="svc-item">
                <div style="display:flex;justify-content:space-between;">
                  <strong>${esc(c.name)}</strong>
                  <span class="tls-badge ${c.status === "running" ? "ok" : "warn"}">${esc(
                c.status
              )}</span>
                </div>
                <span class="svc-meta mono">${esc(c.image)}</span>
                ${
                  (c.ports_json || []).length
                    ? `<span class="svc-meta mono">Ports: ${esc(c.ports_json.join(", "))}</span>`
                    : ""
                }
              </div>`
            )
            .join("")}
        </section>`
      : "";

    const nodeEvents = (topology.events || []).filter((e) => e.node_id === node.id);
    const eventsHtml = nodeEvents.length
      ? nodeEvents
          .map(
            (ev) => `<div class="event-row ${ev.acknowledged ? "ack" : ""}">
              <div>
                <strong>${esc(ev.event_type)}</strong>
                <div class="svc-meta mono">${esc(JSON.stringify(ev.details_json))}</div>
              </div>
              ${
                ev.acknowledged
                  ? ""
                  : `<button class="link-btn" data-ack-ev="${ev.id}">Ack</button>`
              }
            </div>`
          )
          .join("")
      : `<div class="svc-meta">No recent events.</div>`;

    this.bodyEl.innerHTML = `
      <section class="insp-section">
        <h4>Device Summary</h4>
        <div class="kv-grid">
          <div class="kv-k">Vendor OUI</div><div class="kv-v">${esc(node.vendor_oui || "—")}</div>
          <div class="kv-k">OS Guess</div><div class="kv-v">${esc(node.os_guess || "—")}</div>
          <div class="kv-k">Trust</div><div class="kv-v">${esc(node.trust_status)}</div>
          <div class="kv-k">Zone</div><div class="kv-v">${esc(zone ? zone.name : "Unassigned")}</div>
          <div class="kv-k">Hypervisor</div><div class="kv-v">${esc(
            parent ? parent.custom_label || parent.hostname : "—"
          )}</div>
          <div class="kv-k">Position</div><div class="kv-v mono">${Math.round(
            node.canvas_x
          )}, ${Math.round(node.canvas_y)}</div>
        </div>
      </section>

      ${this._buildSwitchFaceplate(node, topology)}

      <section class="insp-section">
        <h4>Interfaces &amp; Cross-VLAN IPs</h4>
        ${ifacesHtml}
      </section>

      <section class="insp-section">
        <h4>Active Services &amp; Proxy Routes (${allServices.length})</h4>
        ${svcsHtml}
        ${unlinkedRoutesHtml}
      </section>

      ${containersHtml}

      <section class="insp-section">
        <h4>Notes</h4>
        <textarea id="insp-notes-input" class="form-textarea" rows="3" style="width:100%;" placeholder="Rack U position, cabling notes...">${esc(
          node.notes || ""
        )}</textarea>
        <div style="display:flex;justify-content:flex-end;margin-top:6px;">
          <button id="insp-save-notes" class="btn btn-secondary">Save Notes</button>
        </div>
      </section>

      <section class="insp-section">
        <h4>Recent Events</h4>
        ${eventsHtml}
      </section>
    `;

    this.bodyEl.querySelectorAll("[data-fp-port]").forEach((el) => {
      el.addEventListener("click", () => {
        this.cb.onBlastRadius(node.id, el.dataset.fpPort);
      });
    });

    this.bodyEl.querySelector("#insp-save-notes").addEventListener("click", async () => {
      const notes = this.bodyEl.querySelector("#insp-notes-input").value;
      const updated = await api.updateNode(node.id, { notes });
      this.cb.onNodeUpdated(updated);
      this.cb.onToast("Saved device notes");
    });

    this.bodyEl.querySelectorAll("[data-ack-ev]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await api.ackEvent(Number(btn.dataset.ackEv));
        this.cb.onRefresh();
      });
    });
  }
}
