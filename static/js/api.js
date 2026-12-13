async function request(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status} ${res.statusText}: ${text}`);
  }
  if (res.status === 204) return null;
  return res.json();
}

export const api = {
  getTopology: () => request("/api/topology"),

  savePositions: (positions) =>
    request("/api/nodes/positions", {
      method: "PATCH",
      body: JSON.stringify({ positions }),
    }),

  createNode: (data) =>
    request("/api/nodes", { method: "POST", body: JSON.stringify(data) }),

  updateNode: (id, data) =>
    request(`/api/nodes/${id}`, { method: "PATCH", body: JSON.stringify(data) }),

  deleteNode: (id) => request(`/api/nodes/${id}`, { method: "DELETE" }),

  createZone: (data) =>
    request("/api/zones", { method: "POST", body: JSON.stringify(data) }),

  updateZone: (id, data) =>
    request(`/api/zones/${id}`, { method: "PATCH", body: JSON.stringify(data) }),

  deleteZone: (id) => request(`/api/zones/${id}`, { method: "DELETE" }),

  updateLink: (id, data) =>
    request(`/api/links/${id}`, { method: "PATCH", body: JSON.stringify(data) }),

  deleteLink: (id) => request(`/api/links/${id}`, { method: "DELETE" }),

  createAnnotation: (data) =>
    request("/api/annotations", { method: "POST", body: JSON.stringify(data) }),

  updateAnnotation: (id, data) =>
    request(`/api/annotations/${id}`, { method: "PATCH", body: JSON.stringify(data) }),

  deleteAnnotation: (id) => request(`/api/annotations/${id}`, { method: "DELETE" }),

  ackEvent: (id) =>
    request(`/api/events/${id}/acknowledge`, { method: "PATCH" }),

  ackAllEvents: () =>
    request("/api/events/acknowledge-all", { method: "POST" }),

  getSetupStatus: () => request("/api/setup/status"),

  completeSetup: (payload) =>
    request("/api/setup/complete", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getDiscoveryStatus: () => request("/api/discovery/status"),

  getCollectorConfigs: () => request("/api/collectors/config"),

  saveCollectorConfig: (name, payload) =>
    request(`/api/collectors/config/${name}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  testCollector: (name, payload) =>
    request(`/api/collectors/test/${name}`, {
      method: "POST",
      body: JSON.stringify(payload || {}),
    }),

  runDiscovery: (subnetCidrs = null) =>
    request("/api/discovery/run", {
      method: "POST",
      body: subnetCidrs ? JSON.stringify({ subnet_cidrs: subnetCidrs }) : null,
    }),

  seedDemo: () => request("/api/discovery/seed-demo?reset=true", { method: "POST" }),

  clearData: () => request("/api/discovery/clear", { method: "POST" }),

  getBlastRadius: (nodeId, params = {}) => {
    const qs = new URLSearchParams();
    if (params.switch_port) qs.set("switch_port", params.switch_port);
    if (params.vlan_id) qs.set("vlan_id", String(params.vlan_id));
    const q = qs.toString();
    return request(`/api/analysis/blast-radius/${nodeId}${q ? `?${q}` : ""}`);
  },

  getIpamHeatmap: () => request("/api/ipam/heatmap"),

  getTriage: () => request("/api/triage"),

  trustAllHardware: () => request("/api/triage/trust-all", { method: "POST" }),

  setNodeTrust: (nodeId, trustStatus) =>
    request(`/api/nodes/${nodeId}/trust`, {
      method: "PATCH",
      body: JSON.stringify({ trust_status: trustStatus }),
    }),

  getFirewallMatrix: () => request("/api/firewall/matrix"),

  getSnapshots: () => request("/api/snapshots"),

  createSnapshot: (label) =>
    request("/api/snapshots", {
      method: "POST",
      body: JSON.stringify({ label }),
    }),

  diffSnapshot: (snapshotId) => request(`/api/snapshots/${snapshotId}/diff`),

  deleteSnapshot: (snapshotId) =>
    request(`/api/snapshots/${snapshotId}`, { method: "DELETE" }),
};
