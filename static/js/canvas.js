import { api } from "./api.js";
import { getDeviceIcon } from "./icons.js";

const GRID_SIZE = 20;

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function snapCoord(val, enabled) {
  if (!enabled) return Math.round(val * 10) / 10;
  return Math.round(val / GRID_SIZE) * GRID_SIZE;
}

export class TopologyCanvas {
  constructor(container, callbacks) {
    this.container = container;
    this.cb = callbacks;
    this.cy = null;
    this.snapToGrid = true;
    this.layoutMode = "preset";
    this.collapsedHypervisors = new Set();
    this.overlay = null;
    this.topology = {
      vlans: [],
      zones: [],
      nodes: [],
      links: [],
      annotations: [],
      events: [],
    };
    this.filters = {
      search: "",
      activeVlans: new Set(),
      showOffline: true,
      hideRandomMacs: false,
      linkTypes: new Set(["trunk", "ethernet", "wifi", "virtual_bridge"]),
    };
    this._zoneDragStart = null;
    this._tooltipEl = document.getElementById("edge-tooltip");
    this._initCytoscape();
  }

  _initCytoscape() {
    this.cy = cytoscape({
      container: this.container,
      minZoom: 0.2,
      maxZoom: 2.8,
      wheelSensitivity: 0.22,
      boxSelectionEnabled: true,
      selectionType: "additive",
      style: [
        {
          selector: 'node[kind="zone"]',
          style: {
            shape: "round-rectangle",
            width: "data(width)",
            height: "data(height)",
            "background-color": "data(colorHex)",
            "background-opacity": 0.12,
            "border-width": 1.8,
            "border-style": "dashed",
            "border-color": "data(colorHex)",
            "border-opacity": 0.72,
            "z-index": 1,
            "overlay-opacity": 0,
          },
        },
        {
          selector: 'node[kind="zone"]:selected',
          style: {
            "border-width": 2.5,
            "border-opacity": 1,
          },
        },
        {
          selector: 'node[kind="device"]',
          style: {
            shape: "round-rectangle",
            width: 188,
            height: 70,
            "background-opacity": 0,
            "border-width": 0,
            "z-index": 10,
            "overlay-padding": 4,
          },
        },
        {
          selector: 'node[kind="device"]:selected',
          style: {
            "border-width": 2,
            "border-color": "#38bdf8",
            "background-color": "#38bdf8",
            "background-opacity": 0.08,
          },
        },
        {
          selector: 'node[kind="annotation"]',
          style: {
            shape: "rectangle",
            width: 220,
            height: 36,
            "background-opacity": 0,
            "border-width": 0,
            "z-index": 15,
          },
        },
        {
          selector: 'node[kind="annotation"]:selected',
          style: {
            "border-width": 1.5,
            "border-color": "#a78bfa",
          },
        },
        {
          selector: "edge",
          style: {
            "curve-style": "bezier",
            "target-arrow-shape": "none",
            width: 2,
            "line-color": "#64748b",
            label: "data(label)",
            "font-size": 10,
            color: "#94a3b8",
            "text-background-color": "#0b0f17",
            "text-background-opacity": 0.85,
            "text-background-padding": "2px",
            "text-rotation": "autorotate",
            "z-index": 5,
          },
        },
        {
          selector: 'edge[linkType="trunk"]',
          style: {
            width: 4,
            "line-color": "#38bdf8",
            "line-style": "solid",
          },
        },
        {
          selector: 'edge[linkType="ethernet"]',
          style: {
            width: 2,
            "line-color": "#94a3b8",
            "line-style": "solid",
          },
        },
        {
          selector: 'edge[linkType="wifi"]',
          style: {
            width: 2,
            "line-color": "#a78bfa",
            "line-style": "dashed",
            "line-dash-pattern": [6, 4],
          },
        },
        {
          selector: 'edge[linkType="virtual_bridge"]',
          style: {
            width: 2,
            "line-color": "#34d399",
            "line-style": "dotted",
            "line-dash-pattern": [2, 4],
          },
        },
        {
          selector: "edge[?offline]",
          style: {
            "line-color": "#ef4444",
            opacity: 0.45,
          },
        },
        {
          selector: "edge[?blastAffected]",
          style: {
            "line-color": "#ef4444",
            width: 4,
            "z-index": 20,
          },
        },
        {
          selector: "edge[?dimmed]",
          style: {
            opacity: 0.16,
          },
        },
        {
          selector: "edge:selected",
          style: {
            "line-color": "#f8fafc",
            width: 3.5,
          },
        },
      ],
    });

    if (typeof this.cy.nodeHtmlLabel === "function") {
      this.cy.nodeHtmlLabel([
        {
          query: 'node[kind="device"]',
          halign: "center",
          valign: "center",
          halignBox: "center",
          valignBox: "center",
          tpl: (data) => this._renderDeviceCardHtml(data),
        },
        {
          query: 'node[kind="zone"]',
          halign: "center",
          valign: "top",
          halignBox: "center",
          valignBox: "bottom",
          tpl: (data) => this._renderZoneLabelHtml(data),
        },
        {
          query: 'node[kind="annotation"]',
          halign: "center",
          valign: "center",
          halignBox: "center",
          valignBox: "center",
          tpl: (data) => this._renderAnnotationHtml(data),
        },
      ]);
    }

    this._bindEvents();
  }

  _renderDeviceCardHtml(data) {
    const n = data.raw;
    const label = n.custom_label || n.hostname;
    const statusClass =
      n.status === "offline" || !n.is_online
        ? "dot-offline"
        : n.status === "degraded"
        ? "dot-degraded"
        : "dot-online";

    const cardState = [
      "unifi-card",
      !n.is_online ? "offline" : "",
      data.highlighted ? "highlighted" : "",
      data.dimmed ? "dimmed" : "",
      data.overlayClass || "",
    ]
      .filter(Boolean)
      .join(" ");

    const iconSvg = getDeviceIcon(n.node_type, n.icon_override);
    const ipHtml = data.primaryIp
      ? `<span class="uc-ip-pill"><span class="vlan-dot" style="background:${escapeHtml(
          data.vlanColor || "#38bdf8"
        )}"></span>${escapeHtml(data.primaryIp)}</span>`
      : `<span class="uc-ip-pill">no IP</span>`;

    const badges = [];
    if (n.is_pinned) badges.push(`<span class="uc-pin" title="Pinned">&#128204;</span>`);
    if (data.hasRandMac) badges.push(`<span class="uc-mini-tag uc-tag-rand" title="Randomized MAC">RND</span>`);
    if (n.trust_status === "unknown" || n.trust_status === "quarantined") {
      badges.push(`<span class="uc-mini-tag uc-tag-rogue">${escapeHtml(n.trust_status)}</span>`);
    }
    if (data.tlsExpiringSoon) {
      badges.push(`<span class="uc-mini-tag uc-tag-tls" title="TLS cert expiring soon">TLS!</span>`);
    }
    if (data.containerCount > 0) {
      badges.push(`<span class="uc-svc-badge">${data.containerCount} ctr</span>`);
    }
    if (data.serviceCount > 0) {
      badges.push(`<span class="uc-svc-badge">${data.serviceCount} svc</span>`);
    }

    let collapseBtn = "";
    if (data.childCount > 0) {
      const isCollapsed = this.collapsedHypervisors.has(n.id);
      collapseBtn = `<button class="uc-collapse-btn" data-toggle-hyp="${n.id}">${
        isCollapsed ? `+${data.childCount} guests (expand)` : `−${data.childCount} guests`
      }</button>`;
    }

    return `
      <div class="${cardState}">
        <div class="uc-top">
          <div class="uc-icon-box">${iconSvg}</div>
          <div class="uc-title-col">
            <div class="uc-name-row">
              <span class="dot ${statusClass}"></span>
              <span class="uc-name">${escapeHtml(label)}</span>
            </div>
            <div class="uc-host">${escapeHtml(n.hostname)}</div>
          </div>
        </div>
        <div class="uc-bottom">
          ${ipHtml}
          <div class="uc-badges">${badges.join("")}</div>
        </div>
        ${collapseBtn}
      </div>
    `;
  }

  _renderZoneLabelHtml(data) {
    const z = data.raw;
    const btnText = z.is_collapsed ? `Expand (${data.memberCount})` : `Collapse`;
    return `
      <div class="zone-label-box" style="border-color:${escapeHtml(z.color_hex)}">
        <span>${escapeHtml(z.name)}</span>
        <span class="zone-type-tag">${escapeHtml(z.zone_type.replace("_", " "))}</span>
        <button class="zone-collapse-btn" data-toggle-zone="${z.id}">${btnText}</button>
      </div>
    `;
  }

  _renderAnnotationHtml(data) {
    const a = data.raw;
    return `<div class="annotation-box" style="color:${escapeHtml(
      a.color_hex
    )};font-size:${a.font_size}px">${escapeHtml(a.text)}</div>`;
  }

  _bindEvents() {
    this.container.addEventListener("click", (ev) => {
      const hypBtn = ev.target.closest("[data-toggle-hyp]");
      if (hypBtn) {
        ev.stopPropagation();
        const nodeId = Number(hypBtn.dataset.toggleHyp);
        if (this.collapsedHypervisors.has(nodeId)) {
          this.collapsedHypervisors.delete(nodeId);
        } else {
          this.collapsedHypervisors.add(nodeId);
        }
        this.render(this.topology, false);
        return;
      }
      const zoneBtn = ev.target.closest("[data-toggle-zone]");
      if (zoneBtn) {
        ev.stopPropagation();
        const zoneId = Number(zoneBtn.dataset.toggleZone);
        const zone = this.topology.zones.find((z) => z.id === zoneId);
        if (zone) this.cb.onToggleZoneCollapse(zone);
      }
    });

    this.cy.on("tap", 'node[kind="device"]', (evt) => {
      this.cb.onSelectNode(evt.target.data("raw"));
    });

    this.cy.on("tap", (evt) => {
      if (evt.target === this.cy) this.cb.onClearSelection();
    });

    this.cy.on("dbltap", 'node[kind="device"]', (evt) => this.cb.onEditNode(evt.target.data("raw")));
    this.cy.on("dbltap", 'node[kind="zone"]', (evt) => this.cb.onEditZone(evt.target.data("raw")));
    this.cy.on("dbltap", 'node[kind="annotation"]', (evt) =>
      this.cb.onEditAnnotation(evt.target.data("raw"))
    );
    this.cy.on("dbltap", "edge", (evt) => this.cb.onEditLink(evt.target.data("raw")));

    this.cy.on("select unselect", () => {
      const selectedDevices = this.cy.$('node[kind="device"]:selected');
      this.cb.onSelectionCountChange(selectedDevices.length);
    });

    // Edge hover latency sparkline tooltip
    this.cy.on("mouseover", "edge", (evt) => {
      const link = evt.target.data("raw");
      this._showEdgeTooltip(link, evt.originalEvent);
    });
    this.cy.on("mousemove", "edge", (evt) => {
      this._positionEdgeTooltip(evt.originalEvent);
    });
    this.cy.on("mouseout", "edge", () => {
      this._tooltipEl.classList.add("hidden");
    });

    this.cy.on("grab", 'node[kind="zone"]', (evt) => {
      const pos = evt.target.position();
      this._zoneDragStart = { id: evt.target.data("raw").id, x: pos.x, y: pos.y };
    });

    this.cy.on("dragfree", 'node[kind="zone"]', async (evt) => {
      const zone = evt.target.data("raw");
      const newX = snapCoord(evt.target.position("x"), this.snapToGrid);
      const newY = snapCoord(evt.target.position("y"), this.snapToGrid);
      evt.target.position({ x: newX, y: newY });

      const dx = this._zoneDragStart ? newX - this._zoneDragStart.x : 0;
      const dy = this._zoneDragStart ? newY - this._zoneDragStart.y : 0;
      this._zoneDragStart = null;

      zone.canvas_x = newX;
      zone.canvas_y = newY;
      await api.updateZone(zone.id, { canvas_x: newX, canvas_y: newY });

      const updates = [];
      this.cy.$('node[kind="device"]').forEach((cyNode) => {
        const raw = cyNode.data("raw");
        if (raw.zone_id === zone.id) {
          const nx = snapCoord(cyNode.position("x") + dx, this.snapToGrid);
          const ny = snapCoord(cyNode.position("y") + dy, this.snapToGrid);
          cyNode.position({ x: nx, y: ny });
          raw.canvas_x = nx;
          raw.canvas_y = ny;
          updates.push({ id: raw.id, canvas_x: nx, canvas_y: ny });
        }
      });
      if (updates.length) await api.savePositions(updates);
      this.cb.onToast(`Moved zone "${zone.name}"`);
    });

    this.cy.on("dragfree", 'node[kind="device"]', async (evt) => {
      const cyNode = evt.target;
      const raw = cyNode.data("raw");
      const nx = snapCoord(cyNode.position("x"), this.snapToGrid);
      const ny = snapCoord(cyNode.position("y"), this.snapToGrid);
      cyNode.position({ x: nx, y: ny });
      raw.canvas_x = nx;
      raw.canvas_y = ny;

      const matchedZone = this._findContainingZone(nx, ny);
      const newZoneId = matchedZone ? matchedZone.id : null;
      const zoneChanged = newZoneId !== raw.zone_id;
      raw.zone_id = newZoneId;

      await api.savePositions([
        { id: raw.id, canvas_x: nx, canvas_y: ny, zone_id: newZoneId, update_zone: true },
      ]);

      if (zoneChanged) {
        this.cb.onToast(
          matchedZone
            ? `${raw.custom_label || raw.hostname} -> Zone "${matchedZone.name}"`
            : `${raw.custom_label || raw.hostname} removed from zone`
        );
      }
    });

    this.cy.on("dragfree", 'node[kind="annotation"]', async (evt) => {
      const cyNode = evt.target;
      const raw = cyNode.data("raw");
      const nx = snapCoord(cyNode.position("x"), this.snapToGrid);
      const ny = snapCoord(cyNode.position("y"), this.snapToGrid);
      cyNode.position({ x: nx, y: ny });
      raw.canvas_x = nx;
      raw.canvas_y = ny;
      await api.updateAnnotation(raw.id, { canvas_x: nx, canvas_y: ny });
    });
  }

  _showEdgeTooltip(link, origEvt) {
    const metrics = (link.metrics || []).slice(-12);
    const title = `${link.link_type.toUpperCase()} • ${link.port_label || "link"} ${
      link.speed_label ? `(${link.speed_label})` : ""
    }`;

    if (!metrics.length) {
      this._tooltipEl.innerHTML = `<div class="edge-tooltip-title">${escapeHtml(
        title
      )}</div><div class="svc-meta">No latency samples recorded</div>`;
    } else {
      const rtts = metrics.map((m) => m.rtt_ms);
      const maxRtt = Math.max(...rtts, 1);
      const minRtt = Math.min(...rtts, 0);
      const span = Math.max(maxRtt - minRtt, 0.2);
      const w = 190;
      const h = 34;
      const pts = rtts
        .map((v, i) => {
          const x = rtts.length === 1 ? w / 2 : (i / (rtts.length - 1)) * w;
          const y = h - 4 - ((v - minRtt) / span) * (h - 8);
          return `${x.toFixed(1)},${y.toFixed(1)}`;
        })
        .join(" ");

      const latest = metrics[metrics.length - 1];
      const maxLoss = Math.max(...metrics.map((m) => m.packet_loss_pct));
      const stroke = maxLoss > 0 ? "#f59e0b" : "#38bdf8";

      this._tooltipEl.innerHTML = `
        <div class="edge-tooltip-title">${escapeHtml(title)}</div>
        <svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">
          <polyline fill="none" stroke="${stroke}" stroke-width="2" points="${pts}" />
        </svg>
        <div class="edge-tooltip-stats">
          <span>RTT ${latest.rtt_ms}ms</span>
          <span>Jit ${latest.jitter_ms}ms</span>
          <span>Loss ${maxLoss}%</span>
        </div>
      `;
    }
    this._tooltipEl.classList.remove("hidden");
    this._positionEdgeTooltip(origEvt);
  }

  _positionEdgeTooltip(origEvt) {
    if (!origEvt) return;
    const rect = this.container.getBoundingClientRect();
    const x = Math.min(origEvt.clientX - rect.left + 14, rect.width - 230);
    const y = Math.min(origEvt.clientY - rect.top + 14, rect.height - 95);
    this._tooltipEl.style.left = `${Math.max(8, x)}px`;
    this._tooltipEl.style.top = `${Math.max(8, y)}px`;
  }

  setBlastRadiusOverlay(blast) {
    this.overlay = {
      type: "blast",
      targetId: blast.target_node_id,
      affectedNodeIds: new Set(blast.affected_node_ids),
      affectedLinkIds: new Set(blast.affected_link_ids),
    };
    this.render(this.topology, false);
  }

  setDiffOverlay(diff) {
    this.overlay = {
      type: "diff",
      addedHosts: new Set(diff.added_nodes.map((n) => n.hostname)),
      changedIds: new Set(diff.status_changed_nodes.map((n) => n.id)),
    };
    this.render(this.topology, false);
  }

  clearOverlay() {
    this.overlay = null;
    this.render(this.topology, false);
  }

  _findContainingZone(x, y) {
    const candidates = this.topology.zones.filter((z) => {
      const halfW = z.width / 2;
      const halfH = z.height / 2;
      return (
        x >= z.canvas_x - halfW &&
        x <= z.canvas_x + halfW &&
        y >= z.canvas_y - halfH &&
        y <= z.canvas_y + halfH
      );
    });
    if (!candidates.length) return null;
    candidates.sort((a, b) => a.width * a.height - b.width * b.height);
    return candidates[0];
  }

  render(topology, runLayout = false) {
    this.topology = topology;
    const vlanMap = new Map(topology.vlans.map((v) => [v.id, v]));
    const childCountMap = new Map();
    for (const n of topology.nodes) {
      if (n.parent_node_id) {
        childCountMap.set(n.parent_node_id, (childCountMap.get(n.parent_node_id) || 0) + 1);
      }
    }

    const collapsedZoneIds = new Set(
      topology.zones.filter((z) => z.is_collapsed).map((z) => z.id)
    );

    const elements = [];
    for (const z of topology.zones) {
      const memberCount = topology.nodes.filter((n) => n.zone_id === z.id).length;
      elements.push({
        group: "nodes",
        data: {
          id: `zone_${z.id}`,
          kind: "zone",
          width: z.is_collapsed ? 220 : z.width,
          height: z.is_collapsed ? 56 : z.height,
          colorHex: z.color_hex,
          memberCount,
          raw: z,
        },
        position: { x: z.canvas_x, y: z.canvas_y },
      });
    }

    const nowMs = Date.now();
    const visibleNodeIds = new Set();
    for (const n of topology.nodes) {
      const hiddenByHyp = n.parent_node_id && this.collapsedHypervisors.has(n.parent_node_id);
      const hiddenByZone = n.zone_id && collapsedZoneIds.has(n.zone_id);
      const hiddenByOffline = !this.filters.showOffline && !n.is_online;
      const hasRandMac = (n.interfaces || []).some((ifc) => ifc.is_randomized_mac);
      const hiddenByRand =
        this.filters.hideRandomMacs && (n.trust_status === "ephemeral" || (hasRandMac && n.trust_status !== "trusted"));

      const nodeVlans = [];
      let primaryIp = null;
      let vlanColor = "#38bdf8";
      let serviceCount = 0;
      let tlsExpiringSoon = false;

      for (const iface of n.interfaces || []) {
        for (const ip of iface.ip_addresses || []) {
          if (!primaryIp) {
            primaryIp = ip.ip_address;
            const v = vlanMap.get(ip.vlan_id);
            if (v) vlanColor = v.color_hex;
          }
          if (ip.vlan_id) nodeVlans.push(ip.vlan_id);
          for (const svc of ip.services || []) {
            serviceCount += 1;
            if (svc.tls_expires_at) {
              const daysLeft = (new Date(svc.tls_expires_at).getTime() - nowMs) / 86400000;
              if (daysLeft <= 14) tlsExpiringSoon = true;
            }
          }
        }
      }

      const hiddenByVlan =
        this.filters.activeVlans.size > 0 &&
        nodeVlans.length > 0 &&
        !nodeVlans.some((vid) => this.filters.activeVlans.has(vid));

      if (hiddenByHyp || hiddenByZone || hiddenByOffline || hiddenByRand || hiddenByVlan) {
        continue;
      }

      visibleNodeIds.add(n.id);
      const matchesSearch = this._nodeMatchesSearch(n, this.filters.search);
      const hasSearch = this.filters.search.trim().length > 0;

      let overlayClass = "";
      let overlayDimmed = false;
      if (this.overlay?.type === "blast") {
        if (n.id === this.overlay.targetId) overlayClass = "blast-target";
        else if (this.overlay.affectedNodeIds.has(n.id)) overlayClass = "blast-affected";
        else overlayDimmed = true;
      } else if (this.overlay?.type === "diff") {
        if (this.overlay.addedHosts.has(n.hostname)) overlayClass = "diff-added";
        else if (this.overlay.changedIds.has(n.id)) overlayClass = "diff-changed";
        else overlayDimmed = true;
      }

      elements.push({
        group: "nodes",
        data: {
          id: `node_${n.id}`,
          kind: "device",
          primaryIp,
          vlanColor,
          serviceCount,
          containerCount: (n.containers || []).length,
          hasRandMac,
          tlsExpiringSoon,
          childCount: childCountMap.get(n.id) || 0,
          highlighted: hasSearch && matchesSearch,
          dimmed: (hasSearch && !matchesSearch) || overlayDimmed,
          overlayClass,
          raw: n,
        },
        position: { x: n.canvas_x || 0, y: n.canvas_y || 0 },
      });
    }

    for (const a of topology.annotations) {
      elements.push({
        group: "nodes",
        data: { id: `ann_${a.id}`, kind: "annotation", raw: a },
        position: { x: a.canvas_x, y: a.canvas_y },
      });
    }

    for (const l of topology.links) {
      if (!this.filters.linkTypes.has(l.link_type)) continue;
      if (!visibleNodeIds.has(l.source_node_id) || !visibleNodeIds.has(l.target_node_id)) {
        continue;
      }
      const label = l.custom_label || l.port_label || "";
      const blastAffected =
        this.overlay?.type === "blast" && this.overlay.affectedLinkIds.has(l.id);
      const dimmed = this.overlay?.type === "blast" && !blastAffected;
      elements.push({
        group: "edges",
        data: {
          id: `link_${l.id}`,
          source: `node_${l.source_node_id}`,
          target: `node_${l.target_node_id}`,
          linkType: l.link_type,
          label,
          offline: !l.is_online,
          blastAffected,
          dimmed,
          raw: l,
        },
      });
    }

    this.cy.elements().remove();
    this.cy.add(elements);

    if (runLayout || this.layoutMode !== "preset") {
      this.applyLayout(this.layoutMode, false);
    } else {
      this.cy.layout({ name: "preset", fit: false }).run();
    }
  }

  _nodeMatchesSearch(node, query) {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    if ((node.hostname || "").toLowerCase().includes(q)) return true;
    if ((node.custom_label || "").toLowerCase().includes(q)) return true;
    if ((node.vendor_oui || "").toLowerCase().includes(q)) return true;
    for (const r of node.proxy_routes || []) {
      if ((r.domain || "").toLowerCase().includes(q)) return true;
    }
    for (const c of node.containers || []) {
      if ((c.name || "").toLowerCase().includes(q)) return true;
      if ((c.image || "").toLowerCase().includes(q)) return true;
    }
    for (const iface of node.interfaces || []) {
      if ((iface.mac_address || "").toLowerCase().includes(q)) return true;
      if ((iface.ssid || "").toLowerCase().includes(q)) return true;
      if ((iface.switch_port || "").toLowerCase().includes(q)) return true;
      for (const ip of iface.ip_addresses || []) {
        if ((ip.ip_address || "").toLowerCase().includes(q)) return true;
        if ((ip.dns_name || "").toLowerCase().includes(q)) return true;
        for (const svc of ip.services || []) {
          if (String(svc.port).includes(q)) return true;
          if ((svc.service_name || "").toLowerCase().includes(q)) return true;
          if ((svc.http_title || "").toLowerCase().includes(q)) return true;
        }
      }
    }
    return false;
  }

  applyLayout(mode, saveAutoLayout = false) {
    this.layoutMode = mode;
    if (mode === "preset") {
      this.cy.$('node[kind="device"]').forEach((cyNode) => {
        const raw = cyNode.data("raw");
        cyNode.position({ x: raw.canvas_x, y: raw.canvas_y });
      });
      this.cy.$('node[kind="zone"], node[kind="annotation"]').style("display", "element");
      this.cy.fit(undefined, 40);
      return;
    }

    this.cy.$('node[kind="zone"]').style("display", "none");
    const deviceGraph = this.cy.$('node[kind="device"], edge');

    let layoutOpts;
    if (mode === "dagre-tb" || mode === "dagre-lr") {
      layoutOpts = {
        name: "dagre",
        rankDir: mode === "dagre-lr" ? "LR" : "TB",
        nodeSep: 55,
        rankSep: 95,
        padding: 40,
        animate: true,
        animationDuration: 300,
      };
    } else if (mode === "fcose") {
      layoutOpts = {
        name: "fcose",
        quality: "default",
        idealEdgeLength: 160,
        nodeRepulsion: 7500,
        animate: true,
        animationDuration: 350,
      };
    }

    const layout = deviceGraph.layout(layoutOpts);
    layout.one("layoutstop", async () => {
      if (saveAutoLayout) {
        const updates = [];
        this.cy.$('node[kind="device"]').forEach((cyNode) => {
          const raw = cyNode.data("raw");
          if (!raw.is_pinned) {
            const pos = cyNode.position();
            raw.canvas_x = pos.x;
            raw.canvas_y = pos.y;
            updates.push({ id: raw.id, canvas_x: pos.x, canvas_y: pos.y });
          } else {
            cyNode.position({ x: raw.canvas_x, y: raw.canvas_y });
          }
        });
        if (updates.length) await api.savePositions(updates);
      }
      this.cy.fit(undefined, 40);
    });
    layout.run();
  }

  async alignSelected(direction) {
    const selected = this.cy.$('node[kind="device"]:selected');
    if (selected.length < 2) return;

    const items = selected.map((el) => ({
      el,
      raw: el.data("raw"),
      x: el.position("x"),
      y: el.position("y"),
    }));

    if (direction === "left") {
      const minX = snapCoord(Math.min(...items.map((i) => i.x)), this.snapToGrid);
      items.forEach((i) => (i.x = minX));
    } else if (direction === "top") {
      const minY = snapCoord(Math.min(...items.map((i) => i.y)), this.snapToGrid);
      items.forEach((i) => (i.y = minY));
    } else if (direction === "dist-h" && items.length >= 3) {
      items.sort((a, b) => a.x - b.x);
      const start = items[0].x;
      const step = (items[items.length - 1].x - start) / (items.length - 1);
      items.forEach((i, idx) => (i.x = snapCoord(start + step * idx, this.snapToGrid)));
    } else if (direction === "dist-v" && items.length >= 3) {
      items.sort((a, b) => a.y - b.y);
      const start = items[0].y;
      const step = (items[items.length - 1].y - start) / (items.length - 1);
      items.forEach((i, idx) => (i.y = snapCoord(start + step * idx, this.snapToGrid)));
    }

    const payload = [];
    for (const i of items) {
      i.el.position({ x: i.x, y: i.y });
      i.raw.canvas_x = i.x;
      i.raw.canvas_y = i.y;
      payload.push({ id: i.raw.id, canvas_x: i.x, canvas_y: i.y });
    }
    await api.savePositions(payload);
    this.cb.onToast(`Aligned ${items.length} nodes`);
  }

  fit() {
    this.cy.fit(undefined, 40);
  }
}
