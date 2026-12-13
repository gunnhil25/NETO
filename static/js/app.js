import { api } from "./api.js";
import { TopologyCanvas } from "./canvas.js";
import { FeatureModals } from "./features.js";
import { InspectorDrawer } from "./inspector.js";
import { ModalManager } from "./modals.js";

function showToast(msg) {
  const container = document.getElementById("toast-container");
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = msg;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3000);
}

let topology = null;

const overlayBanner = document.getElementById("overlay-banner");
const overlayBannerText = document.getElementById("overlay-banner-text");

function clearOverlayBanner() {
  overlayBanner.classList.add("hidden");
  overlayBanner.classList.remove("diff-mode");
  canvas.clearOverlay();
}

document.getElementById("overlay-banner-exit").addEventListener("click", clearOverlayBanner);

const modals = new ModalManager(async (msg) => {
  showToast(msg);
  await loadTopology();
});

async function runBlastRadius(nodeId, switchPort = null) {
  const blast = await api.getBlastRadius(nodeId, switchPort ? { switch_port: switchPort } : {});
  canvas.setBlastRadiusOverlay(blast);
  overlayBanner.classList.remove("hidden", "diff-mode");
  const topSvcs = blast.affected_services
    .slice(0, 4)
    .map((s) => s.domain || s.http_title || `${s.node_hostname}:${s.port}`)
    .join(", ");
  overlayBannerText.innerHTML = `<strong>Blast Radius:</strong> ${blast.summary}${
    topSvcs ? ` <span class="svc-meta">(${topSvcs}${blast.affected_services.length > 4 ? ", ..." : ""})</span>` : ""
  }`;
}

const inspector = new InspectorDrawer({
  onEditNode: (node) => modals.openNodeEditor(node, topology, false),
  onBlastRadius: (nodeId, switchPort) => runBlastRadius(nodeId, switchPort),
  onNodeUpdated: async () => {
    await loadTopology();
  },
  onRefresh: () => loadTopology(),
  onToast: showToast,
});

const canvas = new TopologyCanvas(document.getElementById("cy"), {
  onSelectNode: (node) => inspector.open(node, topology),
  onClearSelection: () => inspector.close(),
  onEditNode: (node) => modals.openNodeEditor(node, topology, false),
  onEditZone: (zone) => modals.openZoneEditor(zone, false),
  onEditAnnotation: (ann) => modals.openAnnotationEditor(ann, false),
  onEditLink: (link) => modals.openLinkEditor(link),
  onToggleZoneCollapse: async (zone) => {
    await api.updateZone(zone.id, { is_collapsed: !zone.is_collapsed });
    await loadTopology();
  },
  onSelectionCountChange: (count) => {
    const alignTools = document.getElementById("align-tools");
    alignTools.classList.toggle("disabled", count < 2);
  },
  onToast: showToast,
});

const features = new FeatureModals({
  onToast: showToast,
  onRefresh: () => loadTopology(),
  onFocusNode: (nodeId) => {
    const node = topology?.nodes.find((n) => n.id === nodeId);
    if (node) {
      inspector.open(node, topology);
      const cyNode = canvas.cy.getElementById(`node_${nodeId}`);
      if (cyNode.length) {
        canvas.cy.animate({ center: { eles: cyNode }, zoom: 1.15 }, { duration: 250 });
      }
    }
  },
  onApplyDiffOverlay: (diff) => {
    canvas.setDiffOverlay(diff);
    overlayBanner.classList.remove("hidden");
    overlayBanner.classList.add("diff-mode");
    overlayBannerText.innerHTML = `<strong>Snapshot Diff ("${diff.label}"):</strong> +${diff.added_nodes.length} added, -${diff.removed_nodes.length} removed, ${diff.status_changed_nodes.length} status changed, +${diff.opened_services.length} ports opened`;
  },
});

async function loadTopology(runLayout = false) {
  topology = await api.getTopology();
  renderVlanPills();
  renderEventsPopover();
  renderTriageBadge();
  renderStatsSummary();
  canvas.render(topology, runLayout);

  if (inspector.currentNode) {
    const refreshed = topology.nodes.find((n) => n.id === inspector.currentNode.id);
    if (refreshed) inspector.open(refreshed, topology);
    else inspector.close();
  }
}

function renderTriageBadge() {
  const badge = document.getElementById("triage-badge");
  const count = topology.nodes.filter(
    (n) =>
      n.trust_status !== "trusted" ||
      (n.interfaces || []).some((ifc) => ifc.is_randomized_mac)
  ).length;
  if (count > 0) {
    badge.textContent = String(count);
    badge.classList.remove("hidden");
  } else {
    badge.classList.add("hidden");
  }
}

function renderVlanPills() {
  const container = document.getElementById("vlan-pills");
  container.innerHTML = "";

  const allBtn = document.createElement("button");
  allBtn.className = `vlan-pill ${canvas.filters.activeVlans.size === 0 ? "active" : ""}`;
  allBtn.textContent = "All";
  allBtn.onclick = () => {
    canvas.filters.activeVlans.clear();
    renderVlanPills();
    canvas.render(topology, false);
  };
  container.appendChild(allBtn);

  for (const v of topology.vlans) {
    const isSelected = canvas.filters.activeVlans.has(v.id);
    const pill = document.createElement("button");
    pill.className = `vlan-pill ${
      isSelected ? "active" : canvas.filters.activeVlans.size > 0 ? "dimmed" : ""
    }`;
    pill.innerHTML = `<span class="vlan-dot" style="background:${v.color_hex}"></span> VLAN ${v.vlan_tag} • ${v.name}`;
    pill.onclick = () => {
      if (isSelected) canvas.filters.activeVlans.delete(v.id);
      else canvas.filters.activeVlans.add(v.id);
      renderVlanPills();
      canvas.render(topology, false);
    };
    container.appendChild(pill);
  }
}

function renderStatsSummary() {
  const el = document.getElementById("stats-summary");
  const online = topology.nodes.filter((n) => n.is_online).length;
  el.textContent = `${online}/${topology.nodes.length} online • ${topology.links.length} links • ${topology.zones.length} zones`;
}

function renderEventsPopover() {
  const list = document.getElementById("events-list");
  const badge = document.getElementById("events-badge");
  const unack = topology.events.filter((e) => !e.acknowledged).length;

  if (unack > 0) {
    badge.textContent = String(unack);
    badge.classList.remove("hidden");
  } else {
    badge.classList.add("hidden");
  }

  list.innerHTML = topology.events.length
    ? topology.events
        .slice(0, 25)
        .map(
          (ev) => `<div class="event-row ${ev.acknowledged ? "ack" : ""}">
            <div>
              <strong>${ev.event_type}</strong>
              <div class="svc-meta mono">${JSON.stringify(ev.details_json)}</div>
            </div>
            ${
              ev.acknowledged
                ? ""
                : `<button class="link-btn" data-ev-ack="${ev.id}">Ack</button>`
            }
          </div>`
        )
        .join("")
    : `<div class="svc-meta">No events recorded yet.</div>`;

  list.querySelectorAll("[data-ev-ack]").forEach((btn) => {
    btn.onclick = async () => {
      await api.ackEvent(Number(btn.dataset.evAck));
      await loadTopology();
    };
  });
}

// Toolbar Bindings
const searchInput = document.getElementById("search-input");
const searchClear = document.getElementById("search-clear");
searchInput.addEventListener("input", () => {
  canvas.filters.search = searchInput.value;
  searchClear.classList.toggle("hidden", !searchInput.value);
  canvas.render(topology, false);
});
searchClear.addEventListener("click", () => {
  searchInput.value = "";
  canvas.filters.search = "";
  searchClear.classList.add("hidden");
  canvas.render(topology, false);
});

document.getElementById("layout-select").addEventListener("change", (e) => {
  canvas.applyLayout(e.target.value, false);
});

const snapBtn = document.getElementById("btn-snap-grid");
snapBtn.addEventListener("click", () => {
  canvas.snapToGrid = !canvas.snapToGrid;
  snapBtn.classList.toggle("active", canvas.snapToGrid);
  document.getElementById("cy").classList.toggle("grid-bg", canvas.snapToGrid);
});

const offlineBtn = document.getElementById("btn-toggle-offline");
offlineBtn.addEventListener("click", () => {
  canvas.filters.showOffline = !canvas.filters.showOffline;
  offlineBtn.classList.toggle("active", canvas.filters.showOffline);
  canvas.render(topology, false);
});

const randBtn = document.getElementById("btn-toggle-randmac");
randBtn.addEventListener("click", () => {
  canvas.filters.hideRandomMacs = !canvas.filters.hideRandomMacs;
  randBtn.classList.toggle("active", canvas.filters.hideRandomMacs);
  canvas.render(topology, false);
});

const linkMenu = document.getElementById("link-filter-menu");
document.getElementById("btn-link-filter").addEventListener("click", (e) => {
  e.stopPropagation();
  linkMenu.classList.toggle("hidden");
});
linkMenu.querySelectorAll("input[data-link-type]").forEach((cb) => {
  cb.addEventListener("change", () => {
    if (cb.checked) canvas.filters.linkTypes.add(cb.dataset.linkType);
    else canvas.filters.linkTypes.delete(cb.dataset.linkType);
    canvas.render(topology, false);
  });
});

const eventsPopover = document.getElementById("events-popover");
document.getElementById("btn-events").addEventListener("click", (e) => {
  e.stopPropagation();
  eventsPopover.classList.toggle("hidden");
});
document.getElementById("btn-ack-all").addEventListener("click", async () => {
  await api.ackAllEvents();
  await loadTopology();
});

document.addEventListener("click", (e) => {
  if (!linkMenu.contains(e.target)) linkMenu.classList.add("hidden");
  if (!eventsPopover.contains(e.target)) eventsPopover.classList.add("hidden");
});

// Feature Modal Buttons
document.getElementById("btn-ipam").addEventListener("click", () => features.openIpam());
document.getElementById("btn-triage").addEventListener("click", () => features.openTriage());
document.getElementById("btn-firewall").addEventListener("click", () => features.openFirewallMatrix());
document.getElementById("btn-snapshots").addEventListener("click", () => features.openSnapshots());
document.getElementById("btn-export").addEventListener("click", () => features.openExport(topology, canvas.filters));
document.getElementById("btn-collectors").addEventListener("click", () => features.openCollectors());

// Left Palette Actions
document.getElementById("btn-add-zone").addEventListener("click", () => modals.openZoneEditor(null, true));
document.getElementById("btn-add-note").addEventListener("click", () => modals.openAnnotationEditor(null, true));
document.getElementById("btn-add-node").addEventListener("click", () => modals.openNodeEditor(null, topology, true));
document.getElementById("btn-fit-view").addEventListener("click", () => canvas.fit());

document.querySelectorAll("[data-align]").forEach((btn) => {
  btn.addEventListener("click", () => canvas.alignSelected(btn.dataset.align));
});

document.getElementById("btn-seed-demo").addEventListener("click", async () => {
  clearOverlayBanner();
  await api.seedDemo();
  showToast("Seeded 5-VLAN homelab demo topology");
  await loadTopology();
  canvas.fit();
});

document.getElementById("btn-clear-data").addEventListener("click", async () => {
  if (!confirm("Clear all topology data, zones, links, and events?")) return;
  clearOverlayBanner();
  inspector.close();
  await api.clearData();
  showToast("Cleared all topology data");
  await loadTopology();
});

document.getElementById("btn-discovery").addEventListener("click", async () => {
  showToast("Running discovery collectors...");
  try {
    const res = await api.runDiscovery();
    if (!(res.sources_run || []).length) {
      showToast("No collectors enabled — opening Collectors & Quick Subnet Scan");
      features.openCollectors();
      return;
    }
    if ((res.warnings || []).length) {
      showToast(`Scan finished with warning: ${res.warnings[0]}`);
    } else {
      showToast(`Discovery complete (${res.nodes_upserted || 0} nodes, ${res.services_upserted || 0} services)`);
    }
    await loadTopology();
    canvas.fit();
  } catch (err) {
    showToast(`Discovery error: ${err.message}`);
  }
});

async function boot() {
  try {
    const setup = await api.getSetupStatus();
    if (!setup.setup_completed) {
      await loadTopology();
      features.openOnboarding(async (res, msg) => {
        const sum = res?.scan_summary;
        if (sum && sum.nodes_upserted !== undefined) {
          showToast(
            `${msg} — discovered ${sum.nodes_upserted} node(s), ${sum.services_upserted || 0} service(s)`
          );
        } else {
          showToast(msg || "Setup complete");
        }
        await loadTopology();
        canvas.fit();
      });
      return;
    }
  } catch {
    // Fall through to standard topology load
  }
  await loadTopology();
  canvas.fit();
}

boot();
