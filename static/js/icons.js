export const DEVICE_ICONS = {
  router: `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8">
    <rect x="3" y="13" width="18" height="6" rx="2"></rect>
    <path d="M7 13V8M12 13V6M17 13V8M6 16h2M11 16h2M16 16h2"></path>
    <path d="M9.5 4.5a3.5 3.5 0 0 1 5 0"></path>
  </svg>`,

  switch: `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8">
    <rect x="2" y="7" width="20" height="10" rx="2"></rect>
    <path d="M6 11h2M10 11h2M14 11h2M18 11h0M6 14h2M10 14h2M14 14h2M18 14h0"></path>
  </svg>`,

  ap: `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8">
    <circle cx="12" cy="14" r="2.2"></circle>
    <path d="M8.5 10.5a5 5 0 0 1 7 0M5.5 7.5a9.5 9.5 0 0 1 13 0M12 16.2V21"></path>
  </svg>`,

  hypervisor: `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8">
    <rect x="3" y="3" width="18" height="6" rx="1.5"></rect>
    <rect x="3" y="10" width="18" height="6" rx="1.5"></rect>
    <path d="M6 6h2M6 13h2M15 6h3M15 13h3M7 19h10M12 16v3"></path>
  </svg>`,

  server: `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8">
    <rect x="4" y="3" width="16" height="7" rx="1.5"></rect>
    <rect x="4" y="13" width="16" height="7" rx="1.5"></rect>
    <circle cx="8" cy="6.5" r="0.8" fill="currentColor"></circle>
    <circle cx="8" cy="16.5" r="0.8" fill="currentColor"></circle>
    <path d="M12 6.5h4M12 16.5h4"></path>
  </svg>`,

  vm: `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8">
    <rect x="4" y="4" width="16" height="16" rx="2.5"></rect>
    <path d="M8 9l2.5 6L13 9M15 15V9l2 3 2-3v6" stroke-width="1.5"></path>
  </svg>`,

  lxc: `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8">
    <path d="M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3z"></path>
    <path d="M12 12l8-4.5M12 12v9M12 12L4 7.5"></path>
  </svg>`,

  client: `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8">
    <rect x="3" y="4" width="18" height="12" rx="2"></rect>
    <path d="M8 20h8M12 16v4"></path>
  </svg>`,

  phone: `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8">
    <rect x="7" y="2.5" width="10" height="19" rx="2"></rect>
    <path d="M11 18.5h2"></path>
  </svg>`,

  iot: `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8">
    <rect x="7" y="7" width="10" height="10" rx="2"></rect>
    <path d="M9 4v3M15 4v3M9 17v3M15 17v3M4 9h3M4 15h3M17 9h3M17 15h3"></path>
  </svg>`,
};

export function getDeviceIcon(nodeType, iconOverride) {
  const key = iconOverride || nodeType || "client";
  return DEVICE_ICONS[key] || DEVICE_ICONS.client;
}
