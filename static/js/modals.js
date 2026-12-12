import { api } from "./api.js";

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export class ModalManager {
  constructor(onSaved) {
    this.onSaved = onSaved;
    this.backdrop = document.getElementById("modal-backdrop");
    this.titleEl = document.getElementById("modal-title");
    this.formEl = document.getElementById("modal-form");
    document.getElementById("modal-close").addEventListener("click", () => this.close());
    this.backdrop.addEventListener("click", (e) => {
      if (e.target === this.backdrop) this.close();
    });
  }

  close() {
    this.backdrop.classList.add("hidden");
    this.formEl.innerHTML = "";
  }

  openNodeEditor(node, topology, isCreate = false) {
    this.titleEl.textContent = isCreate
      ? "Add Device Node"
      : `Edit Node: ${node.hostname}`;
    const zonesOpts = [
      `<option value="">— No Zone —</option>`,
      ...(topology.zones || []).map(
        (z) =>
          `<option value="${z.id}" ${node?.zone_id === z.id ? "selected" : ""}>${esc(
            z.name
          )}</option>`
      ),
    ].join("");

    const types = ["router", "switch", "ap", "hypervisor", "vm", "lxc", "server", "client", "iot"];
    const typeOpts = types
      .map(
        (t) =>
          `<option value="${t}" ${
            (node?.node_type || "client") === t ? "selected" : ""
          }>${t}</option>`
      )
      .join("");

    const icons = ["", "router", "switch", "ap", "hypervisor", "server", "vm", "lxc", "client", "phone", "iot"];
    const iconOpts = icons
      .map(
        (ic) =>
          `<option value="${ic}" ${
            (node?.icon_override || "") === ic ? "selected" : ""
          }>${ic || "(Default by type)"}</option>`
      )
      .join("");

    this.formEl.innerHTML = `
      ${
        isCreate
          ? `<div class="form-field"><label>Hostname</label><input class="form-input" name="hostname" required placeholder="proxmox-02" /></div>`
          : ""
      }
      <div class="form-field">
        <label>Custom Label</label>
        <input class="form-input" name="custom_label" value="${esc(
          node?.custom_label || ""
        )}" placeholder="${esc(node?.hostname || "Display label")}" />
      </div>
      <div class="form-row-2">
        <div class="form-field">
          <label>Node Type</label>
          <select class="form-select" name="node_type">${typeOpts}</select>
        </div>
        <div class="form-field">
          <label>Icon Override</label>
          <select class="form-select" name="icon_override">${iconOpts}</select>
        </div>
      </div>
      <div class="form-row-2">
        <div class="form-field">
          <label>Zone</label>
          <select class="form-select" name="zone_id">${zonesOpts}</select>
        </div>
        <div class="form-field">
          <label>Pin Position</label>
          <select class="form-select" name="is_pinned">
            <option value="true" ${node?.is_pinned ? "selected" : ""}>Pinned</option>
            <option value="false" ${!node?.is_pinned ? "selected" : ""}>Unpinned</option>
          </select>
        </div>
      </div>
      <div class="modal-footer">
        ${
          !isCreate
            ? `<button type="button" id="modal-delete" class="btn btn-danger">Delete</button>`
            : `<span></span>`
        }
        <div style="display:flex;gap:8px;">
          <button type="button" id="modal-cancel" class="btn">Cancel</button>
          <button type="submit" class="btn btn-primary">Save</button>
        </div>
      </div>
    `;

    this.backdrop.classList.remove("hidden");
    this.formEl.querySelector("#modal-cancel").onclick = () => this.close();
    if (!isCreate) {
      this.formEl.querySelector("#modal-delete").onclick = async () => {
        await api.deleteNode(node.id);
        this.close();
        this.onSaved("Node deleted");
      };
    }

    this.formEl.onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(this.formEl);
      const payload = {
        custom_label: fd.get("custom_label") || null,
        node_type: fd.get("node_type"),
        icon_override: fd.get("icon_override") || null,
        zone_id: fd.get("zone_id") ? Number(fd.get("zone_id")) : null,
        is_pinned: fd.get("is_pinned") === "true",
      };
      if (isCreate) {
        payload.hostname = fd.get("hostname");
        payload.canvas_x = 400;
        payload.canvas_y = 300;
        await api.createNode(payload);
        this.close();
        this.onSaved("Node created");
      } else {
        await api.updateNode(node.id, payload);
        this.close();
        this.onSaved("Node updated");
      }
    };
  }

  openZoneEditor(zone, isCreate = false) {
    this.titleEl.textContent = isCreate ? "Create Zone Container" : `Edit Zone: ${zone.name}`;
    const zTypes = ["physical_room", "rack", "vlan_group", "cluster", "custom"];
    const opts = zTypes
      .map(
        (t) =>
          `<option value="${t}" ${
            (zone?.zone_type || "custom") === t ? "selected" : ""
          }>${t}</option>`
      )
      .join("");

    this.formEl.innerHTML = `
      <div class="form-field">
        <label>Zone Name</label>
        <input class="form-input" name="name" required value="${esc(
          zone?.name || ""
        )}" placeholder="12U Rack" />
      </div>
      <div class="form-row-2">
        <div class="form-field">
          <label>Zone Type</label>
          <select class="form-select" name="zone_type">${opts}</select>
        </div>
        <div class="form-field">
          <label>Tint Color</label>
          <input class="form-input" type="color" name="color_hex" value="${esc(
            zone?.color_hex || "#0ea5e9"
          )}" style="height:32px;padding:2px;" />
        </div>
      </div>
      <div class="form-row-2">
        <div class="form-field">
          <label>Width (px)</label>
          <input class="form-input" type="number" name="width" value="${
            zone?.width || 420
          }" min="180" max="2000" />
        </div>
        <div class="form-field">
          <label>Height (px)</label>
          <input class="form-input" type="number" name="height" value="${
            zone?.height || 280
          }" min="120" max="2000" />
        </div>
      </div>
      <div class="modal-footer">
        ${
          !isCreate
            ? `<button type="button" id="modal-delete" class="btn btn-danger">Delete</button>`
            : `<span></span>`
        }
        <div style="display:flex;gap:8px;">
          <button type="button" id="modal-cancel" class="btn">Cancel</button>
          <button type="submit" class="btn btn-primary">Save</button>
        </div>
      </div>
    `;

    this.backdrop.classList.remove("hidden");
    this.formEl.querySelector("#modal-cancel").onclick = () => this.close();
    if (!isCreate) {
      this.formEl.querySelector("#modal-delete").onclick = async () => {
        await api.deleteZone(zone.id);
        this.close();
        this.onSaved("Zone deleted");
      };
    }

    this.formEl.onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(this.formEl);
      const payload = {
        name: fd.get("name"),
        zone_type: fd.get("zone_type"),
        color_hex: fd.get("color_hex"),
        width: Number(fd.get("width")),
        height: Number(fd.get("height")),
      };
      if (isCreate) {
        payload.canvas_x = 500;
        payload.canvas_y = 350;
        await api.createZone(payload);
        this.close();
        this.onSaved("Zone created");
      } else {
        await api.updateZone(zone.id, payload);
        this.close();
        this.onSaved("Zone updated");
      }
    };
  }

  openLinkEditor(link) {
    this.titleEl.textContent = "Edit Link";
    const lTypes = ["trunk", "ethernet", "wifi", "virtual_bridge"];
    const opts = lTypes
      .map(
        (t) =>
          `<option value="${t}" ${link.link_type === t ? "selected" : ""}>${t}</option>`
      )
      .join("");

    this.formEl.innerHTML = `
      <div class="form-field">
        <label>Custom Label</label>
        <input class="form-input" name="custom_label" value="${esc(
          link.custom_label || ""
        )}" placeholder="Override port label" />
      </div>
      <div class="form-row-2">
        <div class="form-field">
          <label>Link Type</label>
          <select class="form-select" name="link_type">${opts}</select>
        </div>
        <div class="form-field">
          <label>Port Label</label>
          <input class="form-input" name="port_label" value="${esc(
            link.port_label || ""
          )}" placeholder="gi4" />
        </div>
      </div>
      <div class="form-field">
        <label>Speed Label</label>
        <input class="form-input" name="speed_label" value="${esc(
          link.speed_label || ""
        )}" placeholder="10GbE" />
      </div>
      <div class="modal-footer">
        <button type="button" id="modal-delete" class="btn btn-danger">Delete</button>
        <div style="display:flex;gap:8px;">
          <button type="button" id="modal-cancel" class="btn">Cancel</button>
          <button type="submit" class="btn btn-primary">Save</button>
        </div>
      </div>
    `;

    this.backdrop.classList.remove("hidden");
    this.formEl.querySelector("#modal-cancel").onclick = () => this.close();
    this.formEl.querySelector("#modal-delete").onclick = async () => {
      await api.deleteLink(link.id);
      this.close();
      this.onSaved("Link deleted");
    };
    this.formEl.onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(this.formEl);
      await api.updateLink(link.id, {
        custom_label: fd.get("custom_label") || null,
        link_type: fd.get("link_type"),
        port_label: fd.get("port_label") || null,
        speed_label: fd.get("speed_label") || null,
      });
      this.close();
      this.onSaved("Link updated");
    };
  }

  openAnnotationEditor(ann, isCreate = false) {
    this.titleEl.textContent = isCreate ? "Add Canvas Note" : "Edit Annotation";
    this.formEl.innerHTML = `
      <div class="form-field">
        <label>Note Text</label>
        <textarea class="form-textarea" name="text" rows="3" required placeholder="VLAN 40 isolated from LAN">${esc(
          ann?.text || ""
        )}</textarea>
      </div>
      <div class="form-row-2">
        <div class="form-field">
          <label>Font Size (px)</label>
          <input class="form-input" type="number" name="font_size" min="10" max="42" value="${
            ann?.font_size || 13
          }" />
        </div>
        <div class="form-field">
          <label>Text Color</label>
          <input class="form-input" type="color" name="color_hex" value="${esc(
            ann?.color_hex || "#94a3b8"
          )}" style="height:32px;padding:2px;" />
        </div>
      </div>
      <div class="modal-footer">
        ${
          !isCreate
            ? `<button type="button" id="modal-delete" class="btn btn-danger">Delete</button>`
            : `<span></span>`
        }
        <div style="display:flex;gap:8px;">
          <button type="button" id="modal-cancel" class="btn">Cancel</button>
          <button type="submit" class="btn btn-primary">Save</button>
        </div>
      </div>
    `;

    this.backdrop.classList.remove("hidden");
    this.formEl.querySelector("#modal-cancel").onclick = () => this.close();
    if (!isCreate) {
      this.formEl.querySelector("#modal-delete").onclick = async () => {
        await api.deleteAnnotation(ann.id);
        this.close();
        this.onSaved("Annotation deleted");
      };
    }
    this.formEl.onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(this.formEl);
      const payload = {
        text: fd.get("text"),
        font_size: Number(fd.get("font_size")),
        color_hex: fd.get("color_hex"),
      };
      if (isCreate) {
        payload.canvas_x = 420;
        payload.canvas_y = 180;
        await api.createAnnotation(payload);
        this.close();
        this.onSaved("Annotation added");
      } else {
        await api.updateAnnotation(ann.id, payload);
        this.close();
        this.onSaved("Annotation updated");
      }
    };
  }
}
